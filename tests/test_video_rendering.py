from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from app.agents.video.rendering import (
    RenderCommandError,
    probe_video_file,
    render_remotion_project,
    validate_srt_file,
)


def make_project(root: Path) -> Path:
    root.mkdir()
    for name in ("index.ts", "Video.tsx", "Root.tsx", "package.json"):
        (root / name).write_text("// fixture", encoding="utf-8")
    return root


def test_render_pipeline_renders_chunks_and_muxes_final_file(tmp_path: Path):
    root = make_project(tmp_path / "project")
    calls = []

    def runner(command, **kwargs):
        calls.append(command)
        if command[0] == "npx":
            Path(command[5]).write_bytes(b"segment")
        elif command[0] == "ffmpeg":
            Path(command[-1]).write_bytes(b"final-mp4")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    result = render_remotion_project(
        root, Path("final.mp4"), duration_frames=601 * 30, fps=30,
        width=1920, height=1080, segment_seconds=300,
        chromium_flags={
            "disable-background-networking": True,
            "host-resolver-rules": "MAP * ~NOTFOUND, EXCLUDE localhost",
        },
        runner=runner,
    )
    chromium_arg = next(arg for arg in calls[0] if arg.startswith("--chromium-flags="))
    assert json.loads(chromium_arg.split("=", 1)[1]) == {
        "disable-background-networking": True,
        "host-resolver-rules": "MAP * ~NOTFOUND, EXCLUDE localhost",
    }
    assert result.output_path == root / "final.mp4"
    assert len(result.segment_paths) == 3
    assert result.output_path.read_bytes() == b"final-mp4"
    assert sum(command[0] == "npx" for command in calls) == 3
    assert calls[-1][0] == "ffmpeg"


def test_render_pipeline_rejects_missing_remotion_project(tmp_path: Path):
    with pytest.raises(FileNotFoundError, match="index.ts"):
        render_remotion_project(
            tmp_path, Path("out.mp4"), duration_frames=150, fps=30,
            width=1920, height=1080,
        )


def test_render_pipeline_rejects_output_path_escape(tmp_path: Path):
    root = make_project(tmp_path / "project")
    with pytest.raises(ValueError, match="escapes"):
        render_remotion_project(
            root, tmp_path / "outside.mp4", duration_frames=150, fps=30,
            width=1920, height=1080,
        )


def test_render_pipeline_rejects_nonzero_command(tmp_path: Path):
    root = make_project(tmp_path / "project")

    def runner(command, **kwargs):
        return subprocess.CompletedProcess(command, 2, stdout="", stderr="render error")

    with pytest.raises(RenderCommandError, match="render error"):
        render_remotion_project(
            root, Path("out.mp4"), duration_frames=150, fps=30,
            width=1920, height=1080, runner=runner,
        )


def test_probe_video_parses_stream_metadata(tmp_path: Path):
    video = tmp_path / "video.mp4"
    video.write_bytes(b"placeholder")

    def runner(command, **kwargs):
        payload = '{"format":{"duration":"12.5","format_name":"mov,mp4,m4a,3gp,3g2,mj2"},"streams":['
        payload += '{"codec_type":"video","codec_name":"h264","width":1920,"height":1080,"avg_frame_rate":"30/1"},'
        payload += '{"codec_type":"audio","codec_name":"aac"}]}'
        return subprocess.CompletedProcess(command, 0, stdout=payload, stderr="")

    probe = probe_video_file(video, runner=runner)
    assert (probe.duration_seconds, probe.width, probe.height) == (12.5, 1920, 1080)
    assert probe.video_codec == "h264"
    assert probe.audio_streams == 1
    assert probe.frame_rate == 30.0
    assert "mp4" in probe.format_name.split(",")


def test_probe_video_rejects_undefined_frame_rate(tmp_path: Path):
    video = tmp_path / "video.mp4"
    video.write_bytes(b"placeholder")

    def runner(command, **kwargs):
        payload = '{"format":{"duration":"12.5","format_name":"mov,mp4,m4a,3gp,3g2,mj2"},"streams":['
        payload += '{"codec_type":"video","codec_name":"h264","width":1920,"height":1080,"avg_frame_rate":"0/0","r_frame_rate":"0/0"}]}'
        return subprocess.CompletedProcess(command, 0, stdout=payload, stderr="")

    with pytest.raises(RenderCommandError, match="incomplete or invalid"):
        probe_video_file(video, runner=runner)



