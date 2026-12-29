[CmdletBinding()]
param(
    [ValidateSet("Prepare", "Build", "Update", "FullBuild", "Verify")]
    [string]$Action = "FullBuild",
    [switch]$SkipTests,
    [switch]$KeepBuildWork
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$script:ExitCode = 0
$script:LogPath = $null
$script:BuildRoot = $null
$script:PythonPath = $null

function Write-Step {
    param([string]$Message)
    Write-Host ""
    Write-Host ("==> " + $Message) -ForegroundColor Cyan
}
function Assert-NativeSuccess {
    param([string]$Operation)
    if ($LASTEXITCODE -ne 0) { throw ("{0} failed with exit code {1}." -f $Operation, $LASTEXITCODE) }
}
function Get-CommandPath {
    param([string]$Name)
    $command = Get-Command $Name -ErrorAction SilentlyContinue
    if ($null -eq $command) { return $null }
    return $command.Source
}
function Get-RepoRoot {
    $candidate = (Get-Location).Path
    if (Test-Path -LiteralPath (Join-Path $candidate ".git")) { return (Resolve-Path -LiteralPath $candidate).Path }
    if ($PSScriptRoot -and (Test-Path -LiteralPath (Join-Path $PSScriptRoot ".git"))) { return (Resolve-Path -LiteralPath $PSScriptRoot).Path }
    throw "Run this script from the root of a Git checkout of tamertim2013-del/oleg-assistant."
}
function Invoke-GitUpdate {
    param([string]$Root)
    $git = Get-CommandPath "git.exe"
    if (-not $git) { $git = Get-CommandPath "git" }
    if (-not $git) { throw "Git is required for -Action Update." }
    Push-Location $Root
    try {
        $inside = & $git rev-parse --is-inside-work-tree 2>&1
        Assert-NativeSuccess "Git repository check"
        if ([string]$inside -ne "true") { throw "The current folder is not a Git worktree." }
        $branch = (& $git branch --show-current 2>&1 | Out-String).Trim()
        Assert-NativeSuccess "Git current branch check"
        if ([string]::IsNullOrWhiteSpace($branch)) { throw "Detached HEAD detected. Switch to an intended branch before updating." }
        $status = & $git status --porcelain
        Assert-NativeSuccess "Git worktree status"
        if (@($status).Count -gt 0) { throw "The worktree has local changes. Update stopped without modifying them; commit or stash changes first." }
        $upstream = (& $git rev-parse --abbrev-ref --symbolic-full-name "@{u}" 2>&1 | Out-String).Trim()
        if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($upstream)) { throw "The current branch has no upstream. Configure its tracking branch before -Action Update." }
        $backupName = "backup/pre-oleg-update-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
        & $git branch $backupName HEAD
        Assert-NativeSuccess "Local pre-update backup branch creation"
        & $git fetch --prune
        Assert-NativeSuccess "Git fetch"
        & $git pull --ff-only
        Assert-NativeSuccess "Fast-forward-only source update"
        Write-Host ("Source updated on branch {0}; local backup: {1}" -f $branch, $backupName) -ForegroundColor Green
    }
    finally { Pop-Location }
}
function Get-Python312 {
    $launcher = Get-CommandPath "py.exe"
    if ($launcher) {
        & $launcher -3.12 -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version"
        Assert-NativeSuccess "Python 3.12 launcher check"
        return (& $launcher -3.12 -c "import sys; print(sys.executable)").Trim()
    }
    $python = Get-CommandPath "python.exe"
    if (-not $python) { $python = Get-CommandPath "python" }
    if (-not $python) { throw "Python 3.12 x64 is required. Install it with the Python Launcher." }
    & $python -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version"
    Assert-NativeSuccess "Python 3.12 version check"
    return $python
}
function Initialize-BuildEnvironment {
    param([string]$Root)
    $venv = Join-Path $Root ".build-venv"
    $python = Join-Path $venv "Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $python)) {
        Write-Step "Creating isolated build environment"
        $basePython = Get-Python312
        & $basePython -m venv $venv
        Assert-NativeSuccess "Build virtual environment creation"
    }
    if (-not (Test-Path -LiteralPath $python)) { throw "Build virtual environment was not created: $python" }
    & $python -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version"
    Assert-NativeSuccess "Build environment Python version check"
    Write-Step "Installing repository-declared build and feature dependencies"
    & $python -m pip install --disable-pip-version-check --upgrade pip
    Assert-NativeSuccess "pip upgrade"
    & $python -m pip install --disable-pip-version-check -e ".[build,voice,automation,dev]"
    Assert-NativeSuccess "Project build, voice and automation dependency installation"
    $script:PythonPath = $python
}
function Invoke-ProjectTests {
    param([string]$Root)
    if ($SkipTests) { Write-Host "Tests skipped by explicit -SkipTests switch." -ForegroundColor Yellow; return }
    if (-not (Test-Path -LiteralPath (Join-Path $Root "tests"))) { Write-Host "No tests directory found; test step skipped." -ForegroundColor Yellow; return }
    Write-Step "Running automated test suite"
    & $script:PythonPath -m pytest -q
    Assert-NativeSuccess "pytest"
}
function Invoke-FullBuild {
    param([string]$Root)
    foreach ($required in @("oleg.spec", "video_agent_worker.spec", "requirements-video.txt")) {
        if (-not (Test-Path -LiteralPath (Join-Path $Root $required))) { throw ("Required build input is missing: {0}" -f $required) }
    }
    $stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
    $dataRoot = Join-Path $env:LOCALAPPDATA "OlegAssistant"
    $script:BuildRoot = Join-Path (Join-Path $dataRoot "builds") $stamp
    $workRoot = Join-Path (Join-Path $dataRoot "build-work") $stamp
    $distRoot = Join-Path $script:BuildRoot "dist"
    New-Item -ItemType Directory -Force -Path $distRoot, $workRoot | Out-Null

    Write-Step "Building Oleg Core from oleg.spec"
    $coreWork = Join-Path $workRoot "core"
    & $script:PythonPath -m PyInstaller --noconfirm --clean --distpath $distRoot --workpath $coreWork (Join-Path $Root "oleg.spec")
    Assert-NativeSuccess "Oleg Core PyInstaller build"

    Write-Step "Building isolated Video Agent worker from video_agent_worker.spec"
    $workerWork = Join-Path $workRoot "video-agent-worker"
    & $script:PythonPath -m PyInstaller --noconfirm --clean --distpath $distRoot --workpath $workerWork (Join-Path $Root "video_agent_worker.spec")
    Assert-NativeSuccess "Video Agent worker PyInstaller build"

    $coreExe = Join-Path $distRoot "Олег\Олег.exe"
    $workerExe = Join-Path $distRoot "video-agent-worker\video-agent-worker.exe"
    if (-not (Test-Path -LiteralPath $coreExe)) { throw "Core executable was not produced: $coreExe" }
    if (-not (Test-Path -LiteralPath $workerExe)) { throw "Video Agent worker executable was not produced: $workerExe" }

    $files = @($coreExe, $workerExe) | ForEach-Object {
        $item = Get-Item -LiteralPath $_
        $hash = Get-FileHash -LiteralPath $_ -Algorithm SHA256
        [ordered]@{ path = $item.FullName.Substring($distRoot.Length).TrimStart([char[]]@([char]92, [char]47)); size_bytes = $item.Length; sha256 = $hash.Hash.ToLowerInvariant() }
    }
    $manifest = [ordered]@{
        product = "Oleg"
        build_id = $stamp
        created_utc = (Get-Date).ToUniversalTime().ToString("o")
        source_branch = (& git -C $Root branch --show-current 2>$null | Out-String).Trim()
        source_commit = (& git -C $Root rev-parse HEAD 2>$null | Out-String).Trim()
        python_version = (& $script:PythonPath --version 2>&1 | Out-String).Trim()
        components = @("Oleg Core", "Video Agent Worker")
        executables = @($files)
        runtime_note = "External Node.js/FFmpeg/Canvas and isolated Video Agent voice runtime are not downloaded by this build step. See the bilingual build guide."
    }
    $manifestPath = Join-Path $script:BuildRoot "build-manifest.json"
    $manifest | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $manifestPath -Encoding UTF8
    $hashManifest = Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256
    Write-Host ""
    Write-Host "BUILD CANDIDATE CREATED" -ForegroundColor Green
    Write-Host ("Output: {0}" -f $distRoot)
    Write-Host ("Manifest: {0}" -f $manifestPath)
    Write-Host ("Manifest SHA-256: {0}" -f $hashManifest.Hash.ToLowerInvariant())
    Write-Host "The current installed Oleg application and user data were not replaced."
    Write-Host "This is a build candidate, not a verified Windows release or an installed update."
    if (-not $KeepBuildWork) { Remove-Item -LiteralPath $workRoot -Recurse -Force }
}
function Invoke-VerifyLatest {
    $buildsRoot = Join-Path (Join-Path $env:LOCALAPPDATA "OlegAssistant") "builds"
    if (-not (Test-Path -LiteralPath $buildsRoot)) { throw "No Oleg build candidates found under $buildsRoot" }
    $latest = Get-ChildItem -LiteralPath $buildsRoot -Directory | Sort-Object Name -Descending | Select-Object -First 1
    $manifestPath = Join-Path $latest.FullName "build-manifest.json"
    $distRoot = Join-Path $latest.FullName "dist"
    if (-not (Test-Path -LiteralPath $manifestPath)) { throw "Build manifest is missing: $manifestPath" }
    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    foreach ($entry in $manifest.executables) {
        $path = Join-Path $distRoot $entry.path
        if (-not (Test-Path -LiteralPath $path)) { throw "Build executable is missing: $path" }
        $actual = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actual -ne $entry.sha256) { throw "SHA-256 mismatch: $path" }
    }
    Write-Host ("Verified candidate files and hashes: {0}" -f $latest.FullName) -ForegroundColor Green
    Write-Host "This checks file presence and integrity only; it does not launch the GUI or render a video."
}

