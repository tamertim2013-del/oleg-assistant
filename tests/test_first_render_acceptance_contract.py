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

    assert "video-python" in build and "Scripts\\python.exe" in build
    assert '"models") "piper"' in build
    assert 'self.data_dir / "tools" / "video-python" / "Scripts" / "python.exe"' in engine
    assert 'models = self.data_dir / "models"' in engine
    assert 'piper = models / "piper" / "ru_RU-dmitri-medium.onnx"' in engine
    assert 'data_dir / "models" / "piper" / "ru_RU-dmitri-medium.onnx"' in smoke
    assert 'voice_python = runtime.video_python' in smoke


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
    assert "scripts/video_agent_sound_smoke.py" in workflow
    command = workflow.split("Run Video Agent contract tests", 1)[1]
    assert 'tests/test_first_render_acceptance_contract.py' in command
    windows_job = workflow.split("real-windows-render:", 1)[1]
    assert 'scripts/setup_video_runtime.ps1' in windows_job
    assert 'scripts/provision_piper_dmitri_model.ps1' in windows_job
    assert 'scripts/video_agent_first_render_smoke.py' in windows_job
    assert 'artifacts/first-render-remotion' in windows_job


def test_piper_model_provisioning_is_pinned_and_transactional():
    provisioner = read_repo_file("scripts/provision_piper_dmitri_model.ps1")
    assert 'a31bce3ed50c05399b2a830efd1c607df03cf4b5' in provisioner
    assert 'f073356ebc4bd0f80c5af58df2953a5988bd5bdab1eb38635ce960b071fbefcb' in provisioner
    assert 'Get-FileHash -LiteralPath $stagedModel -Algorithm SHA256' in provisioner
    assert 'Move-Item -LiteralPath $stagedModel -Destination $modelPath' in provisioner
    assert "existing Piper model pair is incomplete or fails pinned integrity checks" in provisioner
    assert "Piper model destination appeared during provisioning" in provisioner
    assert 'ConvertFrom-Json' in provisioner


def test_first_render_uses_the_encoder_shipped_by_the_lgpl_windows_bundle():
    application = read_repo_file("app/agents/video/application.py")
    rendering = read_repo_file("app/agents/video/rendering.py")
    provisioner = read_repo_file("scripts/provision_video_bundle.ps1")
    assert 'video_encoder="h264_mf"' in application
    assert 'video_encoder == "h264_mf"' in rendering
    assert '"h264_mf"' in rendering
    assert 'h264_mf' in provisioner


def test_windows_deployment_checks_all_powershell_provisioners_and_uses_setup_python():
    workflow = read_repo_file(".github/workflows/video-agent-render-smoke.yml")
    provisioner = read_repo_file("scripts/setup_video_runtime.ps1")
    windows_job = workflow.split("real-windows-render:", 1)[1]
    assert "Validate PowerShell provisioning scripts" in windows_job
    assert '"./scripts/provision_piper_dmitri_model.ps1"' in windows_job
    assert "-PythonExecutable (Get-Command python).Source" in windows_job
    assert "[string]$PythonExecutable" in provisioner
    assert "Configured Python executable does not exist" in provisioner


def test_first_render_smoke_persists_diagnostics_for_runtime_preflight_failures():
    smoke = read_repo_file("scripts/video_agent_first_render_smoke.py")
    report_init = smoke.index('"stage": "bootstrap"')
    runtime_resolution = smoke.index('report["stage"] = "runtime_resolution"')
    runtime_validation = smoke.index('_require_file(path, label)')
    guarded_try = smoke.index("    try:", smoke.index("def main() -> int:"))
    report_persist = smoke.index("        persist_report()", runtime_validation)
    assert report_init < guarded_try < runtime_resolution < runtime_validation < report_persist
    assert 'report["status"] = "failed"' in smoke
    assert 'report["error"] = f"{type(exc).__name__}: {exc}"' in smoke
    assert 'first-render-remotion-report.json' in smoke
    assert "unable to persist First Render acceptance report" in smoke
    assert "json.dumps(report, ensure_ascii=True" in smoke


def test_piper_model_config_requires_a_valid_audio_sample_rate():
    provisioner = read_repo_file("scripts/provision_piper_dmitri_model.ps1")
    assert "$existingConfig.audio.sample_rate" in provisioner
    assert "$config.audio.sample_rate" in provisioner
    assert "$existingSampleRate -ge 8000 -and $existingSampleRate -le 192000" in provisioner
    assert "$sampleRate -lt 8000 -or $sampleRate -gt 192000" in provisioner
    assert "supported audio.sample_rate" in provisioner



def test_procedural_sound_smoke_uses_a_valid_three_option_narration_plan():
    smoke = read_repo_file("scripts/video_agent_sound_smoke.py")
    assert '"narration": "A brief narration window for soundtrack ducking verification."' in smoke
    assert '_option("sound-smoke-c"' in smoke
    workflow = read_repo_file(".github/workflows/video-agent-render-smoke.yml")
    assert "scripts/video_agent_sound_smoke.py" in workflow
    assert "if: always()" in workflow
