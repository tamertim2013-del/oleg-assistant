from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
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


def _persist_render_acceptance_manifest(
    project_dir: Path,
    output_path: Path,
    verification: dict,
) -> None:
    """Update the project manifest after the final MP4 has passed ffprobe."""
    root = Path(project_dir).resolve()
    manifest_path = root / "artifact_manifest.json"
    if manifest_path.is_symlink():
        raise RenderCommandError("artifact manifest path is unsafe")
    if not manifest_path.exists():
        return
    if not manifest_path.resolve().is_relative_to(root):
        raise RenderCommandError("artifact manifest path is unsafe")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise RenderCommandError("artifact manifest is unreadable or corrupt") from exc
    if not isinstance(manifest, dict):
        raise RenderCommandError("artifact manifest must contain a JSON object")
    final_path = Path(output_path).resolve()
    try:
        relative_output = final_path.relative_to(root).as_posix()
    except ValueError as exc:
        raise RenderCommandError("verified MP4 is outside its project directory") from exc
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, dict):
        artifacts = {}
    artifacts["final_video"] = {
        "path": relative_output,
        "sha256": verification["sha256"],
        "size_bytes": verification["artifact_size_bytes"],
    }
    manifest["artifacts"] = artifacts
    manifest["production_status"] = "rendered"
    manifest["render_status"] = "completed"
    manifest["render_acceptance"] = verification
    temp_path = manifest_path.with_suffix(".json.tmp")
    if temp_path.is_symlink() or not temp_path.resolve().is_relative_to(root):
        raise RenderCommandError("artifact manifest temporary path is unsafe")
    # Recover an orphaned staging file after a hard crash, but fail closed on
    # hard links: unlinking one could affect a path outside this project.
    if temp_path.exists():
        try:
            if not temp_path.is_file() or temp_path.stat().st_nlink != 1:
                raise RenderCommandError("artifact manifest temporary path is not safe to remove")
            temp_path.unlink()
        except OSError as exc:
            raise RenderCommandError("cannot recover stale artifact manifest temporary file") from exc
    try:
        with temp_path.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(manifest, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, manifest_path)
    finally:
        if temp_path.exists():
            temp_path.unlink()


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
        project_root = Path(job.project_dir).resolve()
        output_path = Path(job.output_path)
        if output_path.is_symlink():
            raise RenderCommandError("render output cannot be a symbolic link")
        if not output_path.resolve().is_relative_to(project_root):
            raise RenderCommandError("render output escapes its project directory")
        if not output_path.is_file():
            raise RenderCommandError("renderer did not produce a regular output file")
        if output_path.stat().st_size <= 0:
            raise RenderCommandError("renderer produced an empty output file")
        probe_result = probe(output_path, **(probe_options or {}))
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
        digest = hashlib.sha256()
        bytes_hashed = 0
        with output_path.open("rb") as stream:
            before = os.fstat(stream.fileno())
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
                bytes_hashed += len(chunk)
            after = os.fstat(stream.fileno())
        current = output_path.stat()
        if (
            bytes_hashed <= 0
            or bytes_hashed != before.st_size
            or before.st_size != after.st_size
            or before.st_mtime_ns != after.st_mtime_ns
            or after.st_size != current.st_size
            or after.st_mtime_ns != current.st_mtime_ns
        ):
            raise RenderCommandError("render output changed while its acceptance hash was being calculated")
        verification = {
            "container": probe_result.format_name,
            "video_codec": probe_result.video_codec,
            "duration_seconds": probe_result.duration_seconds,
            "width": probe_result.width,
            "height": probe_result.height,
            "frame_rate": probe_result.frame_rate,
            "audio_streams": probe_result.audio_streams,
            "subtitle_streams": probe_result.subtitle_streams,
            "artifact_size_bytes": bytes_hashed,
            "sha256": digest.hexdigest(),
        }
        _persist_render_acceptance_manifest(Path(job.project_dir), output_path, verification)
        completed = store.complete(job.job_id, verification=verification)
        return RenderWorkerResult(completed, render_result, probe_result, True)
    except Exception as exc:
        failed = store.fail(job.job_id, f"{type(exc).__name__}: {exc}")
        return RenderWorkerResult(failed, render_result, probe_result, False)
