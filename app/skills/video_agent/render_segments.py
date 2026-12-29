from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any
from uuid import uuid4


SEGMENT_SCHEMA_VERSION = 1
_GENERATED_DIRS = {"look", "render_segments"}
_GENERATED_FILES = {"render_state.json", "render_plan.json", "poster.jpg"}


class SegmentArtifactError(ValueError):
    """A segment artifact or its metadata is missing, stale or invalid."""



def renderer_source_digest(renderer_dir: str | Path, source_files: tuple[str, ...]) -> str:
    """Hash exact renderer source files and directory bundles deterministically."""
    raw_root = Path(renderer_dir).expanduser()
    if raw_root.is_symlink():
        raise SegmentArtifactError("Renderer source directory is unavailable or unsafe.")
    root = raw_root.resolve()
    if not root.is_dir():
        raise SegmentArtifactError("Renderer source directory is unavailable or unsafe.")
    digest = hashlib.sha256()
    for name in source_files:
        if not isinstance(name, str) or not name:
            raise SegmentArtifactError("Renderer source names must be safe relative paths.")
        relative_root = Path(name)
        if relative_root.is_absolute() or ".." in relative_root.parts:
            raise SegmentArtifactError("Renderer source names must be safe relative paths.")
        target = root / relative_root
        if target.is_symlink() or not target.exists():
            raise SegmentArtifactError(f"Renderer source is missing or unsafe: {name}")
        candidates = [target] if target.is_file() else sorted(
            (item for item in target.rglob("*") if item.is_file() or item.is_symlink()),
            key=lambda item: item.relative_to(root).as_posix(),
        )
        if target.is_dir() and not candidates:
            raise SegmentArtifactError(f"Renderer source directory is empty: {name}")
        for path in candidates:
            if path.is_symlink() or not path.is_file():
                raise SegmentArtifactError(f"Renderer source is missing or unsafe: {path.relative_to(root)}")
            relative = path.relative_to(root).as_posix()
            digest.update(relative.encode("utf-8"))
            digest.update(b"\\0")
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            digest.update(b"\\0")
    return digest.hexdigest()

def project_source_digest(project_dir: str | Path) -> str:
    """Hash project inputs deterministically, excluding generated render outputs."""
    raw_root = Path(project_dir).expanduser()
    if raw_root.is_symlink():
        raise SegmentArtifactError("Project directory is unavailable or unsafe.")
    root = raw_root.resolve()
    if not root.is_dir():
        raise SegmentArtifactError("Project directory is unavailable or unsafe.")
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*"), key=lambda item: item.relative_to(root).as_posix()):
        relative = path.relative_to(root)
        if any(part in _GENERATED_DIRS for part in relative.parts):
            continue
        if (
            relative.as_posix() in _GENERATED_FILES
            or path.name.endswith(".tmp")
            or path.name in {"fx.wav", "mix.m4a"}
            or path.name == f"{root.name}.mp4"
            or path.name == f"{root.name}.srt"
        ):
            continue
        if path.is_symlink():
            raise SegmentArtifactError(f"Project input contains a symbolic link: {relative}")
        if path.is_dir():
            continue
        if not path.is_file():
            raise SegmentArtifactError(f"Project input is not a regular file: {relative}")
        digest.update(relative.as_posix().encode("utf-8"))
        digest.update(b"\0")
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        digest.update(b"\0")
    return digest.hexdigest()


