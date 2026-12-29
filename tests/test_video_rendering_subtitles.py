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
