from __future__ import annotations

import json
import re
import shutil
from fractions import Fraction
from math import isfinite
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

from app.agents.video.duration_policy import build_render_segments

CommandRunner = Callable[..., subprocess.CompletedProcess[str]]


class RenderCommandError(RuntimeError):
    """A local render command failed or did not produce its declared artifact."""


@dataclass(frozen=True, slots=True)
class RenderResult:
    output_path: Path
    segment_paths: tuple[Path, ...]
    duration_frames: int
    fps: int
    width: int
    height: int
    render_status: str = "rendered"


def _run(
    command: Sequence[str],
    *,
    cwd: Path,
    timeout_seconds: int,
    runner: CommandRunner,
) -> subprocess.CompletedProcess[str]:
    try:
        result = runner(
            list(command),
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RenderCommandError(f"Render command timed out after {timeout_seconds}s: {command[0]}") from exc
    except OSError as exc:
        raise RenderCommandError(f"Could not start render command {command[0]!r}: {exc}") from exc
    if result.returncode != 0:
        details = (result.stderr or result.stdout or "no command output").strip()
        raise RenderCommandError(f"Command failed ({result.returncode}): {details[-4000:]}")
    return result


def _inside(root: Path, candidate: Path) -> Path:
    resolved_root = root.resolve()
    resolved = candidate.resolve()
    try:
        resolved.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError(f"render path escapes project directory: {candidate}") from exc
    return resolved


def _concat_quote(path: Path) -> str:
    # FFmpeg concat demuxer uses single-quoted paths with backslash escaping.
    value = path.resolve().as_posix().replace("\\", "\\\\").replace("'", "\\'")
    return f"file '{value}'"



_SRT_TIMESTAMP = re.compile(r"^(\d{2,}):([0-5]\d):([0-5]\d),(\d{3})$")


def _srt_milliseconds(value: str) -> int:
    match = _SRT_TIMESTAMP.fullmatch(value)
    if match is None:
        raise RenderCommandError(f"invalid SRT timestamp: {value!r}")
    hours, minutes, seconds, milliseconds = (int(part) for part in match.groups())
    return (((hours * 60 + minutes) * 60 + seconds) * 1000) + milliseconds


def validate_srt_file(subtitle_path: Path, *, duration_seconds: float) -> int:
    """Validate generated SRT structure and timeline before spending time rendering.

    Returns the cue count. Rejects malformed, overlapping, empty, oversized,
    symlinked or out-of-range subtitle files before Remotion/FFmpeg are started.
    """
    path = Path(subtitle_path)
    if path.is_symlink():
        raise RenderCommandError("subtitle file cannot be a symbolic link")
    if not path.is_file():
        raise FileNotFoundError(f"subtitle file does not exist: {path}")
    size = path.stat().st_size
    if size <= 0:
        raise RenderCommandError("subtitle file is empty")
    if size > 10 * 1024 * 1024:
        raise RenderCommandError("subtitle file exceeds the 10 MiB safety limit")
    if not isfinite(duration_seconds) or duration_seconds <= 0:
        raise ValueError("subtitle timeline duration must be a finite positive number")
    try:
        content = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise RenderCommandError("subtitle file is not readable UTF-8 text") from exc
    normalized = content.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    if not normalized:
        raise RenderCommandError("subtitle file contains no cues")
    blocks = re.split(r"\n[ \t]*\n", normalized)
    previous_end_ms = -1
    maximum_ms = round((duration_seconds + 0.001) * 1000)
    for expected_index, block in enumerate(blocks, start=1):
        lines = block.split("\n")
        if len(lines) < 3 or lines[0].strip() != str(expected_index):
            raise RenderCommandError(f"subtitle cue {expected_index} has an invalid index or structure")
        timing = lines[1].split(" --> ")
        if len(timing) != 2:
            raise RenderCommandError(f"subtitle cue {expected_index} has an invalid timing line")
        start_ms = _srt_milliseconds(timing[0].strip())
        end_ms = _srt_milliseconds(timing[1].strip())
        if start_ms >= end_ms:
            raise RenderCommandError(f"subtitle cue {expected_index} has a non-positive duration")
        if start_ms < previous_end_ms:
            raise RenderCommandError(f"subtitle cue {expected_index} overlaps the previous cue")
        if end_ms > maximum_ms:
            raise RenderCommandError(f"subtitle cue {expected_index} exceeds the video duration")
        if not "\n".join(lines[2:]).strip():
            raise RenderCommandError(f"subtitle cue {expected_index} has empty text")
        previous_end_ms = end_ms
    return len(blocks)


def render_remotion_project(
    project_dir: Path,
    output_path: Path,
    *,
    duration_frames: int,
    fps: int,
    width: int,
    height: int,
    segment_seconds: int = 300,
    remotion_command: str | Sequence[str] = "npx",
    ffmpeg_command: str = "ffmpeg",
    video_encoder: str = "libx264",
    timeout_seconds: int = 60 * 60,
    chromium_flags: dict[str, str | bool] | None = None,
    runner: CommandRunner = subprocess.run,
) -> RenderResult:
    """Render a generated Remotion project in bounded chunks and join them with FFmpeg.

    The caller must only invoke this after the user has approved the selected
    storyboard and output profile. Commands are argument arrays (never a shell
    string); all generated files stay inside the project directory.
    """
    root = Path(project_dir).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"video project directory does not exist: {root}")
    for required in ("index.ts", "Video.tsx", "Root.tsx", "package.json"):
        if not (root / required).is_file():
            raise FileNotFoundError(f"Remotion project is missing {required}")
    if not isinstance(duration_frames, int) or isinstance(duration_frames, bool) or duration_frames < 1:
        raise ValueError("duration_frames must be a positive integer")
    if not isinstance(fps, int) or isinstance(fps, bool) or fps < 1:
        raise ValueError("fps must be a positive integer")
    if width < 1 or height < 1:
        raise ValueError("video dimensions must be positive")
    if timeout_seconds < 1:
        raise ValueError("timeout_seconds must be positive")
    if video_encoder not in {"libx264", "h264_mf"}:
        raise ValueError("video_encoder must be one of the supported H.264 encoders: libx264, h264_mf")
    if chromium_flags is not None:
        if not isinstance(chromium_flags, dict) or any(
            not isinstance(key, str) or not key or not isinstance(value, (str, bool))
            for key, value in chromium_flags.items()
        ):
            raise ValueError("chromium_flags must map non-empty names to string or boolean values")

    destination = _inside(root, Path(output_path) if Path(output_path).is_absolute() else root / output_path)
    if destination == root:
        raise ValueError("output_path must name a file inside the project directory")
    destination.parent.mkdir(parents=True, exist_ok=True)
    total_seconds = duration_frames / fps
    subtitle_file = root / "subtitles.srt"
    if subtitle_file.exists() or subtitle_file.is_symlink():
        validate_srt_file(subtitle_file, duration_seconds=total_seconds)
    segments = build_render_segments(total_seconds, segment_seconds)
    work_root = root / ".oleg_render_work"
    if work_root.exists():
        shutil.rmtree(work_root)
    work_root.mkdir(parents=True)
    segment_paths: list[Path] = []

    for segment in segments:
        first_frame = round(segment.start_seconds * fps)
        last_frame = min(duration_frames - 1, round(segment.end_seconds * fps) - 1)
        segment_path = work_root / f"segment_{segment.index:04d}.mp4"
        command = [
            *(list(remotion_command) if isinstance(remotion_command, (list, tuple)) else [remotion_command]),
            "remotion",
            "render",
            "index.ts",
            "oleg-video",
            str(segment_path),
            f"--frames={first_frame}-{last_frame}",
            "--codec=h264",
            "--audio-codec=aac",
        ]
        if chromium_flags:
            command.append(
                "--chromium-flags="
                + json.dumps(chromium_flags, ensure_ascii=True, separators=(",", ":"))
            )
        _run(command, cwd=root, timeout_seconds=timeout_seconds, runner=runner)
        if not segment_path.is_file() or segment_path.stat().st_size <= 0:
            raise RenderCommandError(f"Remotion did not create a non-empty segment: {segment_path.name}")
        segment_paths.append(segment_path)

    concat_file = work_root / "segments.txt"
    concat_file.write_text("\n".join(_concat_quote(path) for path in segment_paths) + "\n", encoding="utf-8")
    ffmpeg = [
        ffmpeg_command,
        "-hide_banner",
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_file),
    ]
    if subtitle_file.is_file() and subtitle_file.stat().st_size > 0:
        # MP4 uses the mov_text subtitle codec. Keep video/audio from the
        # concatenated render and add the SRT as a selectable subtitle stream.
        ffmpeg.extend([
            "-i", str(subtitle_file),
            "-map", "0:v:0",
            "-map", "0:a?",
            "-map", "1:0",
            "-c:s", "mov_text",
            "-metadata:s:s:0", "language=rus",
        ])
    if video_encoder == "h264_mf":
        # The pinned Windows LGPL FFmpeg bundle intentionally ships Media Foundation
        # H.264 rather than GPL libx264. Keep pixel format compatible with h264_mf.
        ffmpeg.extend(["-c:v", "h264_mf", "-rate_control", "quality", "-quality", "85", "-pix_fmt", "nv12"])
    else:
        ffmpeg.extend(["-c:v", "libx264", "-preset", "medium", "-crf", "18"])
    ffmpeg.extend([
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(destination),
    ])
    _run(ffmpeg, cwd=root, timeout_seconds=timeout_seconds, runner=runner)
    if not destination.is_file() or destination.stat().st_size <= 0:
        raise RenderCommandError("FFmpeg did not create a non-empty final MP4")
    return RenderResult(
        output_path=destination,
        segment_paths=tuple(segment_paths),
        duration_frames=duration_frames,
        fps=fps,
        width=width,
        height=height,
    )


