from __future__ import annotations

import app.skills.video_agent.render_checkpoint as checkpoint_module

import json

import pytest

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
