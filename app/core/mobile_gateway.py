import hashlib
import hmac
import ipaddress
import secrets
import socket
import ssl
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


class MobileGatewayError(RuntimeError):
    """Raised when the optional mobile gateway cannot be started safely."""


class MobileGateway:
    """Opt-in, TLS-only LAN API for the Android companion.

    The mobile surface is deliberately narrow: pairing, conversation metadata,
    conversation history and chat messages. It never exposes arbitrary tools,
    file paths, shell commands, approvals or raw database access.
    """

    PAIRING_TTL_SECONDS = 300
    MAX_PAIRING_ATTEMPTS = 5
    MAX_MESSAGE_LENGTH = 12_000

    def __init__(self, database: Any, agent_runtime: Any, model_name: str) -> None:
        self.db = database
        self.agent_runtime = agent_runtime
        self.model_name = str(model_name or "").strip()
        if not self.model_name:
            raise ValueError("Для мобильного шлюза необходимо указать активную модель.")
        self._pairing_code: str | None = None
        self._pairing_expires_at: datetime | None = None
        self._pairing_attempts: dict[str, int] = {}
        self._pairing_lock = threading.Lock()
        # One in-flight message per paired device prevents cross-conversation
        # races on the (device_id, request_id) idempotency key.
        self._device_request_locks: dict[str, threading.Lock] = {}
        self._device_request_locks_guard = threading.Lock()
        # Short lifecycle gate serializes request admission with device revocation.
        # It is never held while AgentRuntime/model/tools are executing.
        self._device_lifecycle_locks: dict[str, threading.Lock] = {}
        self._device_lifecycle_locks_guard = threading.Lock()
        self._init_schema()

    def _init_schema(self) -> None:
        with self.db.connection() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS mobile_devices (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    token_hash TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    revoked_at TEXT
                );
                CREATE TABLE IF NOT EXISTS mobile_request_dedup (
                    device_id TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    conversation_id TEXT NOT NULL,
                    request_hash TEXT NOT NULL DEFAULT '',
                    response TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'completed',
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (device_id, request_id),
                    FOREIGN KEY(device_id) REFERENCES mobile_devices(id) ON DELETE CASCADE
                );
            """)
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(mobile_request_dedup)")}
            if "request_hash" not in columns:
                conn.execute("ALTER TABLE mobile_request_dedup ADD COLUMN request_hash TEXT NOT NULL DEFAULT ''")
            if "status" not in columns:
                conn.execute(
                    "ALTER TABLE mobile_request_dedup ADD COLUMN status TEXT NOT NULL DEFAULT 'completed'"
                )
            # A processing row left by a previous Gateway process has an
            # unknown execution outcome: tools may already have caused side effects.
            # Never replay it automatically on startup.
            conn.execute(
                "UPDATE mobile_request_dedup SET status='interrupted' WHERE status='processing'"
            )

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    @staticmethod
    def certificate_fingerprint(certificate_path: str | Path) -> str:
        """Return SHA-256 of the DER certificate, formatted for QR pairing."""
        pem = Path(certificate_path).read_text(encoding="ascii")
        der = ssl.PEM_cert_to_DER_cert(pem)
        return hashlib.sha256(der).hexdigest()

    def issue_pairing_code(self) -> dict[str, Any]:
        with self._pairing_lock:
            self._pairing_code = f"{secrets.randbelow(100_000_000):08d}"
            self._pairing_expires_at = self._now() + timedelta(seconds=self.PAIRING_TTL_SECONDS)
            self._pairing_attempts.clear()
            return {
                "code": self._pairing_code,
                "expires_at": self._pairing_expires_at.isoformat(),
                "expires_in_seconds": self.PAIRING_TTL_SECONDS,
            }

    def _pair(self, code: str, device_name: str, source_ip: str) -> dict[str, str]:
        name = " ".join(str(device_name or "").split())[:48]
        if not name:
            raise ValueError("Укажи название устройства.")
        with self._pairing_lock:
            attempts = self._pairing_attempts.get(source_ip, 0)
            if attempts >= self.MAX_PAIRING_ATTEMPTS:
                raise PermissionError("Слишком много попыток сопряжения. Создай новый код на компьютере.")
            expected = self._pairing_code or ""
            expires = self._pairing_expires_at
            valid = bool(
                expected and expires and self._now() < expires
                and isinstance(code, str) and hmac.compare_digest(code, expected)
            )
            if not valid:
                self._pairing_attempts[source_ip] = attempts + 1
                raise PermissionError("Код сопряжения неверен или истёк.")
            self._pairing_code = None
            self._pairing_expires_at = None

        device_id = str(uuid4())
        token = secrets.token_urlsafe(32)
        now = self._now().isoformat()
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        with self.db.connection() as conn:
            conn.execute(
                "INSERT INTO mobile_devices(id,name,token_hash,created_at,last_seen_at,revoked_at) "
                "VALUES(?,?,?,?,?,NULL)",
                (device_id, name, token_hash, now, now),
            )
        return {"device_id": device_id, "device_name": name, "access_token": token}


    def list_devices(self) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT id,name,created_at,last_seen_at,revoked_at FROM mobile_devices "
                "ORDER BY created_at DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def _device_lifecycle_lock(self, device_id: str) -> threading.Lock:
        """Return a stable short-lived gate shared by request admission and revocation."""
        with self._device_lifecycle_locks_guard:
            lock = self._device_lifecycle_locks.get(device_id)
            if lock is None:
                lock = threading.Lock()
                self._device_lifecycle_locks[device_id] = lock
            return lock

    def revoke_device(self, device_id: str) -> bool:
        # The gate is released after request admission, not after model execution.
        with self._device_lifecycle_lock(str(device_id)):
            with self.db.connection() as conn:
                cursor = conn.execute(
                    "UPDATE mobile_devices SET revoked_at=? WHERE id=? AND revoked_at IS NULL",
                    (self._now().isoformat(), str(device_id)),
                )
        return cursor.rowcount > 0

    def _authenticate(self, authorization: str | None) -> dict[str, str]:
        if not authorization or not authorization.startswith("Bearer "):
            raise PermissionError("Требуется авторизация устройства.")
        token = authorization[7:].strip()
        if len(token) < 32 or len(token) > 256:
            raise PermissionError("Недействительный токен устройства.")
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT id,name,token_hash FROM mobile_devices WHERE revoked_at IS NULL"
            ).fetchall()
            for row in rows:
                if hmac.compare_digest(str(row["token_hash"]), token_hash):
                    conn.execute(
                        "UPDATE mobile_devices SET last_seen_at=? WHERE id=?",
                        (self._now().isoformat(), row["id"]),
                    )
                    return {"id": str(row["id"]), "name": str(row["name"])}
        raise PermissionError("Устройство не авторизовано или доступ отозван.")

    def _conversation_lock(self, conversation_id: str) -> threading.Lock:
        return self.db.conversation_lock(conversation_id)

    def _device_request_lock(self, device_id: str) -> threading.Lock:
        """Return a stable per-device lock for mobile request-id deduplication."""
        with self._device_request_locks_guard:
            lock = self._device_request_locks.get(device_id)
            if lock is None:
                lock = threading.Lock()
                self._device_request_locks[device_id] = lock
            return lock

    def _conversation_exists(self, conversation_id: str) -> bool:
        with self.db.connection() as conn:
            return conn.execute(
                "SELECT 1 FROM conversations WHERE id=?", (conversation_id,)
            ).fetchone() is not None

    def create_app(self):
        try:
            from fastapi import FastAPI, Header, HTTPException, Request
            from pydantic import BaseModel, Field
        except ImportError as exc:
            raise MobileGatewayError(
                "Для мобильного шлюза установи зависимости: pip install -e '.[mobile]'."
            ) from exc

        gateway = self
        app = FastAPI(
            title="Oleg Mobile Gateway",
            version="1.0.0",
            docs_url=None,
            redoc_url=None,
            openapi_url=None,
        )

        class PairRequest(BaseModel):
            code: str = Field(min_length=8, max_length=8, pattern=r"^[0-9]{8}$")
            device_name: str = Field(min_length=1, max_length=48)

        class ConversationCreate(BaseModel):
            title: str = Field(default="Мобильный диалог", max_length=44)

        class MessageRequest(BaseModel):
            conversation_id: str = Field(min_length=36, max_length=36)
            request_id: str = Field(min_length=16, max_length=64)
            text: str = Field(min_length=1, max_length=MobileGateway.MAX_MESSAGE_LENGTH)

        def require_device(authorization: str | None):
            try:
                return gateway._authenticate(authorization)
            except PermissionError as exc:
                raise HTTPException(status_code=401, detail=str(exc)) from exc

        @app.get("/v1/status")
        def status():
            return {"service": "oleg-mobile-gateway", "version": "1.0.0", "pairing_required": True}

        @app.post("/v1/pair")
        def pair(payload: PairRequest, request: Request):
            source_ip = request.client.host if request.client else "unknown"
            try:
                return gateway._pair(payload.code, payload.device_name, source_ip)
            except PermissionError as exc:
                raise HTTPException(status_code=429 if "много попыток" in str(exc) else 401,
                                    detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc

        @app.get("/v1/devices")
        def devices(authorization: str | None = Header(default=None)):
            device = require_device(authorization)
            with gateway._device_lifecycle_lock(device["id"]):
                device = require_device(authorization)
                with gateway.db.connection() as conn:
                    rows = conn.execute(
                        "SELECT id,name,created_at,last_seen_at FROM mobile_devices "
                        "WHERE revoked_at IS NULL ORDER BY created_at DESC"
                    ).fetchall()
                return {"current_device_id": device["id"], "devices": [dict(row) for row in rows]}

        @app.delete("/v1/devices/me")
        def revoke_self(authorization: str | None = Header(default=None)):
            device = require_device(authorization)
            with gateway._device_lifecycle_lock(device["id"]):
                device = require_device(authorization)
                with gateway.db.connection() as conn:
                    conn.execute(
                        "UPDATE mobile_devices SET revoked_at=? WHERE id=?",
                        (gateway._now().isoformat(), device["id"]),
                    )
            return {"revoked": True}

        @app.get("/v1/conversations")
        def conversations(authorization: str | None = Header(default=None)):
            device = require_device(authorization)
            with gateway._device_lifecycle_lock(device["id"]):
                require_device(authorization)
                return {"conversations": gateway.db.list_conversations(limit=50)}

        @app.post("/v1/conversations")
        def create_conversation(payload: ConversationCreate,
                                authorization: str | None = Header(default=None)):
            device = require_device(authorization)
            with gateway._device_lifecycle_lock(device["id"]):
                require_device(authorization)
                title = " ".join(payload.title.split()) or "Мобильный диалог"
                conversation_id = gateway.db.create_conversation(title[:44])
                return {"id": conversation_id, "title": title[:44]}

        @app.get("/v1/conversations/{conversation_id}/messages")
        def messages(conversation_id: str, authorization: str | None = Header(default=None)):
            device = require_device(authorization)
            with gateway._device_lifecycle_lock(device["id"]):
                require_device(authorization)
                if not gateway._conversation_exists(conversation_id):
                    raise HTTPException(status_code=404, detail="Диалог не найден.")
                return {"conversation_id": conversation_id,
                        "messages": gateway.db.get_messages(conversation_id, limit=100)}

        @app.post("/v1/messages")
        def send_message(payload: MessageRequest,
                         authorization: str | None = Header(default=None)):
            device = require_device(authorization)
            text = payload.text.strip()
            if not text:
                raise HTTPException(status_code=422, detail="Сообщение пустое.")
            request_lock = gateway._device_request_lock(device["id"])
            if not request_lock.acquire(blocking=False):
                raise HTTPException(status_code=409, detail="Устройство уже обрабатывает другой запрос.")
            try:
                lock = gateway._conversation_lock(payload.conversation_id)
                if not lock.acquire(blocking=False):
                    raise HTTPException(status_code=409, detail="В этом диалоге уже обрабатывается запрос.")
                try:
                    if not gateway._conversation_exists(payload.conversation_id):
                        raise HTTPException(status_code=404, detail="Диалог не найден.")
                    request_hash = hashlib.sha256(
                        (payload.conversation_id + "\\0" + text).encode("utf-8")
                    ).hexdigest()
                    # Revalidate and durably admit the request under the same gate
                    # used by revocation. After this commit the accepted request may
                    # finish, but no request can cross this boundary after revocation.
                    with gateway._device_lifecycle_lock(device["id"]):
                        device = require_device(authorization)
                        with gateway.db.connection() as conn:
                            prior = conn.execute(
                                "SELECT conversation_id,request_hash,response,status FROM mobile_request_dedup "
                                "WHERE device_id=? AND request_id=?",
                                (device["id"], payload.request_id),
                            ).fetchone()
                        if prior:
                            if (str(prior["conversation_id"]) != payload.conversation_id
                                    or str(prior["request_hash"]) != request_hash):
                                raise HTTPException(status_code=409, detail="Request ID уже использован для другого запроса.")
                            prior_status = str(prior["status"])
                            if prior_status == "completed":
                                return {"conversation_id": payload.conversation_id,
                                        "response": str(prior["response"]), "replayed": True}
                            if prior_status in {"processing", "interrupted"}:
                                raise HTTPException(
                                    status_code=409,
                                    detail=(
                                        "Предыдущий запуск этого запроса прервался; результат и побочные "
                                        "эффекты неизвестны. Автоматический повтор заблокирован. "
                                        "Проверь историю диалога и отправь новое сообщение, если повтор нужен."
                                    ),
                                )
                        else:
                            # Commit the idempotency identity and user message together.
                            # A retry resumes this request without appending the user message twice.
                            now = gateway.db.now()
                            with gateway.db.connection() as conn:
                                conn.execute(
                                    "INSERT INTO mobile_request_dedup"
                                    "(device_id,request_id,conversation_id,request_hash,response,status,created_at) "
                                    "VALUES(?,?,?,?,?,?,?)",
                                    (device["id"], payload.request_id, payload.conversation_id,
                                     request_hash, "", "processing", now),
                                )
                                conn.execute(
                                    "INSERT INTO messages VALUES(?,?,?,?,?)",
                                    (str(uuid4()), payload.conversation_id, "user", text, now),
                                )
                                conn.execute(
                                    "UPDATE conversations SET updated_at=? WHERE id=?",
                                    (now, payload.conversation_id),
                                )
                            gateway.db.title_conversation_from_first_message(payload.conversation_id, text)

                    try:
                        history = gateway.db.get_messages(payload.conversation_id, limit=8)
                        system_prompt = gateway.agent_runtime.build_system_prompt(text)
                        answer = gateway.agent_runtime.run(
                            gateway.model_name,
                            [{"role": "system", "content": system_prompt}] + history,
                            conversation_id=payload.conversation_id,
                        )
                        # Assistant output and the completed dedup record are one
                        # transaction: a crash cannot persist only one of them.
                        now = gateway.db.now()
                        with gateway.db.connection() as conn:
                            conn.execute(
                                "INSERT INTO messages VALUES(?,?,?,?,?)",
                                (str(uuid4()), payload.conversation_id, "assistant", answer, now),
                            )
                            conn.execute(
                                "UPDATE conversations SET updated_at=? WHERE id=?",
                                (now, payload.conversation_id),
                            )
                            conn.execute(
                                "UPDATE mobile_request_dedup SET response=?,status='completed' "
                                "WHERE device_id=? AND request_id=? AND status='processing'",
                                (answer, device["id"], payload.request_id),
                            )
                    except Exception:
                        # The runtime may have executed external side effects before
                        # failing. Preserve the request identity and require an explicit
                        # new user action instead of blindly replaying this execution.
                        try:
                            with gateway.db.connection() as conn:
                                conn.execute(
                                    "UPDATE mobile_request_dedup SET status='interrupted' "
                                    "WHERE device_id=? AND request_id=? AND status='processing'",
                                    (device["id"], payload.request_id),
                                )
                        except Exception:
                            pass
                        raise
                    return {"conversation_id": payload.conversation_id,
                            "response": answer, "replayed": False}
                finally:
                    lock.release()
            finally:
                request_lock.release()

        return app

    @staticmethod
    def create_tls_context(certificate_path: str | Path, private_key_path: str | Path) -> ssl.SSLContext:
        cert = Path(certificate_path)
        key = Path(private_key_path)
        if not cert.is_file() or not key.is_file():
            raise MobileGatewayError("Не найдены TLS-сертификат и приватный ключ.")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        try:
            context.load_cert_chain(str(cert), str(key))
        except (OSError, ssl.SSLError) as exc:
            raise MobileGatewayError(f"Не удалось загрузить TLS-сертификат: {exc}") from exc
        return context


    @staticmethod
    def generate_tls_identity(data_dir: str | Path, hostnames: list[str] | None = None) -> tuple[Path, Path]:
        """Create a long-lived local self-signed identity; clients pin its certificate hash."""
        try:
            from cryptography import x509
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import ec
            from cryptography.x509.oid import NameOID
        except ImportError as exc:
            raise MobileGatewayError("Для создания локального TLS-сертификата установи cryptography.") from exc

        directory = Path(data_dir) / "mobile_gateway"
        directory.mkdir(parents=True, exist_ok=True)
        certificate_path = directory / "server-cert.pem"
        private_key_path = directory / "server-key.pem"
        names = list(dict.fromkeys(["localhost", *(hostnames or [])]))
        expected_names = set(names)
        if certificate_path.is_file() and private_key_path.is_file():
            try:
                existing = x509.load_pem_x509_certificate(certificate_path.read_bytes())
                san_ext = existing.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
                existing_names = {
                    str(value) for value in san_ext.get_values_for_type(x509.DNSName)
                } | {
                    str(value) for value in san_ext.get_values_for_type(x509.IPAddress)
                }
                if (expected_names.issubset(existing_names)
                        and existing.not_valid_after > datetime.utcnow()):
                    return certificate_path, private_key_path
            except (ValueError, x509.ExtensionNotFound, OSError):
                pass

        sans = []
        for name in names:
            try:
                sans.append(x509.IPAddress(ipaddress.ip_address(name)))
            except ValueError:
                sans.append(x509.DNSName(name))
        key = ec.generate_private_key(ec.SECP256R1())
        subject = issuer = x509.Name([
            x509.NameAttribute(NameOID.COMMON_NAME, "Oleg Mobile Gateway"),
        ])
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=825))
            .add_extension(x509.SubjectAlternativeName(sans), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .sign(key, hashes.SHA256())
        )
        private_key_path.write_bytes(key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ))
        certificate_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        try:
            private_key_path.chmod(0o600)
        except OSError:
            pass
        return certificate_path, private_key_path

    @staticmethod
    def detect_lan_addresses() -> list[str]:
        addresses: set[str] = set()
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.connect(("192.0.2.1", 9))
            address = probe.getsockname()[0]
            if address:
                parsed = ipaddress.ip_address(address)
                if parsed.version == 4 and parsed.is_private and not parsed.is_loopback and not parsed.is_link_local:
                    addresses.add(address)
        except (OSError, ValueError):
            pass
        finally:
            probe.close()
        return sorted(addresses)

    def start_server(
        self, host: str, port: int, certificate_path: str | Path, private_key_path: str | Path,
    ) -> None:
        try:
            import uvicorn
        except ImportError as exc:
            raise MobileGatewayError("Установи мобильные зависимости: pip install -e '.[mobile]'.") from exc
        if not host or not isinstance(port, int) or not 1 <= port <= 65535:
            raise ValueError("Некорректный адрес или порт мобильного шлюза.")
        if getattr(self, "_server_thread", None) and self._server_thread.is_alive():
            raise MobileGatewayError("Мобильный шлюз уже запущен.")
        self.create_tls_context(certificate_path, private_key_path)
        config = uvicorn.Config(
            self.create_app(), host=host, port=port,
            ssl_certfile=str(certificate_path), ssl_keyfile=str(private_key_path),
            log_level="warning", access_log=False, server_header=False,
        )
        self._server = uvicorn.Server(config)
        self._server_thread = threading.Thread(
            target=self._server.run, name="OlegMobileGateway", daemon=True,
        )
        self._server_thread.start()
        deadline = time.monotonic() + 8.0
        while self._server_thread.is_alive() and not self._server.started and time.monotonic() < deadline:
            time.sleep(0.05)
        if not self._server.started:
            self.stop_server(timeout=2.0)
            raise MobileGatewayError(
                "HTTPS-шлюз не запустился. Проверь, свободен ли порт, и разрешения Windows Firewall."
            )

    def stop_server(self, timeout: float = 5.0) -> None:
        server = getattr(self, "_server", None)
        thread = getattr(self, "_server_thread", None)
        if server is not None:
            server.should_exit = True
        if thread is not None and thread.is_alive():
            thread.join(timeout=max(0.1, min(float(timeout), 15.0)))
        self._server = None
        self._server_thread = None

    def pairing_payload(self, base_url: str, certificate_path: str | Path) -> dict[str, str]:
        if not base_url.startswith("https://"):
            raise MobileGatewayError("Сопряжение разрешено только по HTTPS.")
        issued = self.issue_pairing_code()
        return {
            "base_url": base_url.rstrip("/"),
            "certificate_sha256": self.certificate_fingerprint(certificate_path),
            "pairing_code": issued["code"],
            "expires_at": issued["expires_at"],
        }
