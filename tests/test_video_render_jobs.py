from pathlib import Path
import pytest
from app.agents.video.render_jobs import RenderJobStore


def make_store(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    return RenderJobStore(tmp_path / "queue"), project


def enqueue(store, project, job_id="video-001"):
    return store.enqueue(job_id, project_dir=project, output_path=Path("output.mp4"),
                         duration_frames=900, fps=30, width=1920, height=1080)


def test_queue_persists_state_and_claims_oldest_job(tmp_path):
    store, project = make_store(tmp_path)
    enqueue(store, project, "video-001")
    enqueue(store, project, "video-002")
    claimed = store.claim_next()
    assert claimed.job_id == "video-001"
    assert claimed.status == "running" and claimed.attempts == 1
    reopened = RenderJobStore(tmp_path / "queue")
    assert reopened.get("video-001").status == "running"
    assert reopened.claim_next().job_id == "video-002"


def test_failed_job_can_be_retried_but_completed_job_cannot(tmp_path):
    store, project = make_store(tmp_path)
    enqueue(store, project)
    running = store.claim_next()
    failed = store.fail(running.job_id, "FFmpeg exited with code 1")
    assert failed.status == "failed" and "FFmpeg" in failed.error
    assert store.retry(running.job_id).status == "queued"
    again = store.claim_next()
    # Explicit retry starts a fresh attempt budget while retaining diagnostics.
    assert again.attempts == 1
    assert again.history[-1]["event"] == "attempt_started"
    assert any(event["event"] == "manual_retry" for event in again.history)
    store.complete(again.job_id)
    with pytest.raises(ValueError, match="only failed"):
        store.retry(again.job_id)


def test_interrupted_worker_jobs_are_requeued(tmp_path):
    store, project = make_store(tmp_path)
    enqueue(store, project)
    store.claim_next()
    recovered = RenderJobStore(tmp_path / "queue").recover_interrupted()
    assert len(recovered) == 1 and recovered[0].status == "queued"
    assert "stopped" in recovered[0].error


def test_queue_rejects_output_path_escape_and_duplicate_ids(tmp_path):
    store, project = make_store(tmp_path)
    with pytest.raises(ValueError, match="inside the project"):
        store.enqueue("video-001", project_dir=project, output_path=tmp_path / "outside.mp4",
                      duration_frames=10, fps=30, width=640, height=360)
    enqueue(store, project)
    with pytest.raises(FileExistsError):
        enqueue(store, project)


def test_queue_rejects_invalid_ids_and_frame_counts(tmp_path):
    store, project = make_store(tmp_path)
    with pytest.raises(ValueError, match="job_id"):
        enqueue(store, project, "../escape")
    with pytest.raises(ValueError, match="duration_frames"):
        store.enqueue("video-002", project_dir=project, output_path=Path("out.mp4"),
                      duration_frames=0, fps=30, width=640, height=360)

# Additional worker lifecycle coverage from the Video Agent process-worker stream.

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
        progress_callback(18, "Preparing scene")
        self.started.set()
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



def test_queue_rejects_symlinked_job_records(tmp_path):
    store, project = make_store(tmp_path)
    enqueue(store, project)
    queue_dir = tmp_path / "queue"
    record = queue_dir / "video-002.json"
    try:
        record.symlink_to(queue_dir / "video-001.json")
    except OSError:
        pytest.skip("Symlink creation is unavailable on this platform")
    with pytest.raises(ValueError, match="symbolic link"):
        store.get("video-002")


def test_queue_rejects_symlinked_atomic_write_target(tmp_path):
    store, project = make_store(tmp_path)
    queue_dir = tmp_path / "queue"
    external = tmp_path / "outside.json"
    external.write_text("{}", encoding="utf-8")
    try:
        (queue_dir / "video-001.json.tmp").symlink_to(external)
    except OSError:
        pytest.skip("Symlink creation is unavailable on this platform")
    with pytest.raises(ValueError, match="symbolic links"):
        enqueue(store, project)
    assert external.read_text(encoding="utf-8") == "{}"



def test_queue_never_truncates_hardlinked_temp_target(tmp_path):
    store, project = make_store(tmp_path)
    queue_dir = tmp_path / "queue"
    external = tmp_path / "external.json"
    external.write_text('{"keep":"intact"}', encoding="utf-8")
    try:
        (queue_dir / "video-001.json.tmp").hardlink_to(external)
    except OSError:
        pytest.skip("Hard-link creation is unavailable on this platform")

    with pytest.raises(FileExistsError):
        enqueue(store, project)
    assert external.read_text(encoding="utf-8") == '{"keep":"intact"}'



def _write_raw_job(queue_dir: Path, job_id: str, payload: dict) -> None:
    queue_dir.mkdir(parents=True, exist_ok=True)
    (queue_dir / f"{job_id}.json").write_text(
        __import__("json").dumps(payload), encoding="utf-8"
    )


def _valid_job_payload(tmp_path: Path, job_id: str = "video-001") -> dict:
    project = tmp_path / "project"
    project.mkdir(exist_ok=True)
    now = 1700000000.0
    return {
        "job_id": job_id,
        "project_dir": str(project.resolve()),
        "output_path": str((project / "output.mp4").resolve()),
        "duration_frames": 300,
        "fps": 30,
        "width": 1920,
        "height": 1080,
        "status": "queued",
        "attempts": 0,
        "created_at": now,
        "updated_at": now,
        "error": None,
        "verification": None,
    }


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda data, root: data.update(job_id="different-id"), "does not match"),
        (lambda data, root: data.update(fps=True), "invalid fps"),
        (lambda data, root: data.update(attempts=-1), "invalid attempts"),
        (lambda data, root: data.update(created_at=float("nan")), "invalid created_at"),
        (lambda data, root: data.update(output_path=str(root / "outside.mp4")), "escapes"),
        (lambda data, root: data.update(status="rendering"), "unknown state"),
        (lambda data, root: data.update(status=[]), "unknown state"),
        (lambda data, root: data.update(verification=[]), "invalid verification"),
    ],
)
def test_queue_rejects_malformed_persisted_job_contract(tmp_path, mutate, message):
    queue_dir = tmp_path / "queue"
    payload = _valid_job_payload(tmp_path)
    mutate(payload, tmp_path)
    _write_raw_job(queue_dir, "video-001", payload)
    store = RenderJobStore(queue_dir)
    with pytest.raises(ValueError, match=message):
        store.get("video-001")


def test_queue_rejects_non_string_status_filter(tmp_path):
    store = RenderJobStore(tmp_path / "queue")
    with pytest.raises(ValueError, match="unknown render status"):
        store.list_jobs(status=[])


def test_queue_accepts_valid_legacy_job_record_without_verification(tmp_path):
    queue_dir = tmp_path / "queue"
    payload = _valid_job_payload(tmp_path)
    payload.pop("verification")
    _write_raw_job(queue_dir, "video-001", payload)
    store = RenderJobStore(queue_dir)
    assert store.get("video-001").verification is None



def test_queue_recovers_orphaned_single_link_staging_file_after_interrupted_write(tmp_path):
    store, project = make_store(tmp_path)
    queue_dir = tmp_path / "queue"
    queue_dir.mkdir(exist_ok=True)
    stale_temp = queue_dir / "video-001.json.tmp"
    stale_temp.write_text('{"partial":', encoding="utf-8")

    job = enqueue(store, project)

    assert job.status == "queued"
    assert store.get("video-001").status == "queued"
    assert not stale_temp.exists()
