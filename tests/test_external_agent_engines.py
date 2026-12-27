from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from app.core.managed_process import ManagedProcess, ManagedProcessError
from app.skills.desktop_agent.deskdive_engine import DeskDiveEngine
from app.skills.video_agent.runtime import VideoAgentEngine


def _write_fake_mcp_server(path: Path) -> None:
    path.write_text(
        """import json, sys
for line in sys.stdin:
    try:
        message = json.loads(line)
    except Exception:
        continue
    method = message.get("method")
    request_id = message.get("id")
    if method == "initialize":
        result = {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                  "serverInfo": {"name": "fake-deskdive", "version": "test"}}
    elif method == "tools/list":
        result = {"tools": [
            {"name": "desktop_observe", "description": "Observe desktop",
             "inputSchema": {"type": "object", "properties": {}}},
            {"name": "desktop_act", "description": "Act on desktop",
             "inputSchema": {"type": "object", "properties": {}}}
        ]}
    elif method == "tools/call":
        result = {"content": [{"type": "text", "text": "observed"}], "isError": False}
    elif method == "shutdown":
        result = {}
    elif method == "exit":
        break
    else:
        continue
    if request_id is not None:
        print(json.dumps({"jsonrpc": "2.0", "id": request_id, "result": result}), flush=True)
""",
        encoding="utf-8",
    )


def test_managed_process_starts_and_stops_python_child() -> None:
    process = ManagedProcess(
        sys.executable,
        args=("-c", "import time; time.sleep(30)"),
        cwd=Path(sys.executable).parent,
        startup_grace=0.05,
        stop_timeout=1.0,
    )
    pid = process.start()
    assert pid > 0
    assert process.is_running()
    assert process.stop()
    assert not process.is_running()


def test_managed_process_rejects_missing_executable(tmp_path: Path) -> None:
    process = ManagedProcess(tmp_path / "missing.exe", startup_grace=0)
    with pytest.raises(ManagedProcessError, match="Executable not found"):
        process.start()


def test_deskdive_engine_initializes_mcp_and_enforces_allowlist(tmp_path: Path) -> None:
    server = tmp_path / "fake_mcp_server.py"
    _write_fake_mcp_server(server)
    engine = DeskDiveEngine(
        sys.executable,
        args=("-u", str(server)),
        working_directory=tmp_path,
        request_timeout=2.0,
    )
    engine.start()
    health = engine.health()
    assert health.state.value == "running"
    assert health.details["process_alive"] is True
    assert health.details["mcp_transport_ready"] is True
    assert health.details["tool_count"] == 2
    assert {tool["name"] for tool in engine.list_tools()} == {"desktop_observe", "desktop_act"}
    result = engine.call_tool("desktop_observe", {})
    assert result["content"][0]["text"] == "observed"
    with pytest.raises(PermissionError, match="execution-time authorization"):
        engine.call_tool("desktop_act", {})
    result = engine.call_tool("desktop_act", {}, authorized=True)
    assert result["isError"] is False
    with pytest.raises(ValueError, match="not allow-listed"):
        engine.call_tool("arbitrary_tool", {})
    engine.stop()
    assert engine.health().state.value == "degraded"


def test_video_runtime_preflight_lists_missing_components(tmp_path: Path) -> None:
    engine = VideoAgentEngine(tmp_path, data_dir=tmp_path / "data", workspace_dir=tmp_path / "workspace")
    status = engine.status()
    assert status["ready_for_silent_video"] is False
    assert {"source_repo", "node26", "ffmpeg", "ffprobe"} <= {
        key for key, available in status["checks"].items() if not available
    }


def test_video_engine_is_degraded_until_runtime_is_complete(tmp_path: Path) -> None:
    engine = VideoAgentEngine(tmp_path)
    with pytest.raises(RuntimeError, match="Video runtime is incomplete"):
        engine.start()
    assert engine.health().state.value == "degraded"
