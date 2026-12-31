from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, NoEncryption

from app.core.openclaw_gateway import (
    HEALTH_CAPABILITY,
    OpenClawGatewayClient,
    OpenClawGatewayEngine,
    OpenClawGatewayError,
    OpenClawGatewayOutcomeUnknown,
    validate_loopback_gateway_url,
)


class FakeSocket:
    def __init__(self, *, protocol: int = 4, scopes: list[str] | None = None, methods: list[str] | None = None, drop_tool_response: bool = False) -> None:
        self.protocol = protocol
        self.scopes = scopes if scopes is not None else ["operator.read"]
        self.methods = methods if methods is not None else ["health"]
        self.drop_tool_response = drop_tool_response
        self.incoming = [json.dumps({
            "type": "event",
            "event": "connect.challenge",
            "payload": {"nonce": "test-nonce", "ts": 1777777777000},
        })]
        self.sent: list[dict[str, Any]] = []
        self.closed = False

    def send(self, raw: str) -> None:
        frame = json.loads(raw)
        self.sent.append(frame)
        if frame.get("method") == "connect":
            self.incoming.append(json.dumps({
                "type": "res",
                "id": frame["id"],
                "ok": True,
                "payload": {
                    "type": "hello-ok",
                    "protocol": self.protocol,
                    "server": {"version": "test-gateway", "connId": "conn-test"},
                    "features": {"methods": self.methods, "events": []},
                    "auth": {"role": "operator", "scopes": self.scopes, "deviceToken": "paired-device-token"},
                    "policy": {},
                },
            }))
        elif frame.get("method") == "health":
            self.incoming.append(json.dumps({
                "type": "res", "id": frame["id"], "ok": True,
                "payload": {"ok": True, "uptimeMs": 1234},
            }))
        elif frame.get("method") == "tools.catalog":
            self.incoming.append(json.dumps({
                "type": "res", "id": frame["id"], "ok": True,
                "payload": {"groups": [{"name": "core", "tools": [{"name": "echo"}]}]},
            }))
        elif frame.get("method") == "tools.invoke" and not self.drop_tool_response:
            self.incoming.append(json.dumps({
                "type": "res", "id": frame["id"], "ok": True,
                "payload": {"ok": True, "toolName": frame["params"]["name"], "output": {"done": True}},
            }))

    def recv(self, timeout: float | None = None) -> str:
        if not self.incoming:
            raise TimeoutError("no queued frame")
        return self.incoming.pop(0)

    def close(self) -> None:
        self.closed = True


def _private_key() -> bytes:
    key = Ed25519PrivateKey.generate()
    return key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())


def _factory(socket: FakeSocket):
    def create(url: str, **kwargs: Any) -> FakeSocket:
        assert url == "ws://127.0.0.1:18789"
        assert kwargs["max_size"] == 64 * 1024
        return socket
    return create


def test_gateway_url_is_loopback_only() -> None:
    assert validate_loopback_gateway_url("ws://127.0.0.1:18789") == "ws://127.0.0.1:18789"
    assert validate_loopback_gateway_url("ws://localhost") == "ws://127.0.0.1:18789"
    with pytest.raises(ValueError, match="loopback"):
        validate_loopback_gateway_url("ws://192.168.1.20:18789")
    with pytest.raises(ValueError, match="DNS hostnames"):
        validate_loopback_gateway_url("ws://example.com:18789")
    with pytest.raises(ValueError):
        validate_loopback_gateway_url("wss://127.0.0.1:18789")
    with pytest.raises(ValueError):
        validate_loopback_gateway_url("ws://127.0.0.1:18789/tools/invoke")


def test_client_uses_signed_read_only_handshake_and_health_rpc() -> None:
    socket = FakeSocket()
    client = OpenClawGatewayClient(
        "ws://127.0.0.1:18789", "test-token", _private_key(),
        websocket_factory=_factory(socket),
    )
    hello = client.connect()
    assert hello.protocol == 4
    assert hello.scopes == ("operator.read",)
    assert hello.device_token == "paired-device-token"
    connect_frame = socket.sent[0]
    assert connect_frame["method"] == "connect"
    params = connect_frame["params"]
    assert params["role"] == "operator"
    assert params["scopes"] == ["operator.read"]
    assert params["device"]["nonce"] == "test-nonce"
    assert len(params["device"]["signature"]) > 40
    assert client.health() == {"ok": True, "uptimeMs": 1234}
    assert socket.sent[1]["method"] == "health"
    client.close()
    assert socket.closed


