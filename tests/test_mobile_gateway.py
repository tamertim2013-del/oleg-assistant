from __future__ import annotations

import hashlib
import json
import pytest

from app.core.database import Database
from app.core.mobile_gateway import MobileGateway


class FakeRuntime:
    def build_system_prompt(self, text):
        return "system prompt"

    def run(self, model, messages, conversation_id=None):
        assert messages[-1]["role"] == "user"
        return "Ответ Олега"


def make_gateway(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    gateway = MobileGateway(db, FakeRuntime(), "test-model")
    return db, gateway


def test_pairing_code_is_single_use_and_token_is_not_stored(tmp_path):
    db, gateway = make_gateway(tmp_path)
    issued = gateway.issue_pairing_code()
    device = gateway._pair(issued["code"], "Android phone", "192.168.1.5")
    assert device["access_token"]
    with db.connection() as conn:
        row = conn.execute("SELECT token_hash FROM mobile_devices WHERE id=?",
                           (device["device_id"],)).fetchone()
    assert row["token_hash"] == hashlib.sha256(device["access_token"].encode()).hexdigest()
    with pytest.raises(PermissionError):
        gateway._pair(issued["code"], "Second phone", "192.168.1.5")


def test_pairing_code_expires_and_locks_after_five_attempts(tmp_path, monkeypatch):
    _, gateway = make_gateway(tmp_path)
    issued = gateway.issue_pairing_code()
    for _ in range(gateway.MAX_PAIRING_ATTEMPTS):
        with pytest.raises(PermissionError):
            gateway._pair("00000000", "Phone", "192.168.1.5")
    with pytest.raises(PermissionError, match="много попыток"):
        gateway._pair(issued["code"], "Phone", "192.168.1.5")


def test_token_authentication_and_revocation(tmp_path):
    db, gateway = make_gateway(tmp_path)
    issued = gateway.issue_pairing_code()
    device = gateway._pair(issued["code"], "Phone", "192.168.1.5")
    authenticated = gateway._authenticate("Bearer " + device["access_token"])
    assert authenticated["id"] == device["device_id"]
    with db.connection() as conn:
        conn.execute("UPDATE mobile_devices SET revoked_at='now' WHERE id=?",
                     (device["device_id"],))
    with pytest.raises(PermissionError):
        gateway._authenticate("Bearer " + device["access_token"])


def test_chat_endpoint_persists_messages_and_deduplicates_retries(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    db, gateway = make_gateway(tmp_path)
    app = gateway.create_app()
    client = TestClient(app)
    issued = gateway.issue_pairing_code()
    paired = client.post("/v1/pair", json={
        "code": issued["code"], "device_name": "Android phone"
    })
    assert paired.status_code == 200
    token = paired.json()["access_token"]
    headers = {"Authorization": "Bearer " + token}
    conversation = client.post("/v1/conversations", headers=headers,
                               json={"title": "Phone chat"}).json()
    payload = {
        "conversation_id": conversation["id"],
        "request_id": "request-id-00000001",
        "text": "Привет",
    }
    first = client.post("/v1/messages", headers=headers, json=payload)
    retry = client.post("/v1/messages", headers=headers, json=payload)
    assert first.status_code == 200
    assert retry.status_code == 200
    assert retry.json()["replayed"] is True
    changed_payload = {**payload, "text": "Другой текст"}
    conflict = client.post("/v1/messages", headers=headers, json=changed_payload)
    assert conflict.status_code == 409
    assert [m["role"] for m in db.get_messages(conversation["id"])] == ["user", "assistant"]


def test_chat_endpoint_requires_device_auth_and_rejects_unknown_conversation(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    _, gateway = make_gateway(tmp_path)
    client = TestClient(gateway.create_app())
    response = client.get("/v1/conversations")
    assert response.status_code == 401
    issued = gateway.issue_pairing_code()
    token = client.post("/v1/pair", json={
        "code": issued["code"], "device_name": "Phone"
    }).json()["access_token"]
    response = client.get("/v1/conversations/00000000-0000-0000-0000-000000000000/messages",
                          headers={"Authorization": "Bearer " + token})
    assert response.status_code == 404


def test_pairing_code_expires_after_five_minutes(tmp_path, monkeypatch):
    _, gateway = make_gateway(tmp_path)
    issued = gateway.issue_pairing_code()
    future = gateway._now() + __import__("datetime").timedelta(minutes=6)
    monkeypatch.setattr(gateway, "_now", lambda: future)
    with pytest.raises(PermissionError, match="неверен или истёк"):
        gateway._pair(issued["code"], "Phone", "192.168.1.5")


def test_generate_tls_identity_contains_lan_ip_and_fingerprint_changes_on_rotation(tmp_path):
    pytest.importorskip("cryptography")
    from cryptography import x509

    cert_path, key_path = MobileGateway.generate_tls_identity(tmp_path, ["192.168.1.20"])
    first_fingerprint = MobileGateway.certificate_fingerprint(cert_path)
    certificate = x509.load_pem_x509_certificate(cert_path.read_bytes())
    sans = certificate.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert "192.168.1.20" in {str(value) for value in sans.get_values_for_type(x509.IPAddress)}
    assert key_path.is_file()
    assert len(first_fingerprint) == 64

    same_cert, _ = MobileGateway.generate_tls_identity(tmp_path, ["192.168.1.20"])
    assert MobileGateway.certificate_fingerprint(same_cert) == first_fingerprint
    rotated_cert, _ = MobileGateway.generate_tls_identity(tmp_path, ["192.168.1.21"])
    assert MobileGateway.certificate_fingerprint(rotated_cert) != first_fingerprint


def test_pairing_payload_refuses_plain_http(tmp_path):
    _, gateway = make_gateway(tmp_path)
    with pytest.raises(Exception, match="HTTPS"):
        gateway.pairing_payload("http://192.168.1.20:8765", tmp_path / "missing.pem")


def test_desktop_device_inventory_and_revocation(tmp_path):
    _, gateway = make_gateway(tmp_path)
    issued = gateway.issue_pairing_code()
    device = gateway._pair(issued["code"], "Oleg phone", "192.168.1.5")
    rows = gateway.list_devices()
    assert len(rows) == 1
    assert rows[0]["id"] == device["device_id"]
    assert rows[0]["revoked_at"] is None
    assert gateway.revoke_device(device["device_id"]) is True
    assert gateway.revoke_device(device["device_id"]) is False
    assert gateway.list_devices()[0]["revoked_at"] is not None


def test_lan_discovery_rejects_non_private_interfaces(monkeypatch):
    import socket

    class FakeSocket:
        def __init__(self, *args):
            pass
        def connect(self, address):
            pass
        def getsockname(self):
            return ("8.8.8.8", 12345)
        def close(self):
            pass

    monkeypatch.setattr(socket, "socket", FakeSocket)
    assert MobileGateway.detect_lan_addresses() == []


def test_device_api_lists_and_revokes_current_device(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    _, gateway = make_gateway(tmp_path)
    client = TestClient(gateway.create_app())
    issued = gateway.issue_pairing_code()
    paired = client.post("/v1/pair", json={
        "code": issued["code"], "device_name": "Phone"
    })
    token = paired.json()["access_token"]
    headers = {"Authorization": "Bearer " + token}
    listed = client.get("/v1/devices", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()["devices"]) == 1
    revoked = client.delete("/v1/devices/me", headers=headers)
    assert revoked.status_code == 200
    assert revoked.json()["revoked"] is True
    assert client.get("/v1/conversations", headers=headers).status_code == 401




def test_paired_devices_share_history_but_revocation_blocks_history_and_send(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    db, gateway = make_gateway(tmp_path)
    client = TestClient(gateway.create_app())

    def pair(name):
        issued = gateway.issue_pairing_code()
        response = client.post("/v1/pair", json={
            "code": issued["code"], "device_name": name
        })
        assert response.status_code == 200
        return response.json()["access_token"]

    first_token = pair("Owner phone")
    first_headers = {"Authorization": "Bearer " + first_token}
    conversation = client.post(
        "/v1/conversations", headers=first_headers, json={"title": "Shared history"}
    ).json()
    sent = client.post("/v1/messages", headers=first_headers, json={
        "conversation_id": conversation["id"],
        "request_id": "shared-history-request-01",
        "text": "История для сопряжённых устройств",
    })
    assert sent.status_code == 200

    second_token = pair("Owner tablet")
    second_headers = {"Authorization": "Bearer " + second_token}
    shared_history = client.get(
        f"/v1/conversations/{conversation['id']}/messages", headers=second_headers
    )
    assert shared_history.status_code == 200
    assert [item["role"] for item in shared_history.json()["messages"]] == ["user", "assistant"]

    assert gateway.revoke_device(gateway._authenticate(first_headers["Authorization"])["id"])
    assert client.get(
        f"/v1/conversations/{conversation['id']}/messages", headers=first_headers
    ).status_code == 401
    assert client.post("/v1/messages", headers=first_headers, json={
        "conversation_id": conversation["id"],
        "request_id": "revoked-device-request-01",
        "text": "Это устройство уже отозвано",
    }).status_code == 401
    assert client.get(
        f"/v1/conversations/{conversation['id']}/messages", headers=second_headers
    ).status_code == 200

def test_mobile_request_id_is_serialized_across_conversations(tmp_path):
    pytest.importorskip("fastapi")
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event, Lock
    from fastapi.testclient import TestClient

    started = Event()
    release = Event()

    class BlockingRuntime(FakeRuntime):
        def __init__(self):
            self.calls = 0
            self.calls_lock = Lock()

        def run(self, model, messages, conversation_id=None):
            with self.calls_lock:
                self.calls += 1
            started.set()
            assert release.wait(timeout=5)
            return "Ответ Олега"

    db = Database(tmp_path / "oleg.sqlite3")
    runtime = BlockingRuntime()
    gateway = MobileGateway(db, runtime, "test-model")
    client = TestClient(gateway.create_app())
    issued = gateway.issue_pairing_code()
    token = client.post("/v1/pair", json={
        "code": issued["code"], "device_name": "Android phone"
    }).json()["access_token"]
    headers = {"Authorization": "Bearer " + token}
    first = client.post("/v1/conversations", headers=headers, json={"title": "First"}).json()
    second = client.post("/v1/conversations", headers=headers, json={"title": "Second"})
    assert second.status_code == 200
    request_id = "same-request-id-0001"

    def send(conversation_id, text):
        return client.post("/v1/messages", headers=headers, json={
            "conversation_id": conversation_id,
            "request_id": request_id,
            "text": text,
        })

    with ThreadPoolExecutor(max_workers=1) as pool:
        first_future = pool.submit(send, first["id"], "Первое сообщение")
        assert started.wait(timeout=5)
        competing = send(second.json()["id"], "Другое сообщение")
        assert competing.status_code == 409
        release.set()
        first_response = first_future.result(timeout=5)

    assert first_response.status_code == 200
    assert runtime.calls == 1
    # Once the first request is complete, reusing its ID with another
    # conversation/payload must remain a deterministic conflict.
    conflict = send(second.json()["id"], "Другое сообщение")
    assert conflict.status_code == 409
    assert runtime.calls == 1

def test_mobile_and_desktop_share_process_conversation_lock(tmp_path):
    db, gateway = make_gateway(tmp_path)
    mobile_lock = gateway._conversation_lock("conversation-1")
    desktop_lock = db.conversation_lock("conversation-1")
    assert mobile_lock is desktop_lock
    assert desktop_lock.acquire(blocking=False) is True
    assert gateway._conversation_lock("conversation-1").acquire(blocking=False) is False
    desktop_lock.release()

def test_mobile_interrupted_request_is_not_replayed_after_failure_or_restart(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    class FailOnceRuntime(FakeRuntime):
        def __init__(self):
            self.calls = 0

        def run(self, model, messages, conversation_id=None):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("temporary model failure")
            return "Ответ после явного нового запроса"

    db_path = tmp_path / "oleg.sqlite3"
    db = Database(db_path)
    runtime = FailOnceRuntime()
    gateway = MobileGateway(db, runtime, "test-model")
    client = TestClient(gateway.create_app(), raise_server_exceptions=False)
    issued = gateway.issue_pairing_code()
    token = client.post("/v1/pair", json={
        "code": issued["code"], "device_name": "Android phone"
    }).json()["access_token"]
    headers = {"Authorization": "Bearer " + token}
    conversation = client.post(
        "/v1/conversations", headers=headers, json={"title": "Safe recovery"}
    ).json()
    payload = {
        "conversation_id": conversation["id"],
        "request_id": "interrupted-request-0001",
        "text": "Запрос с неопределённым результатом",
    }

    failed = client.post("/v1/messages", headers=headers, json=payload)
    assert failed.status_code == 500
    assert [m["role"] for m in db.get_messages(conversation["id"])] == ["user"]
    with db.connection() as conn:
        row = conn.execute(
            "SELECT status FROM mobile_request_dedup WHERE request_id=?",
            (payload["request_id"],),
        ).fetchone()
    assert row["status"] == "interrupted"

    # Simulate a hard process stop before the exception handler could persist
    # its outcome: a fresh Gateway must quarantine any leftover processing row.
    with db.connection() as conn:
        conn.execute(
            "UPDATE mobile_request_dedup SET status='processing' WHERE request_id=?",
            (payload["request_id"],),
        )
    db = Database(db_path)
    gateway = MobileGateway(db, runtime, "test-model")
    client = TestClient(gateway.create_app(), raise_server_exceptions=False)
    with db.connection() as conn:
        row = conn.execute(
            "SELECT status FROM mobile_request_dedup WHERE request_id=?",
            (payload["request_id"],),
        ).fetchone()
    assert row["status"] == "interrupted"

    # The same request identity is rejected; it must never replay uncertain tools.
    blocked_retry = client.post("/v1/messages", headers=headers, json=payload)
    assert blocked_retry.status_code == 409
    assert runtime.calls == 1
    assert [m["role"] for m in db.get_messages(conversation["id"])] == ["user"]

    # A deliberate new submission gets a new identity and can proceed.
    explicit_retry = dict(payload)
    explicit_retry["request_id"] = "explicit-new-request-0002"
    explicit_retry["text"] = "Я проверил историю и явно повторяю запрос"
    succeeded = client.post("/v1/messages", headers=headers, json=explicit_retry)
    assert succeeded.status_code == 200
    assert succeeded.json()["response"] == "Ответ после явного нового запроса"
    assert runtime.calls == 2
    assert [m["role"] for m in db.get_messages(conversation["id"])] == [
        "user", "user", "assistant"
    ]

    replayed = client.post("/v1/messages", headers=headers, json=explicit_retry)
    assert replayed.status_code == 200
    assert replayed.json()["replayed"] is True
    assert runtime.calls == 2

def test_revocation_during_inflight_request_blocks_new_requests_but_does_not_cancel_runtime(tmp_path):
    pytest.importorskip("fastapi")
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from fastapi.testclient import TestClient

    started = Event()
    release = Event()

    class BlockingRuntime(FakeRuntime):
        def run(self, model, messages, conversation_id=None):
            started.set()
            assert release.wait(timeout=5)
            return "Ответ уже выполнявшегося запроса"

    db = Database(tmp_path / "oleg.sqlite3")
    gateway = MobileGateway(db, BlockingRuntime(), "test-model")
    client = TestClient(gateway.create_app())
    issued = gateway.issue_pairing_code()
    token = client.post("/v1/pair", json={
        "code": issued["code"], "device_name": "Phone"
    }).json()["access_token"]
    headers = {"Authorization": "Bearer " + token}
    conversation = client.post(
        "/v1/conversations", headers=headers, json={"title": "Revocation race"}
    ).json()
    payload = {
        "conversation_id": conversation["id"],
        "request_id": "revocation-race-request-01",
        "text": "Запрос уже выполняется",
    }

    with ThreadPoolExecutor(max_workers=1) as pool:
        in_flight = pool.submit(
            client.post, "/v1/messages", headers=headers, json=payload
        )
        assert started.wait(timeout=5)

        revoked = client.delete("/v1/devices/me", headers=headers)
        assert revoked.status_code == 200
        assert revoked.json()["revoked"] is True

        blocked = client.get("/v1/conversations", headers=headers)
        assert blocked.status_code == 401
        release.set()
        completed = in_flight.result(timeout=5)

    # Revocation blocks new authenticated requests, but cannot interrupt a
    # model/tool call that had already started before the revocation.
    assert completed.status_code == 200
    assert completed.json()["response"] == "Ответ уже выполнявшегося запроса"
    assert [m["role"] for m in db.get_messages(conversation["id"])] == ["user", "assistant"]


def test_mobile_request_dedup_migrates_legacy_sqlite_schema(tmp_path):
    import sqlite3

    db_path = tmp_path / "legacy.sqlite3"
    db = Database(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            CREATE TABLE mobile_devices (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL, last_seen_at TEXT NOT NULL, revoked_at TEXT
            )
        """)
        conn.execute(
            "INSERT INTO mobile_devices VALUES(?,?,?,?,?,NULL)",
            ("legacy-device", "Legacy phone", "legacy-token-hash", "created", "seen"),
        )
        conn.execute("""
            CREATE TABLE mobile_request_dedup (
                device_id TEXT NOT NULL, request_id TEXT NOT NULL,
                conversation_id TEXT NOT NULL, response TEXT NOT NULL,
                created_at TEXT NOT NULL, PRIMARY KEY(device_id, request_id),
                FOREIGN KEY(device_id) REFERENCES mobile_devices(id) ON DELETE CASCADE
            )
        """)
        conn.execute(
            "INSERT INTO mobile_request_dedup VALUES(?,?,?,?,?)",
            ("legacy-device", "legacy-request-0001", "legacy-conversation",
             "Legacy response", "created"),
        )

    gateway = MobileGateway(db, FakeRuntime(), "test-model")
    with db.connection() as conn:
        columns = {row["name"] for row in conn.execute(
            "PRAGMA table_info(mobile_request_dedup)"
        )}
        row = conn.execute(
            "SELECT request_hash,status,response FROM mobile_request_dedup "
            "WHERE device_id=? AND request_id=?",
            ("legacy-device", "legacy-request-0001"),
        ).fetchone()

    assert {"request_hash", "status"} <= columns
    assert row["request_hash"] == ""
    assert row["status"] == "completed"
    assert row["response"] == "Legacy response"



def test_revocation_wins_if_request_has_not_crossed_admission_boundary(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from fastapi.testclient import TestClient

    reached_request_lock = Event()
    continue_request = Event()

    class CountingRuntime(FakeRuntime):
        def __init__(self):
            self.calls = 0

        def run(self, model, messages, conversation_id=None):
            self.calls += 1
            return "Не должен запускаться"

    db = Database(tmp_path / "oleg.sqlite3")
    runtime = CountingRuntime()
    gateway = MobileGateway(db, runtime, "test-model")
    client = TestClient(gateway.create_app())
    issued = gateway.issue_pairing_code()
    token = client.post("/v1/pair", json={
        "code": issued["code"], "device_name": "Phone"
    }).json()["access_token"]
    headers = {"Authorization": "Bearer " + token}
    conversation = client.post(
        "/v1/conversations", headers=headers, json={"title": "Admission race"}
    ).json()
    device_id = gateway._authenticate(headers["Authorization"])["id"]

    original_request_lock = gateway._device_request_lock

    def pause_after_initial_auth(device):
        reached_request_lock.set()
        assert continue_request.wait(timeout=5)
        return original_request_lock(device)

    monkeypatch.setattr(gateway, "_device_request_lock", pause_after_initial_auth)
    payload = {
        "conversation_id": conversation["id"],
        "request_id": "revocation-before-admission-01",
        "text": "Не должно попасть в обработку",
    }

    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(
            client.post, "/v1/messages", headers=headers, json=payload
        )
        assert reached_request_lock.wait(timeout=5)
        assert gateway.revoke_device(device_id) is True
        continue_request.set()
        response = pending.result(timeout=5)

    assert response.status_code == 401
    assert runtime.calls == 0
    assert db.get_messages(conversation["id"]) == []
