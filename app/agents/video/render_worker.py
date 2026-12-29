from __future__ import annotations

from dataclasses import dataclass
import hashlib
from math import isfinite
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
    if not isfinite(duration_tolerance_seconds) or duration_tolerance_seconds < 0:
        raise ValueError("duration_tolerance_seconds cannot be negative")
    if not isfinite(frame_rate_tolerance) or frame_rate_tolerance < 0:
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
        if "mp4" not in probe_result.format_name.split(","):
            raise RenderCommandError(
                f"render container mismatch: expected MP4, got {probe_result.format_name!r}"
            )
        if probe_result.video_codec.lower() != "h264":
            raise RenderCommandError(
                f"render video codec mismatch: expected h264, got {probe_result.video_codec!r}"
            )
        if not isfinite(probe_result.frame_rate) or abs(probe_result.frame_rate - job.fps) > frame_rate_tolerance:
            raise RenderCommandError(
                f"render frame-rate mismatch: expected {job.fps} fps, "
                f"got {probe_result.frame_rate:.6g} fps"
            )
        if require_audio_stream and probe_result.audio_streams < 1:
            raise RenderCommandError("render output is missing the required narration/audio stream")
        subtitle_file = Path(job.project_dir) / "subtitles.srt"
        if subtitle_file.is_file() and subtitle_file.stat().st_size > 0 and probe_result.subtitle_streams < 1:
            raise RenderCommandError("render output is missing the expected MP4 subtitle stream")
        if not isfinite(probe_result.duration_seconds) or abs(probe_result.duration_seconds - expected_duration) > duration_tolerance_seconds:
            raise RenderCommandError(
                f"render duration mismatch: expected about {expected_duration:.3f}s, "
                f"got {probe_result.duration_seconds:.3f}s"
            )
        output_path = Path(job.output_path)
        digest = hashlib.sha256()
        with output_path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        verification = {
            "container": probe_result.format_name,
            "video_codec": probe_result.video_codec,
            "duration_seconds": probe_result.duration_seconds,
            "width": probe_result.width,
            "height": probe_result.height,
            "frame_rate": probe_result.frame_rate,
            "audio_streams": probe_result.audio_streams,
            "subtitle_streams": probe_result.subtitle_streams,
            "artifact_size_bytes": output_path.stat().st_size,
            "sha256": digest.hexdigest(),
        }
        completed = store.complete(job.job_id, verification=verification)
        return RenderWorkerResult(completed, render_result, probe_result, True)
    except Exception as exc:
        failed = store.fail(job.job_id, f"{type(exc).__name__}: {exc}")
        return RenderWorkerResult(failed, render_result, probe_result, False)