def test_client_rejects_protocol_mismatch_and_extra_scopes() -> None:
    mismatch = FakeSocket(protocol=99)
    client = OpenClawGatewayClient(
        "ws://127.0.0.1:18789", "test-token", _private_key(),
        websocket_factory=_factory(mismatch),
    )
    with pytest.raises(OpenClawGatewayError, match="Unsupported"):
        client.connect()
    assert mismatch.closed

    escalated = FakeSocket(scopes=["operator.read", "operator.write"])
    client = OpenClawGatewayClient(
        "ws://127.0.0.1:18789", "test-token", _private_key(),
        websocket_factory=_factory(escalated),
    )
    with pytest.raises(OpenClawGatewayError, match="beyond"):
        client.connect()
    assert escalated.closed


def test_engine_is_optional_and_requires_explicit_token(tmp_path: Path) -> None:
    engine = OpenClawGatewayEngine(
        tmp_path, token_provider=lambda: None, identity_provider=_private_key,
    )
    with pytest.raises(OpenClawGatewayError, match="not configured"):
        engine.start()
    assert engine.health().state.value == "degraded"


def test_engine_exposes_only_read_only_health_capability(tmp_path: Path) -> None:
    socket = FakeSocket()
    saved_tokens: list[str] = []
    engine = OpenClawGatewayEngine(
        tmp_path,
        token_provider=lambda: "test-token",
        identity_provider=_private_key,
        device_token_saver=saved_tokens.append,
        websocket_factory=_factory(socket),
    )
    engine.start()
    assert engine.health().state.value == "running"
    assert saved_tokens == ["paired-device-token"]
    result = engine.invoke(
        HEALTH_CAPABILITY, {}, request_id="req-1", correlation_id="run-1",
    )
    assert result["success"] is True
    assert result["health"]["ok"] is True
    with pytest.raises(OpenClawGatewayError, match="Only the declared"):
        engine.invoke("openclaw.exec", {"command": "whoami"}, request_id="req-2", correlation_id="run-1")
    engine.stop()
    assert engine.health().state.value == "degraded"


def test_tool_registry_routes_openclaw_status_through_core_worker_gateway(tmp_path: Path, monkeypatch) -> None:
    from app.core.database import Database
    from app.core.engine_contracts import EngineHealth, EngineManifest, EngineState
    from app.core.engine_manager import EngineManager
    from app.core.event_bus import EventBus
    from app.core.security import SecurityManager
    from app.core.tool_registry import ToolRegistry

    app_data = tmp_path / "app_data"
    app_data.mkdir()
    monkeypatch.setattr("app.core.tool_registry.get_data_dir", lambda: app_data)
    db = Database(tmp_path / "oleg.sqlite3")
    bus = EventBus()
    security = SecurityManager(db, bus, workspace_dir=tmp_path / "workspace")

    class FakeOpenClawWorker:
        manifest = EngineManifest(
            name="openclaw-gateway", version="test", capabilities=(HEALTH_CAPABILITY,),
        )

        def start(self) -> None:
            pass

        def stop(self) -> None:
            pass

        def health(self):
            return EngineHealth(EngineState.RUNNING, "now", "test connected")

        def invoke(self, capability, arguments, *, request_id, correlation_id):
            assert capability == HEALTH_CAPABILITY
            assert arguments == {}
            return {"success": True, "health": {"ok": True}}

    manager = EngineManager(bus)
    manager.register(FakeOpenClawWorker())
    class FakeTaskEngine:
        def __init__(self, database):
            self.db = database

    tools = ToolRegistry(
        db, FakeTaskEngine(db), bus, security, engine_manager=manager,
    )
    result = tools.execute(
        "openclaw_gateway_status", {}, correlation_id="openclaw-test", call_index=1,
    )
    assert result["success"] is True
    assert result["health"]["ok"] is True


