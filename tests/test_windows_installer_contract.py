from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]


def test_windows_installer_version_matches_project_metadata():
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    installer = (ROOT / "Oleg_Setup.iss").read_text(encoding="utf-8")
    project_version = re.search(r'^version\s*=\s*"([^"]+)"', project, re.MULTILINE)
    installer_version = re.search(r'^#define MyAppVersion "([^"]+)"', installer, re.MULTILINE)

    assert project_version is not None
    assert installer_version is not None
    assert installer_version.group(1) == project_version.group(1)


def test_windows_installer_uses_complete_frozen_payload_and_per_user_defaults():
    installer = (ROOT / "Oleg_Setup.iss").read_text(encoding="utf-8")

    assert 'DefaultDirName={localappdata}\\Programs\\Oleg Assistant' in installer
    assert "PrivilegesRequired=lowest" in installer
    assert "ArchitecturesAllowed=x64os" in installer
    assert "MinVersion=10.0.19045" in installer
    assert 'Source: "dist\\Олег\\*"; DestDir: "{tmp}\\OlegStage"' in installer
    assert 'Transactional-Install.ps1' in installer
    assert 'Setup-HealthCheck.ps1' in installer
    assert 'Source: "scripts\\windows\\Setup-HealthCheck.ps1"; DestDir: "{tmp}"; Flags: ignoreversion; AfterInstall: RunTransactionalInstall' in installer
    run_section = installer.split("[Run]", 1)[1].split("[Code]", 1)[0]
    assert 'Filename: "{app}\\{#MyAppExeName}"' in run_section
    assert "RunTransactionalInstall" not in run_section
    assert "procedure RunTransactionalInstall();" in installer
    assert "ewWaitUntilTerminated" in installer
    assert "CurStepChanged(CurStep: TSetupStep)" not in installer
    assert "recursesubdirs createallsubdirs" in installer
    files_section = installer.split("[Files]", 1)[1].split("[UninstallDelete]", 1)[0]
    assert "includehidden" not in files_section.lower()
    assert 'Type: filesandordirs; Name: "{app}"' in installer
    assert "CloseApplications=yes" in installer


def test_installer_build_script_checks_inputs_and_emits_sha256():
    script = (ROOT / "scripts" / "windows" / "Build-Oleg.Installer.ps1").read_text(
        encoding="utf-8"
    )

    for required in ("pyproject.toml", "Oleg_Setup.iss", "ISCC.exe"):
        assert required in script
    assert "Get-FileHash" in script
    assert "SHA256" in script
    assert "version mismatch" in script.lower()
    assert "Get-ChildItem -LiteralPath $payloadRoot -Force -Recurse" in script
    assert "[IO.FileAttributes]::Hidden" in script
    assert "normalizedHiddenCount" in script
    assert "preserve every path" in script


def test_windows_ci_verifies_installer_and_archive_hash_sidecars_before_upload():
    workflow = (ROOT / ".github" / "workflows" / "windows-ci.yml").read_text(
        encoding="utf-8"
    )

    assert 'Installer SHA256 sidecar is missing' in workflow
    assert 'Installer SHA256 sidecar mismatch' in workflow
    assert 'Installer exit code: $($install.ExitCode)' in workflow
    assert 'Silent setup acceptance failed.' in workflow
    assert 'Transactional failure report: ' in workflow
    assert 'Health diagnostic $($report.Name):' in workflow
    assert 'Archive SHA256 sidecar mismatch' in workflow
    assert 'Get-FileHash -LiteralPath $archive' in workflow
    assert "-split '\\s+'" in workflow
    assert "-split '\\\\s+'" not in workflow


def test_windows_ci_runs_transactional_installer_rollback_and_recovery_acceptance():
    workflow = (ROOT / ".github" / "workflows" / "windows-ci.yml").read_text(encoding="utf-8")
    assert "Acceptance-test transactional rollback and recovery" in workflow
    assert "Acceptance-test transactional rollback and recovery\n        shell: powershell" in workflow
    assert 'Join-Path $PWD "tests/windows/Test-TransactionalInstall.ps1"' in workflow
    assert "PASS: failed health-check restores previous binaries" in (
        ROOT / "tests" / "windows" / "Test-TransactionalInstall.ps1"
    ).read_text(encoding="utf-8")


