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


def test_windows_ci_builds_and_uploads_setup_executable():
    workflow = (ROOT / ".github" / "workflows" / "windows-ci.yml").read_text(
        encoding="utf-8"
    )

    assert "Install Inno Setup compiler" in workflow
    assert "Build Windows setup.exe and SHA256" in workflow
    assert "Build-Oleg.Installer.ps1" in workflow
    assert "dist/installer/Oleg-Setup-*-x64.exe" in workflow
    assert "dist/installer/Oleg-Setup-*-x64.exe.sha256" in workflow


def test_installer_preflight_checks_windows_architecture_build_ram_and_disk():
    installer = (ROOT / "Oleg_Setup.iss").read_text(encoding="utf-8")

    assert "MinWindowsBuild = 19045" in installer
    assert "GetWindowsVersionEx(Version);" in installer
    assert "if not GetWindowsVersionEx(Version)" not in installer
    assert "Version.Build < MinWindowsBuild" in installer
    assert "GlobalMemoryStatusEx" in installer
    assert "MinPhysicalMemoryBytes = 4 * 1024 * 1024 * 1024" in installer
    assert "PrepareToInstall(var NeedsRestart: Boolean)" in installer
    assert "GetSpaceOnDisk(ExtractFileDrive(ExpandConstant('{app}') + '\\\\'), True, FreeMB, TotalMB)" in installer
    assert "MinFreeDiskMegabytes = 4 * 1024" in installer
    assert "if not IsWin64 then" in installer



def test_installer_preflight_checks_temporary_volume_before_installation():
    installer = (ROOT / "Oleg_Setup.iss").read_text(encoding="utf-8")

    assert "MinTempDiskMegabytes = 2 * 1024" in installer
    assert "GetSpaceOnDisk(ExpandConstant('{tmp}'), True, TempFreeMB, TempTotalMB)" in installer
    assert "if TempFreeMB < MinTempDiskMegabytes then" in installer
    assert "temporary drive" in installer
