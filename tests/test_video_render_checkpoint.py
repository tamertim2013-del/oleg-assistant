from __future__ import annotations

import app.skills.video_agent.render_checkpoint as checkpoint_module

import json

import pytest

from app.skills.video_agent.engine import VideoEngine, VideoEngineError
from app.skills.video_agent.render_checkpoint import (
    RENDER_STAGES,
    RenderCheckpointError,
    RenderCheckpointStore,
)


def test_checkpoint_starts_and_records_stage_progress_atomically(tmp_path):
    store = RenderCheckpointStore(tmp_path)
    started = store.start("final")
    assert started["status"] == "running"
    assert started["attempt"] == 1
    assert started["stages"]["voice"]["status"] == "pending"

    store.mark("voice", "running")
    store.mark("voice", "completed", audio_seconds=4.2)
    snapshot = store.snapshot()
    assert snapshot["stages"]["voice"]["status"] == "completed"
    assert snapshot["stages"]["voice"]["audio_seconds"] == 4.2
    assert json.loads((tmp_path / "render_state.json").read_text()) == snapshot


def test_checkpoint_attempts_are_counted_and_previous_run_is_not_reused(tmp_path):
    store = RenderCheckpointStore(tmp_path)
    store.start("draft")
    store.mark("draft", "completed")
    second = store.start("final")
    assert second["attempt"] == 2
    assert second["quality"] == "final"
    assert all(value["status"] == "pending" for value in second["stages"].values())


def test_checkpoint_records_failure_and_error(tmp_path):
    store = RenderCheckpointStore(tmp_path)
    store.start("final")
    failed = store.mark("visual_qa", "failed", error="QA threshold not met")
    assert failed["status"] == "failed"
    assert failed["last_error"] == "QA threshold not met"
    assert failed["stages"]["visual_qa"]["status"] == "failed"


def test_checkpoint_rejects_unknown_stages_and_corrupt_state(tmp_path):
    store = RenderCheckpointStore(tmp_path)
    store.start("draft")
    with pytest.raises(RenderCheckpointError):
        store.mark("not-a-stage", "completed")
    (tmp_path / "render_state.json").write_text("{broken", encoding="utf-8")
    with pytest.raises(RenderCheckpointError, match="unreadable"):
        store.snapshot()


def test_checkpoint_rejects_invalid_quality_and_symlink_path(tmp_path):
    store = RenderCheckpointStore(tmp_path)
    with pytest.raises(RenderCheckpointError):
        store.start("ultra")
    assert len(RENDER_STAGES) == 7


def test_checkpoint_writer_cleans_temp_after_unexpected_error(tmp_path, monkeypatch):
    store = RenderCheckpointStore(tmp_path)

    def fail_dump(*args, **kwargs):
        raise RuntimeError("simulated serialization failure")

    monkeypatch.setattr(checkpoint_module.json, "dump", fail_dump)
    with pytest.raises(RuntimeError, match="simulated serialization failure"):
        store.start("draft")
    assert not (tmp_path / "render_state.json").exists()
    assert not list(tmp_path.glob("*.tmp"))



def test_checkpoint_fail_closes_attempt_and_running_stage(tmp_path):
    store = RenderCheckpointStore(tmp_path)
    store.start("final")
    store.mark("voice", "completed")
    store.mark("timeline", "running")
    failed = store.fail("timeline calculation raised unexpectedly")
    assert failed["status"] == "failed"
    assert failed["last_error"] == "timeline calculation raised unexpectedly"
    assert failed["stages"]["timeline"]["status"] == "failed"
    assert failed["stages"]["timeline"]["error"] == "timeline calculation raised unexpectedly"
    assert failed["stages"]["voice"]["status"] == "completed"
    assert failed["finished_at"]


def test_render_project_wrapper_records_uncaught_pipeline_failure(tmp_path, monkeypatch):
    engine = VideoEngine.__new__(VideoEngine)
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setattr(engine, "_project_path", lambda project_id: project)

    def fail_attempt(project_id, *, quality, generate_voice, progress_callback=None, cancel_event=None):
        from app.skills.video_agent.render_checkpoint import RenderCheckpointStore
        store = RenderCheckpointStore(project)
        store.start(quality)
        store.mark("voice", "completed")
        store.mark("timeline", "running")
        raise VideoEngineError("unexpected timeline exception")

    monkeypatch.setattr(engine, "_render_project_attempt", fail_attempt)
    with pytest.raises(VideoEngineError, match="unexpected timeline exception"):
        engine.render_project("project", quality="final")
    state = RenderCheckpointStore(project).snapshot()
    assert state["status"] == "failed"
    assert state["stages"]["timeline"]["status"] == "failed"
    assert state["last_error"] == "unexpected timeline exception"



def test_render_project_preflight_error_does_not_fail_previous_attempt(tmp_path, monkeypatch):
    engine = VideoEngine.__new__(VideoEngine)
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setattr(engine, "_project_path", lambda project_id: project)
    store = RenderCheckpointStore(project)
    store.start("draft")
    store.mark("output_probe", "completed")

    def fail_before_start(project_id, *, quality, generate_voice, progress_callback=None, cancel_event=None):
        raise VideoEngineError("invalid render options")

    monkeypatch.setattr(engine, "_render_project_attempt", fail_before_start)
    with pytest.raises(VideoEngineError, match="invalid render options"):
        engine.render_project("project", quality="draft")
    state = store.snapshot()
    assert state["status"] == "running"
    assert state["stages"]["output_probe"]["status"] == "completed"
    assert state["attempt"] == 1



def test_checkpoint_output_probe_stage_can_be_failed_after_running(tmp_path):
    store = RenderCheckpointStore(tmp_path)
    store.start("final")
    store.mark("output_probe", "running")
    failed = store.fail("poster extraction failed")
    assert failed["status"] == "failed"
    assert failed["stages"]["output_probe"]["status"] == "failed"
    assert "poster extraction failed" in failed["stages"]["output_probe"]["error"]



def test_checkpoint_rejects_symlink_project_directory(tmp_path):
    target = tmp_path / "real-project"
    target.mkdir()
    link = tmp_path / "linked-project"
    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("directory symlinks are unavailable on this platform")
    with pytest.raises(RenderCheckpointError, match="unavailable or unsafe"):
        RenderCheckpointStore(link)


def test_output_probe_completion_does_not_clear_earlier_failed_stage(tmp_path):
    store = RenderCheckpointStore(tmp_path)
    store.start("final")
    store.mark("visual_qa", "completed", passed=False)
    store.mark("final_picture", "failed", error="Visual QA did not pass.")
    store.mark("audio_mix", "completed")
    completed = store.mark("output_probe", "completed", duration_seconds=5.0)

    assert completed["status"] == "failed"
    assert completed["stages"]["final_picture"]["status"] == "failed"
    assert completed["stages"]["output_probe"]["status"] == "completed"
    assert completed["last_error"] == "Visual QA did not pass."


def test_checkpoint_fail_is_idempotent_and_preserves_first_error(tmp_path):
    store = RenderCheckpointStore(tmp_path)
    store.start("final")
    store.mark("voice", "completed")
    store.mark("timeline", "running")
    first = store.fail("original timeline failure")
    second = store.fail("secondary wrapper failure")

    assert second["status"] == "failed"
    assert second["last_error"] == "original timeline failure"
    assert second["finished_at"] == first["finished_at"]
    assert second["stages"]["voice"]["status"] == "completed"
    assert second["stages"]["timeline"]["status"] == "failed"
    assert second["stages"]["timeline"]["error"] == "original timeline failure"

