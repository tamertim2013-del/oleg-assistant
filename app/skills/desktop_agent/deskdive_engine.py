from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from app.core.engine_contracts import EngineHealth, EngineManifest, EngineState
from app.core.managed_process import ManagedProcess


class DeskDiveEngine:
    """Lifecycle adapter for the bundled DeskDive executable.

    This adapter supervises the native server process only. MCP stdio
    negotiation, screen/UI-tree requests and action calls are deliberately
    handled by a separate transport client and are not claimed as available
    merely because the process is alive.
    """

    def __init__(
        self,
        executable: str | Path,
        *,
        args: Sequence[str] = (),
        working_directory: str | Path | None = None,
        startup_grace: float = 0.25,
    ) -> None:
        self.manifest = EngineManifest(
            name="deskdive",
            version="0.1.0",
            runtime="process",
            capabilities=("desktop.process_supervision",),
            optional=True,
            metadata={"transport": "MCP stdio", "protocol_client": "pending"},
        )
        self._process = ManagedProcess(
            executable,
            args=args,
            cwd=working_directory,
            startup_grace=startup_grace,
        )
        self._last_error = ""

    def start(self) -> None:
        try:
            self._process.start()
            self._last_error = ""
        except Exception as exc:
            self._last_error = str(exc)[:500]
            raise

    def stop(self) -> None:
        if not self._process.stop():
            raise RuntimeError("DeskDive process did not stop cleanly")

    def health(self) -> EngineHealth:
        running = self._process.is_running()
        return EngineHealth(
            state=EngineState.RUNNING if running else EngineState.DEGRADED,
            checked_at=datetime.now(timezone.utc).isoformat(),
            message="" if running else (self._last_error or "DeskDive process is not running"),
            details={"pid": self._process.pid, "process_alive": running,
                     "mcp_transport_ready": False},
        )