def test_validate_srt_accepts_scene_aligned_cues_and_utf8_bom(tmp_path: Path):
    subtitles = tmp_path / "subtitles.srt"
    subtitles.write_text(
        "\ufeff1\n00:00:00,000 --> 00:00:02,000\nПервая сцена.\n\n"
        "2\n00:00:02,000 --> 00:00:05,000\nВторая сцена.\n",
        encoding="utf-8",
    )
    assert validate_srt_file(subtitles, duration_seconds=5.0) == 2


@pytest.mark.parametrize(
    "content, message",
    [
        ("1\n00:00:00,000 --> 00:00:99,000\nТекст\n", "invalid SRT timestamp"),
        ("1\n00:00:02,000 --> 00:00:01,000\nТекст\n", "non-positive duration"),
        ("1\n00:00:00,000 --> 00:00:03,000\nПервый\n\n"
         "2\n00:00:02,500 --> 00:00:04,000\nВторой\n", "overlaps"),
        ("1\n00:00:00,000 --> 00:00:06,000\nЗа пределами\n", "exceeds the video duration"),
        ("1\n00:00:00,000 --> 00:00:01,000\n   \n", "empty text"),
        ("2\n00:00:00,000 --> 00:00:01,000\nНеверный индекс\n", "invalid index"),
    ],
)
def test_validate_srt_rejects_invalid_cue_timeline(tmp_path: Path, content: str, message: str):
    subtitles = tmp_path / "subtitles.srt"
    subtitles.write_text(content, encoding="utf-8")
    with pytest.raises(RenderCommandError, match=message):
        validate_srt_file(subtitles, duration_seconds=5.0)


def test_render_rejects_invalid_subtitles_before_starting_renderer(tmp_path: Path):
    root = make_project(tmp_path / "project")
    (root / "subtitles.srt").write_text(
        "1\n00:00:00,000 --> 00:00:12,000\nToo long\n", encoding="utf-8"
    )
    calls = []

    def runner(command, **kwargs):
        calls.append(command)
        raise AssertionError("render commands must not start for invalid subtitles")

    with pytest.raises(RenderCommandError, match="exceeds the video duration"):
        render_remotion_project(
            root, Path("final.mp4"), duration_frames=300, fps=30,
            width=1920, height=1080, runner=runner,
        )
    assert calls == []


def test_validate_srt_rejects_symlink_and_oversized_file(tmp_path: Path):
    target = tmp_path / "target.srt"
    target.write_text("1\n00:00:00,000 --> 00:00:01,000\nText\n", encoding="utf-8")
    link = tmp_path / "link.srt"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("Symlink creation is unavailable on this platform")
    with pytest.raises(RenderCommandError, match="symbolic link"):
        validate_srt_file(link, duration_seconds=5.0)

    oversized = tmp_path / "oversized.srt"
    oversized.write_bytes(b" " * (10 * 1024 * 1024 + 1))
    with pytest.raises(RenderCommandError, match="10 MiB"):
        validate_srt_file(oversized, duration_seconds=5.0)


def test_render_pipeline_supports_the_pinned_windows_lgpl_h264_encoder(tmp_path: Path):
    root = make_project(tmp_path / "project")
    calls = []

    def runner(command, **kwargs):
        calls.append(command)
        if command[0] == "npx":
            Path(command[5]).write_bytes(b"segment")
        elif command[0] == "ffmpeg":
            Path(command[-1]).write_bytes(b"final-mp4")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    render_remotion_project(
        root, Path("final.mp4"), duration_frames=240, fps=30,
        width=1920, height=1080, video_encoder="h264_mf", runner=runner,
    )
    final_command = calls[-1]
    assert final_command[final_command.index("-c:v") + 1] == "h264_mf"
    assert final_command[final_command.index("-rate_control") + 1] == "quality"
    assert final_command[final_command.index("-quality") + 1] == "85"
    assert final_command[final_command.index("-pix_fmt") + 1] == "nv12"
    assert "libx264" not in final_command


def test_render_pipeline_rejects_unsupported_video_encoder(tmp_path: Path):
    root = make_project(tmp_path / "project")
    with pytest.raises(ValueError, match="video_encoder"):
        render_remotion_project(
            root, Path("out.mp4"), duration_frames=150, fps=30,
            width=1920, height=1080, video_encoder="unknown",
        )
