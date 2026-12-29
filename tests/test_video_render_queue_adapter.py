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
