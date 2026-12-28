from __future__ import annotations

import atexit
import os
import sys
from pathlib import Path
from typing import Any, Mapping

from app.core.mcp_stdio import McpStdioClient

UIAX_ALLOWED_TOOLS = frozenset({
    "process_list", "select_window", "uia_inspect", "uia_get_text",
    "uia_invoke", "uia_set_value", "uia_send_keys", "uia_legacy_invoke", "uia_mouse_click",
})
UIAX_READ_ONLY_TOOLS = frozenset({"process_list", "uia_inspect", "uia_get_text", "select_window"})
UIAX_MUTATING_TOOLS = UIAX_ALLOWED_TOOLS - UIAX_READ_ONLY_TOOLS


class UIAXEngineError(RuntimeError):
    """UIA-X runtime or MCP contract failure."""


class UIAXEngine:
    """Optional local UIA-X MCP adapter. Mutations require Oleg approval."""

    def __init__(
        self, *, python_executable: str | Path | None = None,
        sidecar_executable: str | Path | None = None,
        working_directory: str | Path | None = None,
        request_timeout: float = 15.0, client_factory: Any = McpStdioClient,
    ) -> None:
        self.python_executable = Path(python_executable or sys.executable).expanduser().resolve()
        self.sidecar_executable = Path(sidecar_executable).expanduser().resolve() if sidecar_executable else self._find_sidecar()
        self.working_directory = Path(working_directory or Path.cwd()).expanduser().resolve()
        self.request_timeout = max(1.0, min(float(request_timeout), 60.0))
        self._client_factory = client_factory
        self._client: McpStdioClient | None = None
        self._tools: dict[str, dict[str, Any]] = {}
        self._last_error = ""
        atexit.register(self.stop)

    @staticmethod
    def _find_sidecar() -> Path | None:
        candidates = [Path(sys.executable).resolve().parent / "tools" / "uiax" / "uiax-server.exe"]
        bundle_root = getattr(sys, "_MEIPASS", None)
        if bundle_root:
            candidates.append(Path(bundle_root) / "tools" / "uiax" / "uiax-server.exe")
        return next((path for path in candidates if path.is_file()), None)

    def _build_client(self) -> McpStdioClient:
        if getattr(sys, "frozen", False) and self.sidecar_executable is None:
            raise UIAXEngineError("UIA-X sidecar is missing from this packaged build. Run scripts/setup_uiax.ps1 before packaging.")
        env = os.environ.copy()
        env["UIAX_AUTH"] = "none"
        env["UIAX_BACKEND"] = "real"
        if self.sidecar_executable is not None:
            executable, args, cwd = self.sidecar_executable, (), self.sidecar_executable.parent
        else:
            executable, args, cwd = self.python_executable, ("-m", "uiax.server"), self.working_directory
        return self._client_factory(executable, args=args, cwd=cwd, env=env, request_timeout=self.request_timeout)

    def start(self) -> dict[str, Any]:
        if self._client is not None and self._client.pid is not None:
            return {"success": True, "already_running": True, "tool_count": len(self._tools)}
        client = self._build_client()
        try:
            handshake = client.start()
            discovered = client.list_tools()
            self._tools = {
                str(item.get("name", "")): dict(item)
                for item in discovered
                if isinstance(item, dict) and str(item.get("name", "")) in UIAX_ALLOWED_TOOLS
            }
            missing = sorted({"process_list", "uia_inspect"} - set(self._tools))
            if missing:
                raise UIAXEngineError("UIA-X server is missing required tools: " + ", ".join(missing))
            self._client = client
            self._last_error = ""
            return {
                "success": True, "server_info": handshake.get("server_info", {}),
                "protocol_version": handshake.get("protocol_version", ""),
                "tool_count": len(self._tools), "tool_names": sorted(self._tools),
                "runtime": "sidecar" if self.sidecar_executable else "python-module",
            }
        except Exception as exc:
            client.close()
            self._last_error = str(exc)[:500]
            if isinstance(exc, UIAXEngineError):
                raise
            raise UIAXEngineError(
                "Не удалось запустить UIA-X. Установите дополнительный компонент "
                "'uia-x[windows]' или проверьте sidecar runtime: " + self._last_error
            ) from exc

    def health(self) -> dict[str, Any]:
        running = self._client is not None and self._client.pid is not None
        return {
            "engine": "UIA-X", "running": running,
            "runtime": "sidecar" if self.sidecar_executable else "python-module",
            "tool_count": len(self._tools), "tool_names": sorted(self._tools),
            "last_error": self._last_error, "license": "MIT", "execution": "local",
        }

    def call_tool(self, name: str, arguments: Mapping[str, Any] | None = None, *, authorized: bool = False) -> dict[str, Any]:
        if name not in UIAX_ALLOWED_TOOLS:
            raise UIAXEngineError(f"UIA-X tool is not allow-listed by Oleg: {name}")
        if name in UIAX_MUTATING_TOOLS and not authorized:
            raise PermissionError(f"{name} requires Oleg's execution-time approval")
        if not isinstance(arguments or {}, Mapping):
            raise TypeError("UIA-X tool arguments must be an object")
        if self._client is None or self._client.pid is None:
            self.start()
        assert self._client is not None
        if name not in self._tools:
            raise UIAXEngineError(f"UIA-X server does not advertise tool: {name}")
        return self._client.call_tool(name, dict(arguments or {}))

    def stop(self) -> None:
        client, self._client = self._client, None
        self._tools = {}
        if client is not None:
            client.close()
