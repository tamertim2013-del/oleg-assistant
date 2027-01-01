from __future__ import annotations

import base64
import hashlib
import json
import os
import platform
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit
from uuid import uuid4

from app.core.engine_contracts import EngineHealth, EngineManifest, EngineState


PROTOCOL_VERSION = 4
CLIENT_ID = "gateway-client"
CLIENT_MODE = "backend"
ROLE = "operator"
REQUESTED_SCOPES = ("operator.read",)
ALLOWED_REQUESTED_SCOPES = frozenset({"operator.read", "operator.write"})
HEALTH_CAPABILITY = "openclaw.health.read"
TOOL_INVOKE_CAPABILITY = "openclaw.tool.invoke"
MAX_FRAME_BYTES = 64 * 1024


class OpenClawGatewayError(RuntimeError):
    """OpenClaw Gateway connection or protocol failure."""


class OpenClawGatewayRejected(OpenClawGatewayError):
    """Gateway returned a definitive RPC rejection."""


class OpenClawGatewayOutcomeUnknown(OpenClawGatewayError):
    """A request may have reached the Gateway, but its outcome was not received."""


def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def validate_loopback_gateway_url(value: str) -> str:
    """Accept only plain WebSocket URLs bound to a loopback host."""
    parsed = urlsplit(value)
    if parsed.scheme != "ws" or parsed.username or parsed.password:
        raise ValueError("OpenClaw must use an unauthenticated ws:// loopback URL; TLS/proxy URLs are not enabled in this local pilot.")
    host_value = parsed.hostname.lower() if parsed.hostname else ""
    if host_value == "localhost":
        host_value = "127.0.0.1"
    if host_value not in {"127.0.0.1", "::1"}:
        raise ValueError("OpenClaw Gateway must use a numeric loopback address; DNS hostnames are not allowed.")
    if parsed.port not in {None, 18789}:
        raise ValueError("OpenClaw Gateway port must be 18789.")
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        raise ValueError("OpenClaw Gateway URL must not contain a path, query or fragment.")
    host = host_value
    if ":" in host:
        host = f"[{host}]"
    return f"ws://{host}:18789"


