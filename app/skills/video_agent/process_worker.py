from __future__ import annotations

import os
import sys
import threading
from pathlib import Path
from typing import Any, Mapping, Sequence

from app.core.engine_contracts import EngineHealth, EngineManifest, EngineState
from app.core.mcp_stdio import McpStdioClient, McpTransportError


VIDEO_CAPABILITIES = (
    "video.runtime_preflight",
    "video.guide",
    "video.project.create",
    "video.project.write",
    "video.project.read",
    "video.project.inspect",
    "video.project.list",
    "video.render",
    "video.job.submit",
    "video.job.status",
    "video.job.cancel",
    "video.scenario.save",
    "video.scenario.inspect",
    "video.scenario.select",
    "video.scenario.validate",
    "video.animation.generate",
)


class VideoWorkerProcessError(RuntimeError):
    """The isolated Video Agent process failed its transport or contract."""


class VideoAgentProcessWorker:
    """EngineManager adapter for a dedicated Video Agent MCP stdio process.

    In source checkouts, Python launches the same worker entrypoint as a child
    process. Frozen Windows builds must ship the dedicated worker executable;
    this adapter never starts a second copy of the GUI application.
    """

    TOOL_NAME = "video.invoke"

    def __init__(
        self,
        install_root: str | Path,
        *,
        workspace_dir: str | Path | None = None,
        data_dir: str | Path | None = None,
        runtime_root: str | Path | None = None,
        executable: str | Path | None = None,
        args: Sequence[str] | None = None,
        request_timeout: float = 60.0,
        render_timeout: float = 900.0,
        health_timeout: float = 10.0,
        heartbeat_interval: float = 15.0,
    ) -> None:
        self.install_root = Path(install_root).expanduser().resolve()
        self.workspace_dir = Path(workspace_dir).expanduser().resolve() if workspace_dir else self.install_root / "workspace"
        self.data_dir = Path(data_dir).expanduser().resolve() if data_dir else Path.home() / ".oleg_assistant"
        self.runtime_root = Path(runtime_root).expanduser().resolve() if runtime_root else self._default_runtime_root()
        worker_candidates = (
            self.install_root / "_internal" / "tools" / "video-agent-worker" / "video-agent-worker.exe",
            self.install_root / "tools" / "video-agent-worker" / "video-agent-worker.exe",
        )
        if executable is not None:
            self.executable = Path(executable).expanduser().resolve()
            self.args = tuple(str(value) for value in (args or ()))
        else:
            packaged = next((path for path in worker_candidates if path.is_file()), None)
            if packaged is not None:
                self.executable = packaged
                self.args = ()
            elif getattr(sys, "frozen", False):
                raise FileNotFoundError(
                    "Packaged Video Agent Worker is missing. Expected tools/video-agent-worker/video-agent-worker.exe."
                )
            else:
                self.executable = Path(sys.executable).resolve()
                self.args = ("-u", "-m", "app.skills.video_agent.worker_server")
        self.request_timeout = max(0.5, min(float(request_timeout), 900.0))
        self.render_timeout = max(self.request_timeout, min(float(render_timeout), 900.0))
        self.health_timeout = max(0.5, min(float(health_timeout), 60.0))
        self.heartbeat_interval = max(2.0, min(float(heartbeat_interval), 300.0))
        self.manifest = EngineManifest(
            name="video-agent",
            version="0.7.0",
            runtime="process",
            capabilities=VIDEO_CAPABILITIES,
            optional=True,
            metadata={
                "transport": "MCP JSON-RPC over stdio",
                "worker": "video-agent-worker.exe",
                "isolation": "separate process; same Windows user security token",
            },
        )
        self._client: McpStdioClient | None = None
        self._lock = threading.RLock()
        self._invoke_lock = threading.RLock()
        self._managed = False
        self._last_error = ""
        self._last_server_info: dict[str, Any] = {}
        self._monitor_stop = threading.Event()
        self._monitor_thread: threading.Thread | None = None

    def _default_runtime_root(self) -> Path:
        internal = self.install_root / "_internal"
        return internal if (internal / "tools").is_dir() else self.install_root

    def _environment(self) -> dict[str, str]:
        # Deliberately do not inherit the full parent environment: API keys,
        # cloud credentials and unrelated integration secrets stay in Core.
        allowed = ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LOCALAPPDATA", "USERPROFILE")
        env = {key: os.environ[key] for key in allowed if os.environ.get(key)}
        path_parts = [
            self.runtime_root / "tools" / "node26",
            self.runtime_root / "tools" / "ffmpeg" / "bin",
            Path(os.environ.get("SYSTEMROOT", "C:/Windows")) / "System32",
        ]
        inherited_path = os.environ.get("PATH", "")
        env["PATH"] = os.pathsep.join([str(item) for item in path_parts] + ([inherited_path] if inherited_path else []))
        env.update({
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
            "OLEG_VIDEO_INSTALL_ROOT": str(self.install_root),
            "OLEG_VIDEO_WORKSPACE": str(self.workspace_dir),
            "OLEG_VIDEO_DATA_DIR": str(self.data_dir),
            "OLEG_VIDEO_RUNTIME_ROOT": str(self.runtime_root),
        })
        if not getattr(sys, "frozen", False) and self.executable == Path(sys.executable).resolve():
            env["PYTHONPATH"] = str(self.install_root)
        return env

    def set_workspace_dir(self, path: str | Path) -> Path:
        candidate = Path(path).expanduser().resolve()
        candidate.mkdir(parents=True, exist_ok=True)
        with self._invoke_lock:
            with self._lock:
                self.workspace_dir = candidate
                client = self._client
                self._client = None
            if client is not None:
                client.close()
        return candidate

    def _new_client(self) -> McpStdioClient:
        return McpStdioClient(
            self.executable,
            args=self.args,
            cwd=self.install_root,
            env=self._environment(),
            request_timeout=self.request_timeout,
        )

    def start(self) -> None:
        # Serialize lifecycle transitions with tool calls; EngineManager owns
        # the persistent process lifetime.
        with self._invoke_lock:
            with self._lock:
                self._managed = True
            try:
                self._ensure_process()
                self._start_heartbeat_monitor()
            except Exception:
                with self._lock:
                    self._managed = False
                raise

    def _ensure_process(self) -> None:
        stale_client = None
        with self._lock:
            if self._client is not None and self._client.pid is not None:
                return
            stale_client = self._client
            self._client = None
        if stale_client is not None:
            stale_client.close()
        with self._lock:
            client = self._new_client()
            try:
                initialized = client.start()
                tools = client.list_tools()
                names = {item.get("name") for item in tools}
                if names != {self.TOOL_NAME}:
                    raise VideoWorkerProcessError(
                        f"Unexpected Video Worker tool surface: {sorted(str(name) for name in names)}"
                    )
                client.request("ping", {})
            except Exception as exc:
                client.close()
                self._last_error = f"{type(exc).__name__}: {str(exc)[:400]}"
                raise VideoWorkerProcessError(self._last_error) from exc
            self._last_server_info = dict(initialized.get("server_info") or {})
            self._last_error = ""
            self._client = client

    def _discard_process(self) -> None:
        with self._lock:
            client = self._client
            self._client = None
        if client is not None:
            client.close()

    def stop(self) -> None:
        self._stop_heartbeat_monitor()
        with self._invoke_lock:
            with self._lock:
                self._managed = False
            self._discard_process()

    def _start_heartbeat_monitor(self) -> None:
        with self._lock:
            if self._monitor_thread is not None and self._monitor_thread.is_alive():
                return
            self._monitor_stop.clear()
            thread = threading.Thread(
                target=self._heartbeat_loop,
                name="oleg-video-worker-heartbeat",
                daemon=True,
            )
            self._monitor_thread = thread
            thread.start()

    def _stop_heartbeat_monitor(self) -> None:
        self._monitor_stop.set()
        with self._lock:
            thread = self._monitor_thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=min(2.0, self.health_timeout))
        with self._lock:
            if self._monitor_thread is thread and (thread is None or not thread.is_alive()):
                self._monitor_thread = None

    def _heartbeat_loop(self) -> None:
        while not self._monitor_stop.wait(self.heartbeat_interval):
            if self._monitor_stop.is_set():
                break
            try:
                with self._invoke_lock:
                    with self._lock:
                        if not self._managed:
                            return
                        client = self._client
                    if client is None or client.pid is None:
                        self._discard_process()
                        self._ensure_process()
                        continue
                    client.request("ping", {}, timeout=self.health_timeout)
                    self._last_error = ""
            except Exception as exc:
                self._last_error = (
                    f"Video Worker heartbeat failed: {type(exc).__name__}: {str(exc)[:300]}"
                )
                try:
                    with self._invoke_lock:
                        with self._lock:
                            managed = self._managed
                        if managed:
                            self._discard_process()
                            self._ensure_process()
                except Exception as restart_exc:
                    self._last_error = (
                        f"{self._last_error}; restart failed: "
                        f"{type(restart_exc).__name__}: {str(restart_exc)[:250]}"
                    )

    def health(self) -> EngineHealth:
        with self._invoke_lock:
            with self._lock:
                client = self._client
                last_error = self._last_error
            if client is None or client.pid is None:
                if client is not None:
                    # Closing the stale MCP client also closes its Windows Job
                    # Object, reaping any surviving renderer descendants.
                    self._discard_process()
                return EngineHealth(
                    state=EngineState.DEGRADED if last_error else EngineState.STOPPED,
                    checked_at=self._now(),
                    message=last_error or "Video Worker process is not running.",
                    details={
                        "process_alive": False,
                        "process_tree_managed": False,
                        "pid": None,
                        "server_info": self._last_server_info,
                    },
                )
            try:
                result = self.invoke(
                    "video.runtime_preflight", {},
                    request_id="health-check",
                    correlation_id="engine-health",
                )
                state_value = str(result.get("state", "degraded"))
                state = EngineState.RUNNING if state_value == EngineState.RUNNING.value else EngineState.DEGRADED
                return EngineHealth(
                    state=state,
                    checked_at=self._now(),
                    message=str(result.get("message") or ""),
                    details={
                        "process_alive": True,
                        "process_tree_managed": client.process_tree_managed,
                        "pid": client.pid,
                        "server_info": self._last_server_info,
                        "runtime": result.get("details", {}),
                    },
                )
            except Exception as exc:
                message = f"Video Worker health check failed: {type(exc).__name__}: {str(exc)[:350]}"
                self._last_error = message
                return EngineHealth(
                    state=EngineState.DEGRADED,
                    checked_at=self._now(),
                    message=message,
                    details={
                        "process_alive": client.pid is not None,
                        "process_tree_managed": client.process_tree_managed,
                        "pid": client.pid,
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
        if capability not in VIDEO_CAPABILITIES:
            raise VideoWorkerProcessError(f"Capability is not allow-listed: {capability}")
        if not isinstance(arguments, dict):
            raise TypeError("Video Worker arguments must be a JSON object.")
        if not isinstance(request_id, str) or not request_id or len(request_id) > 128:
            raise ValueError("Invalid Video Worker request ID.")
        if not isinstance(correlation_id, str) or len(correlation_id) > 128:
            raise ValueError("Invalid Video Worker trace identifiers.")

        # Calls made outside EngineManager's explicit start/stop window use
        # a short-lived process. Managed calls may restart a crashed child but
        # keep ownership with EngineManager.
        with self._invoke_lock:
            with self._lock:
                client = self._client
                managed = self._managed
            transient = not managed
            if client is None or client.pid is None:
                self._ensure_process()
            try:
                with self._lock:
                    client = self._client
                if client is None:
                    raise VideoWorkerProcessError("Video Worker process did not start.")
                response = client.call_tool(
                    self.TOOL_NAME,
                    {
                        "capability": capability,
                        "arguments": arguments,
                        "request_id": request_id,
                        "correlation_id": correlation_id,
                    },
                    timeout=(
                        self.render_timeout if capability == "video.render"
                        else self.health_timeout if capability == "video.runtime_preflight"
                        else self.request_timeout
                    ),
                )
                if response.get("isError") is True:
                    raise VideoWorkerProcessError(
                        self._extract_text(response) or "Video Worker rejected the request."
                    )
                raw = self._extract_text(response)
                if not raw:
                    raise VideoWorkerProcessError("Video Worker returned an empty result.")
                import json
                try:
                    result = json.loads(raw)
                except json.JSONDecodeError as exc:
                    raise VideoWorkerProcessError("Video Worker returned malformed JSON.") from exc
                if not isinstance(result, dict):
                    raise VideoWorkerProcessError("Video Worker result must be a JSON object.")
                self._last_error = ""
                return result
            except (McpTransportError, OSError) as exc:
                self._last_error = f"{type(exc).__name__}: {str(exc)[:400]}"
                self._discard_process()
                raise VideoWorkerProcessError(self._last_error) from exc
            finally:
                if transient:
                    self._discard_process()

    @staticmethod
    def _extract_text(response: Mapping[str, Any]) -> str:
        content = response.get("content")
        if not isinstance(content, list):
            return ""
        text_items = [item.get("text", "") for item in content if isinstance(item, dict) and item.get("type") == "text"]
        if len(text_items) != 1 or not isinstance(text_items[0], str):
            return ""
        return text_items[0]

    @staticmethod
    def _now() -> str:
        from datetime import datetime, timezone
        return datetime.now(timezone.utc).isoformat()
