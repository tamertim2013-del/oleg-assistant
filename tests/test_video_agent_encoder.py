from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from app.skills.video_agent.engine import VideoEngine


def make_runtime(tmp_path: Path, *, patched: bool) -> VideoEngine:
    root = tmp_path / "install"
    film = root / "third_party" / "explainer-video" / "skills" / "make" / "scripts" / "film"
    film.mkdir(parents=True)
    source = (
        'const encoder = process.env.FFMPEG_VIDEO_ENCODER || "libx264";\n'
        'const pixelFormat = encoder === "h264_mf" ? "nv12" : "yuv420p";\n'
        'const filterArgs = ["-vf", "scale=out_color_matrix=bt709:out_range=tv,format=" + pixelFormat];\n'
        'const qualityPreset = process.env.OLEG_VIDEO_QUALITY_PRESET || "high";\n'
        'const qualityLevels = { draft: { mf: "60" }, high: { mf: "85" } };\n'
        'const quality = qualityLevels[qualityPreset] || qualityLevels.high;\n'
        'const codecArgs = encoder === "h264_mf" ? ["-c:v", "h264_mf", "-quality", quality.mf] : [];\n'
        'const args = [...filterArgs, ...codecArgs];\n'
        'const segmentFrom = fromFlag ? Number(fromFlag.slice(7)) : 0;\n'
        'const segmentTo = toFlag ? Number(toFlag.slice(5)) : film.duration;\n'
        'const firstFrame = Math.round(segmentFrom * film.fps), endFrame = Math.round(segmentTo * film.fps);\n'
        'const segmentOutput = outFile(dir, "render_segments", segmentId + ".mp4");\n'
        'const asks = Array.from({ length: n }, (_, i) => ({ t: (firstFrame + i) / film.fps }));\n'
    ) if patched else 'const args = ["-c:v", "libx264"];\n'
    (film / "film.mjs").write_text(source, encoding="utf-8")
    (film / "score.mjs").write_text(
        "phrases: score.captions === false ? [] : phrases(words, score.captions || {}),\n" if patched else "phrases: phrases(words, score.captions || {}),\n",
        encoding="utf-8",
    )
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
    assert status["checks"]["caption_disable_patch"] is False
    assert status["ready_for_silent_video"] is False


def test_video_runtime_accepts_only_the_encoder_adapter_contract(tmp_path: Path, monkeypatch):
    engine = make_runtime(tmp_path, patched=True)

    def fake_run(args, **kwargs):
        executable = Path(args[0]).name.lower()
        if executable == "node.exe":
            output = "canvas-ok" if "-e" in args else "v26.1.0"
        elif executable == "ffmpeg.exe" and "-encoders" in args:
            output = " V..... h264_mf Media Foundation H.264 Encoder\n V..... mpeg4 MPEG-4 part 2"
        else:
            output = "runtime version 1.0"
        return SimpleNamespace(returncode=0, stdout=output, stderr="")

    monkeypatch.setattr("app.skills.video_agent.engine.subprocess.run", fake_run)
    status = engine.status()
    assert status["checks"]["ffmpeg_encoder_patch"] is True
    assert status["checks"]["caption_disable_patch"] is True
    assert status["ready_for_silent_video"] is True
    assert status["checks"]["node_runtime"] is True
    assert status["checks"]["ffmpeg_runtime"] is True
    assert status["checks"]["ffprobe_runtime"] is True
    assert status["checks"]["canvas_runtime"] is True
    assert status["video_encoder"] == "h264_mf"
    assert engine._video_encoder() == "h264_mf"


def test_video_runtime_does_not_claim_encoder_when_ffmpeg_probe_fails(tmp_path: Path, monkeypatch):
    engine = make_runtime(tmp_path, patched=True)

    def failed_run(args, **kwargs):
        return SimpleNamespace(returncode=1, stdout="", stderr="ffmpeg failed")

    monkeypatch.setattr("app.skills.video_agent.engine.subprocess.run", failed_run)
    status = engine.status()
    assert status["video_encoder"] == "unavailable"
    assert status["checks"]["ffmpeg_runtime"] is False
    assert status["checks"]["video_encoder_available"] is False
    assert status["ready_for_silent_video"] is False


def test_video_encoder_probe_can_recover_after_runtime_is_repaired(tmp_path: Path, monkeypatch):
    engine = make_runtime(tmp_path, patched=True)
    state = {"ready": False}

    def changing_run(args, **kwargs):
        executable = Path(args[0]).name.lower()
        if executable == "ffmpeg.exe" and "-encoders" in args:
            if state["ready"]:
                return SimpleNamespace(returncode=0, stdout=" V..... h264_mf Media Foundation H.264 Encoder", stderr="")
            return SimpleNamespace(returncode=1, stdout="", stderr="temporary runtime failure")
        if executable == "node.exe":
            return SimpleNamespace(returncode=0, stdout="canvas-ok" if "-e" in args else "v26.1.0", stderr="")
        return SimpleNamespace(returncode=0, stdout="runtime version 1.0", stderr="")

    monkeypatch.setattr("app.skills.video_agent.engine.subprocess.run", changing_run)
    assert engine._video_encoder() == "unavailable"
    state["ready"] = True
    assert engine._video_encoder() == "h264_mf"


