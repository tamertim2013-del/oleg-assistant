from __future__ import annotations

import pytest

from app.skills.video_agent.engine import VideoEngineError
from app.skills.video_agent.runtime import VideoAgentEngine


def make_runtime(tmp_path):
    engine = VideoAgentEngine(
        install_root=tmp_path / "install",
        workspace_dir=tmp_path / "workspace",
        data_dir=tmp_path / "data",
    )
    engine.status = lambda: {
        "checks": {key: True for key in engine.CORE_CHECKS},
    }
    return engine


def test_final_render_rejects_renderer_qa_downgrade(tmp_path):
    engine = make_runtime(tmp_path)
    engine.renderer.render_project = lambda *args, **kwargs: {
        "success": True,
        "quality": "draft",
        "quality_check_passed": False,
        "quality_report": "motion score below threshold",
    }

    with pytest.raises(VideoEngineError, match="Финальный рендер остановлен") as error:
        engine.render_project("sample-project", quality="final")

    assert "motion score below threshold" in str(error.value)


def test_draft_render_can_return_when_visual_qa_fails(tmp_path):
    engine = make_runtime(tmp_path)
    expected = {
        "success": True,
        "quality": "draft",
        "quality_check_passed": False,
        "quality_report": "motion score below threshold",
    }
    engine.renderer.render_project = lambda *args, **kwargs: expected

    assert engine.render_project("sample-project", quality="draft") is expected


def test_final_render_returns_only_after_visual_qa_passes(tmp_path):
    engine = make_runtime(tmp_path)
    expected = {
        "success": True,
        "quality": "final",
        "quality_check_passed": True,
        "video_path": "verified.mp4",
    }
    engine.renderer.render_project = lambda *args, **kwargs: expected

    assert engine.render_project("sample-project", quality="final") is expected