def test_windows_ci_runs_cross_version_installer_upgrade_acceptance():
    workflow = (ROOT / ".github" / "workflows" / "windows-ci.yml").read_text(encoding="utf-8")
    assert "Acceptance-test cross-version upgrade" in workflow
    assert "legacy install" in workflow
    assert "Cross-version upgrade" in workflow
    assert "Cross-version upgrade removed user data" in workflow
    assert "Cross-version test requires a positive .devN version" in workflow

    assert 'Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6/ISCC.exe"' in workflow
    assert "Oleg-Legacy-Fixture" in workflow
    assert 'Join-Path (Get-Location) (".oleg-legacy-$previous.iss")' in workflow
    assert "Get-FileHash $expectedApp -Algorithm SHA256" in workflow
    assert "returned 0 but expected executable is missing" in workflow
    assert "oleg-cross-version-" in workflow
    assert "requested installation directory" in workflow


def test_transactional_acceptance_runs_in_parallel_with_windows_candidate_build():
    workflow = (ROOT / ".github" / "workflows" / "windows-ci.yml").read_text(encoding="utf-8")
    transactional_job = workflow.split("  test-transactional-installer:", 1)[1].split(
        "  build-windows-feature-candidate:", 1
    )[0]
    candidate_job = workflow.split("  build-windows-feature-candidate:", 1)[1]

    assert "runs-on: windows-latest" in transactional_job
    assert "shell: powershell" in transactional_job
    assert "Test-TransactionalInstall.ps1" in transactional_job
    assert "test-transactional-installer" not in candidate_job.split("    steps:", 1)[0]



def test_windows_ci_builds_and_uploads_setup_executable():
    workflow = (ROOT / ".github" / "workflows" / "windows-ci.yml").read_text(
        encoding="utf-8"
    )

    assert "Install Inno Setup compiler" in workflow
    assert "Build Windows setup.exe and SHA256" in workflow
    assert "Build-Oleg.Installer.ps1" in workflow
    assert "dist/installer/Oleg-Setup-*-x64.exe" in workflow
    assert "dist/installer/Oleg-Setup-*-x64.exe.sha256" in workflow


def test_transactional_setup_returns_nonzero_when_payload_transaction_fails():
    installer = (ROOT / "Oleg_Setup.iss").read_text(encoding="utf-8")
    assert "TransactionalInstallExitCode := 4;" in installer
    assert "TransactionalInstallExitCode := 0;" in installer
    assert "function GetCustomSetupExitCode(): Integer;" in installer
    assert "Result := TransactionalInstallExitCode;" in installer
    assert "function IsTransactionalInstallSuccessful(): Boolean;" in installer
    assert "Check: IsTransactionalInstallSuccessful" in installer


def test_cross_version_acceptance_reports_transactional_failure_details():
    workflow = (ROOT / ".github" / "workflows" / "windows-ci.yml").read_text(encoding="utf-8")
    assert "update-last-failure.log" in workflow
    assert "Transactional report:" in workflow
    assert "Transactional failure report was not created." in workflow


def test_installer_preflight_checks_windows_architecture_build_ram_and_disk():
    installer = (ROOT / "Oleg_Setup.iss").read_text(encoding="utf-8")

    assert "MinWindowsBuild = 19045" in installer
    assert "GetWindowsVersionEx(Version);" in installer
    assert "if not GetWindowsVersionEx(Version)" not in installer
    assert "Version.Build < MinWindowsBuild" in installer
    assert "GlobalMemoryStatusEx" in installer
    assert "MinPhysicalMemoryBytes = 4 * 1024 * 1024 * 1024" in installer
    assert "PrepareToInstall(var NeedsRestart: Boolean)" in installer
    assert "GetSpaceOnDisk(ExtractFileDrive(ExpandConstant('{app}')) + '\\', True, FreeMB, TotalMB)" in installer
    assert "MinFreeDiskMegabytes = 4 * 1024" in installer
    assert "if not IsWin64 then" in installer


def test_installer_preflight_checks_temporary_volume_before_installation():
    installer = (ROOT / "Oleg_Setup.iss").read_text(encoding="utf-8")

    assert "MinTempDiskMegabytes = 2 * 1024" in installer
    assert "GetSpaceOnDisk(ExpandConstant('{tmp}'), True, TempFreeMB, TempTotalMB)" in installer
    assert "if TempFreeMB < MinTempDiskMegabytes then" in installer
    assert "temporary drive" in installer


