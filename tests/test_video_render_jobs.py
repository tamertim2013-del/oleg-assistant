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
    assert again.attempts == 2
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
