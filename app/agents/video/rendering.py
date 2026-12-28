from __future__ import annotations

import json
import shutil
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


def _resolve_ffmpeg_command(command: str) -> str:
    """Use a system FFmpeg or the optional bundled imageio-ffmpeg binary."""
    if Path(command).is_file() or shutil.which(command):
        return command
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return command


def render_remotion_project(
    project_dir: Path,
    output_path: Path,
    *,
    duration_frames: int,
    fps: int,
    width: int,
    height: int,
    segment_seconds: int = 300,
    remotion_command: str = "npx",
    npm_command: str = "npm",
    ffmpeg_command: str = "ffmpeg",
    install_dependencies: bool = True,
    ensure_browser: bool = True,
    timeout_seconds: int = 60 * 60,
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

    destination = _inside(root, Path(output_path) if Path(output_path).is_absolute() else root / output_path)
    if destination == root:
        raise ValueError("output_path must name a file inside the project directory")
    destination.parent.mkdir(parents=True, exist_ok=True)
    total_seconds = duration_frames / fps
    segments = build_render_segments(total_seconds, segment_seconds)
    work_root = root / ".oleg_render_work"
    if work_root.exists():
        shutil.rmtree(work_root)
    work_root.mkdir(parents=True)
    segment_paths: list[Path] = []

    # Generated projects are portable: install their declared dependencies on first render.
    # npm writes a lockfile beside package.json so subsequent builds are reproducible.
    remotion_bins = root / "node_modules" / ".bin"
    remotion_installed = any(
        (remotion_bins / name).is_file()
        for name in ("remotion", "remotion.cmd")
    )
    if install_dependencies and not remotion_installed:
        _run(
            [npm_command, "install", "--no-audit", "--no-fund"],
            cwd=root,
            timeout_seconds=timeout_seconds,
            runner=runner,
        )
    if ensure_browser:
        _run(
            [remotion_command, "--no-install", "remotion", "browser", "ensure"],
            cwd=root,
            timeout_seconds=timeout_seconds,
            runner=runner,
        )

    for segment in segments:
        first_frame = round(segment.start_seconds * fps)
        last_frame = min(duration_frames - 1, round(segment.end_seconds * fps) - 1)
        segment_path = work_root / f"segment_{segment.index:04d}.mp4"
        command = [
            remotion_command,
            "--no-install",
            "remotion",
            "render",
            "index.ts",
            "oleg-video",
            str(segment_path),
            f"--frames={first_frame}-{last_frame}",
            "--codec=h264",
            "--audio-codec=aac",
        ]
        _run(command, cwd=root, timeout_seconds=timeout_seconds, runner=runner)
        if not segment_path.is_file() or segment_path.stat().st_size <= 0:
            raise RenderCommandError(f"Remotion did not create a non-empty segment: {segment_path.name}")
        segment_paths.append(segment_path)

    concat_file = work_root / "segments.txt"
    concat_file.write_text("\n".join(_concat_quote(path) for path in segment_paths) + "\n", encoding="utf-8")
    ffmpeg = [
        _resolve_ffmpeg_command(ffmpeg_command),
        "-hide_banner",
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_file),
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(destination),
    ]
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


def _probe_with_pyav(path: Path) -> VideoProbe:
    """Fallback metadata reader for environments without a standalone ffprobe binary."""
    try:
        import av
    except ImportError as exc:
        raise RenderCommandError(
            "ffprobe is unavailable; install the 'video_render' extra for the local PyAV fallback"
        ) from exc
    try:
        with av.open(str(path)) as container:
            video_stream = next(stream for stream in container.streams if stream.type == "video")
            duration = (
                float(container.duration) / float(av.time_base)
                if container.duration is not None
                else 0.0
            )
            if duration <= 0:
                durations = [
                    float(stream.duration * stream.time_base)
                    for stream in container.streams
                    if stream.duration is not None and stream.time_base is not None
                ]
                duration = max(durations, default=0.0)
            if duration <= 0:
                raise ValueError("video duration is unavailable")
            return VideoProbe(
                duration_seconds=duration,
                width=int(video_stream.codec_context.width),
                height=int(video_stream.codec_context.height),
                video_codec=str(video_stream.codec_context.name or ""),
                audio_streams=sum(stream.type == "audio" for stream in container.streams),
            )
    except Exception as exc:
        raise RenderCommandError(f"PyAV could not inspect rendered video: {exc}") from exc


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
    if ffprobe_command == "ffprobe" and shutil.which(ffprobe_command) is None:
        return _probe_with_pyav(path)
    command = [
        ffprobe_command,
        "-v",
        "error",
        "-show_entries",
        "format=duration:stream=codec_type,codec_name,width,height",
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
    except (KeyError, StopIteration, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise RenderCommandError("ffprobe returned incomplete or invalid video metadata") from exc
    if duration <= 0 or width <= 0 or height <= 0:
        raise RenderCommandError("ffprobe reported invalid duration or dimensions")
    audio_count = sum(stream.get("codec_type") == "audio" for stream in streams)
    return VideoProbe(duration, width, height, codec, audio_count)
