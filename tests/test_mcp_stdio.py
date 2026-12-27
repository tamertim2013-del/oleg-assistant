import json
import sys

import pytest

from app.core.mcp_stdio import McpStdioClient
from app.skills.desktop_agent.deskdive_engine import DeskDiveEngine


FAKE_MCP_SERVER = r"""
import json
import sys

TOOLS = [
    {"name": "desktop_observe", "description": "Observe desktop", "inputSchema": {"type": "object"}},
    {"name": "desktop_act", "description": "Act on desktop", "inputSchema": {"type": "object"}},
    {"name": "session_stop", "description": "Stop session", "inputSchema": {"type": "object"}},
    {"name": "run_arbitrary_code", "description": "Not allowed", "inputSchema": {"type": "object"}},
]

for line in sys.stdin:
    try:
        message = json.loads(line)
    except Exception:
        continue
    method = message.get("method")
    request_id = message.get("id")
    if method == "notifications/initialized" or method == "exit":
        if method == "exit":
            break
        continue
    if method == "initialize":
        result = {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "fake-deskdive", "version": "test"},
        }
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        params = message.get("params", {})
        result = {"content": [{"type": "text", "text": params.get("name", "")}]}
    elif method == "shutdown":
        result = {}
    else:
        result = {}
    if request_id is not None:
        print(json.dumps({"jsonrpc": "2.0", "id": request_id, "result": result}), flush=True)
"""


def make_server_args():
    return ("-u", "-c", FAKE_MCP_SERVER)


def test_mcp_stdio_initialize_list_call_and_shutdown(tmp_path):
    client = McpStdioClient(
        sys.executable,
        args=make_server_args(),
        cwd=tmp_path,
        request_timeout=3,
    )

    initialized = client.start()
    assert initialized["success"] is True
    assert initialized["protocol_version"] == "2024-11-05"

    tools = client.list_tools()
    assert {item["name"] for item in tools} >= {"desktop_observe", "desktop_act"}

    result = client.call_tool("desktop_observe", {"include_image": False})
    assert result["content"][0]["text"] == "desktop_observe"

    assert client.pid is not None
    client.close()
    assert client.pid is None


def test_deskdive_engine_filters_tools_and_requires_action_authorization(tmp_path):
    engine = DeskDiveEngine(
        sys.executable,
        args=make_server_args(),
        working_directory=tmp_path,
        request_timeout=3,
    )
    try:
        engine.start()
        names = {item["name"] for item in engine.list_tools()}
        assert {"desktop_observe", "desktop_act", "session_stop"} <= names
        assert "run_arbitrary_code" not in names

        with pytest.raises(PermissionError, match="authorization"):
            engine.call_tool("desktop_act", {"action": "click"})

        result = engine.call_tool("desktop_act", {"action": "click"}, authorized=True)
        assert result["content"][0]["text"] == "desktop_act"

        with pytest.raises(ValueError, match="not allow-listed"):
            engine.call_tool("run_arbitrary_code", {})
    finally:
        engine.stop()
    assert engine.health().details["process_alive"] is False
