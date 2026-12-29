from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from app.agents.video.render_jobs import RenderJob, RenderJobStore
from app.agents.video.rendering import (
    RenderCommandError,
    RenderResult,
    VideoProbe,
    probe_video_file,
    render_remotion_project,
)


@dataclass(frozen=True, slots=True)
class RenderWorkerResult:
    job: RenderJob
    render: RenderResult | None
    probe: VideoProbe | None
    succeeded: bool


RenderFunction = Callable[..., RenderResult]
ProbeFunction = Callable[..., VideoProbe]


def run_next_render_job(
    store: RenderJobStore,
    *,
    render: RenderFunction = render_remotion_project,
    probe: ProbeFunction = probe_video_file,
    render_options: dict | None = None,
    probe_options: dict | None = None,
    duration_tolerance_seconds: float = 1.0,
    require_audio_stream: bool = True,
    frame_rate_tolerance: float = 0.01,
) -> RenderWorkerResult | None:
    """Claim, render, technically validate and finalize one queued job.

    A job is marked completed only after ffprobe confirms the expected frame
    size, approximate duration and (by default) an audio stream. Callers that
    intentionally create silent videos may explicitly disable the audio gate.
    Any exception is persisted as a failed job for inspection and retry.
    """
    if duration_tolerance_seconds < 0:
        raise ValueError("duration_tolerance_seconds cannot be negative")
    if frame_rate_tolerance < 0:
        raise ValueError("frame_rate_tolerance cannot be negative")
    job = store.claim_next()
    if job is None:
        return None
    render_result: RenderResult | None = None
    probe_result: VideoProbe | None = None
    try:
        render_result = render(
            Path(job.project_dir),
            Path(job.output_path),
            duration_frames=job.duration_frames,
            fps=job.fps,
            width=job.width,
            height=job.height,
            **(render_options or {}),
        )
        probe_result = probe(Path(job.output_path), **(probe_options or {}))
        expected_duration = job.duration_frames / job.fps
        if (probe_result.width, probe_result.height) != (job.width, job.height):
            raise RenderCommandError(
                f"render dimensions mismatch: expected {job.width}x{job.height}, "
                f"got {probe_result.width}x{probe_result.height}"
            )
        if abs(probe_result.frame_rate - job.fps) > frame_rate_tolerance:
            raise RenderCommandError(
                f"render frame-rate mismatch: expected {job.fps} fps, "
                f"got {probe_result.frame_rate:.6g} fps"
            )
        if require_audio_stream and probe_result.audio_streams < 1:
            raise RenderCommandError("render output is missing the required narration/audio stream")
        subtitle_file = Path(job.project_dir) / "subtitles.srt"
        if subtitle_file.is_file() and subtitle_file.stat().st_size > 0 and probe_result.subtitle_streams < 1:
            raise RenderCommandError("render output is missing the expected MP4 subtitle stream")
        if abs(probe_result.duration_seconds - expected_duration) > duration_tolerance_seconds:
            raise RenderCommandError(
                f"render duration mismatch: expected about {expected_duration:.3f}s, "
                f"got {probe_result.duration_seconds:.3f}s"
            )
        completed = store.complete(job.job_id)
        return RenderWorkerResult(completed, render_result, probe_result, True)
    except Exception as exc:
        failed = store.fail(job.job_id, f"{type(exc).__name__}: {exc}")
        return RenderWorkerResult(failed, render_result, probe_result, False)
