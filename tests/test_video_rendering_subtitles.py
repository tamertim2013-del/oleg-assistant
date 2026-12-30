from pathlib import Path
from subprocess import CompletedProcess

from app.agents.video.rendering import render_remotion_project


def _project(tmp_path: Path, *, subtitles: bool) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    for name in ("index.ts", "Video.tsx", "Root.tsx", "package.json"):
        (root / name).write_text("// test", encoding="utf-8")
    if subtitles:
        (root / "subtitles.srt").write_text(
            "1\n00:00:00,000 --> 00:00:02,000\nHello\n", encoding="utf-8"
        )
    return root


def test_render_embeds_srt_as_selectable_mov_text_stream(tmp_path: Path):
    root = _project(tmp_path, subtitles=True)
    commands = []

    def runner(command, **kwargs):
        commands.append(command)
        output = Path(command[5]) if command[0] == "npx" else Path(command[-1])
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"rendered")
        return CompletedProcess(command, 0, "", "")

    result = render_remotion_project(
        root, Path("output/final.mp4"), duration_frames=60, fps=30,
        width=1920, height=1080, runner=runner,
    )

    final = commands[-1]
    assert result.output_path.is_file()
    assert str(root / "subtitles.srt") in final
    assert final[final.index("-c:s") + 1] == "mov_text"
    assert final[final.index("-map") + 1] == "0:v:0"
    assert "0:a?" in final
    assert "1:0" in final


def test_render_without_srt_keeps_video_audio_mux_path(tmp_path: Path):
    root = _project(tmp_path, subtitles=False)
    commands = []

    def runner(command, **kwargs):
        commands.append(command)
        output = Path(command[5]) if command[0] == "npx" else Path(command[-1])
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"rendered")
        return CompletedProcess(command, 0, "", "")

    render_remotion_project(
        root, Path("output/final.mp4"), duration_frames=60, fps=30,
        width=1920, height=1080, runner=runner,
    )

    final = commands[-1]
    assert "-c:s" not in final
    assert str(root / "subtitles.srt") not in final


def test_ffprobe_video_metadata_counts_embedded_subtitle_stream(tmp_path: Path):
    from app.agents.video.rendering import probe_video_file

    video = tmp_path / "result.mp4"
    video.write_bytes(b"fake-mp4")

    def runner(command, **kwargs):
        return CompletedProcess(
            command, 0,
            '{"format":{"duration":"2.0","format_name":"mov,mp4,m4a,3gp,3g2,mj2"},"streams":['
            '{"codec_type":"video","codec_name":"h264","width":1920,"height":1080,"avg_frame_rate":"30/1"},'
            '{"codec_type":"audio","codec_name":"aac"},'
            '{"codec_type":"subtitle","codec_name":"mov_text"}]}',
            "",
        )

    result = probe_video_file(video, runner=runner)
    assert result.audio_streams == 1
    assert result.subtitle_streams == 1


def test_render_supports_bundled_node_and_npx_cli_prefix(tmp_path: Path):
    root = _project(tmp_path, subtitles=False)
    commands = []
    prefix = ["C:/Oleg/tools/node26/node.exe", "C:/Oleg/tools/node26/node_modules/npm/bin/npx-cli.js"]

    def runner(command, **kwargs):
        commands.append(command)
        output = Path(command[6]) if command[:2] == prefix else Path(command[-1])
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"rendered")
        return CompletedProcess(command, 0, "", "")

    render_remotion_project(
        root, Path("output/final.mp4"), duration_frames=60, fps=30,
        width=1920, height=1080, remotion_command=prefix, runner=runner,
    )

    assert commands[0][:2] == prefix
    assert commands[0][2:4] == ["remotion", "render"]