def build_segment_fingerprint(
    *,
    project_digest: str,
    renderer_revision: str,
    segment_index: int,
    start_seconds: float,
    end_seconds: float,
    width: int,
    height: int,
    fps: int,
    quality: str,
    encoder: str,
) -> str:
    """Return a stable cache key for one independently rendered timeline segment."""
    if not project_digest or not renderer_revision or not encoder:
        raise SegmentArtifactError("Project digest, renderer revision and encoder are required.")
    if isinstance(segment_index, bool) or not isinstance(segment_index, int) or segment_index < 1:
        raise SegmentArtifactError("Segment index must be a positive integer.")
    if not math.isfinite(float(start_seconds)) or not math.isfinite(float(end_seconds)) or not (0 <= start_seconds < end_seconds):
        raise SegmentArtifactError("Segment bounds must be finite and satisfy 0 <= start < end.")
    if any(isinstance(v, bool) or not isinstance(v, int) or v <= 0 for v in (width, height, fps)):
        raise SegmentArtifactError("Segment dimensions and FPS must be positive integers.")
    if quality not in {"draft", "final"}:
        raise SegmentArtifactError("Quality must be draft or final.")
    payload = {
        "schema_version": SEGMENT_SCHEMA_VERSION,
        "project_digest": project_digest,
        "renderer_revision": renderer_revision,
        "segment_index": segment_index,
        "start_seconds": round(float(start_seconds), 9),
        "end_seconds": round(float(end_seconds), 9),
        "width": width,
        "height": height,
        "fps": fps,
        "quality": quality,
        "encoder": encoder,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _rate(value: Any) -> float | None:
    if not isinstance(value, str) or "/" not in value:
        return None
    numerator, denominator = value.split("/", 1)
    try:
        top, bottom = float(numerator), float(denominator)
    except ValueError:
        return None
    if bottom == 0 or not math.isfinite(top) or not math.isfinite(bottom):
        return None
    rate = top / bottom
    return rate if math.isfinite(rate) else None


def validate_segment_probe(
    probe: dict[str, Any],
    *,
    duration_seconds: float,
    width: int,
    height: int,
    fps: int,
    video_codec: str,
    audio_expected: bool = False,
) -> dict[str, Any]:
    """Fail closed unless ffprobe confirms the segment's expected media properties."""
    if isinstance(fps, bool) or not isinstance(fps, int) or fps <= 0:
        raise SegmentArtifactError("Expected FPS must be a positive integer.")
    if (
        not isinstance(duration_seconds, (int, float))
        or isinstance(duration_seconds, bool)
        or not math.isfinite(float(duration_seconds))
        or duration_seconds <= 0
        or not all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in (width, height))
    ):
        raise SegmentArtifactError("Expected duration and dimensions must be finite and positive.")
    if not isinstance(probe, dict):
        raise SegmentArtifactError("ffprobe result must be an object.")
    fmt = probe.get("format")
    streams = probe.get("streams")
    if not isinstance(fmt, dict) or not isinstance(streams, list):
        raise SegmentArtifactError("ffprobe result is missing format or streams.")
    video = next((item for item in streams if isinstance(item, dict) and item.get("codec_type") == "video"), None)
    if video is None:
        raise SegmentArtifactError("Segment has no video stream.")
    try:
        actual_duration = float(fmt.get("duration"))
    except (TypeError, ValueError):
        raise SegmentArtifactError("Segment duration is missing or invalid.") from None
    tolerance = max(0.025, 1.0 / fps + 0.005)
    if not math.isfinite(actual_duration) or abs(actual_duration - duration_seconds) > tolerance:
        raise SegmentArtifactError("Segment duration does not match its planned time range.")
    if video.get("width") != width or video.get("height") != height:
        raise SegmentArtifactError("Segment dimensions do not match the output profile.")
    if video.get("codec_name") != video_codec:
        raise SegmentArtifactError("Segment video codec does not match the selected encoder.")
    actual_fps = _rate(video.get("avg_frame_rate"))
    if actual_fps is None or abs(actual_fps - fps) > 0.01:
        raise SegmentArtifactError("Segment frame rate does not match the output profile.")
    has_audio = any(isinstance(item, dict) and item.get("codec_type") == "audio" for item in streams)
    if has_audio != audio_expected:
        raise SegmentArtifactError("Segment audio-stream presence does not match the expected profile.")
    return {
        "duration_seconds": actual_duration,
        "width": width,
        "height": height,
        "fps": actual_fps,
        "video_codec": video_codec,
        "audio": has_audio,
    }




def file_sha256(path: str | Path) -> str:
    """Hash a completed media artifact before it is trusted for cache reuse."""
    target = Path(path)
    if target.is_symlink() or not target.is_file():
        raise SegmentArtifactError("Media artifact is missing or unsafe.")
    digest = hashlib.sha256()
    try:
        with target.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise SegmentArtifactError(f"Could not hash media artifact: {exc}") from exc
    return digest.hexdigest()

def write_concat_manifest(path: str | Path, segment_paths: list[str | Path]) -> None:
    """Atomically write an ffmpeg concat-demuxer manifest with safely quoted paths."""
    target = Path(path)
    if target.is_symlink():
        raise SegmentArtifactError("Concat manifest path cannot be a symbolic link.")
    if not segment_paths:
        raise SegmentArtifactError("At least one segment is required for assembly.")
    lines: list[str] = []
    for raw_path in segment_paths:
        segment = Path(raw_path)
        if segment.is_symlink() or not segment.is_file():
            raise SegmentArtifactError(f"Concat segment is missing or unsafe: {segment}")
        normalized = segment.resolve().as_posix()
        if any(char in normalized for char in ("\n", "\r", "\0")):
            raise SegmentArtifactError("Concat segment paths cannot contain control characters.")
        escaped = normalized.replace("'", "'\\''")
        lines.append(f"file '{escaped}'\n")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.parent.is_symlink():
        raise SegmentArtifactError("Concat manifest directory cannot be a symbolic link.")
    temporary = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as stream:
            stream.writelines(lines)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    except OSError as exc:
        raise SegmentArtifactError(f"Could not persist concat manifest: {exc}") from exc
    finally:
        temporary.unlink(missing_ok=True)