try {
    if ($env:OS -ne "Windows_NT") { throw "This script must run on Windows." }
    if (-not [Environment]::Is64BitOperatingSystem) { throw "Oleg Windows build requires 64-bit Windows." }
    if ($PSVersionTable.PSVersion -lt [version]"5.1") { throw "Windows PowerShell 5.1 or PowerShell 7+ is required." }

    $repoRoot = Get-RepoRoot
    $transcriptRoot = Join-Path $env:LOCALAPPDATA "OlegAssistant\logs"
    New-Item -ItemType Directory -Force -Path $transcriptRoot | Out-Null
    $script:LogPath = Join-Path $transcriptRoot ("build-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ") + ".log")
    Start-Transcript -LiteralPath $script:LogPath -Force | Out-Null

    Write-Host "OLEG CUMULATIVE WINDOWS BUILD / UPDATE" -ForegroundColor Cyan
    Write-Host ("Action: {0}" -f $Action)
    Write-Host ("Repository: {0}" -f $repoRoot)
    Write-Host ("Log: {0}" -f $script:LogPath)

    if ($Action -eq "Verify") {
        Invoke-VerifyLatest
    } else {
        if ($Action -eq "Update") {
            Write-Step "Safely updating the current Git branch"
            Invoke-GitUpdate -Root $repoRoot
        }
        Initialize-BuildEnvironment -Root $repoRoot
        if ($Action -eq "Prepare") {
            Write-Host "Build environment is ready. No application files were built or installed." -ForegroundColor Green
        } else {
            Invoke-ProjectTests -Root $repoRoot
            Invoke-FullBuild -Root $repoRoot
        }
    }
    Write-Host ""
    Write-Host "Completed. Review the build manifest and log before any installation step." -ForegroundColor Green
} catch {
    Write-Host ""
    Write-Host ("FAILED: " + $_.Exception.Message) -ForegroundColor Red
    Write-Host "No existing installed Oleg application or user database was intentionally modified." -ForegroundColor Yellow
    $script:ExitCode = 1
} finally {
    if ($script:LogPath) { try { Stop-Transcript | Out-Null } catch {} }
}
if ($script:ExitCode -ne 0) { exit $script:ExitCode }