def test_transactional_setup_stages_verifies_and_rolls_back_payload():
    script = (ROOT / "scripts" / "windows" / "Transactional-Install.ps1").read_text(
        encoding="utf-8"
    )

    for required in (
        "Get-TreeManifest",
        "Get-FileSha256",
        "SHA-256 mismatch",
        "candidate_verified",
        "previous_version_backed_up",
        "new_version_activated",
        "committed",
        "rolled_back",
        "Move-Item -LiteralPath $backup -Destination $install",
        "rollback_failed",
    ):
        assert required in script
    assert "same volume as InstallDir for atomic directory renames" in script
    assert "User data and application binaries must be in separate directory trees" in script
    assert "unins\\d*" in script
    assert "WaitForExit($HealthCheckTimeoutSeconds * 1000)" in script
    assert "System.Diagnostics.ProcessStartInfo" in script
    assert "StandardOutput.ReadToEndAsync()" in script
    assert "StandardError.ReadToEndAsync()" in script
    assert "$healthExitCode = [int]$healthProcess.ExitCode" in script
    assert "Post-install health check timed out" in script
    assert "previous_version_manifest_sha256" in script
    assert "Get-ChildItem -LiteralPath $Root -File -Recurse -Force" in script
    assert "Get-ChildItem -LiteralPath $stage -Force | Copy-Item" in script
    assert "Get-FileHash" not in script
    assert "function Get-FileSha256" in script
    assert "function Test-PathWithin" in script
    assert "cannot be inside or equal to InstallDir" in script
    assert "BackupRoot and StageDir must not overlap" in script
    assert script.index("Test-PathWithin $data $install") < script.index("New-Item -ItemType Directory -Path $installParent")


def test_transactional_installer_persists_health_check_diagnostics_for_inno_setup():
    helper = (ROOT / "scripts" / "windows" / "Transactional-Install.ps1").read_text(encoding="utf-8")
    installer = (ROOT / "Oleg_Setup.iss").read_text(encoding="utf-8")

    assert "update-last-failure.log" in helper
    assert "update-health-" in helper
    assert "diagnostic output truncated" in helper
    assert "[string](Get-Content -LiteralPath $diagnosticPath -Raw" in helper
    assert "[string]::IsNullOrEmpty($diagnosticContent)" in helper
    assert "Diagnostics are best-effort and must never prevent restoration" in helper
    assert "LoadStringFromFile(DiagnosticPath, DiagnosticText)" in installer
    assert "Transactional installer failure report saved at:" in installer
    assert "DiagnosticText: AnsiString" in installer
    assert "DiagnosticPath := DataRoot + '\\update-last-failure.log';" in installer


def test_transactional_setup_recovers_interrupted_updates_from_journal():
    script = (ROOT / "scripts" / "windows" / "Transactional-Install.ps1").read_text(
        encoding="utf-8"
    )

    assert 'update-transaction.json' in script
    assert "recovered_after_interruption" in script
    assert "previous_version_existed" in script
    assert "current installation does not match the recorded previous-version manifest" in script
    assert "Update journal backup path is outside the configured backup root" in script
    assert "Update journal candidate path is outside the installation parent" in script


def test_setup_health_check_requires_executable_to_survive_startup_window():
    script = (ROOT / "scripts" / "windows" / "Setup-HealthCheck.ps1").read_text(
        encoding="utf-8"
    )

    assert '$olegExecutableName = [string]::Concat([char]0x041E, [char]0x043B, [char]0x0435, [char]0x0433, ".exe")' in script
    assert "Start-Process" in script
    assert "Start-Sleep -Seconds $StartupWindowSeconds" in script
    assert "$process.HasExited" in script
    assert "taskkill.exe" in script
    assert "exit $exitCode" in script
    assert "finally {" in script
    assert "$env:USERPROFILE = $healthProfile" in script
    assert "$env:LOCALAPPDATA = $healthLocal" in script
    assert "$env:APPDATA = $healthRoaming" in script
    assert "isolated profile" in script
    assert "taskkill.exe" in script
    assert 'Remove-Item -LiteralPath $healthRoot -Recurse -Force' in script


def test_transactional_installer_persists_preflight_failures_before_transaction_mutation():
    helper = (ROOT / "scripts" / "windows" / "Transactional-Install.ps1").read_text(encoding="utf-8")
    assert "$data = $null" in helper
    assert "try {\n$stage = Get-NormalizedPath $StageDir" in helper
    assert 'Join-Path $reportRoot "update-last-failure.log"' in helper
    assert "ScriptStackTrace:" in helper
    assert "Oleg-Transactional-Install-Failure-" in helper


def test_installer_powershell_scripts_are_ascii_safe_for_inno_setup_extraction():
    for relative in (
        "scripts/windows/Transactional-Install.ps1",
        "scripts/windows/Setup-HealthCheck.ps1",
        "tests/windows/Test-TransactionalInstall.ps1",
    ):
        source = (ROOT / relative).read_text(encoding="utf-8")
        assert all(ord(character) < 128 for character in source), relative
    helper = (ROOT / "scripts" / "windows" / "Transactional-Install.ps1").read_text(encoding="utf-8")
    assert '$olegExecutableName = [string]::Concat([char]0x041E, [char]0x043B, [char]0x0435, [char]0x0433, ".exe")' in helper
