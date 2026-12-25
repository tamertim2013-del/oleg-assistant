from __future__ import annotations

import json
import os
import queue
import secrets
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from uuid import uuid4


class FigmaEngineError(RuntimeError):
    pass


class FigmaRestClient:
    """Small read-only Figma REST client. Token is read only from environment."""

    BASE_URL = "https://api.figma.com/v1"

    def __init__(self, token: str | None = None, timeout: float = 15.0) -> None:
        self.token = token if token is not None else os.getenv("FIGMA_ACCESS_TOKEN", "")
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self.token.strip())

    def get_file(self, file_key: str) -> dict[str, Any]:
        if not self.configured:
            raise FigmaEngineError("Figma REST API не настроен: задайте FIGMA_ACCESS_TOKEN в окружении Олега.")
        if not file_key or len(file_key) > 128 or not file_key.isalnum():
            raise FigmaEngineError("Некорректный Figma file key.")
        request = urllib.request.Request(
            f"{self.BASE_URL}/files/{file_key}?depth=1",
            headers={"X-Figma-Token": self.token, "Accept": "application/json"},
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read(4 * 1024 * 1024).decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise FigmaEngineError("Figma API ограничил частоту запросов (HTTP 429).") from exc
            if exc.code in (401, 403):
                raise FigmaEngineError("Figma отклонил токен или у токена нет доступа к файлу.") from exc
            raise FigmaEngineError(f"Figma API вернул HTTP {exc.code}.") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise FigmaEngineError(f"Не удалось получить данные Figma: {exc}") from exc
        document = payload.get("document") or {}
        return {
            "name": payload.get("name", ""),
            "last_modified": payload.get("lastModified"),
            "version": payload.get("version"),
            "document_name": document.get("name", ""),
            "children": [
                {"id": child.get("id"), "name": child.get("name"), "type": child.get("type")}
                for child in document.get("children", [])[:100]
            ],
        }


class _BridgeState:
    def __init__(self, token: str) -> None:
        self.token = token
        self.commands: queue.Queue[dict[str, Any]] = queue.Queue()
        self.pending: dict[str, dict[str, Any]] = {}
        self.lock = threading.Lock()
        self.plugin_connected_at: float | None = None


class FigmaBridgeServer:
    """Loopback-only HTTP bridge. Plugin can execute only a fixed operation allow-list."""

    ALLOWED_OPS = {"get_document_summary", "create_frame", "create_text", "create_rectangle"}

    def __init__(self, host: str = "127.0.0.1", port: int = 8765) -> None:
        self.host = host
        self.port = port
        self.state = _BridgeState(secrets.token_urlsafe(24))
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._server:
            return
        state = self.state

        class Handler(BaseHTTPRequestHandler):
            server_version = "OlegFigmaBridge/1.0"

            def _json(self, status: int, body: dict[str, Any]) -> None:
                raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Oleg-Token")
                self.end_headers()
                self.wfile.write(raw)

            def do_OPTIONS(self) -> None:  # noqa: N802
                self._json(204, {})

            def _authorized(self) -> bool:
                return secrets.compare_digest(self.headers.get("X-Oleg-Token", ""), state.token)

            def do_GET(self) -> None:  # noqa: N802
                if self.path == "/health":
                    self._json(200, {"service": "oleg-figma-bridge", "status": "ready"})
                    return
                if self.path != "/next" or not self._authorized():
                    self._json(403, {"error": "forbidden"})
                    return
                state.plugin_connected_at = time.time()
                try:
                    command = state.commands.get(timeout=20)
                except queue.Empty:
                    self._json(200, {"command": None})
                    return
                self._json(200, {"command": command})

            def do_POST(self) -> None:  # noqa: N802
                if self.path != "/result" or not self._authorized():
                    self._json(403, {"error": "forbidden"})
                    return
                try:
                    length = min(int(self.headers.get("Content-Length", "0")), 256_000)
                    payload = json.loads(self.rfile.read(length).decode("utf-8"))
                    command_id = str(payload.get("id", ""))
                    if not command_id:
                        raise ValueError("missing id")
                    with state.lock:
                        pending = state.pending.get(command_id)
                        if pending is None:
                            raise ValueError("unknown command")
                        pending["result"] = payload.get("result")
                        pending["error"] = str(payload.get("error", ""))
                        pending["event"].set()
                    self._json(200, {"accepted": True})
                except (ValueError, TypeError, json.JSONDecodeError):
                    self._json(400, {"error": "invalid payload"})

            def log_message(self, *_args: Any) -> None:
                return

        try:
            self._server = ThreadingHTTPServer((self.host, self.port), Handler)
        except OSError as exc:
            raise FigmaEngineError(f"Не удалось запустить локальный Figma bridge на {self.host}:{self.port}: {exc}") from exc
        self.port = int(self._server.server_address[1])
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, name="OlegFigmaBridge", daemon=True)
        self._thread.start()

    def status(self) -> dict[str, Any]:
        connected = self.state.plugin_connected_at is not None and time.time() - self.state.plugin_connected_at < 35
        return {
            "bridge": "running" if self._server else "stopped",
            "plugin_connected": connected,
            "host": self.host,
            "port": self.port,
            "token": self.state.token,
            "transport": "localhost HTTP polling",
        }

    def submit(self, operation: str, arguments: dict[str, Any], timeout: float = 20.0) -> dict[str, Any]:
        if operation not in self.ALLOWED_OPS:
            raise FigmaEngineError("Операция отсутствует в разрешённом списке Figma bridge.")
        if not self._server:
            raise FigmaEngineError("Figma bridge не запущен.")
        command_id = str(uuid4())
        event = threading.Event()
        pending: dict[str, Any] = {"event": event, "result": None, "error": ""}
        with self.state.lock:
            self.state.pending[command_id] = pending
        self.state.commands.put({"id": command_id, "op": operation, "args": arguments})
        try:
            if not event.wait(timeout):
                raise FigmaEngineError("Figma Plugin не ответил. Убедитесь, что плагин запущен и подключён к Олегу.")
            if pending["error"]:
                raise FigmaEngineError(pending["error"])
            return pending["result"] or {"success": True}
        finally:
            with self.state.lock:
                self.state.pending.pop(command_id, None)

    def shutdown(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None


class FigmaEngine:
    def __init__(self) -> None:
        self.bridge = FigmaBridgeServer()
        self.rest = FigmaRestClient()

    def status(self) -> dict[str, Any]:
        if not self.bridge._server:
            self.bridge.start()
        return {**self.bridge.status(), "rest_api_configured": self.rest.configured,
                "primary_executor": "Figma Plugin API", "fallback": "Windows UI Automation"}

    def plugin_command(self, operation: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if not self.bridge._server:
            self.bridge.start()
        return self.bridge.submit(operation, arguments)

    def shutdown(self) -> None:
        self.bridge.shutdown()
