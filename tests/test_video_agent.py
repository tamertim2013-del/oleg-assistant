from pathlib import Path

import pytest

from app.core.engine_contracts import EngineState
from app.skills.video_agent.runtime import VideoAgentEngine, VideoRuntimeLayout


def _touch_runtime(layout: VideoRuntimeLayout, *, node_version: str = "node24") -> None:
    for path in (
        layout.root / "tools" / node_version / "node.exe",
        layout.ffmpeg,
        layout.python,
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"runtime-stub")
    layout.make_skill.mkdir(parents=True, exist_ok=True)


def test_video_runtime_reports_missing_dependencies(tmp_path):
    engine = VideoAgentEngine(tmp_path)

    status = engine.health().to_dict()
    assert status["state"] == EngineState.DEGRADED.value
    assert set(status["details"]["missing"]) == {
        "node", "ffmpeg", "video_python", "explainer_video_repository", "make_skill"
    }

    with pytest.raises(RuntimeError, match="Video runtime is incomplete"):
        engine.start()
    assert engine.health().state == EngineState.DEGRADED


def test_video_runtime_accepts_node24_and_reports_exact_path(tmp_path):
    layout = VideoRuntimeLayout(tmp_path)
    _touch_runtime(layout, node_version="node24")

    status = layout.inspect()
    assert status["ready"] is True
    assert status["node_path"] == str(layout.root / "tools" / "node24" / "node.exe")

    engine = VideoAgentEngine(tmp_path)
    engine.start()
    assert engine.health().state == EngineState.RUNNING
    engine.stop()
    assert engine.health().state == EngineState.DEGRADED


def test_video_runtime_prefers_node26_when_both_are_present(tmp_path):
    layout = VideoRuntimeLayout(tmp_path)
    _touch_runtime(layout, node_version="node24")
    node26 = layout.root / "tools" / "node26" / "node.exe"
    node26.parent.mkdir(parents=True, exist_ok=True)
    node26.write_bytes(b"node26-stub")

    assert layout.node == node26