def update_render_plan(
    path: str | Path,
    quality: str,
    status: str,
    *,
    segment_index: int | None = None,
    segment_status: str | None = None,
    **details: Any,
) -> bool:
    """Atomically record per-quality segment execution without changing the plan."""
    target = Path(path)
    if target.is_symlink():
        raise SegmentArtifactError("Render plan path cannot be a symbolic link.")
    if quality not in {"draft", "final"} or status not in {"running", "completed", "failed"}:
        raise SegmentArtifactError("Render plan quality or execution status is invalid.")
    if not target.is_file():
        return False  # Older projects may predate render-plan scaffolding.
    try:
        plan = json.loads(target.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SegmentArtifactError("Render plan is unreadable; refusing to overwrite it.") from exc
    if not isinstance(plan, dict) or plan.get("schema_version") != 1 or not isinstance(plan.get("segments"), list):
        raise SegmentArtifactError("Render plan schema is invalid.")
    planned_segments = details.pop("planned_segments", None)
    if planned_segments is not None:
        if not isinstance(planned_segments, list):
            raise SegmentArtifactError("Render plan segments must be a list.")
        indices = [
            item.get("index") if isinstance(item, dict) else None
            for item in planned_segments
        ]
        if indices != list(range(1, len(planned_segments) + 1)):
            raise SegmentArtifactError("Render plan segment indices must be unique and contiguous from one.")
        plan["segments"] = planned_segments
    executions = plan.setdefault("executions", {})
    if not isinstance(executions, dict):
        raise SegmentArtifactError("Render plan execution state is invalid.")
    run = executions.setdefault(quality, {"status": "pending", "segments": {}})
    if not isinstance(run, dict):
        raise SegmentArtifactError("Render plan quality execution is invalid.")
    segment_states = run.setdefault("segments", {})
    if not isinstance(segment_states, dict):
        raise SegmentArtifactError("Render plan segment execution state is invalid.")
    if status == "running" and segment_index is None:
        run["segments"] = {}
        # Rebind after reset: the previous dict reference is now detached.
        segment_states = run["segments"]
        for stale_key in ("assembled_path", "duration_seconds", "error"):
            run.pop(stale_key, None)
    run.update({"status": status, **details})
    if status == "failed":
        failure = str(details.get("error", "render execution failed"))[:2000]
        for segment_state in segment_states.values():
            if isinstance(segment_state, dict) and segment_state.get("status") == "running":
                segment_state["status"] = "failed"
                segment_state["error"] = failure
    if segment_index is not None:
        if isinstance(segment_index, bool) or not isinstance(segment_index, int) or segment_index < 1:
            raise SegmentArtifactError("Render plan segment index must be a positive integer.")
        if not any(isinstance(item, dict) and item.get("index") == segment_index for item in plan["segments"]):
            raise SegmentArtifactError("Render plan does not contain the requested segment.")
        if segment_status not in {"running", "completed", "reused", "failed"}:
            raise SegmentArtifactError("Render plan segment status is invalid.")
        segment_states[str(segment_index)] = {"status": segment_status, **details}

    temporary = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(plan, stream, ensure_ascii=False, sort_keys=True, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    except OSError as exc:
        raise SegmentArtifactError(f"Could not persist render plan: {exc}") from exc
    finally:
        temporary.unlink(missing_ok=True)
    return True


def write_segment_metadata(path: str | Path, metadata: dict[str, Any]) -> None:
    """Persist segment provenance atomically after its media file has passed ffprobe."""
    target = Path(path)
    if target.is_symlink():
        raise SegmentArtifactError("Segment metadata path cannot be a symbolic link.")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
    payload = {"schema_version": SEGMENT_SCHEMA_VERSION, **metadata}
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(payload, stream, ensure_ascii=False, sort_keys=True, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    except OSError as exc:
        raise SegmentArtifactError(f"Could not persist segment metadata: {exc}") from exc
    finally:
        temporary.unlink(missing_ok=True)


def read_segment_metadata(path: str | Path, *, expected_fingerprint: str) -> dict[str, Any]:
    """Read a checkpoint only when its schema and exact render fingerprint match."""
    target = Path(path)
    if target.is_symlink() or not target.is_file():
        raise SegmentArtifactError("Segment metadata is missing or unsafe.")
    try:
        metadata = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SegmentArtifactError("Segment metadata is unreadable.") from exc
    if not isinstance(metadata, dict) or metadata.get("schema_version") != SEGMENT_SCHEMA_VERSION:
        raise SegmentArtifactError("Unsupported segment metadata schema.")
    if metadata.get("fingerprint") != expected_fingerprint:
        raise SegmentArtifactError("Segment metadata fingerprint is stale.")
    return metadata
