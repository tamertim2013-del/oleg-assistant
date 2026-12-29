from pathlib import Path

from app.agents.video.application import FirstRenderApplication
from app.agents.video.render_jobs import RenderJobStore


def _enqueue(store: RenderJobStore, project: Path, job_id: str) -> None:
    store.enqueue(
        job_id,
        project_dir=project,
        output_path=Path("output/final.mp4"),
        duration_frames=300,
        fps=30,
        width=1920,
        height=1080,
    )


def test_first_render_recovers_interrupted_jobs_once_at_application_startup(tmp_path):
    data_dir = tmp_path / "data"
    workspace = tmp_path / "workspace"
    project = workspace / "videos" / "first-render" / "plan"
    project.mkdir(parents=True)
    queue_dir = data_dir / "video-agent-render-queue"

    previous_process = RenderJobStore(queue_dir)
    _enqueue(previous_process, project, "fr-interrupted-job")
    assert previous_process.claim_next().status == "running"

    app = FirstRenderApplication(data_dir, workspace)
    assert len(app.recovered_jobs) == 1
    assert app.recovered_jobs[0].job_id == "fr-interrupted-job"
    assert app.render_store.get("fr-interrupted-job").status == "queued"


def test_first_render_does_not_requeue_a_live_job_on_each_worker_poll(tmp_path):
    data_dir = tmp_path / "data"
    workspace = tmp_path / "workspace"
    project = workspace / "videos" / "first-render" / "plan"
    project.mkdir(parents=True)
    app = FirstRenderApplication(data_dir, workspace)

    _enqueue(app.render_store, project, "fr-active-job")
    assert app.render_store.claim_next().status == "running"

    # An idle poll must not reinterpret the active worker's lease as a crash.
    assert app.run_next_job() is None
    assert app.render_store.get("fr-active-job").status == "running"