@dataclass(frozen=True, slots=True)
class VideoProbe:
    duration_seconds: float
    width: int
    height: int
    video_codec: str
    audio_streams: int
    subtitle_streams: int = 0
    frame_rate: float = 0.0
    format_name: str = ""


def probe_video_file(
    video_path: Path,
    *,
    ffprobe_command: str = "ffprobe",
    timeout_seconds: int = 30,
    runner: CommandRunner = subprocess.run,
) -> VideoProbe:
    """Read technical MP4 metadata with ffprobe; fail closed on missing video streams."""
    path = Path(video_path)
    if not path.is_file() or path.stat().st_size <= 0:
        raise FileNotFoundError(f"video output is missing or empty: {path}")
    command = [
        ffprobe_command,
        "-v",
        "error",
        "-show_entries",
        "format=duration,format_name:stream=codec_type,codec_name,width,height,avg_frame_rate,r_frame_rate",
        "-of",
        "json",
        str(path),
    ]
    result = _run(command, cwd=path.parent.resolve(), timeout_seconds=timeout_seconds, runner=runner)
    try:
        data = json.loads(result.stdout)
        streams = data["streams"]
        video_stream = next(stream for stream in streams if stream.get("codec_type") == "video")
        duration = float(data["format"]["duration"])
        width, height = int(video_stream["width"]), int(video_stream["height"])
        codec = str(video_stream["codec_name"])
        rate_text = str(video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate") or "")
        frame_rate = float(Fraction(rate_text)) if rate_text else 0.0
        format_name = str(data["format"]["format_name"])
    except (KeyError, StopIteration, TypeError, ValueError, ZeroDivisionError, json.JSONDecodeError) as exc:
        raise RenderCommandError("ffprobe returned incomplete or invalid video metadata") from exc
    if not isfinite(duration) or not isfinite(frame_rate) or duration <= 0 or width <= 0 or height <= 0 or not format_name:
        raise RenderCommandError("ffprobe reported invalid duration, dimensions or frame rate")
    audio_count = sum(stream.get("codec_type") == "audio" for stream in streams)
    subtitle_count = sum(stream.get("codec_type") == "subtitle" for stream in streams)
    return VideoProbe(duration, width, height, codec, audio_count, subtitle_count, frame_rate, format_name)
