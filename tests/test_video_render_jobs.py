from __future__ import annotations

import json
import threading
import time
import sys
from pathlib import Path

import pytest

from app.skills.video_agent.engine import VideoEngine, VideoRenderCancelled
from app.skills.video_agent.jobs import VideoRenderJobManager


class _FakeRenderer:
    def __init__(self) -> None:
        self.started = threading.Event()
        self.release = threading.Event()

    def render_project(self, project_id, *, quality, generate_voice, progress_callback, cancel_event):
        self.started.set()
        progress_callback(18, "Preparing scene")
        while not self.release.wait(0.02):
            if cancel_event.is_set():
                raise VideoRenderCancelled("cancelled in test")
        progress_callback(95, "Verifying output")
        return {"success": True, "project_id": project_id, "quality": quality}


def _wait_for(manager: VideoRenderJobManager, job_id: str, states: set[str], timeout: float = 3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        record = manager.status(job_id)
        if record["status"] in states:
            return record
        time.sleep(0.02)
    raise AssertionError(f"Job did not reach one of {states}: {manager.status(job_id)}")


def test_render_job_reports_progress_and_persists_result(tmp_path: Path) -> None:
    renderer = _FakeRenderer()
    manager = VideoRenderJobManager(renderer, tmp_path)
    submitted = manager.submit("project-one", quality="draft", generate_voice=False)
    job_id = submitted["job_id"]
    assert renderer.started.wait(1)
    running = manager.status(job_id)
    assert running["status"] == "running"
    assert running["progress"] >= 18
    assert running["stage"] == "Preparing scene"

    renderer.release.set()
    completed = _wait_for(manager, job_id, {"completed"})
    assert completed["progress"] == 100
    assert completed["result"]["success"] is True

    reloaded = VideoRenderJobManager(renderer, tmp_path)
    assert reloaded.status(job_id)["status"] == "completed"


def test_render_job_cancellation_is_cooperative(tmp_path: Path) -> None:
    renderer = _FakeRenderer()
    manager = VideoRenderJobManager(renderer, tmp_path)
    submitted = manager.submit("project-two")
    job_id = submitted["job_id"]
    assert renderer.started.wait(1)

    cancelled = manager.cancel(job_id)
    assert cancelled["status"] == "cancel_requested"
    result = _wait_for(manager, job_id, {"cancelled"})
    assert result["status"] == "cancelled"
    assert result["error"] is None


def test_worker_restart_marks_unfinished_jobs_interrupted(tmp_path: Path) -> None:
    jobs_dir = tmp_path / "video-jobs"
    jobs_dir.mkdir()
    job_id = "video-" + "a" * 32
    (jobs_dir / f"{job_id}.json").write_text(json.dumps({
        "job_id": job_id,
        "project_id": "crashed-project",
        "status": "running",
        "progress": 42,
        "stage": "Rendering frames",
    }), encoding="utf-8")

    manager = VideoRenderJobManager(_FakeRenderer(), tmp_path)
    recovered = manager.status(job_id)
    assert recovered["status"] == "interrupted"
    assert recovered["progress"] == 42
    assert "Worker stopped" in recovered["message"]


def test_job_manager_shutdown_requests_cancellation(tmp_path: Path) -> None:
    renderer = _FakeRenderer()
    manager = VideoRenderJobManager(renderer, tmp_path)
    submitted = manager.submit("project-three")
    job_id = submitted["job_id"]
    assert renderer.started.wait(1)

    renderer.release.set()
    result = manager.shutdown(timeout=2)
    assert result["success"] is True
    assert manager.status(job_id)["status"] == "completed"


def test_video_renderer_terminates_active_subprocess_on_cancel(tmp_path: Path) -> None:
    engine = VideoEngine(tmp_path / "workspace", tmp_path / "data", project_root=tmp_path, runtime_root=tmp_path)
    engine.film_dir.mkdir(parents=True)
    cancel_event = threading.Event()
    timer = threading.Timer(0.15, cancel_event.set)
    timer.start()
    try:
        with pytest.raises(VideoRenderCancelled):
            engine._run(
                [sys.executable, "-c", "import time; time.sleep(10)"],
                timeout=30,
                cancel_event=cancel_event,
            )
    finally:
        timer.cancel()


def test_render_manager_rejects_concurrent_jobs_for_shared_renderer(tmp_path: Path) -> None:
    renderer = _FakeRenderer()
    manager = VideoRenderJobManager(renderer, tmp_path)
    submitted = manager.submit("project-active")
    assert renderer.started.wait(1)
    with pytest.raises(RuntimeError, match="engine is busy"):
        manager.submit("project-second")
    renderer.release.set()
    assert _wait_for(manager, submitted["job_id"], {"completed"})["status"] == "completed"
