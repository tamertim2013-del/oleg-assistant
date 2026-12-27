from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

from app.core.managed_process import ManagedProcess, ManagedProcessError
from app.skills.desktop_agent.deskdive_engine import DeskDiveEngine
from app.skills.video_agent.runtime import VideoAgentEngine, VideoRuntimeLayout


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


def test_deskdive_engine_reports_process_only_capability(tmp_path: Path) -> None:
    executable = Path(sys.executable)
    engine = DeskDiveEngine(
        executable,
        args=("-c", "import time; time.sleep(30)"),
        working_directory=executable.parent,
        startup_grace=0.05,
    )
    engine.start()
    health = engine.health()
    assert health.state.value == "running"
    assert health.details["process_alive"] is True
    assert health.details["mcp_transport_ready"] is False
    engine.stop()
    assert engine.health().state.value == "degraded"


def test_video_runtime_preflight_lists_missing_components(tmp_path: Path) -> None:
    layout = VideoRuntimeLayout(tmp_path)
    status = layout.inspect()
    assert status["ready"] is False
    assert {"node", "ffmpeg", "video_python", "explainer_video_repository", "make_skill"} <= set(status["missing"])


def test_video_engine_is_degraded_until_runtime_is_complete(tmp_path: Path) -> None:
    engine = VideoAgentEngine(tmp_path)
    with pytest.raises(RuntimeError, match="Video runtime is incomplete"):
        engine.start()
    assert engine.health().state.value == "degraded"
