from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def read_repo_file(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_powershell_acceptance_invokes_the_new_first_render_smoke():
    build = read_repo_file("Build-Oleg.ps1")
    assert 'scripts\\video_agent_first_render_smoke.py' in build
    assert '--output-dir $firstRenderOutputRoot --data-dir' in build
    assert '$firstRenderExit = $LASTEXITCODE' in build
    assert 'if ($firstRenderExit -ne 0)' in build
    assert 'first-render-remotion-report.json' in build
    assert '$firstRenderReport.status -ne "verified"' in build


def test_acceptance_runtime_paths_match_video_engine_data_layout():
    build = read_repo_file("Build-Oleg.ps1")
    engine = read_repo_file("app/skills/video_agent/engine.py")
    smoke = read_repo_file("scripts/video_agent_first_render_smoke.py")

    assert 'OlegAssistant\\tools\\video-python\\Scripts\\python.exe' in build
    assert 'OlegAssistant\\models\\piper' in build
    assert 'self.data_dir / "tools" / "video-python" / "Scripts" / "python.exe"' in engine
    assert 'self.data_dir / "models" / "piper" / "ru_RU-dmitri-medium.onnx"' in engine
    assert 'data_dir / "models" / "piper" / "ru_RU-dmitri-medium.onnx"' in smoke
    assert 'runtime.video_python' in smoke


def test_live_smoke_fails_closed_on_media_and_manifest_acceptance():
    smoke = read_repo_file("scripts/video_agent_first_render_smoke.py")
    for required_gate in (
        'probe.width, probe.height) != (1920, 1080)',
        'abs(probe.frame_rate - 30.0) > 0.01',
        'probe.video_codec.lower() != "h264"',
        'probe.audio_streams < 1',
        'probe.subtitle_streams < 1',
        'voice_manifest.get("synchronization_status") != "measured_within_tolerance"',
        'independent_sha256 != verification.get("sha256")',
        'return 0 if report["status"] == "verified" else 1',
    ):
        assert required_gate in smoke


def test_ci_compiles_live_smoke_and_runs_acceptance_contract_test():
    workflow = read_repo_file(".github/workflows/video-agent-render-smoke.yml")
    assert 'python -m py_compile scripts/video_agent_first_render_smoke.py' in workflow
    assert 'tests/test_first_render_acceptance_contract.py' in workflow
    assert 'tests/test_first_render_acceptance_contract.py' in workflow.split("Run Video Agent contract tests", 1)[1]
