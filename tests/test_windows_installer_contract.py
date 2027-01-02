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
    assert 'Source: "dist\\Олег\\*"' in installer
    assert "recursesubdirs createallsubdirs" in installer
    assert "UninstallDelete" not in installer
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
    assert "CompilerTimeoutSeconds = 600" in script
    assert "WaitForExit($CompilerTimeoutSeconds * 1000)" in script
    assert "Inno Setup compilation timed out" in script
    assert "RedirectStandardOutput" in script
    assert "RedirectStandardError" in script


def test_windows_ci_verifies_installer_and_archive_hash_sidecars_before_upload():
    workflow = (ROOT / ".github" / "workflows" / "windows-ci.yml").read_text(
        encoding="utf-8"
    )

    assert 'Installer SHA256 sidecar is missing' in workflow
    assert 'Installer SHA256 sidecar mismatch' in workflow
    assert 'Archive SHA256 sidecar mismatch' in workflow
    assert 'Get-FileHash -LiteralPath $archive' in workflow
    assert "-split '\\s+'" in workflow
    assert "-split '\\\\s+'" not in workflow


def test_windows_ci_exercises_cross_version_upgrade_then_repair_and_uninstall():
    workflow = (ROOT / ".github" / "workflows" / "windows-ci.yml").read_text(
        encoding="utf-8"
    )

    assert "Previous-version installer fixture" in workflow
    assert "Cross-version in-place upgrade" in workflow
    assert "Cross-version upgrade did not install the current packaged executable" in workflow
    assert "Same-version repair/reinstall restored application binaries" in workflow
    assert "Cross-version upgrade removed user data" in workflow
    assert "function Invoke-SetupWithTimeout" in workflow
    assert "WaitForExit(300000)" in workflow
    assert 'Join-Path (Get-Location) ("Oleg_Setup.Legacy-" + $previousVersion + ".iss")' in workflow
    assert "timed out after 300 seconds" in workflow
    assert "oleg-legacy-iscc.stdout.log" in workflow
    assert "WaitForExit(600000)" in workflow
    assert "Previous-version fixture compilation timed out after 600 seconds" in workflow
    assert "oleg-legacy-iscc.stderr.log" in workflow
    assert "-Wait -PassThru" not in workflow
    assert '$unexpected = @($remaining | Where-Object { $_.Name -ne "unins000.exe" })' in workflow
    assert "residual uninstaller cleanup" in workflow
    assert 'Remove-Item -LiteralPath $residualUninstaller -Force' in workflow
    assert "$afterCleanup.Count -gt 0" in workflow


def test_windows_ci_builds_and_uploads_setup_executable():
    workflow = (ROOT / ".github" / "workflows" / "windows-ci.yml").read_text(
        encoding="utf-8"
    )

    assert "Install Inno Setup compiler" in workflow
    assert "Build Windows setup.exe and SHA256" in workflow
    assert "Build-Oleg.Installer.ps1" in workflow
    assert "dist/installer/Oleg-Setup-*-x64.exe" in workflow
    assert "dist/installer/Oleg-Setup-*-x64.exe.sha256" in workflow


def test_windows_candidate_includes_verified_shared_resource_lease_heartbeat():
    coordinator = (
        ROOT / "oleg_core" / "src" / "oleg_core" / "resource_coordination.py"
    ).read_text(encoding="utf-8")
    regression = (
        ROOT / "oleg_core" / "tests" / "test_resource_coordination.py"
    ).read_text(encoding="utf-8")

    assert "max(float(lease_ttl_seconds), 5.0)" in coordinator
    assert "self.lease_ttl_seconds / 4" in coordinator
    assert "await asyncio.sleep(6.5)" in regression
    assert "renewed_expiry > initial_expiry + 1.0" in regression


def test_windows_ci_validates_installer_acceptance_branch_pushes():
    workflow = (ROOT / ".github" / "workflows" / "windows-ci.yml").read_text(encoding="utf-8")
    assert "      - 'test/**'" in workflow
