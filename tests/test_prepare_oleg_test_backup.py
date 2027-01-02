from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_test_backup_script_is_non_destructive_and_refuses_running_oleg():
    script = (ROOT / "scripts" / "windows" / "Prepare-Oleg-TestBackup.ps1").read_text(
        encoding="utf-8"
    )

    assert 'Get-Process -Name "Олег"' in script
    assert "the script will not terminate the application" in script
    assert "BackupRoot must be outside the Oleg user-data directory" in script
    assert "No files were changed" in script
    assert "Remove-Item" not in script
    assert "Stop-Process" not in script
    assert "taskkill" not in script


def test_test_backup_script_verifies_full_backup_by_sha256_before_reporting_success():
    script = (ROOT / "scripts" / "windows" / "Prepare-Oleg-TestBackup.ps1").read_text(
        encoding="utf-8"
    )

    assert "robocopy.exe" in script
    assert "/E /COPY:DAT /DCOPY:DAT /R:2 /W:2 /XJ" in script
    assert "| Out-Null" in script
    assert "Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256" in script
    assert "$sourceMap = Get-RelativeFileMap $data" in script
    assert "$backupMap = Get-RelativeFileMap $backup" in script
    assert "$missing.Count -or $extra.Count -or $mismatched.Count" in script
    assert 'result = "BACKUP_VERIFIED"' in script
    assert 'verification = "sha256_match"' in script


def test_test_backup_script_checks_destination_capacity_and_keeps_backup_outside_install():
    script = (ROOT / "scripts" / "windows" / "Prepare-Oleg-TestBackup.ps1").read_text(
        encoding="utf-8"
    )

    assert "AvailableFreeSpace" in script
    assert "512MB" in script
    assert "BackupRoot" in script
    assert "Oleg-Test-Backup-" in script
    assert "backup-manifest.json" in script
