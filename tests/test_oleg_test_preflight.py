from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_windows_test_preflight_is_read_only_and_reports_hardware():
    script = (ROOT / "scripts" / "windows" / "Get-Oleg-TestPreflight.ps1").read_text(
        encoding="utf-8"
    )

    assert "Get-CimInstance Win32_OperatingSystem" in script
    assert "Get-CimInstance Win32_ComputerSystem" in script
    assert "Get-CimInstance Win32_Processor" in script
    assert "Win32_VideoController" in script
    assert "supported_windows_build" in script
    assert "install_volume_4_gib" in script
    assert "temp_volume_2_gib" in script
    assert "READY_FOR_CONTROLLED_TEST" in script
    assert "PREFLIGHT_BLOCKED" in script
    assert "Read-only preflight" in script
    assert "Start-Process" not in script
    assert "Stop-Process" not in script
    assert "Remove-Item" not in script
    assert "Set-Content" not in script


def test_windows_ci_executes_preflight_and_backup_runtime_acceptance():
    workflow = (ROOT / ".github" / "workflows" / "windows-ci.yml").read_text(
        encoding="utf-8"
    )
    harness = (ROOT / "tests" / "windows" / "Test-OlegTestUtilities.ps1").read_text(
        encoding="utf-8"
    )

    assert "Runtime-test Windows test preflight and verified backup helper" in workflow
    assert "pwsh -File tests/windows/Test-OlegTestUtilities.ps1" in workflow
    assert "READY_FOR_CONTROLLED_TEST" in (ROOT / "scripts" / "windows" / "Get-Oleg-TestPreflight.ps1").read_text(encoding="utf-8")
    assert "BACKUP_VERIFIED" in (ROOT / "scripts" / "windows" / "Prepare-Oleg-TestBackup.ps1").read_text(encoding="utf-8")
    assert ".hidden-test-file" in harness
    assert "Original source profile was unexpectedly modified" in harness
    assert "backup-manifest.json" in (ROOT / "scripts" / "windows" / "Prepare-Oleg-TestBackup.ps1").read_text(encoding="utf-8")