def test_video_runtime_reports_canvas_module_load_failure(tmp_path: Path, monkeypatch):
    engine = make_runtime(tmp_path, patched=True)

    def no_canvas(args, **kwargs):
        executable = Path(args[0]).name.lower()
        if executable == "node.exe" and "-e" in args:
            return SimpleNamespace(returncode=1, stdout="", stderr="Cannot find module @napi-rs/canvas")
        if executable == "ffmpeg.exe" and "-encoders" in args:
            return SimpleNamespace(returncode=0, stdout=" V..... h264_mf Media Foundation H.264 Encoder", stderr="")
        return SimpleNamespace(returncode=0, stdout="runtime version 1.0", stderr="")

    monkeypatch.setattr("app.skills.video_agent.engine.subprocess.run", no_canvas)
    status = engine.status()
    assert status["checks"]["canvas_runtime"] is False
    assert status["runtime_diagnostics"]["canvas"] == "Cannot find module @napi-rs/canvas"
    assert status["ready_for_silent_video"] is False



def test_repo_provisioning_contains_the_verified_encoder_patch():
    repo_root = Path(__file__).resolve().parents[1]
    script = (repo_root / "scripts" / "provision_video_bundle.ps1").read_text(encoding="utf-8")
    assert 'if ($Target -eq "Repo") {' in script
    expected_score_path = r'third_party\explainer-video\skills\make\scripts\film\score.mjs'
    assert script.count(f'$scoreScript = Join-Path $repoRoot "{expected_score_path}"') == 2
    assert 'const codecArgs = encoder === "h264_mf"' in script
    assert 'const pixelFormat = encoder === "h264_mf" ? "nv12" : "yuv420p";' in script
    assert 'const filterArgs = ["-vf", "scale=out_color_matrix=bt709:out_range=tv,format=" + pixelFormat];' in script
    assert 'const qualityPreset = process.env.OLEG_VIDEO_QUALITY_PRESET || "high";' in script
    assert 'const qualityPreset = process.env.OLEG_VIDEO_QUALITY_PRESET || "high";' in script
    assert 'const qualityLevels = {' in script
    assert 'const segmentFrom = fromFlag ? Number(fromFlag.slice(7)) : 0;' in script
    assert 't: (firstFrame + i) / film.fps' in script
    assert 'outFile(dir, "render_segments", segmentId + ".mp4")' in script
    assert 'draft: { mf: "60", x264: "28", nvenc: "30", mpeg4: "8" }' in script
    assert 'maximum: { mf: "95", x264: "14", nvenc: "16", mpeg4: "1" }' in script
    assert "Upgraded the existing encoder patch with quality-preset controls." in script
    assert "$newEncoderArgs = '...codecArgs'" in script
    assert "$newFilterArgs = '...filterArgs'" in script
    assert "Unexpected explainer-video segment renderer source. Refusing to provision a bundle without verified segment support." in script
    assert "Runtime transaction backup path already exists; refusing to overwrite it" in script
    assert "$installedDestinations = [System.Collections.Generic.List[object]]::new()" in script
    assert "for ($i = $installedDestinations.Count - 1; $i -ge 0; $i--)" in script
    assert "Final Canvas runtime verification failed (" in script
    assert "Retain previous runtimes until all three components and the manifest have passed verification." in script


def test_appdata_provisioning_verifies_without_mutating_packaged_source():
    repo_root = Path(__file__).resolve().parents[1]
    script = (repo_root / "scripts" / "provision_video_bundle.ps1").read_text(encoding="utf-8")
    appdata_guard = script.index("else {\n    # AppData provisioning must never mutate")
    appdata_section = script[appdata_guard:script.index("# Node.js:", appdata_guard)]
    assert "requiredPatchMarkers" in appdata_section
    assert "caption-disable patch" in appdata_section
    assert 'const segmentFrom = fromFlag ? Number(fromFlag.slice(7)) : 0;' in appdata_section
    assert "WriteAllText" not in appdata_section
    assert "Packaged LGPL encoder compatibility patch verified; installed source was not modified." in appdata_section


def test_render_smoke_runs_the_integrated_final_quality_gate():
    repo_root = Path(__file__).resolve().parents[1]
    smoke = (repo_root / "scripts" / "video_agent_render_smoke.py").read_text(encoding="utf-8")
    assert 'engine.render_project(project_id, quality="final", generate_voice=False)' in smoke
    assert 'result.get("quality_check_passed")' in smoke
    assert 'result.get("video_codec")' in smoke
    assert 'report_path.write_text' in smoke
