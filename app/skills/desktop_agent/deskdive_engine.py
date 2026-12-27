from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from app.core.engine_contracts import EngineHealth, EngineManifest, EngineState
from app.core.mcp_stdio import McpStdioClient


class DeskDiveEngine:
    """DeskDive MCP engine: process lifecycle plus MCP initialize/tools discovery.

    This adapter does not execute desktop actions automatically. A separate
    allow-list and execution-time authorization layer must approve each call.
    """

    def __init__(
        self,
        executable: str | Path,
        *,
        args: Sequence[str] = (),
        working_directory: str | Path | None = None,
        request_timeout: float = 10.0,
    ) -> None:
        # DeskDive exposes its stdio MCP server through the explicit "mcp" subcommand.
        command_args = tuple(args) if args else ("mcp",)
        self.manifest = EngineManifest(
            name="deskdive",
            version="0.2.0",
            runtime="process",
            capabilities=("desktop.mcp_transport", "desktop.tools_discovery"),
            optional=True,
            metadata={"transport": "MCP stdio", "actions_require_authorization": True},
        )
        self._client = McpStdioClient(
            executable,
            args=command_args,
            cwd=working_directory,
            request_timeout=request_timeout,
        )
        self._tools: list[dict] = []
        self._last_error = ""

    def start(self) -> None:
        try:
            self._client.start()
            self._tools = self._client.list_tools()
            self._last_error = ""
        except Exception as exc:
            self._last_error = str(exc)[:500]
            self._client.close()
            raise

    def stop(self) -> None:
        self._client.close()
        self._tools = []

    def health(self) -> EngineHealth:
        running = self._client.pid is not None
        return EngineHealth(
            state=EngineState.RUNNING if running else EngineState.DEGRADED,
            checked_at=datetime.now(timezone.utc).isoformat(),
            message="" if running else (self._last_error or "DeskDive MCP server is not running"),
            details={
                "pid": self._client.pid,
                "process_alive": running,
                "mcp_transport_ready": running,
                "tool_count": len(self._tools),
                "tool_names": [str(tool.get("name", ""))[:128] for tool in self._tools[:100]],
                "stderr_tail": list(self._client.stderr_tail),
            },
        )

    def list_tools(self) -> list[dict]:
        """Return the discovered tool schemas; callers must enforce an allow-list."""
        return [dict(tool) for tool in self._tools]

    def call_tool(self, name: str, arguments: dict) -> dict:
        """Transport-only call. Caller must authorize and validate arguments first."""
        if name not in {str(tool.get("name", "")) for tool in self._tools}:
            raise ValueError(f"DeskDive tool is not advertised by the server: {name}")
        return self._client.call_tool(name, arguments)
