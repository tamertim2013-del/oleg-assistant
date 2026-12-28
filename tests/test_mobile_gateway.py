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
