from pathlib import Path
import re


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "provision_video_bundle.ps1"


def test_video_runtime_provisioner_uses_native_exit_code_contracts() -> None:
    script = SCRIPT.read_text(encoding="utf-8")

    assert "$PSNativeCommandUseErrorActionPreference = $false" in script
    assert "$exitCode = $LASTEXITCODE" in script
    assert script.count(".ExitCode -ne 0") >= 8
    assert "Node.js version probe failed" in script
    assert "FFmpeg license probe failed" in script
    assert "FFmpeg build configuration probe failed" in script
    assert "FFmpeg encoder probe failed" in script


def test_video_runtime_provisioner_commits_all_runtime_components_transactionally() -> None:
    script = SCRIPT.read_text(encoding="utf-8")

    assert "$installedDestinations = [System.Collections.Generic.List[object]]::new()" in script
    assert script.count("-TransactionId $transactionId") == 3
    assert "for ($i = $installedDestinations.Count - 1; $i -ge 0; $i--)" in script
    assert "Move-Item -LiteralPath $entry.Backup -Destination $entry.Destination" in script
    assert "Retain previous runtimes until all three components and the manifest have passed verification." in script


def test_runtime_manifest_is_staged_and_part_of_the_same_rollback_transaction() -> None:
    script = SCRIPT.read_text(encoding="utf-8")

    assert "$manifestStage = Join-Path $tempRoot" in script
    assert "Runtime manifest staging failed" in script
    assert "$installedDestinations.Add([pscustomobject]@{" in script
    assert "Destination = $manifestPath" in script
    assert "Backup = if ($hadManifest) { $manifestBackup } else { \"\" }" in script


def test_runtime_backup_names_are_transaction_scoped_and_never_overwritten() -> None:
    script = SCRIPT.read_text(encoding="utf-8")

    assert '$backup = "$Destination.backup-$TransactionId"' in script
    assert "Runtime transaction backup path already exists" in script
    assert '$manifestBackup = "$manifestPath.backup-$transactionId"' in script
    assert "Runtime manifest backup already exists" in script


def test_no_provisioner_installation_happens_before_staging_and_smoke_checks() -> None:
    script = SCRIPT.read_text(encoding="utf-8")

    install_start = script.index("$installedDestinations = [System.Collections.Generic.List[object]]::new()")
    node_stage = script.index("Staged Node.js runtime is missing node.exe")
    ffmpeg_stage = script.index("FFmpeg build does not expose the required h264_mf encoder.")
    canvas_stage = script.index("Canvas native module smoke test failed:")
    assert install_start > node_stage
    assert install_start > ffmpeg_stage
    assert install_start > canvas_stage


def test_video_voice_runtime_is_staged_verified_and_only_then_installed() -> None:
    setup = SCRIPT.parent / "setup_video_runtime.ps1"
    script = setup.read_text(encoding="utf-8")

    assert "video-python.stage-" in script
    assert "Video Agent voice runtime verification failed" in script
    assert "Move-Item -LiteralPath $stageVenv -Destination $venv" in script
    assert script.index("Video Agent voice runtime verification failed") < script.index("Move-Item -LiteralPath $stageVenv -Destination $venv")
    assert "finally {" in script
    assert "Remove-Item -LiteralPath $stageVenv -Recurse -Force" in script
    assert "return" in script
    assert "exit 0" not in script
