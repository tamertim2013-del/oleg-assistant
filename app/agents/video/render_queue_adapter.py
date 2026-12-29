from __future__ import annotations

from pathlib import Path

from app.agents.video.models import VideoProject
from app.agents.video.render_jobs import RenderJob, RenderJobStore


def enqueue_video_project_render(
    project: VideoProject,
    project_dir: Path,
    store: RenderJobStore,
    *,
    job_id: str,
    output_path: Path | str = Path("output/final.mp4"),
) -> RenderJob:
    """Queue a compiled VideoProject in the existing durable Remotion render worker.

    This adapter deliberately does not render or mark a job complete. The existing
    worker owns execution and ffprobe validation; callers can persist the returned
    job id and poll/recover it through RenderJobStore.
    """
    if not isinstance(project, VideoProject):
        raise TypeError("project must be a VideoProject")
    if not isinstance(store, RenderJobStore):
        raise TypeError("store must be a RenderJobStore")
    root = Path(project_dir).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"video project directory does not exist: {root}")
    duration_frames = round(project.duration_seconds * project.fps)
    if duration_frames < 1:
        raise ValueError("compiled project must contain at least one render frame")
    return store.enqueue(
        job_id,
        project_dir=root,
        output_path=Path(output_path),
        duration_frames=duration_frames,
        fps=project.fps,
        width=project.width,
        height=project.height,
    )


__all__ = ["enqueue_video_project_render"]
