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


def test_first_render_runtime_readiness_does_not_claim_execution_was_verified(tmp_path):
    from types import SimpleNamespace

    data_dir = tmp_path / "data"
    workspace = tmp_path / "workspace"
    node = tmp_path / "runtime" / "node.exe"
    ffmpeg_bin = tmp_path / "runtime" / "ffmpeg"
    npm_bin = node.parent / "node_modules" / "npm" / "bin"
    for path in (node, npm_bin / "npm-cli.js", npm_bin / "npx-cli.js",
                 ffmpeg_bin / "ffmpeg.exe", ffmpeg_bin / "ffprobe.exe",
                 data_dir / "models" / "piper" / "ru_RU-dmitri-medium.onnx",
                 data_dir / "models" / "piper" / "ru_RU-dmitri-medium.onnx.json"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"placeholder")

    model_config = data_dir / "models" / "piper" / "ru_RU-dmitri-medium.onnx.json"
    model_config.write_text('{"audio":{"sample_rate":22050}}', encoding="utf-8")

    video_python = data_dir / "tools" / "video-python" / "Scripts" / "python.exe"
    video_python.parent.mkdir(parents=True, exist_ok=True)
    video_python.write_bytes(b"python")
    renderer = SimpleNamespace(node=node, ffmpeg_bin=ffmpeg_bin, video_python=video_python)

    def successful_runner(command, **kwargs):
        return SimpleNamespace(returncode=0, stdout="v-test\\n", stderr="")

    status = FirstRenderApplication(
        data_dir, workspace, renderer=renderer, runtime_runner=successful_runner
    ).runtime_status()

    assert status["ready_for_narrated_video"] is True
    assert status["verification_scope"] == "runtime_execution_checks_only"
    assert status["execution_verified"] is False


def test_first_render_status_and_history_expose_persisted_verification(tmp_path):
    data_dir = tmp_path / "data"
    workspace = tmp_path / "workspace"
    project = workspace / "videos" / "first-render" / "plan"
    project.mkdir(parents=True)
    app = FirstRenderApplication(data_dir, workspace)
    _enqueue(app.render_store, project, "fr-verified-job")
    app.render_store.claim_next()
    evidence = {
        "container": "mov,mp4,m4a,3gp,3g2,mj2",
        "video_codec": "h264",
        "width": 1920,
        "height": 1080,
        "frame_rate": 30.0,
        "audio_streams": 1,
        "subtitle_streams": 1,
        "artifact_size_bytes": 1024,
        "sha256": "a" * 64,
    }
    app.render_store.complete("fr-verified-job", verification=evidence)

    assert app.job_status("fr-verified-job")["verification"] == evidence
    assert app.list_jobs()["jobs"][0]["verification"] == evidence
