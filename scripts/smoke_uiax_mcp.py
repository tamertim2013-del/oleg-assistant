from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from app.core.mcp_stdio import McpStdioClient


REQUIRED_TOOLS = {
    "process_list",
    "select_window",
    "uia_inspect",
    "uia_get_text",
    "uia_invoke",
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify the packaged UIA-X MCP sidecar.")
    parser.add_argument("--executable", required=True, type=Path)
    args = parser.parse_args()
    executable = args.executable.expanduser().resolve()
    if not executable.is_file():
        raise SystemExit(f"UIA-X sidecar does not exist: {executable}")

    env = os.environ.copy()
    env["UIAX_AUTH"] = "none"
    env["UIAX_BACKEND"] = "mock"
    client = McpStdioClient(
        executable,
        cwd=executable.parent,
        env=env,
        request_timeout=20,
    )
    try:
        handshake = client.start()
        names = {
            str(item.get("name", ""))
            for item in client.list_tools()
            if isinstance(item, dict)
        }
        missing = REQUIRED_TOOLS - names
        if missing:
            raise SystemExit(f"UIA-X MCP sidecar is missing required tools: {sorted(missing)}")
        print(json.dumps({
            "status": "passed",
            "executable": str(executable),
            "protocol_version": handshake.get("protocol_version", ""),
            "required_tools": sorted(REQUIRED_TOOLS),
            "discovered_tool_count": len(names),
        }, ensure_ascii=False))
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())
