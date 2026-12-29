from __future__ import annotations

import json
import os
from pathlib import Path

from app.skills.desktop_agent.deskdive_engine import DeskDiveEngine


def main() -> int:
    executable = Path(os.environ.get("OLEG_DESKDIVE_EXECUTABLE", "tools/deskdive/deskdive.exe")).expanduser().resolve()
    if not executable.is_file():
        raise FileNotFoundError(f"DeskDive executable is missing: {executable}")

    engine = DeskDiveEngine(
        executable,
        working_directory=Path.cwd(),
        request_timeout=20,
    )
    try:
        engine.start()
        names = {item.get("name") for item in engine.list_tools()}
        required = {"desktop_observe", "desktop_act", "session_stop"}
        missing = required - names
        if missing:
            raise RuntimeError(f"DeskDive MCP is missing required tools: {sorted(missing)}")
        print(json.dumps({
            "success": True,
            "executable": str(executable),
            "tools": sorted(names),
        }, ensure_ascii=False))
        return 0
    finally:
        engine.stop()


if __name__ == "__main__":
    raise SystemExit(main())