class DpapiIdentityStore:
    """Persist the Ed25519 private key protected for the current Windows user."""

    ENTROPY = b"Oleg.OpenClaw.DeviceIdentity.v1"

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path).expanduser().resolve()

    @property
    def token_path(self) -> Path:
        return self.path.with_name("openclaw-device-token.dpapi")

    def load_device_token(self) -> str | None:
        if os.name != "nt":
            raise OpenClawGatewayError("Persistent OpenClaw device token requires Windows DPAPI.")
        path = self.token_path
        if path.is_symlink():
            raise OpenClawGatewayError("OpenClaw device-token path must not be a symlink.")
        if not path.exists():
            return None
        try:
            token = self._unprotect(path.read_bytes()).decode("utf-8")
        except Exception as exc:
            raise OpenClawGatewayError("Stored OpenClaw device token could not be decrypted.") from exc
        if not token or len(token) > 4096:
            raise OpenClawGatewayError("Stored OpenClaw device token is invalid.")
        return token

    def save_device_token(self, token: str) -> None:
        if os.name != "nt":
            raise OpenClawGatewayError("Persistent OpenClaw device token requires Windows DPAPI.")
        if not token or len(token) > 4096:
            raise ValueError("OpenClaw device token is invalid.")
        path = self.token_path
        if path.is_symlink():
            raise OpenClawGatewayError("OpenClaw device-token path must not be a symlink.")
        path.parent.mkdir(parents=True, exist_ok=True)
        protected = self._protect(token.encode("utf-8"))
        fd, temporary = tempfile.mkstemp(prefix="openclaw-token-", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(protected)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def load_or_create(self) -> bytes:
        if os.name != "nt":
            raise OpenClawGatewayError("Persistent OpenClaw device identity requires Windows DPAPI.")
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, NoEncryption

        if self.path.is_symlink():
            raise OpenClawGatewayError("OpenClaw identity path must not be a symlink.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            protected = self.path.read_bytes()
            raw = self._unprotect(protected)
            if len(raw) != 32:
                raise OpenClawGatewayError("Stored OpenClaw identity has an invalid key length.")
            return raw

        raw = Ed25519PrivateKey.generate().private_bytes(
            Encoding.Raw, PrivateFormat.Raw, NoEncryption()
        )
        protected = self._protect(raw)
        fd, temporary = tempfile.mkstemp(prefix="openclaw-", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(protected)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        return raw

    @classmethod
    def _blob(cls, value: bytes):
        import ctypes
        from ctypes import wintypes

        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

        buffer = ctypes.create_string_buffer(value)
        blob = DATA_BLOB(len(value), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)))
        return DATA_BLOB, blob, buffer

    @classmethod
    def _crypt(cls, value: bytes, *, protect: bool) -> bytes:
        import ctypes
        from ctypes import wintypes

        DATA_BLOB, source, source_buffer = cls._blob(value)
        entropy_buffer = ctypes.create_string_buffer(cls.ENTROPY)
        entropy = DATA_BLOB(
            len(cls.ENTROPY),
            ctypes.cast(entropy_buffer, ctypes.POINTER(ctypes.c_byte)),
        )
        output = DATA_BLOB()
        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
        crypt32.CryptProtectData.argtypes = [
            ctypes.POINTER(DATA_BLOB), wintypes.LPCWSTR, ctypes.POINTER(DATA_BLOB),
            ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(DATA_BLOB),
        ]
        crypt32.CryptProtectData.restype = wintypes.BOOL
        crypt32.CryptUnprotectData.argtypes = [
            ctypes.POINTER(DATA_BLOB), ctypes.POINTER(wintypes.LPWSTR), ctypes.POINTER(DATA_BLOB),
            ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(DATA_BLOB),
        ]
        crypt32.CryptUnprotectData.restype = wintypes.BOOL
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree.restype = ctypes.c_void_p
        if protect:
            ok = crypt32.CryptProtectData(
                ctypes.byref(source), "Oleg OpenClaw device identity",
                ctypes.byref(entropy), None, None, 0x1, ctypes.byref(output),
            )
        else:
            ok = crypt32.CryptUnprotectData(
                ctypes.byref(source), None, ctypes.byref(entropy),
                None, None, 0x1, ctypes.byref(output),
            )
        if not ok:
            raise OpenClawGatewayError("Windows DPAPI could not protect/unprotect the OpenClaw device identity.")
        try:
            return ctypes.string_at(output.pbData, output.cbData)
        finally:
            kernel32.LocalFree(output.pbData)

    @classmethod
    def _protect(cls, value: bytes) -> bytes:
        return cls._crypt(value, protect=True)

    @classmethod
    def _unprotect(cls, value: bytes) -> bytes:
        return cls._crypt(value, protect=False)


@dataclass(slots=True)
class GatewayHello:
    protocol: int
    server_version: str
    connection_id: str
    scopes: tuple[str, ...]
    methods: tuple[str, ...]
    device_token: str | None = field(default=None, repr=False)


class OpenClawGatewayClient:
    """Least-privilege OpenClaw WebSocket client with explicitly requested scopes."""

    def __init__(
        self,
        url: str,
        token: str,
        private_key_raw: bytes,
        *,
        timeout: float = 5.0,
        websocket_factory: Callable[..., Any] | None = None,
        requested_scopes: tuple[str, ...] = REQUESTED_SCOPES,
    ) -> None:
        self.url = validate_loopback_gateway_url(url)
        if not token or len(token) > 4096:
            raise ValueError("OpenClaw Gateway token is required.")
        if len(private_key_raw) != 32:
            raise ValueError("OpenClaw Ed25519 private key must be 32 raw bytes.")
        scopes = tuple(dict.fromkeys(requested_scopes))
        if (
            not scopes or "operator.read" not in scopes
            or any(scope not in ALLOWED_REQUESTED_SCOPES for scope in scopes)
        ):
            raise ValueError("Only operator.read and explicitly requested operator.write scopes are supported.")
        self._requested_scopes = scopes
        self._token = token
        self._private_key_raw = bytes(private_key_raw)
        self._timeout = max(0.5, min(float(timeout), 15.0))
        self._websocket_factory = websocket_factory
        self._socket: Any | None = None
        self.hello: GatewayHello | None = None

    def connect(self) -> GatewayHello:
        if self._socket is not None:
            return self.hello  # type: ignore[return-value]
        factory = self._websocket_factory or self._default_websocket_factory
        try:
            socket = factory(
                self.url, open_timeout=self._timeout, close_timeout=2,
                max_size=MAX_FRAME_BYTES, compression=None,
            )
        except Exception as exc:
            raise OpenClawGatewayError(f"Could not connect to local OpenClaw Gateway: {type(exc).__name__}") from exc
        self._socket = socket
        try:
            challenge = self._recv_json()
            if challenge.get("type") != "event" or challenge.get("event") != "connect.challenge":
                raise OpenClawGatewayError("Gateway did not send connect.challenge as its first frame.")
            challenge_payload = challenge.get("payload")
            if not isinstance(challenge_payload, dict):
                raise OpenClawGatewayError("Gateway challenge payload is malformed.")
            nonce = challenge_payload.get("nonce")
            signed_at = challenge_payload.get("ts")
            if not isinstance(nonce, str) or not nonce or not isinstance(signed_at, int) or signed_at < 0:
                raise OpenClawGatewayError("Gateway challenge nonce/timestamp is invalid.")

            device = self._device_signature(nonce, signed_at)
            request_id = str(uuid4())
            params = {
                "minProtocol": PROTOCOL_VERSION,
                "maxProtocol": PROTOCOL_VERSION,
                "client": {
                    "id": CLIENT_ID,
                    "version": "4.3.0",
                    "platform": platform.system().lower(),
                    "mode": CLIENT_MODE,
                },
                "role": ROLE,
                "scopes": list(self._requested_scopes),
                "caps": [],
                "commands": [],
                "permissions": {},
                "auth": {"token": self._token},
                "locale": "en-US",
                "userAgent": "oleg-desktop/4.3.0",
                "device": device,
            }
            self._send_json({"type": "req", "id": request_id, "method": "connect", "params": params})
            response = self._recv_response(request_id)
            payload = response.get("payload")
            if not isinstance(payload, dict) or payload.get("type") != "hello-ok":
                raise OpenClawGatewayError("Gateway connect response is not hello-ok.")
            protocol = payload.get("protocol")
            auth = payload.get("auth")
            if protocol != PROTOCOL_VERSION or not isinstance(auth, dict):
                raise OpenClawGatewayError("Unsupported or malformed OpenClaw Gateway protocol response.")
            granted = auth.get("scopes")
            if not isinstance(granted, list) or not set(self._requested_scopes).issubset(set(granted)):
                raise OpenClawGatewayError("Gateway did not grant every explicitly requested scope.")
            if any(scope not in self._requested_scopes for scope in granted):
                raise OpenClawGatewayError("Gateway granted scopes beyond Oleg's requested allow-list.")
            server = payload.get("server") if isinstance(payload.get("server"), dict) else {}
            features = payload.get("features") if isinstance(payload.get("features"), dict) else {}
            methods = features.get("methods", [])
            device_token = auth.get("deviceToken")
            if device_token is not None and (
                not isinstance(device_token, str) or not device_token or len(device_token) > 4096
            ):
                raise OpenClawGatewayError("Gateway returned a malformed device token.")
            self.hello = GatewayHello(
                protocol=protocol,
                server_version=str(server.get("version", ""))[:80],
                connection_id=str(server.get("connId", ""))[:120],
                scopes=tuple(granted),
                methods=tuple(x for x in methods if isinstance(x, str)) if isinstance(methods, list) else (),
                device_token=device_token,
            )
            return self.hello
        except Exception:
            self.close()
            raise

    @property
    def is_open(self) -> bool:
        if self._socket is None or self.hello is None:
            return False
        if getattr(self._socket, "closed", False):
            return False
        state = getattr(self._socket, "state", None)
        state_name = getattr(state, "name", None)
        return state_name in {None, "OPEN"}

    def health(self) -> dict[str, Any]:
        if not self.is_open:
            raise OpenClawGatewayError("OpenClaw Gateway is not connected.")
        request_id = str(uuid4())
        self._send_json({"type": "req", "id": request_id, "method": "health", "params": {}})
        response = self._recv_response(request_id)
        payload = response.get("payload")
        if not isinstance(payload, dict):
            raise OpenClawGatewayError("OpenClaw health response is malformed.")
        # Return only a tiny allow-listed summary, never sessions, providers, auth or config.
        clean: dict[str, Any] = {}
        if isinstance(payload.get("ok"), bool):
            clean["ok"] = payload["ok"]
        if isinstance(payload.get("uptimeMs"), int) and payload["uptimeMs"] >= 0:
            clean["uptimeMs"] = payload["uptimeMs"]
        if isinstance(payload.get("version"), str):
            clean["version"] = payload["version"][:80]
        if isinstance(payload.get("status"), str):
            clean["status"] = payload["status"][:80]
        return clean

    def tools_catalog(self, *, agent_id: str | None = None, session_key: str | None = None) -> dict[str, Any]:
        if not self.is_open or "operator.read" not in self._requested_scopes:
            raise OpenClawGatewayError("OpenClaw Gateway read scope is not connected.")
        if "tools.catalog" not in self.hello.methods:
            raise OpenClawGatewayError("Gateway does not advertise tools.catalog.")
        params: dict[str, Any] = {}
        if agent_id is not None:
            if not agent_id or len(agent_id) > 128:
                raise ValueError("agent_id must contain 1..128 characters.")
            params["agentId"] = agent_id
        if session_key is not None:
            if not session_key or len(session_key) > 256:
                raise ValueError("session_key must contain 1..256 characters.")
            params["sessionKey"] = session_key
        request_id = str(uuid4())
        self._send_json({"type": "req", "id": request_id, "method": "tools.catalog", "params": params})
        response = self._recv_response(request_id)
        payload = response.get("payload")
        if not isinstance(payload, dict):
            raise OpenClawGatewayError("Gateway tools.catalog response is malformed.")
        return payload

    def invoke_tool(
        self, name: str, args: dict[str, Any], *,
        idempotency_key: str, session_key: str | None = None,
        agent_id: str | None = None, confirm: bool = False,
    ) -> dict[str, Any]:
        if not self.is_open or "operator.write" not in self._requested_scopes:
            raise OpenClawGatewayError("OpenClaw Gateway operator.write scope is not connected.")
        if "tools.invoke" not in self.hello.methods:
            raise OpenClawGatewayError("Gateway does not advertise tools.invoke.")
        if not isinstance(name, str) or not name or len(name) > 128:
            raise ValueError("Tool name must contain 1..128 characters.")
        if not isinstance(args, dict):
            raise ValueError("Tool arguments must be a JSON object.")
        if not isinstance(idempotency_key, str) or not idempotency_key or len(idempotency_key) > 128:
            raise ValueError("A stable idempotency key is required.")
        if not isinstance(confirm, bool):
            raise ValueError("confirm must be a boolean.")
        try:
            json.dumps(args, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("Tool arguments must contain finite JSON values only.") from exc
        if session_key is not None and (not session_key or len(session_key) > 256):
            raise ValueError("session_key must contain 1..256 characters.")
        if agent_id is not None and (not agent_id or len(agent_id) > 128):
            raise ValueError("agent_id must contain 1..128 characters.")
        params: dict[str, Any] = {
            "name": name, "args": args, "idempotencyKey": idempotency_key,
        }
        if session_key is not None:
            params["sessionKey"] = session_key
        if agent_id is not None:
            params["agentId"] = agent_id
        if confirm:
            params["confirm"] = True
        encoded = json.dumps(
            {"type": "req", "id": "0" * 36, "method": "tools.invoke", "params": params},
            ensure_ascii=False, separators=(",", ":"), allow_nan=False,
        ).encode("utf-8")
        if len(encoded) > MAX_FRAME_BYTES:
            raise OpenClawGatewayError("Gateway tool invocation exceeds the 64 KiB frame limit.")
        request_id = str(uuid4())
        frame = {"type": "req", "id": request_id, "method": "tools.invoke", "params": params}
        raw = json.dumps(frame, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        try:
            self._socket.send(raw)
        except Exception as exc:
            self.close()
            raise OpenClawGatewayOutcomeUnknown(
                "Gateway tool invocation may have been transmitted; reconcile using the same idempotency key."
            ) from exc
        try:
            response = self._recv_response(request_id)
        except OpenClawGatewayRejected:
            raise
        except Exception as exc:
            self.close()
            raise OpenClawGatewayOutcomeUnknown(
                "Gateway tool invocation was sent but no definitive result arrived; reconcile using the same idempotency key and do not retry with a new key."
            ) from exc
        payload = response.get("payload")
        if not isinstance(payload, dict) or not isinstance(payload.get("ok"), bool):
            self.close()
            raise OpenClawGatewayOutcomeUnknown(
                "Gateway tool invocation returned an unrecognizable result; reconcile with the same key."
            )
        return payload

    def close(self) -> None:
        socket, self._socket = self._socket, None
        self.hello = None
        if socket is not None:
            try:
                socket.close()
            except Exception:
                pass

    def _device_signature(self, nonce: str, signed_at: int) -> dict[str, Any]:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

        private = Ed25519PrivateKey.from_private_bytes(self._private_key_raw)
        public_raw = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        device_id = hashlib.sha256(public_raw).hexdigest()
        platform_name = platform.system().lower()
        device_family = "desktop"
        scopes = ",".join(self._requested_scopes)
        payload = "|".join((
            "v3", device_id, CLIENT_ID, CLIENT_MODE, ROLE, scopes,
            str(signed_at), self._token, nonce, platform_name, device_family,
        ))
        signature = private.sign(payload.encode("utf-8"))
        return {
            "id": device_id,
            "publicKey": _b64url(public_raw),
            "signature": _b64url(signature),
            "signedAt": signed_at,
            "nonce": nonce,
        }

    def _recv_json(self) -> dict[str, Any]:
        try:
            raw = self._socket.recv(timeout=self._timeout)
            if not isinstance(raw, str) or len(raw.encode("utf-8")) > MAX_FRAME_BYTES:
                raise OpenClawGatewayError("Gateway frame is not text or exceeds 64 KiB.")
            value = json.loads(raw)
        except OpenClawGatewayError:
            raise
        except Exception as exc:
            raise OpenClawGatewayError(f"Gateway receive failed: {type(exc).__name__}") from exc
        if not isinstance(value, dict):
            raise OpenClawGatewayError("Gateway frame must be a JSON object.")
        return value

    def _recv_response(self, request_id: str) -> dict[str, Any]:
        for _ in range(64):
            frame = self._recv_json()
            if frame.get("type") == "event":
                continue
            if frame.get("type") != "res" or frame.get("id") != request_id:
                continue
            if frame.get("ok") is not True:
                error = frame.get("error")
                code = error.get("code", "unknown") if isinstance(error, dict) else "unknown"
                raise OpenClawGatewayRejected(f"Gateway rejected request ({str(code)[:80]}).")
            return frame
        raise OpenClawGatewayError("Gateway sent too many unrelated events/responses before the matching reply.")

    def _send_json(self, value: dict[str, Any]) -> None:
        payload = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        if len(payload.encode("utf-8")) > MAX_FRAME_BYTES:
            raise OpenClawGatewayError("Gateway request exceeds 64 KiB.")
        try:
            self._socket.send(payload)
        except Exception as exc:
            raise OpenClawGatewayError(f"Gateway send failed: {type(exc).__name__}") from exc

    @staticmethod
    def _default_websocket_factory(url: str, **kwargs: Any) -> Any:
        try:
            from websockets.sync.client import connect
        except ImportError as exc:
            raise OpenClawGatewayError(
                "Install Oleg's optional OpenClaw adapter dependencies: pip install 'oleg-desktop[openclaw]'."
            ) from exc
        return connect(url, **kwargs)


class OpenClawGatewayEngine:
    """Optional read-only Gateway adapter registered under Oleg EngineManager."""

    def __init__(
        self,
        data_dir: str | Path,
        *,
        token_provider: Callable[[], str | None] | None = None,
        identity_provider: Callable[[], bytes] | None = None,
        device_token_provider: Callable[[], str | None] | None = None,
        device_token_saver: Callable[[str], None] | None = None,
        websocket_factory: Callable[..., Any] | None = None,
        gateway_url: str | None = None,
    ) -> None:
        self.data_dir = Path(data_dir)
        self._token_provider = token_provider or (lambda: os.environ.get("OPENCLAW_GATEWAY_TOKEN"))
        self._identity_store = DpapiIdentityStore(
            self.data_dir / "secure" / "openclaw-device.dpapi"
        )
        self._identity_provider = identity_provider or self._identity_store.load_or_create
        self._device_token_provider = device_token_provider or (
            self._identity_store.load_device_token if os.name == "nt" else (lambda: None)
        )
        self._device_token_saver = device_token_saver or (
            self._identity_store.save_device_token if os.name == "nt" else (lambda _token: None)
        )
        self._websocket_factory = websocket_factory
        self._gateway_url = gateway_url or os.environ.get(
            "OPENCLAW_GATEWAY_URL", "ws://127.0.0.1:18789"
        )
        self.manifest = EngineManifest(
            name="openclaw-gateway",
            version="0.1.0",
            runtime="python",
            capabilities=(HEALTH_CAPABILITY,),
            optional=True,
            metadata={"transport": "websocket", "mode": "read-only", "protocol": PROTOCOL_VERSION},
        )
        self._client: OpenClawGatewayClient | None = None
        self._last_health: dict[str, Any] = {}

    def start(self) -> None:
        url = validate_loopback_gateway_url(self._gateway_url)
        shared_token = self._token_provider()
        token = self._device_token_provider() or shared_token
        if not token:
            raise OpenClawGatewayError("OPENCLAW_GATEWAY_TOKEN is not configured and no paired device token is stored; adapter remains disabled.")
        private_key = self._identity_provider()
        client = OpenClawGatewayClient(
            url, token, private_key, websocket_factory=self._websocket_factory
        )
        hello = client.connect()
        try:
            if hello.device_token:
                self._device_token_saver(hello.device_token)
        except Exception:
            client.close()
            raise
        self._client = client

    def stop(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def health(self) -> EngineHealth:
        now = datetime.now(timezone.utc).isoformat()
        if self._client is None or not self._client.is_open:
            return EngineHealth(
                state=EngineState.DEGRADED,
                checked_at=now,
                message="OpenClaw Gateway is not connected.",
                details={
                    "mode": "read-only",
                    "configured": bool(self._token_provider() or self._device_token_provider()),
                },
            )
        hello = self._client.hello
        return EngineHealth(
            state=EngineState.RUNNING,
            checked_at=now,
            message="Connected to local OpenClaw Gateway with read-only scope.",
            details={
                "protocol": hello.protocol,
                "server_version": hello.server_version,
                "connection_id": hello.connection_id,
                "scopes": list(hello.scopes),
                "mode": "read-only",
            },
        )

    def invoke(
        self,
        capability: str,
        arguments: dict[str, Any],
        *,
        request_id: str,
        correlation_id: str,
    ) -> dict[str, Any]:
        if capability != HEALTH_CAPABILITY or arguments:
            raise OpenClawGatewayError("Only the declared read-only OpenClaw health capability is available.")
        if self._client is None or not self._client.is_open:
            self.start()
        if self._client is None:
            raise OpenClawGatewayError("OpenClaw Gateway is not connected.")
        try:
            result = self._client.health()
        except Exception:
            self._client.close()
            self._client = None
            raise
        self._last_health = result
        return {
            "success": True,
            "request_id": request_id,
            "correlation_id": correlation_id,
            "gateway": self.health().to_dict(),
            "health": result,
        }
