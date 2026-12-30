from pathlib import Path

import pytest

from app.agents.video.models import SceneSpec, StoryboardVariant, VideoProject
from app.agents.video.render_jobs import RenderJobStore
from app.agents.video.render_queue_adapter import enqueue_video_project_render


def make_project() -> VideoProject:
    return VideoProject(
        theme="Город будущего",
        selected_variant=StoryboardVariant(
            title="Город для людей",
            creative_direction="cinematic motion graphics",
            audience="Широкая аудитория",
            target_duration_seconds=10,
            scenes=(
                SceneSpec("Пробуждение", "Город на рассвете", "Город просыпается.", 5),
                SceneSpec("Будущее", "Люди в зелёном городе", "Технологии помогают людям.", 5),
            ),
        ),
        fps=30,
        width=1280,
        height=720,
    )


def test_compiled_video_project_is_queued_in_existing_render_worker(tmp_path: Path):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    store = RenderJobStore(tmp_path / "queue")

    job = enqueue_video_project_render(
        make_project(), project_dir, store, job_id="video-render-001"
    )

    assert job.status == "queued"
    assert job.duration_frames == 300
    assert (job.fps, job.width, job.height) == (30, 1280, 720)
    assert Path(job.output_path) == (project_dir / "output" / "final.mp4").resolve()
    assert store.get(job.job_id) == job


def test_render_queue_adapter_rejects_missing_project_directory(tmp_path: Path):
    store = RenderJobStore(tmp_path / "queue")
    with pytest.raises(FileNotFoundError, match="project directory"):
        enqueue_video_project_render(
            make_project(), tmp_path / "missing", store, job_id="video-render-002"
        )


def test_render_queue_adapter_rejects_non_video_project(tmp_path: Path):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    store = RenderJobStore(tmp_path / "queue")
    with pytest.raises(TypeError, match="VideoProject"):
        enqueue_video_project_render(
            object(), project_dir, store, job_id="video-render-003"  # type: ignore[arg-type]
        )


def test_queued_project_runs_through_existing_worker_and_ffprobe_gate(tmp_path: Path):
    from app.agents.video.render_worker import run_next_render_job
    from app.agents.video.rendering import RenderResult, VideoProbe

    project_dir = tmp_path / "project"
    project_dir.mkdir()
    store = RenderJobStore(tmp_path / "queue")
    project = make_project()
    queued = enqueue_video_project_render(
        project, project_dir, store, job_id="video-render-004"
    )

    def fake_render(root, output, **kwargs):
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"fake-mp4")
        return RenderResult(
            output, (), kwargs["duration_frames"], kwargs["fps"],
            kwargs["width"], kwargs["height"],
        )

    def fake_probe(path):
        assert path.read_bytes() == b"fake-mp4"
        return VideoProbe(10.0, 1280, 720, "h264", 1, 0, 30.0, "mov,mp4,m4a,3gp,3g2,mj2")

    result = run_next_render_job(store, render=fake_render, probe=fake_probe)

    assert result is not None and result.succeeded
    assert result.job.job_id == queued.job_id
    assert result.job.status == "completed"
    assert result.probe is not None and result.probe.video_codec == "h264"


def test_selected_storyboard_orchestration_compiles_and_enqueues(monkeypatch, tmp_path: Path):
    from app.agents.video import workflow

    project_dir = tmp_path / "project"
    project_dir.mkdir()
    store = RenderJobStore(tmp_path / "queue")
    project = make_project()
    manifest = project_dir / "artifact_manifest.json"
    manifest.write_text("{}", encoding="utf-8")
    files = {"manifest": manifest}
    calls = []

    def fake_prepare(plan, option_index, output_dir, **kwargs):
        calls.append((plan, option_index, output_dir, kwargs))
        return project, files

    monkeypatch.setattr(workflow, "prepare_selected_video", fake_prepare)
    compiled, artifacts, job = workflow.prepare_and_enqueue_selected_video(
        object(),
        project_dir,
        store,
        job_id="video-render-005",
        option_index=1,
        fps=30,
        width=1280,
        height=720,
    )

    assert compiled is project
    assert artifacts == files
    assert calls[0][1] == 1
    assert calls[0][2] == project_dir
    assert job.status == "queued"
    assert job.duration_frames == 300
    assert store.get(job.job_id) == job
