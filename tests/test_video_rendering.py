from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from app.agents.video.rendering import (
    RenderCommandError,
    probe_video_file,
    render_remotion_project,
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
        width=1920, height=1080, segment_seconds=300, runner=runner,
    )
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