@pytest.mark.skipif(__import__("os").name != "nt", reason="Windows DPAPI is only available on Windows")
def test_dpapi_identity_store_persists_user_protected_key(tmp_path: Path) -> None:
    from app.core.openclaw_gateway import DpapiIdentityStore

    store = DpapiIdentityStore(tmp_path / "secure" / "device.dpapi")
    first = store.load_or_create()
    second = store.load_or_create()
    assert len(first) == 32
    assert second == first
    assert store.path.read_bytes() != first
    store.save_device_token("device-token-secret")
    assert store.load_device_token() == "device-token-secret"
    assert store.token_path.read_bytes() != b"device-token-secret"


def test_engine_prefers_scoped_device_token_over_shared_bootstrap_token(tmp_path: Path) -> None:
    socket = FakeSocket()
    engine = OpenClawGatewayEngine(
        tmp_path,
        token_provider=lambda: "shared-bootstrap-token",
        identity_provider=_private_key,
        device_token_provider=lambda: "stored-scoped-device-token",
        device_token_saver=lambda _token: None,
        websocket_factory=_factory(socket),
    )
    engine.start()
    connect = socket.sent[0]["params"]
    assert connect["auth"]["token"] == "stored-scoped-device-token"
    engine.stop()



def test_write_rpc_requires_explicit_scope_and_advertised_method():
    read_socket = FakeSocket(methods=["health", "tools.invoke"])
    read_client = OpenClawGatewayClient(
        "ws://127.0.0.1:18789", "test-token", _private_key(),
        websocket_factory=_factory(read_socket),
    )
    read_client.connect()
    with pytest.raises(OpenClawGatewayError, match="operator.write"):
        read_client.invoke_tool("echo", {"value": "x"}, idempotency_key="stable-key")
    read_client.close()

    socket = FakeSocket(
        scopes=["operator.read", "operator.write"],
        methods=["health", "tools.catalog", "tools.invoke"],
    )
    client = OpenClawGatewayClient(
        "ws://127.0.0.1:18789", "test-token", _private_key(),
        websocket_factory=_factory(socket),
        requested_scopes=("operator.read", "operator.write"),
    )
    client.connect()
    assert socket.sent[0]["params"]["scopes"] == ["operator.read", "operator.write"]
    catalog = client.tools_catalog()
    assert catalog["groups"][0]["tools"][0]["name"] == "echo"
    result = client.invoke_tool("echo", {"value": "x"}, idempotency_key="stable-key")
    assert result == {"ok": True, "toolName": "echo", "output": {"done": True}}
    invocation = socket.sent[-1]
    assert invocation["method"] == "tools.invoke"
    assert invocation["params"]["idempotencyKey"] == "stable-key"
    assert "confirm" not in invocation["params"]
    client.close()


def test_write_rpc_rejects_scope_escalation_and_unadvertised_method():
    with pytest.raises(ValueError, match="Only operator.read"):
        OpenClawGatewayClient(
            "ws://127.0.0.1:18789", "test-token", _private_key(),
            requested_scopes=("operator.read", "operator.admin"),
        )
    socket = FakeSocket(scopes=["operator.read", "operator.write"], methods=["health"])
    client = OpenClawGatewayClient(
        "ws://127.0.0.1:18789", "test-token", _private_key(),
        websocket_factory=_factory(socket),
        requested_scopes=("operator.read", "operator.write"),
    )
    client.connect()
    with pytest.raises(OpenClawGatewayError, match="does not advertise"):
        client.invoke_tool("echo", {}, idempotency_key="key")
    client.close()


def test_tool_invoke_timeout_is_marked_outcome_unknown_and_connection_closed():
    socket = FakeSocket(
        scopes=["operator.read", "operator.write"],
        methods=["health", "tools.invoke"], drop_tool_response=True,
    )
    client = OpenClawGatewayClient(
        "ws://127.0.0.1:18789", "test-token", _private_key(),
        websocket_factory=_factory(socket),
        requested_scopes=("operator.read", "operator.write"), timeout=0.5,
    )
    client.connect()
    with pytest.raises(OpenClawGatewayOutcomeUnknown, match="do not retry with a new key"):
        client.invoke_tool("echo", {"value": "x"}, idempotency_key="stable-key")
    assert socket.closed
