from __future__ import annotations

from pathlib import Path

from app.skills.video_agent.engine import VideoEngine


def make_runtime(tmp_path: Path, *, patched: bool) -> VideoEngine:
    root = tmp_path / "install"
    film = root / "third_party" / "explainer-video" / "skills" / "make" / "scripts" / "film"
    film.mkdir(parents=True)
    source = (
        'const encoder = process.env.FFMPEG_VIDEO_ENCODER || "libx264";\n'
        'const pixelFormat = encoder === "h264_mf" ? "nv12" : "yuv420p";\n'
        'const filterArgs = ["-vf", "scale=out_color_matrix=bt709:out_range=tv,format=" + pixelFormat];\n'
        'const codecArgs = encoder === "h264_mf" ? ["-c:v", "h264_mf"] : [];\n'
        'const args = [...filterArgs, ...codecArgs];\n'
    ) if patched else 'const args = ["-c:v", "libx264"];\n'
    (film / "film.mjs").write_text(source, encoding="utf-8")
    for name in ("mix.mjs", "check.mjs"):
        (film / name).write_text("// fixture\n", encoding="utf-8")

    tools = root / "tools"
    (tools / "node26").mkdir(parents=True)
    (tools / "node26" / "node.exe").write_bytes(b"fixture")
    ffmpeg_bin = tools / "ffmpeg" / "bin"
    ffmpeg_bin.mkdir(parents=True)
    (ffmpeg_bin / "ffmpeg.exe").write_bytes(b"fixture")
    (ffmpeg_bin / "ffprobe.exe").write_bytes(b"fixture")
    canvas = tools / "video-node-cache" / "canvas" / "node_modules" / "@napi-rs" / "canvas"
    canvas.mkdir(parents=True)

    return VideoEngine(
        workspace_dir=tmp_path / "workspace",
        data_dir=tmp_path / "data",
        project_root=root,
        runtime_root=root,
    )


def test_video_runtime_rejects_unpatched_upstream_encoder(tmp_path: Path):
    engine = make_runtime(tmp_path, patched=False)
    status = engine.status()
    assert status["checks"]["ffmpeg_encoder_patch"] is False
    assert status["ready_for_silent_video"] is False


def test_video_runtime_accepts_only_the_encoder_adapter_contract(tmp_path: Path):
    engine = make_runtime(tmp_path, patched=True)
    status = engine.status()
    assert status["checks"]["ffmpeg_encoder_patch"] is True
    assert status["ready_for_silent_video"] is True
