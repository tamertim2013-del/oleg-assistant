[CmdletBinding()]
param(
    [ValidateSet("Prepare", "Build", "Update", "FullBuild", "Verify")]
    [string]$Action = "FullBuild",
    [switch]$SkipTests,
    [switch]$KeepBuildWork,
    [switch]$SkipVideoRuntimeProvisioning
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$script:ExitCode = 0
$script:LogPath = $null
$script:BuildRoot = $null
$script:PythonPath = $null
$script:RuntimeProvisioningStatus = "not-run"
$script:DeskDiveProvisioningStatus = "not-run"
$script:UIAXProvisioningStatus = "not-run"
$script:SourceRoot = $null
$script:SourceBranch = $null
$script:SourceCommit = $null
$script:WorkspacePath = $null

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

function Get-BuildRegistry {
    param([string]$Root)
    $registryPath = Join-Path $Root "build-modules.json"
    if (-not (Test-Path -LiteralPath $registryPath)) { throw "Build module registry is missing: $registryPath" }
    try { $registry = Get-Content -LiteralPath $registryPath -Raw | ConvertFrom-Json }
    catch { throw "Build module registry is not valid JSON: $($_.Exception.Message)" }
    if ($registry.schema_version -ne 1) { throw "Unsupported build registry schema_version: $($registry.schema_version)" }
    if ($registry.python_version -ne "3.12") { throw "This Windows build currently requires registry Python version 3.12." }
    $extras = @($registry.python_extras)
    if ($extras.Count -eq 0) { throw "Build registry must declare at least one Python extra." }
    foreach ($extra in $extras) {
        if ([string]$extra -notmatch '^[A-Za-z0-9_-]+$') { throw "Invalid Python extra name in build registry: $extra" }
    }
    $modules = @($registry.modules | Where-Object { $_.enabled -eq $true })
    if ($modules.Count -eq 0) { throw "Build registry contains no enabled modules." }
    $seen = @{}
    $seenExecutables = @{}
    foreach ($module in $modules) {
        if ([string]$module.id -notmatch '^[a-z0-9][a-z0-9-]*$') { throw "Invalid build module id: $($module.id)" }
        if ($seen.ContainsKey([string]$module.id)) { throw "Duplicate build module id: $($module.id)" }
        $seen[[string]$module.id] = $true
        if ([string]::IsNullOrWhiteSpace([string]$module.display_name)) { throw "Build module $($module.id) must declare a display_name." }
        if ($module.kind -ne "pyinstaller_spec") { throw "Unsupported build module kind '$($module.kind)' for $($module.id)." }
        $executableKey = ([string]$module.expected_executable).Replace("/", "\").ToLowerInvariant()
        if ($seenExecutables.ContainsKey($executableKey)) { throw "Duplicate expected executable path in build registry: $($module.expected_executable)" }
        $seenExecutables[$executableKey] = $true
        if ($null -ne $module.build_order) {
            $parsedOrder = 0
            if (-not [int]::TryParse([string]$module.build_order, [ref]$parsedOrder) -or $parsedOrder -lt 0) { throw "build_order must be a non-negative integer for module $($module.id)." }
        }
        if (-not [string]::IsNullOrWhiteSpace([string]$module.bundle_into_core)) {
            $bundlePath = [string]$module.bundle_into_core
            if ([IO.Path]::IsPathRooted($bundlePath) -or $bundlePath -match '(^|[\\/])\.\.([\\/]|$)') {
                throw "Unsafe bundle_into_core path for module $($module.id): $bundlePath"
            }
        }
        foreach ($relative in @([string]$module.spec, [string]$module.expected_executable)) {
            if ([string]::IsNullOrWhiteSpace($relative) -or [IO.Path]::IsPathRooted($relative) -or $relative -match '(^|[\\/])\.\.([\\/]|$)') {
                throw "Unsafe or empty relative path in build registry for module $($module.id): $relative"
            }
        }
        if (-not (Test-Path -LiteralPath (Join-Path $Root $module.spec) -PathType Leaf)) {
            throw "Build spec for module $($module.id) is missing: $($module.spec)"
        }
    }
    return $registry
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
        $status = @(& $git status --porcelain)
        Assert-NativeSuccess "Git worktree status"
        if ($status.Count -gt 0) {
            $allowedSubmodulePatch = $false
            if ($status.Count -eq 1 -and ([string]$status[0]).TrimEnd() -eq " m third_party/explainer-video") {
                $submoduleRoot = Join-Path $Root "third_party\explainer-video"
                $submoduleStatus = @(& $git -C $submoduleRoot status --porcelain)
                Assert-NativeSuccess "Video Agent submodule worktree status"
                $expected = @(
                    " M skills/make/scripts/film/film.mjs",
                    " M skills/make/scripts/render.mjs"
                ) | Sort-Object
                $actual = @($submoduleStatus | ForEach-Object { ([string]$_).TrimEnd() } | Sort-Object)
                $allowedSubmodulePatch = (($actual -join "|") -eq ($expected -join "|"))
            }
            if (-not $allowedSubmodulePatch) {
                throw "The worktree has local changes outside the known Video Agent encoder patch. Update stopped without modifying them."
            }
            Write-Host "Allowing only the known, pinned Video Agent encoder patch in the submodule; all other local changes are rejected." -ForegroundColor Yellow
        }
        $upstream = (& $git rev-parse --abbrev-ref --symbolic-full-name "@{u}" 2>&1 | Out-String).Trim()
        if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($upstream)) { throw "The current branch has no upstream. Configure its tracking branch before -Action Update." }
        $backupName = "backup/pre-oleg-update-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
        & $git branch $backupName HEAD
        Assert-NativeSuccess "Local pre-update backup branch creation"
        & $git fetch --prune 2>&1 | Out-Host
        Assert-NativeSuccess "Git fetch"
        & $git pull --ff-only 2>&1 | Out-Host
        Assert-NativeSuccess "Fast-forward-only source update"
        Write-Host ("Source updated on branch {0}; local backup: {1}" -f $branch, $backupName) -ForegroundColor Green
    }
    finally { Pop-Location }
}
function New-BuildWorkspace {
    param([string]$SourceRoot)

    $git = Get-CommandPath "git.exe"
    if (-not $git) { $git = Get-CommandPath "git" }
    if (-not $git) { throw "Git is required to create an isolated build workspace." }

    Push-Location $SourceRoot
    try {
        $branch = (& $git branch --show-current 2>&1 | Out-String).Trim()
        Assert-NativeSuccess "Source branch detection"
        if ([string]::IsNullOrWhiteSpace($branch)) {
            throw "Detached source checkout detected. Build from a named source branch."
        }

        $commit = (& $git rev-parse HEAD 2>&1 | Out-String).Trim()
        Assert-NativeSuccess "Source commit detection"
        if ($commit -notmatch '^[0-9a-fA-F]{40}
    $launcher = Get-CommandPath "py.exe"
    if ($launcher) {
        & $launcher -3.12 -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version; assert sys.maxsize > 2**32, '64-bit Python is required'" 2>&1 | Out-Host
        Assert-NativeSuccess "Python 3.12 launcher check"
        return (& $launcher -3.12 -c "import sys; print(sys.executable)").Trim()
    }
    $python = Get-CommandPath "python.exe"
    if (-not $python) { $python = Get-CommandPath "python" }
    if (-not $python) { throw "Python 3.12 x64 is required. Install it with the Python Launcher." }
    & $python -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version; assert sys.maxsize > 2**32, '64-bit Python is required'" 2>&1 | Out-Host
    Assert-NativeSuccess "Python 3.12 version check"
    return $python
}
function Initialize-BuildEnvironment {
    param([string]$Root)
    $registry = Get-BuildRegistry -Root $Root
    $commit = $script:SourceCommit
    if ([string]::IsNullOrWhiteSpace([string]$commit)) {
        $commit = (& git -C $Root rev-parse HEAD 2>$null | Out-String).Trim()
        if ($LASTEXITCODE -ne 0 -or $commit -notmatch '^[0-9a-fA-F]{40}
    if (-not (Test-Path -LiteralPath $python)) {
        Write-Step "Creating isolated build environment"
        $basePython = Get-Python312
        & $basePython -m venv $venv
        Assert-NativeSuccess "Build virtual environment creation"
    }
    if (-not (Test-Path -LiteralPath $python)) { throw "Build virtual environment was not created: $python" }
    & $python -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version; assert sys.maxsize > 2**32, '64-bit Python is required'" 2>&1 | Out-Host
    Assert-NativeSuccess "Build environment Python version check"
    Write-Step "Installing repository-declared build and feature dependencies"
    & $python -m pip install --disable-pip-version-check --upgrade pip 2>&1 | Out-Host
    Assert-NativeSuccess "pip upgrade"
    $extras = (@($registry.python_extras) -join ",")
    $extraSpec = ".[" + $extras + "]"
    Push-Location $Root
    try {
        & $python -m pip install --disable-pip-version-check $extraSpec 2>&1 | Out-Host
        Assert-NativeSuccess ("Project dependency installation for extras: {0}" -f $extras)
        $coreProject = Join-Path $Root "oleg_core"
        if (Test-Path -LiteralPath (Join-Path $coreProject "pyproject.toml") -PathType Leaf) {
            $coreSpec = $coreProject + "[dev]"
            & $python -m pip install --disable-pip-version-check $coreSpec 2>&1 | Out-Host
            Assert-NativeSuccess "Oleg Core dependency installation"
        }
    }
    finally { Pop-Location }
    $script:PythonPath = $python
}
function Invoke-ProjectTests {
    param([string]$Root)
    if ($SkipTests) { Write-Host "Tests skipped by explicit -SkipTests switch." -ForegroundColor Yellow; return }
    if (-not (Test-Path -LiteralPath (Join-Path $Root "tests"))) { Write-Host "No tests directory found; test step skipped." -ForegroundColor Yellow; return }
    Write-Step "Running automated test suite"
    & $script:PythonPath -m pytest -q 2>&1 | Out-Host
    Assert-NativeSuccess "pytest"
    $coreTests = Join-Path $Root "oleg_core"
    if (Test-Path -LiteralPath (Join-Path $coreTests "pyproject.toml") -PathType Leaf) {
        Write-Step "Running Oleg Core regression suite"
        Push-Location $coreTests
        try {
            & $script:PythonPath -m pytest -q 2>&1 | Out-Host
            Assert-NativeSuccess "Oleg Core pytest"
        }
        finally { Pop-Location }
    }
}

function Invoke-VideoRuntimeProvisioning {
    param([string]$Root)

    if ($SkipVideoRuntimeProvisioning) {
        Write-Host "Video runtime provisioning skipped by explicit -SkipVideoRuntimeProvisioning switch." -ForegroundColor Yellow
        $script:RuntimeProvisioningStatus = "skipped-by-user"
        return
    }

    $git = Get-CommandPath "git.exe"
    if (-not $git) { $git = Get-CommandPath "git" }
    if (-not $git) { throw "Git is required to initialize and patch the pinned Video Agent submodule." }
    $childShell = Get-CommandPath "pwsh.exe"
    if (-not $childShell) { $childShell = Get-CommandPath "powershell.exe" }
    if (-not $childShell) { throw "PowerShell executable was not found for isolated runtime setup scripts." }

    $submodule = Join-Path $Root "third_party\explainer-video"
    $filmEntry = Join-Path $submodule "skills\make\scripts\film\film.mjs"
    $patch = Join-Path $Root "patches\explainer-video\0001-configurable-ffmpeg-encoder.patch"
    if (-not (Test-Path -LiteralPath $patch -PathType Leaf)) {
        throw "Required encoder compatibility patch is missing: $patch"
    }

    $expectedModified = @(
        " M skills/make/scripts/film/film.mjs",
        " M skills/make/scripts/render.mjs"
    )
    $parentSubmoduleStatus = (& $git -C $Root submodule status -- third_party/explainer-video 2>&1 | Out-String).Trim()
    Assert-NativeSuccess "Pinned explainer-video submodule revision check"
    if ($parentSubmoduleStatus.StartsWith("U")) {
        throw "Explainer-video submodule has a merge conflict; resolve it before building."
    }
    $submoduleNeedsSync = (-not (Test-Path -LiteralPath $filmEntry -PathType Leaf)) -or $parentSubmoduleStatus.StartsWith("+") -or $parentSubmoduleStatus.StartsWith("-")
    if ($submoduleNeedsSync) {
        $submoduleStatus = @()
        if (Test-Path -LiteralPath (Join-Path $submodule ".git")) {
            $submoduleStatus = @(& $git -C $submodule status --porcelain)
            Assert-NativeSuccess "Explainer-video submodule worktree status before sync"
        }
        if ($submoduleStatus.Count -gt 0) {
            $actual = @($submoduleStatus | ForEach-Object { ([string]$_).TrimEnd() } | Sort-Object)
            $expected = @($expectedModified | Sort-Object)
            if (($actual -join "|") -ne ($expected -join "|")) {
                throw "Explainer-video submodule contains unrelated local changes; refusing to update its pinned revision."
            }
            & $git -C $submodule apply --reverse --check $patch 2>&1 | Out-Null
            Assert-NativeSuccess "Video Agent patch reverse preflight"
            & $git -C $submodule apply --reverse $patch 2>&1 | Out-Null
            Assert-NativeSuccess "Video Agent patch rollback before submodule sync"
        }
        Write-Step "Synchronizing the pinned explainer-video submodule revision"
        & $git -C $Root submodule update --init --recursive -- third_party/explainer-video 2>&1 | Out-Null
        Assert-NativeSuccess "Explainer-video submodule synchronization"
    }
    if (-not (Test-Path -LiteralPath $filmEntry -PathType Leaf)) {
        throw "Pinned explainer-video submodule is unavailable: $submodule"
    }
    $submoduleStatus = @(& $git -C $submodule status --porcelain)
    Assert-NativeSuccess "Explainer-video submodule status"
    if ($submoduleStatus.Count -gt 0) {
        $actual = @($submoduleStatus | ForEach-Object { ([string]$_).TrimEnd() } | Sort-Object)
        $expected = @($expectedModified | Sort-Object)
        if (($actual -join "|") -ne ($expected -join "|")) {
            throw "Explainer-video submodule contains unrelated local changes. Runtime provisioning stopped without modifying them."
        }
    }

    & $git -C $submodule apply --check $patch 2>&1 | Out-Null
    $patchCheck = $LASTEXITCODE
    if ($patchCheck -eq 0) {
        Write-Step "Applying the pinned Windows FFmpeg encoder compatibility patch"
        & $git -C $submodule apply $patch 2>&1 | Out-Null
        Assert-NativeSuccess "Explainer-video encoder patch application"
    } else {
        & $git -C $submodule apply --reverse --check $patch 2>&1 | Out-Null
        $reverseCheck = $LASTEXITCODE
        if ($reverseCheck -ne 0) {
            throw "Encoder patch is neither cleanly applicable nor already applied. Manual submodule review is required."
        }
        Write-Host "Encoder compatibility patch is already applied." -ForegroundColor Green
    }

    $toolsRoot = Join-Path $Root "tools"
    $node = Join-Path $toolsRoot "node26\node.exe"
    $ffmpeg = Join-Path $toolsRoot "ffmpeg\bin\ffmpeg.exe"
    $ffprobe = Join-Path $toolsRoot "ffmpeg\bin\ffprobe.exe"
    $canvasRoot = Join-Path $toolsRoot "video-node-cache\canvas"
    $canvasEntry = Join-Path $canvasRoot "node_modules\@napi-rs\canvas\index.js"
    $runtimeManifest = Join-Path $toolsRoot "VIDEO_RUNTIME_MANIFEST_RU_EN.txt"
    $runtimeReady = $true
    foreach ($required in @($node, $ffmpeg, $ffprobe, $canvasEntry, $runtimeManifest)) {
        if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { $runtimeReady = $false }
    }

    if ($runtimeReady) {
        $nodeVersion = (& $node --version 2>&1 | Out-String).Trim()
        if ($LASTEXITCODE -ne 0 -or $nodeVersion -ne "v26.15.1") { $runtimeReady = $false }
        $ffmpegEncoders = (& $ffmpeg -hide_banner -encoders 2>&1 | Out-String)
        if ($LASTEXITCODE -ne 0 -or $ffmpegEncoders -notmatch "h264_mf") { $runtimeReady = $false }
        if ($runtimeReady) {
            Push-Location $canvasRoot
            try {
                $canvasCheck = (& $node -e "const c=require('@napi-rs/canvas'); console.log(c.createCanvas(16,16).width)" 2>&1 | Out-String).Trim()
                if ($LASTEXITCODE -ne 0 -or $canvasCheck -ne "16") { $runtimeReady = $false }
            } finally { Pop-Location }
        }
    }

    if (-not $runtimeReady) {
        $provisioner = Join-Path $Root "scripts\provision_video_bundle.ps1"
        if (-not (Test-Path -LiteralPath $provisioner -PathType Leaf)) { throw "Video runtime provisioner is missing: $provisioner" }
        Write-Step "Provisioning pinned Node.js, LGPL FFmpeg and Canvas runtimes"
        & $childShell -NoProfile -ExecutionPolicy Bypass -File $provisioner -Target Repo
        Assert-NativeSuccess "Video runtime bundle provisioning"
    } else {
        Write-Host "Pinned Node.js, FFmpeg and Canvas runtimes already pass preflight; download/provisioning skipped." -ForegroundColor Green
    }

    $voiceSetup = Join-Path $Root "scripts\setup_video_runtime.ps1"
    if (-not (Test-Path -LiteralPath $voiceSetup -PathType Leaf)) { throw "Video Agent voice runtime setup script is missing: $voiceSetup" }
    Write-Step "Checking/installing the isolated pinned Video Agent voice runtime"
    & $childShell -NoProfile -ExecutionPolicy Bypass -File $voiceSetup
    Assert-NativeSuccess "Video Agent voice runtime setup"

    $smoke = Join-Path $Root "scripts\smoke_video_runtime.py"
    if (-not (Test-Path -LiteralPath $smoke -PathType Leaf)) { throw "Video Agent runtime smoke test is missing: $smoke" }
    Write-Step "Running a short silent Video Agent render smoke test"
    & $script:PythonPath $smoke 2>&1 | Out-Host
    Assert-NativeSuccess "Video Agent runtime smoke render"
    $script:RuntimeProvisioningStatus = "provisioned-and-smoke-tested"
}


function Invoke-DeskDiveProvisioning {
    param([string]$Root)

    $version = "v0.5.2"
    $archiveName = "deskdive-x86_64-pc-windows-msvc.zip"
    $downloadUrl = "https://github.com/lymvista/DeskDive/releases/download/$version/$archiveName"
    $expectedArchiveSha256 = "87f4403df4c82e10c890abe1c32ebd64fa3e3fb4b57b97002eb52a923bbed8b1"
    $toolsRoot = Join-Path $Root "tools"
    $destination = Join-Path $toolsRoot "deskdive"
    $executable = Join-Path $destination "deskdive.exe"
    $manifestPath = Join-Path $destination "deskdive.manifest.json"
    $ready = $false

    if ((Test-Path -LiteralPath $executable -PathType Leaf) -and (Test-Path -LiteralPath $manifestPath -PathType Leaf)) {
        try {
            $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
            $actualExeHash = (Get-FileHash -LiteralPath $executable -Algorithm SHA256).Hash.ToLowerInvariant()
            $ready = ($manifest.version -eq $version -and
                $manifest.archive_sha256 -eq $expectedArchiveSha256 -and
                $manifest.executable_sha256 -eq $actualExeHash)
        } catch {
            $ready = $false
        }
    }

    if (-not $ready) {
        $tempRoot = Join-Path $env:TEMP ("OlegDeskDiveSetup-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ"))
        New-Item -ItemType Directory -Force -Path $tempRoot, $toolsRoot | Out-Null
        $archivePath = Join-Path $tempRoot $archiveName
        $extractRoot = Join-Path $tempRoot "extract"
        Write-Step "Downloading and verifying pinned DeskDive $version runtime"
        Invoke-WebRequest -Uri $downloadUrl -OutFile $archivePath -UseBasicParsing
        $actualArchiveSha256 = (Get-FileHash -LiteralPath $archivePath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actualArchiveSha256 -ne $expectedArchiveSha256) {
            throw "DeskDive archive SHA-256 mismatch: expected $expectedArchiveSha256, got $actualArchiveSha256"
        }
        Expand-Archive -LiteralPath $archivePath -DestinationPath $extractRoot -Force
        $executables = @(Get-ChildItem -LiteralPath $extractRoot -Recurse -File -Filter "deskdive.exe")
        if ($executables.Count -ne 1 -or $executables[0].Length -le 0) {
            throw "Expected exactly one non-empty deskdive.exe in the verified release archive."
        }

        $stage = $destination + ".stage-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
        $backup = $destination + ".backup-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
        if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
        if (Test-Path -LiteralPath $backup) { throw "DeskDive backup path already exists; refusing to overwrite it: $backup" }
        New-Item -ItemType Directory -Force -Path $stage | Out-Null
        Copy-Item -LiteralPath $executables[0].FullName -Destination (Join-Path $stage "deskdive.exe") -Force
        $stagedHash = (Get-FileHash -LiteralPath (Join-Path $stage "deskdive.exe") -Algorithm SHA256).Hash.ToLowerInvariant()
        $metadata = [ordered]@{
            version = $version
            download_url = $downloadUrl
            archive_sha256 = $expectedArchiveSha256
            executable_sha256 = $stagedHash
            created_utc = (Get-Date).ToUniversalTime().ToString("o")
        }
        $metadata | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $stage "deskdive.manifest.json") -Encoding UTF8

        $existing = Get-Item -LiteralPath $destination -Force -ErrorAction SilentlyContinue
        if ($existing -and ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Refusing to replace a reparse-point DeskDive directory: $destination"
        }
        $hadDestination = Test-Path -LiteralPath $destination
        if ($hadDestination) { Move-Item -LiteralPath $destination -Destination $backup }
        try {
            Move-Item -LiteralPath $stage -Destination $destination
        } catch {
            if (Test-Path -LiteralPath $destination) { Remove-Item -LiteralPath $destination -Recurse -Force }
            if ($hadDestination -and (Test-Path -LiteralPath $backup)) {
                Move-Item -LiteralPath $backup -Destination $destination
            }
            throw
        }
        if ($hadDestination) {
            Write-Host ("Previous DeskDive runtime retained for rollback at: {0}" -f $backup) -ForegroundColor Yellow
        }
        Remove-Item -LiteralPath $tempRoot -Recurse -Force
    } else {
        Write-Host "Pinned DeskDive $version already passes manifest and executable SHA-256 checks; download skipped." -ForegroundColor Green
    }

    $smoke = Join-Path $Root "scripts\smoke_deskdive_mcp.py"
    if (-not (Test-Path -LiteralPath $smoke -PathType Leaf)) { throw "DeskDive MCP smoke test is missing: $smoke" }
    Write-Step "Verifying DeskDive MCP initialize and required tool discovery"
    & $script:PythonPath $smoke 2>&1 | Out-Host
    Assert-NativeSuccess "DeskDive MCP initialize/tools-list smoke test"
    $script:DeskDiveProvisioningStatus = "provisioned-and-mcp-smoke-tested"
}


function Invoke-UIAXProvisioning {
    param([string]$Root)

    $sidecar = Join-Path $Root "tools\uiax\uiax-server.exe"
    $setup = Join-Path $Root "scripts\setup_uiax.ps1"
    $smoke = Join-Path $Root "scripts\smoke_uiax_mcp.py"
    if (-not (Test-Path -LiteralPath $smoke -PathType Leaf)) {
        throw "UIA-X MCP smoke script is missing: $smoke"
    }

    if (-not (Test-Path -LiteralPath $sidecar -PathType Leaf)) {
        if (-not (Test-Path -LiteralPath $setup -PathType Leaf)) {
            throw "UIA-X provisioner is missing: $setup"
        }
        $childShell = Get-CommandPath "pwsh.exe"
        if (-not $childShell) { $childShell = Get-CommandPath "powershell.exe" }
        if (-not $childShell) { throw "PowerShell executable was not found for UIA-X setup." }

        Write-Step "Building the pinned UIA-X MCP sidecar"
        & $childShell -NoProfile -ExecutionPolicy Bypass -File $setup -PythonPath $script:PythonPath -TargetRoot $Root
        Assert-NativeSuccess "UIA-X sidecar provisioning"
    }

    if (-not (Test-Path -LiteralPath $sidecar -PathType Leaf)) {
        throw "UIA-X sidecar was not produced: $sidecar"
    }

    Write-Step "Verifying UIA-X MCP initialize and required tool discovery"
    & $script:PythonPath $smoke --executable $sidecar 2>&1 | Out-Host
    Assert-NativeSuccess "UIA-X MCP initialize/tools-list smoke test"
    $script:UIAXProvisioningStatus = "provisioned-and-mcp-smoke-tested"
}

function Invoke-PackagedRuntimeVerification {
    param([string]$Root, [string]$DistRoot)

    $coreInstallRoot = Join-Path $DistRoot "Олег"
    $coreInternal = Join-Path $coreInstallRoot "_internal"
    $requiredRelative = @(
        "Олег/_internal/tools/deskdive/deskdive.exe",
        "Олег/_internal/tools/deskdive/deskdive.manifest.json",
        "Олег/_internal/tools/uiax/uiax-server.exe",
        "Олег/_internal/app/skills/video_agent/voice_pipeline.py",
        "Олег/_internal/tools/video-agent-worker/_internal/app/skills/video_agent/voice_pipeline.py"
    )
    if (-not $SkipVideoRuntimeProvisioning) {
        $requiredRelative += @(
            "Олег/_internal/tools/node26/node.exe",
            "Олег/_internal/tools/ffmpeg/bin/ffmpeg.exe",
            "Олег/_internal/tools/ffmpeg/bin/ffprobe.exe",
            "Олег/_internal/tools/ffmpeg/LICENSE.txt",
            "Олег/_internal/tools/ffmpeg/NOTICE_RU_EN.txt",
            "Олег/_internal/tools/VIDEO_RUNTIME_MANIFEST_RU_EN.txt",
            "Олег/_internal/tools/video-node-cache/canvas/node_modules/@napi-rs/canvas/index.js",
            "Олег/_internal/third_party/explainer-video/skills/make/scripts/film/film.mjs",
            "Олег/_internal/scripts/provision_video_bundle.ps1",
            "Олег/_internal/scripts/setup_video_runtime.ps1",
            "Олег/_internal/runtime/video-canvas/package-lock.json",
            "Олег/_internal/docs/VIDEO_RUNTIME_LICENSES_RU_EN.md",
            "Олег/_internal/docs/DEV29_USER_HANDOFF_RU_EN.md",
            "Олег/_internal/docs/DEV29_CONCEPT_COMPARISON_RU_EN.md"
        )
    }

    $runtimeAssets = New-Object System.Collections.Generic.List[object]
    foreach ($relative in $requiredRelative) {
        $normalized = $relative.Replace("/", [string][IO.Path]::DirectorySeparatorChar)
        $path = Join-Path $DistRoot $normalized
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
            throw "Packaged Oleg runtime asset is missing: $path"
        }
        $item = Get-Item -LiteralPath $path
        $hash = Get-FileHash -LiteralPath $path -Algorithm SHA256
        $runtimeAssets.Add([ordered]@{
            path = $relative
            size_bytes = $item.Length
            sha256 = $hash.Hash.ToLowerInvariant()
        })
    }

    $smokeWorker = Join-Path $Root "scripts\smoke_video_worker_process.py"
    $smokeDeskDive = Join-Path $Root "scripts\smoke_deskdive_mcp.py"
    if (-not (Test-Path -LiteralPath $smokeDeskDive -PathType Leaf)) { throw "Packaged DeskDive smoke script is missing: $smokeDeskDive" }
    if (-not (Test-Path -LiteralPath $smokeUIAX -PathType Leaf)) { throw "Packaged UIA-X smoke script is missing: $smokeUIAX" }
    if (-not $SkipVideoRuntimeProvisioning -and -not (Test-Path -LiteralPath $smokeWorker -PathType Leaf)) {
        throw "Packaged Video Agent Worker smoke script is missing: $smokeWorker"
    }

    $oldProjectRoot = $env:OLEG_VIDEO_PROJECT_ROOT
    $oldRuntimeRoot = $env:OLEG_VIDEO_RUNTIME_ROOT
    $oldDeskDiveExe = $env:OLEG_DESKDIVE_EXECUTABLE
    $oldUIAXBackend = $env:UIAX_BACKEND
    try {
        if (-not $SkipVideoRuntimeProvisioning) {
            $env:OLEG_VIDEO_PROJECT_ROOT = $coreInternal
            $env:OLEG_VIDEO_RUNTIME_ROOT = $coreInternal
            $smokeVideo = Join-Path $Root "scripts\smoke_video_runtime.py"
            if (-not (Test-Path -LiteralPath $smokeVideo -PathType Leaf)) { throw "Packaged Video Agent render smoke script is missing: $smokeVideo" }
            Write-Step "Smoke-testing silent MP4 render against packaged Node/FFmpeg/Canvas assets"
            & $script:PythonPath $smokeVideo 2>&1 | Out-Host
            Assert-NativeSuccess "Packaged Video Agent silent MP4 smoke render"

            Write-Step "Smoke-testing the packaged Video Agent Worker process and health handshake"
            & $script:PythonPath $smokeWorker --install-root $coreInstallRoot 2>&1 | Out-Host
            Assert-NativeSuccess "Packaged Video Agent Worker process smoke test"
        } else {
            Write-Host "Packaged Video Agent render/Worker smoke checks skipped because -SkipVideoRuntimeProvisioning was explicitly supplied." -ForegroundColor Yellow
        }

        $env:OLEG_DESKDIVE_EXECUTABLE = Join-Path $coreInternal "tools\deskdive\deskdive.exe"
        Write-Step "Smoke-testing packaged DeskDive MCP initialize and tools/list"
        & $script:PythonPath $smokeDeskDive 2>&1 | Out-Host
        Assert-NativeSuccess "Packaged DeskDive MCP smoke test"

        $env:UIAX_BACKEND = "mock"
        $packagedUIAX = Join-Path $coreInternal "tools\uiax\uiax-server.exe"
        Write-Step "Smoke-testing packaged UIA-X MCP initialize and required tool discovery"
        & $script:PythonPath $smokeUIAX --executable $packagedUIAX 2>&1 | Out-Host
        Assert-NativeSuccess "Packaged UIA-X MCP smoke test"
    }
    finally {
        if ($null -eq $oldProjectRoot) { Remove-Item Env:OLEG_VIDEO_PROJECT_ROOT -ErrorAction SilentlyContinue }
        else { $env:OLEG_VIDEO_PROJECT_ROOT = $oldProjectRoot }
        if ($null -eq $oldRuntimeRoot) { Remove-Item Env:OLEG_VIDEO_RUNTIME_ROOT -ErrorAction SilentlyContinue }
        else { $env:OLEG_VIDEO_RUNTIME_ROOT = $oldRuntimeRoot }
        if ($null -eq $oldDeskDiveExe) { Remove-Item Env:OLEG_DESKDIVE_EXECUTABLE -ErrorAction SilentlyContinue }
        else { $env:OLEG_DESKDIVE_EXECUTABLE = $oldDeskDiveExe }
        if ($null -eq $oldUIAXBackend) { Remove-Item Env:UIAX_BACKEND -ErrorAction SilentlyContinue }
        else { $env:UIAX_BACKEND = $oldUIAXBackend }
    }

    return $runtimeAssets.ToArray()
}

function Invoke-FullBuild {
    param([string]$Root)
    $registry = Get-BuildRegistry -Root $Root
    if (-not (Test-Path -LiteralPath (Join-Path $Root "requirements-video.txt") -PathType Leaf)) {
        throw "Pinned Video Agent voice requirements are missing: requirements-video.txt"
    }

    $stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
    $dataRoot = Join-Path $env:LOCALAPPDATA "OlegAssistant"
    $script:BuildRoot = Join-Path (Join-Path $dataRoot "builds") $stamp
    $workRoot = Join-Path (Join-Path $dataRoot "build-work") $stamp
    $distRoot = Join-Path $script:BuildRoot "dist"
    New-Item -ItemType Directory -Force -Path $distRoot, $workRoot | Out-Null

    $files = New-Object System.Collections.Generic.List[object]
    $components = New-Object System.Collections.Generic.List[string]
    foreach ($module in @($registry.modules | Where-Object { $_.enabled -eq $true } | Sort-Object @{ Expression = { if ($null -eq $_.build_order) { 1000 } else { [int]$_.build_order } } }, id)) {
        $moduleId = [string]$module.id
        $moduleName = [string]$module.display_name
        $specPath = Join-Path $Root ([string]$module.spec)
        $moduleWork = Join-Path $workRoot $moduleId
        $expectedRelative = ([string]$module.expected_executable).Replace("/", [string][IO.Path]::DirectorySeparatorChar)
        $expectedPath = Join-Path $distRoot $expectedRelative

        Write-Step ("Building {0} from {1}" -f $moduleName, $module.spec)
        & $script:PythonPath -m PyInstaller --noconfirm --clean --distpath $distRoot --workpath $moduleWork $specPath 2>&1 | Out-Host
        Assert-NativeSuccess ("PyInstaller build for module " + $moduleId)

        if (-not (Test-Path -LiteralPath $expectedPath -PathType Leaf)) {
            throw ("Expected executable for module {0} was not produced: {1}" -f $moduleId, $expectedPath)
        }
        $item = Get-Item -LiteralPath $expectedPath
        $hash = Get-FileHash -LiteralPath $expectedPath -Algorithm SHA256
        $relativePath = $item.FullName.Substring($distRoot.Length).TrimStart([char[]]@([char]92, [char]47))
        $files.Add([ordered]@{
            module_id = $moduleId
            module_name = $moduleName
            path = $relativePath
            size_bytes = $item.Length
            sha256 = $hash.Hash.ToLowerInvariant()
        })
        $components.Add($moduleName)

        if (-not [string]::IsNullOrWhiteSpace([string]$module.bundle_into_core)) {
            $bundleDestination = Join-Path $Root ([string]$module.bundle_into_core)
            $bundleParent = Split-Path -Parent $bundleDestination
            New-Item -ItemType Directory -Force -Path $bundleParent | Out-Null
            $existingBundle = Get-Item -LiteralPath $bundleDestination -Force -ErrorAction SilentlyContinue
            if ($existingBundle -and ($existingBundle.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                throw "Refusing to replace a reparse-point module bundle: $bundleDestination"
            }

            $bundleStage = $bundleDestination + ".stage-" + $stamp
            $bundleBackup = $bundleDestination + ".backup-" + $stamp
            if (Test-Path -LiteralPath $bundleStage) { Remove-Item -LiteralPath $bundleStage -Recurse -Force }
            New-Item -ItemType Directory -Force -Path $bundleStage | Out-Null
            $bundleSource = Split-Path -Parent $expectedPath
            Copy-Item -Path (Join-Path $bundleSource "*") -Destination $bundleStage -Recurse -Force
            $stagedExecutable = Join-Path $bundleStage (Split-Path -Leaf $expectedPath)
            if (-not (Test-Path -LiteralPath $stagedExecutable -PathType Leaf)) {
                throw "Staged module executable is missing: $stagedExecutable"
            }

            if (Test-Path -LiteralPath $bundleBackup) { throw "Timestamped module backup already exists; refusing to overwrite it: $bundleBackup" }
            $hadBundle = Test-Path -LiteralPath $bundleDestination
            if ($hadBundle) { Move-Item -LiteralPath $bundleDestination -Destination $bundleBackup }
            try {
                Move-Item -LiteralPath $bundleStage -Destination $bundleDestination
            }
            catch {
                if (Test-Path -LiteralPath $bundleDestination) { Remove-Item -LiteralPath $bundleDestination -Recurse -Force }
                if ($hadBundle -and (Test-Path -LiteralPath $bundleBackup)) {
                    Move-Item -LiteralPath $bundleBackup -Destination $bundleDestination
                }
                throw
            }
            if ($hadBundle) {
                Write-Host ("Previous bundled module retained for rollback at: {0}" -f $bundleBackup) -ForegroundColor Yellow
            }
            Write-Host ("Staged {0} into Core package source: {1}" -f $moduleName, $bundleDestination) -ForegroundColor Green
        }
    }

    $bundledFiles = New-Object System.Collections.Generic.List[object]
    foreach ($module in @($registry.modules | Where-Object { $_.enabled -eq $true -and -not [string]::IsNullOrWhiteSpace([string]$_.bundle_into_core) })) {
        $coreInternal = Join-Path $distRoot "Олег\_internal"
        $embeddedPath = Join-Path (Join-Path $coreInternal ([string]$module.bundle_into_core)) (Split-Path -Leaf ([string]$module.expected_executable))
        if (-not (Test-Path -LiteralPath $embeddedPath -PathType Leaf)) {
            throw ("Core package is missing bundled module {0}: {1}" -f $module.id, $embeddedPath)
        }
        $embeddedItem = Get-Item -LiteralPath $embeddedPath
        $embeddedHash = Get-FileHash -LiteralPath $embeddedPath -Algorithm SHA256
        $embeddedRelative = $embeddedPath.Substring($distRoot.Length).TrimStart([char[]]@([char]92, [char]47))
        $bundledFiles.Add([ordered]@{
            module_id = [string]$module.id
            module_name = [string]$module.display_name
            path = $embeddedRelative
            size_bytes = $embeddedItem.Length
            sha256 = $embeddedHash.Hash.ToLowerInvariant()
        })
    }

    $runtimeAssets = Invoke-PackagedRuntimeVerification -Root $Root -DistRoot $distRoot

    $manifest = [ordered]@{
        product = [string]$registry.product
        build_id = $stamp
        created_utc = (Get-Date).ToUniversalTime().ToString("o")
        source_branch = $script:SourceBranch
        source_commit = (& git -C $Root rev-parse HEAD 2>$null | Out-String).Trim()
        python_version = (& $script:PythonPath --version 2>&1 | Out-String).Trim()
        registry_schema_version = $registry.schema_version
        video_runtime_status = $script:RuntimeProvisioningStatus
        deskdive_runtime_status = $script:DeskDiveProvisioningStatus
        uiax_runtime_status = $script:UIAXProvisioningStatus
        components = @($components.ToArray())
        executables = @($files.ToArray())
        bundled_executables = @($bundledFiles.ToArray())
        runtime_assets = @($runtimeAssets)
        runtime_note = "Video, DeskDive and UIA-X runtime provisioning statuses are recorded separately. A successful PyInstaller build alone is not a verified Windows release or GUI/worker acceptance."
    }
    $manifestPath = Join-Path $script:BuildRoot "build-manifest.json"
    $manifest | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $manifestPath -Encoding UTF8
    $hashManifest = Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256

    Write-Host ""
    Write-Host "BUILD CANDIDATE CREATED" -ForegroundColor Green
    Write-Host ("Output: {0}" -f $distRoot)
    Write-Host ("Manifest: {0}" -f $manifestPath)
    Write-Host ("Manifest SHA-256: {0}" -f $hashManifest.Hash.ToLowerInvariant())
    Write-Host ("Packaged modules: {0}" -f ($components -join ", "))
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
    $entries = @($manifest.executables) + @($manifest.bundled_executables) + @($manifest.runtime_assets)
    foreach ($entry in $entries) {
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
        $workspaceRoot = New-BuildWorkspace -SourceRoot $repoRoot
        Initialize-BuildEnvironment -Root $workspaceRoot
        if ($Action -eq "Prepare") {
            Write-Host "Build environment is ready. No application files were built or installed." -ForegroundColor Green
        } else {
            if ($Action -eq "FullBuild" -or $Action -eq "Update") {
                Invoke-ProjectTests -Root $workspaceRoot
            } elseif ($Action -eq "Build") {
                Write-Host "Build action skips pytest. Use FullBuild or Update for test-gated builds." -ForegroundColor Yellow
            }
            Invoke-VideoRuntimeProvisioning -Root $workspaceRoot
            Invoke-DeskDiveProvisioning -Root $workspaceRoot
            Invoke-UIAXProvisioning -Root $workspaceRoot
            Invoke-FullBuild -Root $workspaceRoot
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
    if ($script:WorkspacePath) {
        if ($script:ExitCode -eq 0) {
            Remove-BuildWorkspace
        } else {
            Write-Host ("Isolated source workspace retained for diagnostics: {0}" -f $script:WorkspacePath) -ForegroundColor Yellow
        }
    }
    if ($script:LogPath) { try { Stop-Transcript | Out-Null } catch {} }
}
if ($script:ExitCode -ne 0) { exit $script:ExitCode }
) { throw "Could not resolve a full source commit SHA." }

        $status = @(& $git status --porcelain)
        Assert-NativeSuccess "Source worktree status"
        if ($status.Count -gt 0) {
            $allowedSubmodulePatch = $false
            if ($status.Count -eq 1 -and ([string]$status[0]).TrimEnd() -eq " m third_party/explainer-video") {
                $submoduleRoot = Join-Path $SourceRoot "third_party\explainer-video"
                $submoduleStatus = @(& $git -C $submoduleRoot status --porcelain)
                Assert-NativeSuccess "Source Video Agent submodule status"
                $expected = @(
                    " M skills/make/scripts/film/film.mjs",
                    " M skills/make/scripts/render.mjs"
                ) | Sort-Object
                $actual = @($submoduleStatus | ForEach-Object { ([string]$_).TrimEnd() } | Sort-Object)
                $allowedSubmodulePatch = (($actual -join "|") -eq ($expected -join "|"))
            }
            if (-not $allowedSubmodulePatch) {
                throw "Source checkout contains local changes outside the known pinned Video Agent patch. Commit or preserve them before building."
            }
            Write-Host "Only the known pinned Video Agent patch is present in the source checkout; the isolated worktree will be created from the committed submodule revision." -ForegroundColor Yellow
        }

        $workspaceParent = Join-Path $env:LOCALAPPDATA "OlegAssistant\source-workspaces"
        New-Item -ItemType Directory -Force -Path $workspaceParent | Out-Null
        $stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
        $workspace = Join-Path $workspaceParent ("oleg-" + $commit.Substring(0, 12) + "-" + $stamp)

        $script:SourceRoot = $SourceRoot
        $script:SourceBranch = $branch
        $script:SourceCommit = $commit
        $script:WorkspacePath = $workspace

        Write-Step ("Creating isolated Git worktree for {0} ({1})" -f $branch, $commit.Substring(0, 12))
        & $git worktree add --detach $workspace $commit 2>&1 | Out-Host
        Assert-NativeSuccess "Isolated source worktree creation"

        Write-Step "Initializing pinned Git submodules in the isolated workspace"
        & $git -C $workspace submodule update --init --recursive 2>&1 | Out-Host
        Assert-NativeSuccess "Isolated Git submodule initialization"

        return $workspace
    }
    finally { Pop-Location }
}

function Remove-BuildWorkspace {
    if ([string]::IsNullOrWhiteSpace([string]$script:WorkspacePath) -or
        [string]::IsNullOrWhiteSpace([string]$script:SourceRoot)) { return }

    $workspaceParent = [IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA "OlegAssistant\source-workspaces"))
    $workspace = [IO.Path]::GetFullPath($script:WorkspacePath)
    $prefix = $workspaceParent.TrimEnd([char]92, [char]47) + [IO.Path]::DirectorySeparatorChar
    if (-not $workspace.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
        Write-Warning "Refusing to remove a build workspace outside the managed workspace directory: $workspace"
        return
    }

    $git = Get-CommandPath "git.exe"
    if (-not $git) { $git = Get-CommandPath "git" }
    if (-not $git) { Write-Warning "Git is unavailable; isolated build workspace was retained: $workspace"; return }

    Push-Location $script:SourceRoot
    try {
        & $git worktree remove --force $workspace 2>&1 | Out-Host
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "Could not remove isolated build workspace; it was retained for manual inspection: $workspace"
        } else {
            Write-Host ("Removed isolated build workspace: {0}" -f $workspace) -ForegroundColor Green
            $script:WorkspacePath = $null
        }
    }
    finally { Pop-Location }
}

function Get-Python312 {
    $launcher = Get-CommandPath "py.exe"
    if ($launcher) {
        & $launcher -3.12 -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version; assert sys.maxsize > 2**32, '64-bit Python is required'" 2>&1 | Out-Host
        Assert-NativeSuccess "Python 3.12 launcher check"
        return (& $launcher -3.12 -c "import sys; print(sys.executable)").Trim()
    }
    $python = Get-CommandPath "python.exe"
    if (-not $python) { $python = Get-CommandPath "python" }
    if (-not $python) { throw "Python 3.12 x64 is required. Install it with the Python Launcher." }
    & $python -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version; assert sys.maxsize > 2**32, '64-bit Python is required'" 2>&1 | Out-Host
    Assert-NativeSuccess "Python 3.12 version check"
    return $python
}
function Initialize-BuildEnvironment {
    param([string]$Root)
    $registry = Get-BuildRegistry -Root $Root
    $venv = Join-Path $Root ".build-venv"
    $python = Join-Path $venv "Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $python)) {
        Write-Step "Creating isolated build environment"
        $basePython = Get-Python312
        & $basePython -m venv $venv
        Assert-NativeSuccess "Build virtual environment creation"
    }
    if (-not (Test-Path -LiteralPath $python)) { throw "Build virtual environment was not created: $python" }
    & $python -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version; assert sys.maxsize > 2**32, '64-bit Python is required'" 2>&1 | Out-Host
    Assert-NativeSuccess "Build environment Python version check"
    Write-Step "Installing repository-declared build and feature dependencies"
    & $python -m pip install --disable-pip-version-check --upgrade pip 2>&1 | Out-Host
    Assert-NativeSuccess "pip upgrade"
    $extras = (@($registry.python_extras) -join ",")
    $extraSpec = ".[" + $extras + "]"
    & $python -m pip install --disable-pip-version-check -e $extraSpec 2>&1 | Out-Host
    Assert-NativeSuccess ("Project dependency installation for extras: {0}" -f $extras)
    $coreProject = Join-Path $Root "oleg_core"
    if (Test-Path -LiteralPath (Join-Path $coreProject "pyproject.toml") -PathType Leaf) {
        $coreSpec = $coreProject + "[dev]"
        & $python -m pip install --disable-pip-version-check -e $coreSpec 2>&1 | Out-Host
        Assert-NativeSuccess "Oleg Core dependency installation"
    }
    $script:PythonPath = $python
}
function Invoke-ProjectTests {
    param([string]$Root)
    if ($SkipTests) { Write-Host "Tests skipped by explicit -SkipTests switch." -ForegroundColor Yellow; return }
    if (-not (Test-Path -LiteralPath (Join-Path $Root "tests"))) { Write-Host "No tests directory found; test step skipped." -ForegroundColor Yellow; return }
    Write-Step "Running automated test suite"
    & $script:PythonPath -m pytest -q 2>&1 | Out-Host
    Assert-NativeSuccess "pytest"
    $coreTests = Join-Path $Root "oleg_core"
    if (Test-Path -LiteralPath (Join-Path $coreTests "pyproject.toml") -PathType Leaf) {
        Write-Step "Running Oleg Core regression suite"
        Push-Location $coreTests
        try {
            & $script:PythonPath -m pytest -q 2>&1 | Out-Host
            Assert-NativeSuccess "Oleg Core pytest"
        }
        finally { Pop-Location }
    }
}

function Invoke-VideoRuntimeProvisioning {
    param([string]$Root)

    if ($SkipVideoRuntimeProvisioning) {
        Write-Host "Video runtime provisioning skipped by explicit -SkipVideoRuntimeProvisioning switch." -ForegroundColor Yellow
        $script:RuntimeProvisioningStatus = "skipped-by-user"
        return
    }

    $git = Get-CommandPath "git.exe"
    if (-not $git) { $git = Get-CommandPath "git" }
    if (-not $git) { throw "Git is required to initialize and patch the pinned Video Agent submodule." }
    $childShell = Get-CommandPath "pwsh.exe"
    if (-not $childShell) { $childShell = Get-CommandPath "powershell.exe" }
    if (-not $childShell) { throw "PowerShell executable was not found for isolated runtime setup scripts." }

    $submodule = Join-Path $Root "third_party\explainer-video"
    $filmEntry = Join-Path $submodule "skills\make\scripts\film\film.mjs"
    $patch = Join-Path $Root "patches\explainer-video\0001-configurable-ffmpeg-encoder.patch"
    if (-not (Test-Path -LiteralPath $patch -PathType Leaf)) {
        throw "Required encoder compatibility patch is missing: $patch"
    }

    $expectedModified = @(
        " M skills/make/scripts/film/film.mjs",
        " M skills/make/scripts/render.mjs"
    )
    $parentSubmoduleStatus = (& $git -C $Root submodule status -- third_party/explainer-video 2>&1 | Out-String).Trim()
    Assert-NativeSuccess "Pinned explainer-video submodule revision check"
    if ($parentSubmoduleStatus.StartsWith("U")) {
        throw "Explainer-video submodule has a merge conflict; resolve it before building."
    }
    $submoduleNeedsSync = (-not (Test-Path -LiteralPath $filmEntry -PathType Leaf)) -or $parentSubmoduleStatus.StartsWith("+") -or $parentSubmoduleStatus.StartsWith("-")
    if ($submoduleNeedsSync) {
        $submoduleStatus = @()
        if (Test-Path -LiteralPath (Join-Path $submodule ".git")) {
            $submoduleStatus = @(& $git -C $submodule status --porcelain)
            Assert-NativeSuccess "Explainer-video submodule worktree status before sync"
        }
        if ($submoduleStatus.Count -gt 0) {
            $actual = @($submoduleStatus | ForEach-Object { ([string]$_).TrimEnd() } | Sort-Object)
            $expected = @($expectedModified | Sort-Object)
            if (($actual -join "|") -ne ($expected -join "|")) {
                throw "Explainer-video submodule contains unrelated local changes; refusing to update its pinned revision."
            }
            & $git -C $submodule apply --reverse --check $patch 2>&1 | Out-Null
            Assert-NativeSuccess "Video Agent patch reverse preflight"
            & $git -C $submodule apply --reverse $patch 2>&1 | Out-Null
            Assert-NativeSuccess "Video Agent patch rollback before submodule sync"
        }
        Write-Step "Synchronizing the pinned explainer-video submodule revision"
        & $git -C $Root submodule update --init --recursive -- third_party/explainer-video 2>&1 | Out-Null
        Assert-NativeSuccess "Explainer-video submodule synchronization"
    }
    if (-not (Test-Path -LiteralPath $filmEntry -PathType Leaf)) {
        throw "Pinned explainer-video submodule is unavailable: $submodule"
    }
    $submoduleStatus = @(& $git -C $submodule status --porcelain)
    Assert-NativeSuccess "Explainer-video submodule status"
    if ($submoduleStatus.Count -gt 0) {
        $actual = @($submoduleStatus | ForEach-Object { ([string]$_).TrimEnd() } | Sort-Object)
        $expected = @($expectedModified | Sort-Object)
        if (($actual -join "|") -ne ($expected -join "|")) {
            throw "Explainer-video submodule contains unrelated local changes. Runtime provisioning stopped without modifying them."
        }
    }

    & $git -C $submodule apply --check $patch 2>&1 | Out-Null
    $patchCheck = $LASTEXITCODE
    if ($patchCheck -eq 0) {
        Write-Step "Applying the pinned Windows FFmpeg encoder compatibility patch"
        & $git -C $submodule apply $patch 2>&1 | Out-Null
        Assert-NativeSuccess "Explainer-video encoder patch application"
    } else {
        & $git -C $submodule apply --reverse --check $patch 2>&1 | Out-Null
        $reverseCheck = $LASTEXITCODE
        if ($reverseCheck -ne 0) {
            throw "Encoder patch is neither cleanly applicable nor already applied. Manual submodule review is required."
        }
        Write-Host "Encoder compatibility patch is already applied." -ForegroundColor Green
    }

    $toolsRoot = Join-Path $Root "tools"
    $node = Join-Path $toolsRoot "node26\node.exe"
    $ffmpeg = Join-Path $toolsRoot "ffmpeg\bin\ffmpeg.exe"
    $ffprobe = Join-Path $toolsRoot "ffmpeg\bin\ffprobe.exe"
    $canvasRoot = Join-Path $toolsRoot "video-node-cache\canvas"
    $canvasEntry = Join-Path $canvasRoot "node_modules\@napi-rs\canvas\index.js"
    $runtimeManifest = Join-Path $toolsRoot "VIDEO_RUNTIME_MANIFEST_RU_EN.txt"
    $runtimeReady = $true
    foreach ($required in @($node, $ffmpeg, $ffprobe, $canvasEntry, $runtimeManifest)) {
        if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { $runtimeReady = $false }
    }

    if ($runtimeReady) {
        $nodeVersion = (& $node --version 2>&1 | Out-String).Trim()
        if ($LASTEXITCODE -ne 0 -or $nodeVersion -ne "v26.15.1") { $runtimeReady = $false }
        $ffmpegEncoders = (& $ffmpeg -hide_banner -encoders 2>&1 | Out-String)
        if ($LASTEXITCODE -ne 0 -or $ffmpegEncoders -notmatch "h264_mf") { $runtimeReady = $false }
        if ($runtimeReady) {
            Push-Location $canvasRoot
            try {
                $canvasCheck = (& $node -e "const c=require('@napi-rs/canvas'); console.log(c.createCanvas(16,16).width)" 2>&1 | Out-String).Trim()
                if ($LASTEXITCODE -ne 0 -or $canvasCheck -ne "16") { $runtimeReady = $false }
            } finally { Pop-Location }
        }
    }

    if (-not $runtimeReady) {
        $provisioner = Join-Path $Root "scripts\provision_video_bundle.ps1"
        if (-not (Test-Path -LiteralPath $provisioner -PathType Leaf)) { throw "Video runtime provisioner is missing: $provisioner" }
        Write-Step "Provisioning pinned Node.js, LGPL FFmpeg and Canvas runtimes"
        & $childShell -NoProfile -ExecutionPolicy Bypass -File $provisioner -Target Repo
        Assert-NativeSuccess "Video runtime bundle provisioning"
    } else {
        Write-Host "Pinned Node.js, FFmpeg and Canvas runtimes already pass preflight; download/provisioning skipped." -ForegroundColor Green
    }

    $voiceSetup = Join-Path $Root "scripts\setup_video_runtime.ps1"
    if (-not (Test-Path -LiteralPath $voiceSetup -PathType Leaf)) { throw "Video Agent voice runtime setup script is missing: $voiceSetup" }
    Write-Step "Checking/installing the isolated pinned Video Agent voice runtime"
    & $childShell -NoProfile -ExecutionPolicy Bypass -File $voiceSetup
    Assert-NativeSuccess "Video Agent voice runtime setup"

    $smoke = Join-Path $Root "scripts\smoke_video_runtime.py"
    if (-not (Test-Path -LiteralPath $smoke -PathType Leaf)) { throw "Video Agent runtime smoke test is missing: $smoke" }
    Write-Step "Running a short silent Video Agent render smoke test"
    & $script:PythonPath $smoke 2>&1 | Out-Host
    Assert-NativeSuccess "Video Agent runtime smoke render"
    $script:RuntimeProvisioningStatus = "provisioned-and-smoke-tested"
}


function Invoke-DeskDiveProvisioning {
    param([string]$Root)

    $version = "v0.5.2"
    $archiveName = "deskdive-x86_64-pc-windows-msvc.zip"
    $downloadUrl = "https://github.com/lymvista/DeskDive/releases/download/$version/$archiveName"
    $expectedArchiveSha256 = "87f4403df4c82e10c890abe1c32ebd64fa3e3fb4b57b97002eb52a923bbed8b1"
    $toolsRoot = Join-Path $Root "tools"
    $destination = Join-Path $toolsRoot "deskdive"
    $executable = Join-Path $destination "deskdive.exe"
    $manifestPath = Join-Path $destination "deskdive.manifest.json"
    $ready = $false

    if ((Test-Path -LiteralPath $executable -PathType Leaf) -and (Test-Path -LiteralPath $manifestPath -PathType Leaf)) {
        try {
            $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
            $actualExeHash = (Get-FileHash -LiteralPath $executable -Algorithm SHA256).Hash.ToLowerInvariant()
            $ready = ($manifest.version -eq $version -and
                $manifest.archive_sha256 -eq $expectedArchiveSha256 -and
                $manifest.executable_sha256 -eq $actualExeHash)
        } catch {
            $ready = $false
        }
    }

    if (-not $ready) {
        $tempRoot = Join-Path $env:TEMP ("OlegDeskDiveSetup-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ"))
        New-Item -ItemType Directory -Force -Path $tempRoot, $toolsRoot | Out-Null
        $archivePath = Join-Path $tempRoot $archiveName
        $extractRoot = Join-Path $tempRoot "extract"
        Write-Step "Downloading and verifying pinned DeskDive $version runtime"
        Invoke-WebRequest -Uri $downloadUrl -OutFile $archivePath -UseBasicParsing
        $actualArchiveSha256 = (Get-FileHash -LiteralPath $archivePath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actualArchiveSha256 -ne $expectedArchiveSha256) {
            throw "DeskDive archive SHA-256 mismatch: expected $expectedArchiveSha256, got $actualArchiveSha256"
        }
        Expand-Archive -LiteralPath $archivePath -DestinationPath $extractRoot -Force
        $executables = @(Get-ChildItem -LiteralPath $extractRoot -Recurse -File -Filter "deskdive.exe")
        if ($executables.Count -ne 1 -or $executables[0].Length -le 0) {
            throw "Expected exactly one non-empty deskdive.exe in the verified release archive."
        }

        $stage = $destination + ".stage-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
        $backup = $destination + ".backup-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
        if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
        if (Test-Path -LiteralPath $backup) { throw "DeskDive backup path already exists; refusing to overwrite it: $backup" }
        New-Item -ItemType Directory -Force -Path $stage | Out-Null
        Copy-Item -LiteralPath $executables[0].FullName -Destination (Join-Path $stage "deskdive.exe") -Force
        $stagedHash = (Get-FileHash -LiteralPath (Join-Path $stage "deskdive.exe") -Algorithm SHA256).Hash.ToLowerInvariant()
        $metadata = [ordered]@{
            version = $version
            download_url = $downloadUrl
            archive_sha256 = $expectedArchiveSha256
            executable_sha256 = $stagedHash
            created_utc = (Get-Date).ToUniversalTime().ToString("o")
        }
        $metadata | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $stage "deskdive.manifest.json") -Encoding UTF8

        $existing = Get-Item -LiteralPath $destination -Force -ErrorAction SilentlyContinue
        if ($existing -and ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Refusing to replace a reparse-point DeskDive directory: $destination"
        }
        $hadDestination = Test-Path -LiteralPath $destination
        if ($hadDestination) { Move-Item -LiteralPath $destination -Destination $backup }
        try {
            Move-Item -LiteralPath $stage -Destination $destination
        } catch {
            if (Test-Path -LiteralPath $destination) { Remove-Item -LiteralPath $destination -Recurse -Force }
            if ($hadDestination -and (Test-Path -LiteralPath $backup)) {
                Move-Item -LiteralPath $backup -Destination $destination
            }
            throw
        }
        if ($hadDestination) {
            Write-Host ("Previous DeskDive runtime retained for rollback at: {0}" -f $backup) -ForegroundColor Yellow
        }
        Remove-Item -LiteralPath $tempRoot -Recurse -Force
    } else {
        Write-Host "Pinned DeskDive $version already passes manifest and executable SHA-256 checks; download skipped." -ForegroundColor Green
    }

    $smoke = Join-Path $Root "scripts\smoke_deskdive_mcp.py"
    if (-not (Test-Path -LiteralPath $smoke -PathType Leaf)) { throw "DeskDive MCP smoke test is missing: $smoke" }
    Write-Step "Verifying DeskDive MCP initialize and required tool discovery"
    & $script:PythonPath $smoke 2>&1 | Out-Host
    Assert-NativeSuccess "DeskDive MCP initialize/tools-list smoke test"
    $script:DeskDiveProvisioningStatus = "provisioned-and-mcp-smoke-tested"
}


function Invoke-UIAXProvisioning {
    param([string]$Root)

    $sidecar = Join-Path $Root "tools\uiax\uiax-server.exe"
    $setup = Join-Path $Root "scripts\setup_uiax.ps1"
    $smoke = Join-Path $Root "scripts\smoke_uiax_mcp.py"
    if (-not (Test-Path -LiteralPath $smoke -PathType Leaf)) {
        throw "UIA-X MCP smoke script is missing: $smoke"
    }

    if (-not (Test-Path -LiteralPath $sidecar -PathType Leaf)) {
        if (-not (Test-Path -LiteralPath $setup -PathType Leaf)) {
            throw "UIA-X provisioner is missing: $setup"
        }
        $childShell = Get-CommandPath "pwsh.exe"
        if (-not $childShell) { $childShell = Get-CommandPath "powershell.exe" }
        if (-not $childShell) { throw "PowerShell executable was not found for UIA-X setup." }

        Write-Step "Building the pinned UIA-X MCP sidecar"
        & $childShell -NoProfile -ExecutionPolicy Bypass -File $setup -PythonPath $script:PythonPath -TargetRoot $Root
        Assert-NativeSuccess "UIA-X sidecar provisioning"
    }

    if (-not (Test-Path -LiteralPath $sidecar -PathType Leaf)) {
        throw "UIA-X sidecar was not produced: $sidecar"
    }

    Write-Step "Verifying UIA-X MCP initialize and required tool discovery"
    & $script:PythonPath $smoke --executable $sidecar 2>&1 | Out-Host
    Assert-NativeSuccess "UIA-X MCP initialize/tools-list smoke test"
    $script:UIAXProvisioningStatus = "provisioned-and-mcp-smoke-tested"
}

function Invoke-PackagedRuntimeVerification {
    param([string]$Root, [string]$DistRoot)

    $coreInstallRoot = Join-Path $DistRoot "Олег"
    $coreInternal = Join-Path $coreInstallRoot "_internal"
    $requiredRelative = @(
        "Олег/_internal/tools/deskdive/deskdive.exe",
        "Олег/_internal/tools/deskdive/deskdive.manifest.json",
        "Олег/_internal/tools/uiax/uiax-server.exe",
        "Олег/_internal/app/skills/video_agent/voice_pipeline.py",
        "Олег/_internal/tools/video-agent-worker/_internal/app/skills/video_agent/voice_pipeline.py"
    )
    if (-not $SkipVideoRuntimeProvisioning) {
        $requiredRelative += @(
            "Олег/_internal/tools/node26/node.exe",
            "Олег/_internal/tools/ffmpeg/bin/ffmpeg.exe",
            "Олег/_internal/tools/ffmpeg/bin/ffprobe.exe",
            "Олег/_internal/tools/ffmpeg/LICENSE.txt",
            "Олег/_internal/tools/ffmpeg/NOTICE_RU_EN.txt",
            "Олег/_internal/tools/VIDEO_RUNTIME_MANIFEST_RU_EN.txt",
            "Олег/_internal/tools/video-node-cache/canvas/node_modules/@napi-rs/canvas/index.js",
            "Олег/_internal/third_party/explainer-video/skills/make/scripts/film/film.mjs",
            "Олег/_internal/scripts/provision_video_bundle.ps1",
            "Олег/_internal/scripts/setup_video_runtime.ps1",
            "Олег/_internal/runtime/video-canvas/package-lock.json",
            "Олег/_internal/docs/VIDEO_RUNTIME_LICENSES_RU_EN.md",
            "Олег/_internal/docs/DEV29_USER_HANDOFF_RU_EN.md",
            "Олег/_internal/docs/DEV29_CONCEPT_COMPARISON_RU_EN.md"
        )
    }

    $runtimeAssets = New-Object System.Collections.Generic.List[object]
    foreach ($relative in $requiredRelative) {
        $normalized = $relative.Replace("/", [string][IO.Path]::DirectorySeparatorChar)
        $path = Join-Path $DistRoot $normalized
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
            throw "Packaged Oleg runtime asset is missing: $path"
        }
        $item = Get-Item -LiteralPath $path
        $hash = Get-FileHash -LiteralPath $path -Algorithm SHA256
        $runtimeAssets.Add([ordered]@{
            path = $relative
            size_bytes = $item.Length
            sha256 = $hash.Hash.ToLowerInvariant()
        })
    }

    $smokeWorker = Join-Path $Root "scripts\smoke_video_worker_process.py"
    $smokeDeskDive = Join-Path $Root "scripts\smoke_deskdive_mcp.py"
    if (-not (Test-Path -LiteralPath $smokeDeskDive -PathType Leaf)) { throw "Packaged DeskDive smoke script is missing: $smokeDeskDive" }
    if (-not (Test-Path -LiteralPath $smokeUIAX -PathType Leaf)) { throw "Packaged UIA-X smoke script is missing: $smokeUIAX" }
    if (-not $SkipVideoRuntimeProvisioning -and -not (Test-Path -LiteralPath $smokeWorker -PathType Leaf)) {
        throw "Packaged Video Agent Worker smoke script is missing: $smokeWorker"
    }

    $oldProjectRoot = $env:OLEG_VIDEO_PROJECT_ROOT
    $oldRuntimeRoot = $env:OLEG_VIDEO_RUNTIME_ROOT
    $oldDeskDiveExe = $env:OLEG_DESKDIVE_EXECUTABLE
    $oldUIAXBackend = $env:UIAX_BACKEND
    try {
        if (-not $SkipVideoRuntimeProvisioning) {
            $env:OLEG_VIDEO_PROJECT_ROOT = $coreInternal
            $env:OLEG_VIDEO_RUNTIME_ROOT = $coreInternal
            $smokeVideo = Join-Path $Root "scripts\smoke_video_runtime.py"
            if (-not (Test-Path -LiteralPath $smokeVideo -PathType Leaf)) { throw "Packaged Video Agent render smoke script is missing: $smokeVideo" }
            Write-Step "Smoke-testing silent MP4 render against packaged Node/FFmpeg/Canvas assets"
            & $script:PythonPath $smokeVideo 2>&1 | Out-Host
            Assert-NativeSuccess "Packaged Video Agent silent MP4 smoke render"

            Write-Step "Smoke-testing the packaged Video Agent Worker process and health handshake"
            & $script:PythonPath $smokeWorker --install-root $coreInstallRoot 2>&1 | Out-Host
            Assert-NativeSuccess "Packaged Video Agent Worker process smoke test"
        } else {
            Write-Host "Packaged Video Agent render/Worker smoke checks skipped because -SkipVideoRuntimeProvisioning was explicitly supplied." -ForegroundColor Yellow
        }

        $env:OLEG_DESKDIVE_EXECUTABLE = Join-Path $coreInternal "tools\deskdive\deskdive.exe"
        Write-Step "Smoke-testing packaged DeskDive MCP initialize and tools/list"
        & $script:PythonPath $smokeDeskDive 2>&1 | Out-Host
        Assert-NativeSuccess "Packaged DeskDive MCP smoke test"

        $env:UIAX_BACKEND = "mock"
        $packagedUIAX = Join-Path $coreInternal "tools\uiax\uiax-server.exe"
        Write-Step "Smoke-testing packaged UIA-X MCP initialize and required tool discovery"
        & $script:PythonPath $smokeUIAX --executable $packagedUIAX 2>&1 | Out-Host
        Assert-NativeSuccess "Packaged UIA-X MCP smoke test"
    }
    finally {
        if ($null -eq $oldProjectRoot) { Remove-Item Env:OLEG_VIDEO_PROJECT_ROOT -ErrorAction SilentlyContinue }
        else { $env:OLEG_VIDEO_PROJECT_ROOT = $oldProjectRoot }
        if ($null -eq $oldRuntimeRoot) { Remove-Item Env:OLEG_VIDEO_RUNTIME_ROOT -ErrorAction SilentlyContinue }
        else { $env:OLEG_VIDEO_RUNTIME_ROOT = $oldRuntimeRoot }
        if ($null -eq $oldDeskDiveExe) { Remove-Item Env:OLEG_DESKDIVE_EXECUTABLE -ErrorAction SilentlyContinue }
        else { $env:OLEG_DESKDIVE_EXECUTABLE = $oldDeskDiveExe }
        if ($null -eq $oldUIAXBackend) { Remove-Item Env:UIAX_BACKEND -ErrorAction SilentlyContinue }
        else { $env:UIAX_BACKEND = $oldUIAXBackend }
    }

    return $runtimeAssets.ToArray()
}

function Invoke-FullBuild {
    param([string]$Root)
    $registry = Get-BuildRegistry -Root $Root
    if (-not (Test-Path -LiteralPath (Join-Path $Root "requirements-video.txt") -PathType Leaf)) {
        throw "Pinned Video Agent voice requirements are missing: requirements-video.txt"
    }

    $stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
    $dataRoot = Join-Path $env:LOCALAPPDATA "OlegAssistant"
    $script:BuildRoot = Join-Path (Join-Path $dataRoot "builds") $stamp
    $workRoot = Join-Path (Join-Path $dataRoot "build-work") $stamp
    $distRoot = Join-Path $script:BuildRoot "dist"
    New-Item -ItemType Directory -Force -Path $distRoot, $workRoot | Out-Null

    $files = New-Object System.Collections.Generic.List[object]
    $components = New-Object System.Collections.Generic.List[string]
    foreach ($module in @($registry.modules | Where-Object { $_.enabled -eq $true } | Sort-Object @{ Expression = { if ($null -eq $_.build_order) { 1000 } else { [int]$_.build_order } } }, id)) {
        $moduleId = [string]$module.id
        $moduleName = [string]$module.display_name
        $specPath = Join-Path $Root ([string]$module.spec)
        $moduleWork = Join-Path $workRoot $moduleId
        $expectedRelative = ([string]$module.expected_executable).Replace("/", [string][IO.Path]::DirectorySeparatorChar)
        $expectedPath = Join-Path $distRoot $expectedRelative

        Write-Step ("Building {0} from {1}" -f $moduleName, $module.spec)
        & $script:PythonPath -m PyInstaller --noconfirm --clean --distpath $distRoot --workpath $moduleWork $specPath 2>&1 | Out-Host
        Assert-NativeSuccess ("PyInstaller build for module " + $moduleId)

        if (-not (Test-Path -LiteralPath $expectedPath -PathType Leaf)) {
            throw ("Expected executable for module {0} was not produced: {1}" -f $moduleId, $expectedPath)
        }
        $item = Get-Item -LiteralPath $expectedPath
        $hash = Get-FileHash -LiteralPath $expectedPath -Algorithm SHA256
        $relativePath = $item.FullName.Substring($distRoot.Length).TrimStart([char[]]@([char]92, [char]47))
        $files.Add([ordered]@{
            module_id = $moduleId
            module_name = $moduleName
            path = $relativePath
            size_bytes = $item.Length
            sha256 = $hash.Hash.ToLowerInvariant()
        })
        $components.Add($moduleName)

        if (-not [string]::IsNullOrWhiteSpace([string]$module.bundle_into_core)) {
            $bundleDestination = Join-Path $Root ([string]$module.bundle_into_core)
            $bundleParent = Split-Path -Parent $bundleDestination
            New-Item -ItemType Directory -Force -Path $bundleParent | Out-Null
            $existingBundle = Get-Item -LiteralPath $bundleDestination -Force -ErrorAction SilentlyContinue
            if ($existingBundle -and ($existingBundle.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                throw "Refusing to replace a reparse-point module bundle: $bundleDestination"
            }

            $bundleStage = $bundleDestination + ".stage-" + $stamp
            $bundleBackup = $bundleDestination + ".backup-" + $stamp
            if (Test-Path -LiteralPath $bundleStage) { Remove-Item -LiteralPath $bundleStage -Recurse -Force }
            New-Item -ItemType Directory -Force -Path $bundleStage | Out-Null
            $bundleSource = Split-Path -Parent $expectedPath
            Copy-Item -Path (Join-Path $bundleSource "*") -Destination $bundleStage -Recurse -Force
            $stagedExecutable = Join-Path $bundleStage (Split-Path -Leaf $expectedPath)
            if (-not (Test-Path -LiteralPath $stagedExecutable -PathType Leaf)) {
                throw "Staged module executable is missing: $stagedExecutable"
            }

            if (Test-Path -LiteralPath $bundleBackup) { throw "Timestamped module backup already exists; refusing to overwrite it: $bundleBackup" }
            $hadBundle = Test-Path -LiteralPath $bundleDestination
            if ($hadBundle) { Move-Item -LiteralPath $bundleDestination -Destination $bundleBackup }
            try {
                Move-Item -LiteralPath $bundleStage -Destination $bundleDestination
            }
            catch {
                if (Test-Path -LiteralPath $bundleDestination) { Remove-Item -LiteralPath $bundleDestination -Recurse -Force }
                if ($hadBundle -and (Test-Path -LiteralPath $bundleBackup)) {
                    Move-Item -LiteralPath $bundleBackup -Destination $bundleDestination
                }
                throw
            }
            if ($hadBundle) {
                Write-Host ("Previous bundled module retained for rollback at: {0}" -f $bundleBackup) -ForegroundColor Yellow
            }
            Write-Host ("Staged {0} into Core package source: {1}" -f $moduleName, $bundleDestination) -ForegroundColor Green
        }
    }

    $bundledFiles = New-Object System.Collections.Generic.List[object]
    foreach ($module in @($registry.modules | Where-Object { $_.enabled -eq $true -and -not [string]::IsNullOrWhiteSpace([string]$_.bundle_into_core) })) {
        $coreInternal = Join-Path $distRoot "Олег\_internal"
        $embeddedPath = Join-Path (Join-Path $coreInternal ([string]$module.bundle_into_core)) (Split-Path -Leaf ([string]$module.expected_executable))
        if (-not (Test-Path -LiteralPath $embeddedPath -PathType Leaf)) {
            throw ("Core package is missing bundled module {0}: {1}" -f $module.id, $embeddedPath)
        }
        $embeddedItem = Get-Item -LiteralPath $embeddedPath
        $embeddedHash = Get-FileHash -LiteralPath $embeddedPath -Algorithm SHA256
        $embeddedRelative = $embeddedPath.Substring($distRoot.Length).TrimStart([char[]]@([char]92, [char]47))
        $bundledFiles.Add([ordered]@{
            module_id = [string]$module.id
            module_name = [string]$module.display_name
            path = $embeddedRelative
            size_bytes = $embeddedItem.Length
            sha256 = $embeddedHash.Hash.ToLowerInvariant()
        })
    }

    $runtimeAssets = Invoke-PackagedRuntimeVerification -Root $Root -DistRoot $distRoot

    $manifest = [ordered]@{
        product = [string]$registry.product
        build_id = $stamp
        created_utc = (Get-Date).ToUniversalTime().ToString("o")
        source_branch = (& git -C $Root branch --show-current 2>$null | Out-String).Trim()
        source_commit = (& git -C $Root rev-parse HEAD 2>$null | Out-String).Trim()
        python_version = (& $script:PythonPath --version 2>&1 | Out-String).Trim()
        registry_schema_version = $registry.schema_version
        video_runtime_status = $script:RuntimeProvisioningStatus
        deskdive_runtime_status = $script:DeskDiveProvisioningStatus
        uiax_runtime_status = $script:UIAXProvisioningStatus
        components = @($components.ToArray())
        executables = @($files.ToArray())
        bundled_executables = @($bundledFiles.ToArray())
        runtime_assets = @($runtimeAssets)
        runtime_note = "Video, DeskDive and UIA-X runtime provisioning statuses are recorded separately. A successful PyInstaller build alone is not a verified Windows release or GUI/worker acceptance."
    }
    $manifestPath = Join-Path $script:BuildRoot "build-manifest.json"
    $manifest | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $manifestPath -Encoding UTF8
    $hashManifest = Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256

    Write-Host ""
    Write-Host "BUILD CANDIDATE CREATED" -ForegroundColor Green
    Write-Host ("Output: {0}" -f $distRoot)
    Write-Host ("Manifest: {0}" -f $manifestPath)
    Write-Host ("Manifest SHA-256: {0}" -f $hashManifest.Hash.ToLowerInvariant())
    Write-Host ("Packaged modules: {0}" -f ($components -join ", "))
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
    $entries = @($manifest.executables) + @($manifest.bundled_executables) + @($manifest.runtime_assets)
    foreach ($entry in $entries) {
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
            if ($Action -eq "FullBuild" -or $Action -eq "Update") {
                Invoke-ProjectTests -Root $repoRoot
            } elseif ($Action -eq "Build") {
                Write-Host "Build action skips pytest. Use FullBuild or Update for test-gated builds." -ForegroundColor Yellow
            }
            Invoke-VideoRuntimeProvisioning -Root $repoRoot
            Invoke-DeskDiveProvisioning -Root $repoRoot
            Invoke-UIAXProvisioning -Root $repoRoot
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
) {
            throw "Could not determine source commit for the isolated build environment."
        }
    }
    $venvRoot = Join-Path $env:LOCALAPPDATA "OlegAssistant\build-env"
    $venv = Join-Path $venvRoot $commit
    $python = Join-Path $venv "Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $python)) {
        Write-Step "Creating isolated build environment"
        $basePython = Get-Python312
        & $basePython -m venv $venv
        Assert-NativeSuccess "Build virtual environment creation"
    }
    if (-not (Test-Path -LiteralPath $python)) { throw "Build virtual environment was not created: $python" }
    & $python -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version; assert sys.maxsize > 2**32, '64-bit Python is required'" 2>&1 | Out-Host
    Assert-NativeSuccess "Build environment Python version check"
    Write-Step "Installing repository-declared build and feature dependencies"
    & $python -m pip install --disable-pip-version-check --upgrade pip 2>&1 | Out-Host
    Assert-NativeSuccess "pip upgrade"
    $extras = (@($registry.python_extras) -join ",")
    $extraSpec = ".[" + $extras + "]"
    & $python -m pip install --disable-pip-version-check -e $extraSpec 2>&1 | Out-Host
    Assert-NativeSuccess ("Project dependency installation for extras: {0}" -f $extras)
    $coreProject = Join-Path $Root "oleg_core"
    if (Test-Path -LiteralPath (Join-Path $coreProject "pyproject.toml") -PathType Leaf) {
        $coreSpec = $coreProject + "[dev]"
        & $python -m pip install --disable-pip-version-check -e $coreSpec 2>&1 | Out-Host
        Assert-NativeSuccess "Oleg Core dependency installation"
    }
    $script:PythonPath = $python
}
function Invoke-ProjectTests {
    param([string]$Root)
    if ($SkipTests) { Write-Host "Tests skipped by explicit -SkipTests switch." -ForegroundColor Yellow; return }
    if (-not (Test-Path -LiteralPath (Join-Path $Root "tests"))) { Write-Host "No tests directory found; test step skipped." -ForegroundColor Yellow; return }
    Write-Step "Running automated test suite"
    & $script:PythonPath -m pytest -q 2>&1 | Out-Host
    Assert-NativeSuccess "pytest"
    $coreTests = Join-Path $Root "oleg_core"
    if (Test-Path -LiteralPath (Join-Path $coreTests "pyproject.toml") -PathType Leaf) {
        Write-Step "Running Oleg Core regression suite"
        Push-Location $coreTests
        try {
            & $script:PythonPath -m pytest -q 2>&1 | Out-Host
            Assert-NativeSuccess "Oleg Core pytest"
        }
        finally { Pop-Location }
    }
}

function Invoke-VideoRuntimeProvisioning {
    param([string]$Root)

    if ($SkipVideoRuntimeProvisioning) {
        Write-Host "Video runtime provisioning skipped by explicit -SkipVideoRuntimeProvisioning switch." -ForegroundColor Yellow
        $script:RuntimeProvisioningStatus = "skipped-by-user"
        return
    }

    $git = Get-CommandPath "git.exe"
    if (-not $git) { $git = Get-CommandPath "git" }
    if (-not $git) { throw "Git is required to initialize and patch the pinned Video Agent submodule." }
    $childShell = Get-CommandPath "pwsh.exe"
    if (-not $childShell) { $childShell = Get-CommandPath "powershell.exe" }
    if (-not $childShell) { throw "PowerShell executable was not found for isolated runtime setup scripts." }

    $submodule = Join-Path $Root "third_party\explainer-video"
    $filmEntry = Join-Path $submodule "skills\make\scripts\film\film.mjs"
    $patch = Join-Path $Root "patches\explainer-video\0001-configurable-ffmpeg-encoder.patch"
    if (-not (Test-Path -LiteralPath $patch -PathType Leaf)) {
        throw "Required encoder compatibility patch is missing: $patch"
    }

    $expectedModified = @(
        " M skills/make/scripts/film/film.mjs",
        " M skills/make/scripts/render.mjs"
    )
    $parentSubmoduleStatus = (& $git -C $Root submodule status -- third_party/explainer-video 2>&1 | Out-String).Trim()
    Assert-NativeSuccess "Pinned explainer-video submodule revision check"
    if ($parentSubmoduleStatus.StartsWith("U")) {
        throw "Explainer-video submodule has a merge conflict; resolve it before building."
    }
    $submoduleNeedsSync = (-not (Test-Path -LiteralPath $filmEntry -PathType Leaf)) -or $parentSubmoduleStatus.StartsWith("+") -or $parentSubmoduleStatus.StartsWith("-")
    if ($submoduleNeedsSync) {
        $submoduleStatus = @()
        if (Test-Path -LiteralPath (Join-Path $submodule ".git")) {
            $submoduleStatus = @(& $git -C $submodule status --porcelain)
            Assert-NativeSuccess "Explainer-video submodule worktree status before sync"
        }
        if ($submoduleStatus.Count -gt 0) {
            $actual = @($submoduleStatus | ForEach-Object { ([string]$_).TrimEnd() } | Sort-Object)
            $expected = @($expectedModified | Sort-Object)
            if (($actual -join "|") -ne ($expected -join "|")) {
                throw "Explainer-video submodule contains unrelated local changes; refusing to update its pinned revision."
            }
            & $git -C $submodule apply --reverse --check $patch 2>&1 | Out-Null
            Assert-NativeSuccess "Video Agent patch reverse preflight"
            & $git -C $submodule apply --reverse $patch 2>&1 | Out-Null
            Assert-NativeSuccess "Video Agent patch rollback before submodule sync"
        }
        Write-Step "Synchronizing the pinned explainer-video submodule revision"
        & $git -C $Root submodule update --init --recursive -- third_party/explainer-video 2>&1 | Out-Null
        Assert-NativeSuccess "Explainer-video submodule synchronization"
    }
    if (-not (Test-Path -LiteralPath $filmEntry -PathType Leaf)) {
        throw "Pinned explainer-video submodule is unavailable: $submodule"
    }
    $submoduleStatus = @(& $git -C $submodule status --porcelain)
    Assert-NativeSuccess "Explainer-video submodule status"
    if ($submoduleStatus.Count -gt 0) {
        $actual = @($submoduleStatus | ForEach-Object { ([string]$_).TrimEnd() } | Sort-Object)
        $expected = @($expectedModified | Sort-Object)
        if (($actual -join "|") -ne ($expected -join "|")) {
            throw "Explainer-video submodule contains unrelated local changes. Runtime provisioning stopped without modifying them."
        }
    }

    & $git -C $submodule apply --check $patch 2>&1 | Out-Null
    $patchCheck = $LASTEXITCODE
    if ($patchCheck -eq 0) {
        Write-Step "Applying the pinned Windows FFmpeg encoder compatibility patch"
        & $git -C $submodule apply $patch 2>&1 | Out-Null
        Assert-NativeSuccess "Explainer-video encoder patch application"
    } else {
        & $git -C $submodule apply --reverse --check $patch 2>&1 | Out-Null
        $reverseCheck = $LASTEXITCODE
        if ($reverseCheck -ne 0) {
            throw "Encoder patch is neither cleanly applicable nor already applied. Manual submodule review is required."
        }
        Write-Host "Encoder compatibility patch is already applied." -ForegroundColor Green
    }

    $toolsRoot = Join-Path $Root "tools"
    $node = Join-Path $toolsRoot "node26\node.exe"
    $ffmpeg = Join-Path $toolsRoot "ffmpeg\bin\ffmpeg.exe"
    $ffprobe = Join-Path $toolsRoot "ffmpeg\bin\ffprobe.exe"
    $canvasRoot = Join-Path $toolsRoot "video-node-cache\canvas"
    $canvasEntry = Join-Path $canvasRoot "node_modules\@napi-rs\canvas\index.js"
    $runtimeManifest = Join-Path $toolsRoot "VIDEO_RUNTIME_MANIFEST_RU_EN.txt"
    $runtimeReady = $true
    foreach ($required in @($node, $ffmpeg, $ffprobe, $canvasEntry, $runtimeManifest)) {
        if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { $runtimeReady = $false }
    }

    if ($runtimeReady) {
        $nodeVersion = (& $node --version 2>&1 | Out-String).Trim()
        if ($LASTEXITCODE -ne 0 -or $nodeVersion -ne "v26.15.1") { $runtimeReady = $false }
        $ffmpegEncoders = (& $ffmpeg -hide_banner -encoders 2>&1 | Out-String)
        if ($LASTEXITCODE -ne 0 -or $ffmpegEncoders -notmatch "h264_mf") { $runtimeReady = $false }
        if ($runtimeReady) {
            Push-Location $canvasRoot
            try {
                $canvasCheck = (& $node -e "const c=require('@napi-rs/canvas'); console.log(c.createCanvas(16,16).width)" 2>&1 | Out-String).Trim()
                if ($LASTEXITCODE -ne 0 -or $canvasCheck -ne "16") { $runtimeReady = $false }
            } finally { Pop-Location }
        }
    }

    if (-not $runtimeReady) {
        $provisioner = Join-Path $Root "scripts\provision_video_bundle.ps1"
        if (-not (Test-Path -LiteralPath $provisioner -PathType Leaf)) { throw "Video runtime provisioner is missing: $provisioner" }
        Write-Step "Provisioning pinned Node.js, LGPL FFmpeg and Canvas runtimes"
        & $childShell -NoProfile -ExecutionPolicy Bypass -File $provisioner -Target Repo
        Assert-NativeSuccess "Video runtime bundle provisioning"
    } else {
        Write-Host "Pinned Node.js, FFmpeg and Canvas runtimes already pass preflight; download/provisioning skipped." -ForegroundColor Green
    }

    $voiceSetup = Join-Path $Root "scripts\setup_video_runtime.ps1"
    if (-not (Test-Path -LiteralPath $voiceSetup -PathType Leaf)) { throw "Video Agent voice runtime setup script is missing: $voiceSetup" }
    Write-Step "Checking/installing the isolated pinned Video Agent voice runtime"
    & $childShell -NoProfile -ExecutionPolicy Bypass -File $voiceSetup
    Assert-NativeSuccess "Video Agent voice runtime setup"

    $smoke = Join-Path $Root "scripts\smoke_video_runtime.py"
    if (-not (Test-Path -LiteralPath $smoke -PathType Leaf)) { throw "Video Agent runtime smoke test is missing: $smoke" }
    Write-Step "Running a short silent Video Agent render smoke test"
    & $script:PythonPath $smoke 2>&1 | Out-Host
    Assert-NativeSuccess "Video Agent runtime smoke render"
    $script:RuntimeProvisioningStatus = "provisioned-and-smoke-tested"
}


function Invoke-DeskDiveProvisioning {
    param([string]$Root)

    $version = "v0.5.2"
    $archiveName = "deskdive-x86_64-pc-windows-msvc.zip"
    $downloadUrl = "https://github.com/lymvista/DeskDive/releases/download/$version/$archiveName"
    $expectedArchiveSha256 = "87f4403df4c82e10c890abe1c32ebd64fa3e3fb4b57b97002eb52a923bbed8b1"
    $toolsRoot = Join-Path $Root "tools"
    $destination = Join-Path $toolsRoot "deskdive"
    $executable = Join-Path $destination "deskdive.exe"
    $manifestPath = Join-Path $destination "deskdive.manifest.json"
    $ready = $false

    if ((Test-Path -LiteralPath $executable -PathType Leaf) -and (Test-Path -LiteralPath $manifestPath -PathType Leaf)) {
        try {
            $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
            $actualExeHash = (Get-FileHash -LiteralPath $executable -Algorithm SHA256).Hash.ToLowerInvariant()
            $ready = ($manifest.version -eq $version -and
                $manifest.archive_sha256 -eq $expectedArchiveSha256 -and
                $manifest.executable_sha256 -eq $actualExeHash)
        } catch {
            $ready = $false
        }
    }

    if (-not $ready) {
        $tempRoot = Join-Path $env:TEMP ("OlegDeskDiveSetup-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ"))
        New-Item -ItemType Directory -Force -Path $tempRoot, $toolsRoot | Out-Null
        $archivePath = Join-Path $tempRoot $archiveName
        $extractRoot = Join-Path $tempRoot "extract"
        Write-Step "Downloading and verifying pinned DeskDive $version runtime"
        Invoke-WebRequest -Uri $downloadUrl -OutFile $archivePath -UseBasicParsing
        $actualArchiveSha256 = (Get-FileHash -LiteralPath $archivePath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actualArchiveSha256 -ne $expectedArchiveSha256) {
            throw "DeskDive archive SHA-256 mismatch: expected $expectedArchiveSha256, got $actualArchiveSha256"
        }
        Expand-Archive -LiteralPath $archivePath -DestinationPath $extractRoot -Force
        $executables = @(Get-ChildItem -LiteralPath $extractRoot -Recurse -File -Filter "deskdive.exe")
        if ($executables.Count -ne 1 -or $executables[0].Length -le 0) {
            throw "Expected exactly one non-empty deskdive.exe in the verified release archive."
        }

        $stage = $destination + ".stage-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
        $backup = $destination + ".backup-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
        if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
        if (Test-Path -LiteralPath $backup) { throw "DeskDive backup path already exists; refusing to overwrite it: $backup" }
        New-Item -ItemType Directory -Force -Path $stage | Out-Null
        Copy-Item -LiteralPath $executables[0].FullName -Destination (Join-Path $stage "deskdive.exe") -Force
        $stagedHash = (Get-FileHash -LiteralPath (Join-Path $stage "deskdive.exe") -Algorithm SHA256).Hash.ToLowerInvariant()
        $metadata = [ordered]@{
            version = $version
            download_url = $downloadUrl
            archive_sha256 = $expectedArchiveSha256
            executable_sha256 = $stagedHash
            created_utc = (Get-Date).ToUniversalTime().ToString("o")
        }
        $metadata | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $stage "deskdive.manifest.json") -Encoding UTF8

        $existing = Get-Item -LiteralPath $destination -Force -ErrorAction SilentlyContinue
        if ($existing -and ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Refusing to replace a reparse-point DeskDive directory: $destination"
        }
        $hadDestination = Test-Path -LiteralPath $destination
        if ($hadDestination) { Move-Item -LiteralPath $destination -Destination $backup }
        try {
            Move-Item -LiteralPath $stage -Destination $destination
        } catch {
            if (Test-Path -LiteralPath $destination) { Remove-Item -LiteralPath $destination -Recurse -Force }
            if ($hadDestination -and (Test-Path -LiteralPath $backup)) {
                Move-Item -LiteralPath $backup -Destination $destination
            }
            throw
        }
        if ($hadDestination) {
            Write-Host ("Previous DeskDive runtime retained for rollback at: {0}" -f $backup) -ForegroundColor Yellow
        }
        Remove-Item -LiteralPath $tempRoot -Recurse -Force
    } else {
        Write-Host "Pinned DeskDive $version already passes manifest and executable SHA-256 checks; download skipped." -ForegroundColor Green
    }

    $smoke = Join-Path $Root "scripts\smoke_deskdive_mcp.py"
    if (-not (Test-Path -LiteralPath $smoke -PathType Leaf)) { throw "DeskDive MCP smoke test is missing: $smoke" }
    Write-Step "Verifying DeskDive MCP initialize and required tool discovery"
    & $script:PythonPath $smoke 2>&1 | Out-Host
    Assert-NativeSuccess "DeskDive MCP initialize/tools-list smoke test"
    $script:DeskDiveProvisioningStatus = "provisioned-and-mcp-smoke-tested"
}


function Invoke-UIAXProvisioning {
    param([string]$Root)

    $sidecar = Join-Path $Root "tools\uiax\uiax-server.exe"
    $setup = Join-Path $Root "scripts\setup_uiax.ps1"
    $smoke = Join-Path $Root "scripts\smoke_uiax_mcp.py"
    if (-not (Test-Path -LiteralPath $smoke -PathType Leaf)) {
        throw "UIA-X MCP smoke script is missing: $smoke"
    }

    if (-not (Test-Path -LiteralPath $sidecar -PathType Leaf)) {
        if (-not (Test-Path -LiteralPath $setup -PathType Leaf)) {
            throw "UIA-X provisioner is missing: $setup"
        }
        $childShell = Get-CommandPath "pwsh.exe"
        if (-not $childShell) { $childShell = Get-CommandPath "powershell.exe" }
        if (-not $childShell) { throw "PowerShell executable was not found for UIA-X setup." }

        Write-Step "Building the pinned UIA-X MCP sidecar"
        & $childShell -NoProfile -ExecutionPolicy Bypass -File $setup -PythonPath $script:PythonPath -TargetRoot $Root
        Assert-NativeSuccess "UIA-X sidecar provisioning"
    }

    if (-not (Test-Path -LiteralPath $sidecar -PathType Leaf)) {
        throw "UIA-X sidecar was not produced: $sidecar"
    }

    Write-Step "Verifying UIA-X MCP initialize and required tool discovery"
    & $script:PythonPath $smoke --executable $sidecar 2>&1 | Out-Host
    Assert-NativeSuccess "UIA-X MCP initialize/tools-list smoke test"
    $script:UIAXProvisioningStatus = "provisioned-and-mcp-smoke-tested"
}

function Invoke-PackagedRuntimeVerification {
    param([string]$Root, [string]$DistRoot)

    $coreInstallRoot = Join-Path $DistRoot "Олег"
    $coreInternal = Join-Path $coreInstallRoot "_internal"
    $requiredRelative = @(
        "Олег/_internal/tools/deskdive/deskdive.exe",
        "Олег/_internal/tools/deskdive/deskdive.manifest.json",
        "Олег/_internal/tools/uiax/uiax-server.exe",
        "Олег/_internal/app/skills/video_agent/voice_pipeline.py",
        "Олег/_internal/tools/video-agent-worker/_internal/app/skills/video_agent/voice_pipeline.py"
    )
    if (-not $SkipVideoRuntimeProvisioning) {
        $requiredRelative += @(
            "Олег/_internal/tools/node26/node.exe",
            "Олег/_internal/tools/ffmpeg/bin/ffmpeg.exe",
            "Олег/_internal/tools/ffmpeg/bin/ffprobe.exe",
            "Олег/_internal/tools/ffmpeg/LICENSE.txt",
            "Олег/_internal/tools/ffmpeg/NOTICE_RU_EN.txt",
            "Олег/_internal/tools/VIDEO_RUNTIME_MANIFEST_RU_EN.txt",
            "Олег/_internal/tools/video-node-cache/canvas/node_modules/@napi-rs/canvas/index.js",
            "Олег/_internal/third_party/explainer-video/skills/make/scripts/film/film.mjs",
            "Олег/_internal/scripts/provision_video_bundle.ps1",
            "Олег/_internal/scripts/setup_video_runtime.ps1",
            "Олег/_internal/runtime/video-canvas/package-lock.json",
            "Олег/_internal/docs/VIDEO_RUNTIME_LICENSES_RU_EN.md",
            "Олег/_internal/docs/DEV29_USER_HANDOFF_RU_EN.md",
            "Олег/_internal/docs/DEV29_CONCEPT_COMPARISON_RU_EN.md"
        )
    }

    $runtimeAssets = New-Object System.Collections.Generic.List[object]
    foreach ($relative in $requiredRelative) {
        $normalized = $relative.Replace("/", [string][IO.Path]::DirectorySeparatorChar)
        $path = Join-Path $DistRoot $normalized
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
            throw "Packaged Oleg runtime asset is missing: $path"
        }
        $item = Get-Item -LiteralPath $path
        $hash = Get-FileHash -LiteralPath $path -Algorithm SHA256
        $runtimeAssets.Add([ordered]@{
            path = $relative
            size_bytes = $item.Length
            sha256 = $hash.Hash.ToLowerInvariant()
        })
    }

    $smokeWorker = Join-Path $Root "scripts\smoke_video_worker_process.py"
    $smokeDeskDive = Join-Path $Root "scripts\smoke_deskdive_mcp.py"
    if (-not (Test-Path -LiteralPath $smokeDeskDive -PathType Leaf)) { throw "Packaged DeskDive smoke script is missing: $smokeDeskDive" }
    if (-not (Test-Path -LiteralPath $smokeUIAX -PathType Leaf)) { throw "Packaged UIA-X smoke script is missing: $smokeUIAX" }
    if (-not $SkipVideoRuntimeProvisioning -and -not (Test-Path -LiteralPath $smokeWorker -PathType Leaf)) {
        throw "Packaged Video Agent Worker smoke script is missing: $smokeWorker"
    }

    $oldProjectRoot = $env:OLEG_VIDEO_PROJECT_ROOT
    $oldRuntimeRoot = $env:OLEG_VIDEO_RUNTIME_ROOT
    $oldDeskDiveExe = $env:OLEG_DESKDIVE_EXECUTABLE
    $oldUIAXBackend = $env:UIAX_BACKEND
    try {
        if (-not $SkipVideoRuntimeProvisioning) {
            $env:OLEG_VIDEO_PROJECT_ROOT = $coreInternal
            $env:OLEG_VIDEO_RUNTIME_ROOT = $coreInternal
            $smokeVideo = Join-Path $Root "scripts\smoke_video_runtime.py"
            if (-not (Test-Path -LiteralPath $smokeVideo -PathType Leaf)) { throw "Packaged Video Agent render smoke script is missing: $smokeVideo" }
            Write-Step "Smoke-testing silent MP4 render against packaged Node/FFmpeg/Canvas assets"
            & $script:PythonPath $smokeVideo 2>&1 | Out-Host
            Assert-NativeSuccess "Packaged Video Agent silent MP4 smoke render"

            Write-Step "Smoke-testing the packaged Video Agent Worker process and health handshake"
            & $script:PythonPath $smokeWorker --install-root $coreInstallRoot 2>&1 | Out-Host
            Assert-NativeSuccess "Packaged Video Agent Worker process smoke test"
        } else {
            Write-Host "Packaged Video Agent render/Worker smoke checks skipped because -SkipVideoRuntimeProvisioning was explicitly supplied." -ForegroundColor Yellow
        }

        $env:OLEG_DESKDIVE_EXECUTABLE = Join-Path $coreInternal "tools\deskdive\deskdive.exe"
        Write-Step "Smoke-testing packaged DeskDive MCP initialize and tools/list"
        & $script:PythonPath $smokeDeskDive 2>&1 | Out-Host
        Assert-NativeSuccess "Packaged DeskDive MCP smoke test"

        $env:UIAX_BACKEND = "mock"
        $packagedUIAX = Join-Path $coreInternal "tools\uiax\uiax-server.exe"
        Write-Step "Smoke-testing packaged UIA-X MCP initialize and required tool discovery"
        & $script:PythonPath $smokeUIAX --executable $packagedUIAX 2>&1 | Out-Host
        Assert-NativeSuccess "Packaged UIA-X MCP smoke test"
    }
    finally {
        if ($null -eq $oldProjectRoot) { Remove-Item Env:OLEG_VIDEO_PROJECT_ROOT -ErrorAction SilentlyContinue }
        else { $env:OLEG_VIDEO_PROJECT_ROOT = $oldProjectRoot }
        if ($null -eq $oldRuntimeRoot) { Remove-Item Env:OLEG_VIDEO_RUNTIME_ROOT -ErrorAction SilentlyContinue }
        else { $env:OLEG_VIDEO_RUNTIME_ROOT = $oldRuntimeRoot }
        if ($null -eq $oldDeskDiveExe) { Remove-Item Env:OLEG_DESKDIVE_EXECUTABLE -ErrorAction SilentlyContinue }
        else { $env:OLEG_DESKDIVE_EXECUTABLE = $oldDeskDiveExe }
        if ($null -eq $oldUIAXBackend) { Remove-Item Env:UIAX_BACKEND -ErrorAction SilentlyContinue }
        else { $env:UIAX_BACKEND = $oldUIAXBackend }
    }

    return $runtimeAssets.ToArray()
}

function Invoke-FullBuild {
    param([string]$Root)
    $registry = Get-BuildRegistry -Root $Root
    if (-not (Test-Path -LiteralPath (Join-Path $Root "requirements-video.txt") -PathType Leaf)) {
        throw "Pinned Video Agent voice requirements are missing: requirements-video.txt"
    }

    $stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
    $dataRoot = Join-Path $env:LOCALAPPDATA "OlegAssistant"
    $script:BuildRoot = Join-Path (Join-Path $dataRoot "builds") $stamp
    $workRoot = Join-Path (Join-Path $dataRoot "build-work") $stamp
    $distRoot = Join-Path $script:BuildRoot "dist"
    New-Item -ItemType Directory -Force -Path $distRoot, $workRoot | Out-Null

    $files = New-Object System.Collections.Generic.List[object]
    $components = New-Object System.Collections.Generic.List[string]
    foreach ($module in @($registry.modules | Where-Object { $_.enabled -eq $true } | Sort-Object @{ Expression = { if ($null -eq $_.build_order) { 1000 } else { [int]$_.build_order } } }, id)) {
        $moduleId = [string]$module.id
        $moduleName = [string]$module.display_name
        $specPath = Join-Path $Root ([string]$module.spec)
        $moduleWork = Join-Path $workRoot $moduleId
        $expectedRelative = ([string]$module.expected_executable).Replace("/", [string][IO.Path]::DirectorySeparatorChar)
        $expectedPath = Join-Path $distRoot $expectedRelative

        Write-Step ("Building {0} from {1}" -f $moduleName, $module.spec)
        & $script:PythonPath -m PyInstaller --noconfirm --clean --distpath $distRoot --workpath $moduleWork $specPath 2>&1 | Out-Host
        Assert-NativeSuccess ("PyInstaller build for module " + $moduleId)

        if (-not (Test-Path -LiteralPath $expectedPath -PathType Leaf)) {
            throw ("Expected executable for module {0} was not produced: {1}" -f $moduleId, $expectedPath)
        }
        $item = Get-Item -LiteralPath $expectedPath
        $hash = Get-FileHash -LiteralPath $expectedPath -Algorithm SHA256
        $relativePath = $item.FullName.Substring($distRoot.Length).TrimStart([char[]]@([char]92, [char]47))
        $files.Add([ordered]@{
            module_id = $moduleId
            module_name = $moduleName
            path = $relativePath
            size_bytes = $item.Length
            sha256 = $hash.Hash.ToLowerInvariant()
        })
        $components.Add($moduleName)

        if (-not [string]::IsNullOrWhiteSpace([string]$module.bundle_into_core)) {
            $bundleDestination = Join-Path $Root ([string]$module.bundle_into_core)
            $bundleParent = Split-Path -Parent $bundleDestination
            New-Item -ItemType Directory -Force -Path $bundleParent | Out-Null
            $existingBundle = Get-Item -LiteralPath $bundleDestination -Force -ErrorAction SilentlyContinue
            if ($existingBundle -and ($existingBundle.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                throw "Refusing to replace a reparse-point module bundle: $bundleDestination"
            }

            $bundleStage = $bundleDestination + ".stage-" + $stamp
            $bundleBackup = $bundleDestination + ".backup-" + $stamp
            if (Test-Path -LiteralPath $bundleStage) { Remove-Item -LiteralPath $bundleStage -Recurse -Force }
            New-Item -ItemType Directory -Force -Path $bundleStage | Out-Null
            $bundleSource = Split-Path -Parent $expectedPath
            Copy-Item -Path (Join-Path $bundleSource "*") -Destination $bundleStage -Recurse -Force
            $stagedExecutable = Join-Path $bundleStage (Split-Path -Leaf $expectedPath)
            if (-not (Test-Path -LiteralPath $stagedExecutable -PathType Leaf)) {
                throw "Staged module executable is missing: $stagedExecutable"
            }

            if (Test-Path -LiteralPath $bundleBackup) { throw "Timestamped module backup already exists; refusing to overwrite it: $bundleBackup" }
            $hadBundle = Test-Path -LiteralPath $bundleDestination
            if ($hadBundle) { Move-Item -LiteralPath $bundleDestination -Destination $bundleBackup }
            try {
                Move-Item -LiteralPath $bundleStage -Destination $bundleDestination
            }
            catch {
                if (Test-Path -LiteralPath $bundleDestination) { Remove-Item -LiteralPath $bundleDestination -Recurse -Force }
                if ($hadBundle -and (Test-Path -LiteralPath $bundleBackup)) {
                    Move-Item -LiteralPath $bundleBackup -Destination $bundleDestination
                }
                throw
            }
            if ($hadBundle) {
                Write-Host ("Previous bundled module retained for rollback at: {0}" -f $bundleBackup) -ForegroundColor Yellow
            }
            Write-Host ("Staged {0} into Core package source: {1}" -f $moduleName, $bundleDestination) -ForegroundColor Green
        }
    }

    $bundledFiles = New-Object System.Collections.Generic.List[object]
    foreach ($module in @($registry.modules | Where-Object { $_.enabled -eq $true -and -not [string]::IsNullOrWhiteSpace([string]$_.bundle_into_core) })) {
        $coreInternal = Join-Path $distRoot "Олег\_internal"
        $embeddedPath = Join-Path (Join-Path $coreInternal ([string]$module.bundle_into_core)) (Split-Path -Leaf ([string]$module.expected_executable))
        if (-not (Test-Path -LiteralPath $embeddedPath -PathType Leaf)) {
            throw ("Core package is missing bundled module {0}: {1}" -f $module.id, $embeddedPath)
        }
        $embeddedItem = Get-Item -LiteralPath $embeddedPath
        $embeddedHash = Get-FileHash -LiteralPath $embeddedPath -Algorithm SHA256
        $embeddedRelative = $embeddedPath.Substring($distRoot.Length).TrimStart([char[]]@([char]92, [char]47))
        $bundledFiles.Add([ordered]@{
            module_id = [string]$module.id
            module_name = [string]$module.display_name
            path = $embeddedRelative
            size_bytes = $embeddedItem.Length
            sha256 = $embeddedHash.Hash.ToLowerInvariant()
        })
    }

    $runtimeAssets = Invoke-PackagedRuntimeVerification -Root $Root -DistRoot $distRoot

    $manifest = [ordered]@{
        product = [string]$registry.product
        build_id = $stamp
        created_utc = (Get-Date).ToUniversalTime().ToString("o")
        source_branch = (& git -C $Root branch --show-current 2>$null | Out-String).Trim()
        source_commit = (& git -C $Root rev-parse HEAD 2>$null | Out-String).Trim()
        python_version = (& $script:PythonPath --version 2>&1 | Out-String).Trim()
        registry_schema_version = $registry.schema_version
        video_runtime_status = $script:RuntimeProvisioningStatus
        deskdive_runtime_status = $script:DeskDiveProvisioningStatus
        uiax_runtime_status = $script:UIAXProvisioningStatus
        components = @($components.ToArray())
        executables = @($files.ToArray())
        bundled_executables = @($bundledFiles.ToArray())
        runtime_assets = @($runtimeAssets)
        runtime_note = "Video, DeskDive and UIA-X runtime provisioning statuses are recorded separately. A successful PyInstaller build alone is not a verified Windows release or GUI/worker acceptance."
    }
    $manifestPath = Join-Path $script:BuildRoot "build-manifest.json"
    $manifest | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $manifestPath -Encoding UTF8
    $hashManifest = Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256

    Write-Host ""
    Write-Host "BUILD CANDIDATE CREATED" -ForegroundColor Green
    Write-Host ("Output: {0}" -f $distRoot)
    Write-Host ("Manifest: {0}" -f $manifestPath)
    Write-Host ("Manifest SHA-256: {0}" -f $hashManifest.Hash.ToLowerInvariant())
    Write-Host ("Packaged modules: {0}" -f ($components -join ", "))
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
    $entries = @($manifest.executables) + @($manifest.bundled_executables) + @($manifest.runtime_assets)
    foreach ($entry in $entries) {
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
            if ($Action -eq "FullBuild" -or $Action -eq "Update") {
                Invoke-ProjectTests -Root $repoRoot
            } elseif ($Action -eq "Build") {
                Write-Host "Build action skips pytest. Use FullBuild or Update for test-gated builds." -ForegroundColor Yellow
            }
            Invoke-VideoRuntimeProvisioning -Root $repoRoot
            Invoke-DeskDiveProvisioning -Root $repoRoot
            Invoke-UIAXProvisioning -Root $repoRoot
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
) { throw "Could not resolve a full source commit SHA." }

        $status = @(& $git status --porcelain)
        Assert-NativeSuccess "Source worktree status"
        if ($status.Count -gt 0) {
            $allowedSubmodulePatch = $false
            if ($status.Count -eq 1 -and ([string]$status[0]).TrimEnd() -eq " m third_party/explainer-video") {
                $submoduleRoot = Join-Path $SourceRoot "third_party\explainer-video"
                $submoduleStatus = @(& $git -C $submoduleRoot status --porcelain)
                Assert-NativeSuccess "Source Video Agent submodule status"
                $expected = @(
                    " M skills/make/scripts/film/film.mjs",
                    " M skills/make/scripts/render.mjs"
                ) | Sort-Object
                $actual = @($submoduleStatus | ForEach-Object { ([string]$_).TrimEnd() } | Sort-Object)
                $allowedSubmodulePatch = (($actual -join "|") -eq ($expected -join "|"))
            }
            if (-not $allowedSubmodulePatch) {
                throw "Source checkout contains local changes outside the known pinned Video Agent patch. Commit or preserve them before building."
            }
            Write-Host "Only the known pinned Video Agent patch is present in the source checkout; the isolated worktree will be created from the committed submodule revision." -ForegroundColor Yellow
        }

        $workspaceParent = Join-Path $env:LOCALAPPDATA "OlegAssistant\source-workspaces"
        New-Item -ItemType Directory -Force -Path $workspaceParent | Out-Null
        $stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
        $workspace = Join-Path $workspaceParent ("oleg-" + $commit.Substring(0, 12) + "-" + $stamp)

        $script:SourceRoot = $SourceRoot
        $script:SourceBranch = $branch
        $script:SourceCommit = $commit
        $script:WorkspacePath = $workspace

        Write-Step ("Creating isolated Git worktree for {0} ({1})" -f $branch, $commit.Substring(0, 12))
        & $git worktree add --detach $workspace $commit 2>&1 | Out-Host
        Assert-NativeSuccess "Isolated source worktree creation"

        Write-Step "Initializing pinned Git submodules in the isolated workspace"
        & $git -C $workspace submodule update --init --recursive 2>&1 | Out-Host
        Assert-NativeSuccess "Isolated Git submodule initialization"

        return $workspace
    }
    finally { Pop-Location }
}

function Remove-BuildWorkspace {
    if ([string]::IsNullOrWhiteSpace([string]$script:WorkspacePath) -or
        [string]::IsNullOrWhiteSpace([string]$script:SourceRoot)) { return }

    $workspaceParent = [IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA "OlegAssistant\source-workspaces"))
    $workspace = [IO.Path]::GetFullPath($script:WorkspacePath)
    $prefix = $workspaceParent.TrimEnd([char]92, [char]47) + [IO.Path]::DirectorySeparatorChar
    if (-not $workspace.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
        Write-Warning "Refusing to remove a build workspace outside the managed workspace directory: $workspace"
        return
    }

    $git = Get-CommandPath "git.exe"
    if (-not $git) { $git = Get-CommandPath "git" }
    if (-not $git) { Write-Warning "Git is unavailable; isolated build workspace was retained: $workspace"; return }

    Push-Location $script:SourceRoot
    try {
        & $git worktree remove --force $workspace 2>&1 | Out-Host
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "Could not remove isolated build workspace; it was retained for manual inspection: $workspace"
        } else {
            Write-Host ("Removed isolated build workspace: {0}" -f $workspace) -ForegroundColor Green
            $script:WorkspacePath = $null
        }
    }
    finally { Pop-Location }
}

function Get-Python312 {
    $launcher = Get-CommandPath "py.exe"
    if ($launcher) {
        & $launcher -3.12 -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version; assert sys.maxsize > 2**32, '64-bit Python is required'" 2>&1 | Out-Host
        Assert-NativeSuccess "Python 3.12 launcher check"
        return (& $launcher -3.12 -c "import sys; print(sys.executable)").Trim()
    }
    $python = Get-CommandPath "python.exe"
    if (-not $python) { $python = Get-CommandPath "python" }
    if (-not $python) { throw "Python 3.12 x64 is required. Install it with the Python Launcher." }
    & $python -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version; assert sys.maxsize > 2**32, '64-bit Python is required'" 2>&1 | Out-Host
    Assert-NativeSuccess "Python 3.12 version check"
    return $python
}
function Initialize-BuildEnvironment {
    param([string]$Root)
    $registry = Get-BuildRegistry -Root $Root
    $venv = Join-Path $Root ".build-venv"
    $python = Join-Path $venv "Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $python)) {
        Write-Step "Creating isolated build environment"
        $basePython = Get-Python312
        & $basePython -m venv $venv
        Assert-NativeSuccess "Build virtual environment creation"
    }
    if (-not (Test-Path -LiteralPath $python)) { throw "Build virtual environment was not created: $python" }
    & $python -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version; assert sys.maxsize > 2**32, '64-bit Python is required'" 2>&1 | Out-Host
    Assert-NativeSuccess "Build environment Python version check"
    Write-Step "Installing repository-declared build and feature dependencies"
    & $python -m pip install --disable-pip-version-check --upgrade pip 2>&1 | Out-Host
    Assert-NativeSuccess "pip upgrade"
    $extras = (@($registry.python_extras) -join ",")
    $extraSpec = ".[" + $extras + "]"
    & $python -m pip install --disable-pip-version-check -e $extraSpec 2>&1 | Out-Host
    Assert-NativeSuccess ("Project dependency installation for extras: {0}" -f $extras)
    $coreProject = Join-Path $Root "oleg_core"
    if (Test-Path -LiteralPath (Join-Path $coreProject "pyproject.toml") -PathType Leaf) {
        $coreSpec = $coreProject + "[dev]"
        & $python -m pip install --disable-pip-version-check -e $coreSpec 2>&1 | Out-Host
        Assert-NativeSuccess "Oleg Core dependency installation"
    }
    $script:PythonPath = $python
}
function Invoke-ProjectTests {
    param([string]$Root)
    if ($SkipTests) { Write-Host "Tests skipped by explicit -SkipTests switch." -ForegroundColor Yellow; return }
    if (-not (Test-Path -LiteralPath (Join-Path $Root "tests"))) { Write-Host "No tests directory found; test step skipped." -ForegroundColor Yellow; return }
    Write-Step "Running automated test suite"
    & $script:PythonPath -m pytest -q 2>&1 | Out-Host
    Assert-NativeSuccess "pytest"
    $coreTests = Join-Path $Root "oleg_core"
    if (Test-Path -LiteralPath (Join-Path $coreTests "pyproject.toml") -PathType Leaf) {
        Write-Step "Running Oleg Core regression suite"
        Push-Location $coreTests
        try {
            & $script:PythonPath -m pytest -q 2>&1 | Out-Host
            Assert-NativeSuccess "Oleg Core pytest"
        }
        finally { Pop-Location }
    }
}

function Invoke-VideoRuntimeProvisioning {
    param([string]$Root)

    if ($SkipVideoRuntimeProvisioning) {
        Write-Host "Video runtime provisioning skipped by explicit -SkipVideoRuntimeProvisioning switch." -ForegroundColor Yellow
        $script:RuntimeProvisioningStatus = "skipped-by-user"
        return
    }

    $git = Get-CommandPath "git.exe"
    if (-not $git) { $git = Get-CommandPath "git" }
    if (-not $git) { throw "Git is required to initialize and patch the pinned Video Agent submodule." }
    $childShell = Get-CommandPath "pwsh.exe"
    if (-not $childShell) { $childShell = Get-CommandPath "powershell.exe" }
    if (-not $childShell) { throw "PowerShell executable was not found for isolated runtime setup scripts." }

    $submodule = Join-Path $Root "third_party\explainer-video"
    $filmEntry = Join-Path $submodule "skills\make\scripts\film\film.mjs"
    $patch = Join-Path $Root "patches\explainer-video\0001-configurable-ffmpeg-encoder.patch"
    if (-not (Test-Path -LiteralPath $patch -PathType Leaf)) {
        throw "Required encoder compatibility patch is missing: $patch"
    }

    $expectedModified = @(
        " M skills/make/scripts/film/film.mjs",
        " M skills/make/scripts/render.mjs"
    )
    $parentSubmoduleStatus = (& $git -C $Root submodule status -- third_party/explainer-video 2>&1 | Out-String).Trim()
    Assert-NativeSuccess "Pinned explainer-video submodule revision check"
    if ($parentSubmoduleStatus.StartsWith("U")) {
        throw "Explainer-video submodule has a merge conflict; resolve it before building."
    }
    $submoduleNeedsSync = (-not (Test-Path -LiteralPath $filmEntry -PathType Leaf)) -or $parentSubmoduleStatus.StartsWith("+") -or $parentSubmoduleStatus.StartsWith("-")
    if ($submoduleNeedsSync) {
        $submoduleStatus = @()
        if (Test-Path -LiteralPath (Join-Path $submodule ".git")) {
            $submoduleStatus = @(& $git -C $submodule status --porcelain)
            Assert-NativeSuccess "Explainer-video submodule worktree status before sync"
        }
        if ($submoduleStatus.Count -gt 0) {
            $actual = @($submoduleStatus | ForEach-Object { ([string]$_).TrimEnd() } | Sort-Object)
            $expected = @($expectedModified | Sort-Object)
            if (($actual -join "|") -ne ($expected -join "|")) {
                throw "Explainer-video submodule contains unrelated local changes; refusing to update its pinned revision."
            }
            & $git -C $submodule apply --reverse --check $patch 2>&1 | Out-Null
            Assert-NativeSuccess "Video Agent patch reverse preflight"
            & $git -C $submodule apply --reverse $patch 2>&1 | Out-Null
            Assert-NativeSuccess "Video Agent patch rollback before submodule sync"
        }
        Write-Step "Synchronizing the pinned explainer-video submodule revision"
        & $git -C $Root submodule update --init --recursive -- third_party/explainer-video 2>&1 | Out-Null
        Assert-NativeSuccess "Explainer-video submodule synchronization"
    }
    if (-not (Test-Path -LiteralPath $filmEntry -PathType Leaf)) {
        throw "Pinned explainer-video submodule is unavailable: $submodule"
    }
    $submoduleStatus = @(& $git -C $submodule status --porcelain)
    Assert-NativeSuccess "Explainer-video submodule status"
    if ($submoduleStatus.Count -gt 0) {
        $actual = @($submoduleStatus | ForEach-Object { ([string]$_).TrimEnd() } | Sort-Object)
        $expected = @($expectedModified | Sort-Object)
        if (($actual -join "|") -ne ($expected -join "|")) {
            throw "Explainer-video submodule contains unrelated local changes. Runtime provisioning stopped without modifying them."
        }
    }

    & $git -C $submodule apply --check $patch 2>&1 | Out-Null
    $patchCheck = $LASTEXITCODE
    if ($patchCheck -eq 0) {
        Write-Step "Applying the pinned Windows FFmpeg encoder compatibility patch"
        & $git -C $submodule apply $patch 2>&1 | Out-Null
        Assert-NativeSuccess "Explainer-video encoder patch application"
    } else {
        & $git -C $submodule apply --reverse --check $patch 2>&1 | Out-Null
        $reverseCheck = $LASTEXITCODE
        if ($reverseCheck -ne 0) {
            throw "Encoder patch is neither cleanly applicable nor already applied. Manual submodule review is required."
        }
        Write-Host "Encoder compatibility patch is already applied." -ForegroundColor Green
    }

    $toolsRoot = Join-Path $Root "tools"
    $node = Join-Path $toolsRoot "node26\node.exe"
    $ffmpeg = Join-Path $toolsRoot "ffmpeg\bin\ffmpeg.exe"
    $ffprobe = Join-Path $toolsRoot "ffmpeg\bin\ffprobe.exe"
    $canvasRoot = Join-Path $toolsRoot "video-node-cache\canvas"
    $canvasEntry = Join-Path $canvasRoot "node_modules\@napi-rs\canvas\index.js"
    $runtimeManifest = Join-Path $toolsRoot "VIDEO_RUNTIME_MANIFEST_RU_EN.txt"
    $runtimeReady = $true
    foreach ($required in @($node, $ffmpeg, $ffprobe, $canvasEntry, $runtimeManifest)) {
        if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { $runtimeReady = $false }
    }

    if ($runtimeReady) {
        $nodeVersion = (& $node --version 2>&1 | Out-String).Trim()
        if ($LASTEXITCODE -ne 0 -or $nodeVersion -ne "v26.15.1") { $runtimeReady = $false }
        $ffmpegEncoders = (& $ffmpeg -hide_banner -encoders 2>&1 | Out-String)
        if ($LASTEXITCODE -ne 0 -or $ffmpegEncoders -notmatch "h264_mf") { $runtimeReady = $false }
        if ($runtimeReady) {
            Push-Location $canvasRoot
            try {
                $canvasCheck = (& $node -e "const c=require('@napi-rs/canvas'); console.log(c.createCanvas(16,16).width)" 2>&1 | Out-String).Trim()
                if ($LASTEXITCODE -ne 0 -or $canvasCheck -ne "16") { $runtimeReady = $false }
            } finally { Pop-Location }
        }
    }

    if (-not $runtimeReady) {
        $provisioner = Join-Path $Root "scripts\provision_video_bundle.ps1"
        if (-not (Test-Path -LiteralPath $provisioner -PathType Leaf)) { throw "Video runtime provisioner is missing: $provisioner" }
        Write-Step "Provisioning pinned Node.js, LGPL FFmpeg and Canvas runtimes"
        & $childShell -NoProfile -ExecutionPolicy Bypass -File $provisioner -Target Repo
        Assert-NativeSuccess "Video runtime bundle provisioning"
    } else {
        Write-Host "Pinned Node.js, FFmpeg and Canvas runtimes already pass preflight; download/provisioning skipped." -ForegroundColor Green
    }

    $voiceSetup = Join-Path $Root "scripts\setup_video_runtime.ps1"
    if (-not (Test-Path -LiteralPath $voiceSetup -PathType Leaf)) { throw "Video Agent voice runtime setup script is missing: $voiceSetup" }
    Write-Step "Checking/installing the isolated pinned Video Agent voice runtime"
    & $childShell -NoProfile -ExecutionPolicy Bypass -File $voiceSetup
    Assert-NativeSuccess "Video Agent voice runtime setup"

    $smoke = Join-Path $Root "scripts\smoke_video_runtime.py"
    if (-not (Test-Path -LiteralPath $smoke -PathType Leaf)) { throw "Video Agent runtime smoke test is missing: $smoke" }
    Write-Step "Running a short silent Video Agent render smoke test"
    & $script:PythonPath $smoke 2>&1 | Out-Host
    Assert-NativeSuccess "Video Agent runtime smoke render"
    $script:RuntimeProvisioningStatus = "provisioned-and-smoke-tested"
}


function Invoke-DeskDiveProvisioning {
    param([string]$Root)

    $version = "v0.5.2"
    $archiveName = "deskdive-x86_64-pc-windows-msvc.zip"
    $downloadUrl = "https://github.com/lymvista/DeskDive/releases/download/$version/$archiveName"
    $expectedArchiveSha256 = "87f4403df4c82e10c890abe1c32ebd64fa3e3fb4b57b97002eb52a923bbed8b1"
    $toolsRoot = Join-Path $Root "tools"
    $destination = Join-Path $toolsRoot "deskdive"
    $executable = Join-Path $destination "deskdive.exe"
    $manifestPath = Join-Path $destination "deskdive.manifest.json"
    $ready = $false

    if ((Test-Path -LiteralPath $executable -PathType Leaf) -and (Test-Path -LiteralPath $manifestPath -PathType Leaf)) {
        try {
            $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
            $actualExeHash = (Get-FileHash -LiteralPath $executable -Algorithm SHA256).Hash.ToLowerInvariant()
            $ready = ($manifest.version -eq $version -and
                $manifest.archive_sha256 -eq $expectedArchiveSha256 -and
                $manifest.executable_sha256 -eq $actualExeHash)
        } catch {
            $ready = $false
        }
    }

    if (-not $ready) {
        $tempRoot = Join-Path $env:TEMP ("OlegDeskDiveSetup-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ"))
        New-Item -ItemType Directory -Force -Path $tempRoot, $toolsRoot | Out-Null
        $archivePath = Join-Path $tempRoot $archiveName
        $extractRoot = Join-Path $tempRoot "extract"
        Write-Step "Downloading and verifying pinned DeskDive $version runtime"
        Invoke-WebRequest -Uri $downloadUrl -OutFile $archivePath -UseBasicParsing
        $actualArchiveSha256 = (Get-FileHash -LiteralPath $archivePath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actualArchiveSha256 -ne $expectedArchiveSha256) {
            throw "DeskDive archive SHA-256 mismatch: expected $expectedArchiveSha256, got $actualArchiveSha256"
        }
        Expand-Archive -LiteralPath $archivePath -DestinationPath $extractRoot -Force
        $executables = @(Get-ChildItem -LiteralPath $extractRoot -Recurse -File -Filter "deskdive.exe")
        if ($executables.Count -ne 1 -or $executables[0].Length -le 0) {
            throw "Expected exactly one non-empty deskdive.exe in the verified release archive."
        }

        $stage = $destination + ".stage-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
        $backup = $destination + ".backup-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
        if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
        if (Test-Path -LiteralPath $backup) { throw "DeskDive backup path already exists; refusing to overwrite it: $backup" }
        New-Item -ItemType Directory -Force -Path $stage | Out-Null
        Copy-Item -LiteralPath $executables[0].FullName -Destination (Join-Path $stage "deskdive.exe") -Force
        $stagedHash = (Get-FileHash -LiteralPath (Join-Path $stage "deskdive.exe") -Algorithm SHA256).Hash.ToLowerInvariant()
        $metadata = [ordered]@{
            version = $version
            download_url = $downloadUrl
            archive_sha256 = $expectedArchiveSha256
            executable_sha256 = $stagedHash
            created_utc = (Get-Date).ToUniversalTime().ToString("o")
        }
        $metadata | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $stage "deskdive.manifest.json") -Encoding UTF8

        $existing = Get-Item -LiteralPath $destination -Force -ErrorAction SilentlyContinue
        if ($existing -and ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Refusing to replace a reparse-point DeskDive directory: $destination"
        }
        $hadDestination = Test-Path -LiteralPath $destination
        if ($hadDestination) { Move-Item -LiteralPath $destination -Destination $backup }
        try {
            Move-Item -LiteralPath $stage -Destination $destination
        } catch {
            if (Test-Path -LiteralPath $destination) { Remove-Item -LiteralPath $destination -Recurse -Force }
            if ($hadDestination -and (Test-Path -LiteralPath $backup)) {
                Move-Item -LiteralPath $backup -Destination $destination
            }
            throw
        }
        if ($hadDestination) {
            Write-Host ("Previous DeskDive runtime retained for rollback at: {0}" -f $backup) -ForegroundColor Yellow
        }
        Remove-Item -LiteralPath $tempRoot -Recurse -Force
    } else {
        Write-Host "Pinned DeskDive $version already passes manifest and executable SHA-256 checks; download skipped." -ForegroundColor Green
    }

    $smoke = Join-Path $Root "scripts\smoke_deskdive_mcp.py"
    if (-not (Test-Path -LiteralPath $smoke -PathType Leaf)) { throw "DeskDive MCP smoke test is missing: $smoke" }
    Write-Step "Verifying DeskDive MCP initialize and required tool discovery"
    & $script:PythonPath $smoke 2>&1 | Out-Host
    Assert-NativeSuccess "DeskDive MCP initialize/tools-list smoke test"
    $script:DeskDiveProvisioningStatus = "provisioned-and-mcp-smoke-tested"
}


function Invoke-UIAXProvisioning {
    param([string]$Root)

    $sidecar = Join-Path $Root "tools\uiax\uiax-server.exe"
    $setup = Join-Path $Root "scripts\setup_uiax.ps1"
    $smoke = Join-Path $Root "scripts\smoke_uiax_mcp.py"
    if (-not (Test-Path -LiteralPath $smoke -PathType Leaf)) {
        throw "UIA-X MCP smoke script is missing: $smoke"
    }

    if (-not (Test-Path -LiteralPath $sidecar -PathType Leaf)) {
        if (-not (Test-Path -LiteralPath $setup -PathType Leaf)) {
            throw "UIA-X provisioner is missing: $setup"
        }
        $childShell = Get-CommandPath "pwsh.exe"
        if (-not $childShell) { $childShell = Get-CommandPath "powershell.exe" }
        if (-not $childShell) { throw "PowerShell executable was not found for UIA-X setup." }

        Write-Step "Building the pinned UIA-X MCP sidecar"
        & $childShell -NoProfile -ExecutionPolicy Bypass -File $setup -PythonPath $script:PythonPath -TargetRoot $Root
        Assert-NativeSuccess "UIA-X sidecar provisioning"
    }

    if (-not (Test-Path -LiteralPath $sidecar -PathType Leaf)) {
        throw "UIA-X sidecar was not produced: $sidecar"
    }

    Write-Step "Verifying UIA-X MCP initialize and required tool discovery"
    & $script:PythonPath $smoke --executable $sidecar 2>&1 | Out-Host
    Assert-NativeSuccess "UIA-X MCP initialize/tools-list smoke test"
    $script:UIAXProvisioningStatus = "provisioned-and-mcp-smoke-tested"
}

function Invoke-PackagedRuntimeVerification {
    param([string]$Root, [string]$DistRoot)

    $coreInstallRoot = Join-Path $DistRoot "Олег"
    $coreInternal = Join-Path $coreInstallRoot "_internal"
    $requiredRelative = @(
        "Олег/_internal/tools/deskdive/deskdive.exe",
        "Олег/_internal/tools/deskdive/deskdive.manifest.json",
        "Олег/_internal/tools/uiax/uiax-server.exe",
        "Олег/_internal/app/skills/video_agent/voice_pipeline.py",
        "Олег/_internal/tools/video-agent-worker/_internal/app/skills/video_agent/voice_pipeline.py"
    )
    if (-not $SkipVideoRuntimeProvisioning) {
        $requiredRelative += @(
            "Олег/_internal/tools/node26/node.exe",
            "Олег/_internal/tools/ffmpeg/bin/ffmpeg.exe",
            "Олег/_internal/tools/ffmpeg/bin/ffprobe.exe",
            "Олег/_internal/tools/ffmpeg/LICENSE.txt",
            "Олег/_internal/tools/ffmpeg/NOTICE_RU_EN.txt",
            "Олег/_internal/tools/VIDEO_RUNTIME_MANIFEST_RU_EN.txt",
            "Олег/_internal/tools/video-node-cache/canvas/node_modules/@napi-rs/canvas/index.js",
            "Олег/_internal/third_party/explainer-video/skills/make/scripts/film/film.mjs",
            "Олег/_internal/scripts/provision_video_bundle.ps1",
            "Олег/_internal/scripts/setup_video_runtime.ps1",
            "Олег/_internal/runtime/video-canvas/package-lock.json",
            "Олег/_internal/docs/VIDEO_RUNTIME_LICENSES_RU_EN.md",
            "Олег/_internal/docs/DEV29_USER_HANDOFF_RU_EN.md",
            "Олег/_internal/docs/DEV29_CONCEPT_COMPARISON_RU_EN.md"
        )
    }

    $runtimeAssets = New-Object System.Collections.Generic.List[object]
    foreach ($relative in $requiredRelative) {
        $normalized = $relative.Replace("/", [string][IO.Path]::DirectorySeparatorChar)
        $path = Join-Path $DistRoot $normalized
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
            throw "Packaged Oleg runtime asset is missing: $path"
        }
        $item = Get-Item -LiteralPath $path
        $hash = Get-FileHash -LiteralPath $path -Algorithm SHA256
        $runtimeAssets.Add([ordered]@{
            path = $relative
            size_bytes = $item.Length
            sha256 = $hash.Hash.ToLowerInvariant()
        })
    }

    $smokeWorker = Join-Path $Root "scripts\smoke_video_worker_process.py"
    $smokeDeskDive = Join-Path $Root "scripts\smoke_deskdive_mcp.py"
    if (-not (Test-Path -LiteralPath $smokeDeskDive -PathType Leaf)) { throw "Packaged DeskDive smoke script is missing: $smokeDeskDive" }
    if (-not (Test-Path -LiteralPath $smokeUIAX -PathType Leaf)) { throw "Packaged UIA-X smoke script is missing: $smokeUIAX" }
    if (-not $SkipVideoRuntimeProvisioning -and -not (Test-Path -LiteralPath $smokeWorker -PathType Leaf)) {
        throw "Packaged Video Agent Worker smoke script is missing: $smokeWorker"
    }

    $oldProjectRoot = $env:OLEG_VIDEO_PROJECT_ROOT
    $oldRuntimeRoot = $env:OLEG_VIDEO_RUNTIME_ROOT
    $oldDeskDiveExe = $env:OLEG_DESKDIVE_EXECUTABLE
    $oldUIAXBackend = $env:UIAX_BACKEND
    try {
        if (-not $SkipVideoRuntimeProvisioning) {
            $env:OLEG_VIDEO_PROJECT_ROOT = $coreInternal
            $env:OLEG_VIDEO_RUNTIME_ROOT = $coreInternal
            $smokeVideo = Join-Path $Root "scripts\smoke_video_runtime.py"
            if (-not (Test-Path -LiteralPath $smokeVideo -PathType Leaf)) { throw "Packaged Video Agent render smoke script is missing: $smokeVideo" }
            Write-Step "Smoke-testing silent MP4 render against packaged Node/FFmpeg/Canvas assets"
            & $script:PythonPath $smokeVideo 2>&1 | Out-Host
            Assert-NativeSuccess "Packaged Video Agent silent MP4 smoke render"

            Write-Step "Smoke-testing the packaged Video Agent Worker process and health handshake"
            & $script:PythonPath $smokeWorker --install-root $coreInstallRoot 2>&1 | Out-Host
            Assert-NativeSuccess "Packaged Video Agent Worker process smoke test"
        } else {
            Write-Host "Packaged Video Agent render/Worker smoke checks skipped because -SkipVideoRuntimeProvisioning was explicitly supplied." -ForegroundColor Yellow
        }

        $env:OLEG_DESKDIVE_EXECUTABLE = Join-Path $coreInternal "tools\deskdive\deskdive.exe"
        Write-Step "Smoke-testing packaged DeskDive MCP initialize and tools/list"
        & $script:PythonPath $smokeDeskDive 2>&1 | Out-Host
        Assert-NativeSuccess "Packaged DeskDive MCP smoke test"

        $env:UIAX_BACKEND = "mock"
        $packagedUIAX = Join-Path $coreInternal "tools\uiax\uiax-server.exe"
        Write-Step "Smoke-testing packaged UIA-X MCP initialize and required tool discovery"
        & $script:PythonPath $smokeUIAX --executable $packagedUIAX 2>&1 | Out-Host
        Assert-NativeSuccess "Packaged UIA-X MCP smoke test"
    }
    finally {
        if ($null -eq $oldProjectRoot) { Remove-Item Env:OLEG_VIDEO_PROJECT_ROOT -ErrorAction SilentlyContinue }
        else { $env:OLEG_VIDEO_PROJECT_ROOT = $oldProjectRoot }
        if ($null -eq $oldRuntimeRoot) { Remove-Item Env:OLEG_VIDEO_RUNTIME_ROOT -ErrorAction SilentlyContinue }
        else { $env:OLEG_VIDEO_RUNTIME_ROOT = $oldRuntimeRoot }
        if ($null -eq $oldDeskDiveExe) { Remove-Item Env:OLEG_DESKDIVE_EXECUTABLE -ErrorAction SilentlyContinue }
        else { $env:OLEG_DESKDIVE_EXECUTABLE = $oldDeskDiveExe }
        if ($null -eq $oldUIAXBackend) { Remove-Item Env:UIAX_BACKEND -ErrorAction SilentlyContinue }
        else { $env:UIAX_BACKEND = $oldUIAXBackend }
    }

    return $runtimeAssets.ToArray()
}

function Invoke-FullBuild {
    param([string]$Root)
    $registry = Get-BuildRegistry -Root $Root
    if (-not (Test-Path -LiteralPath (Join-Path $Root "requirements-video.txt") -PathType Leaf)) {
        throw "Pinned Video Agent voice requirements are missing: requirements-video.txt"
    }

    $stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
    $dataRoot = Join-Path $env:LOCALAPPDATA "OlegAssistant"
    $script:BuildRoot = Join-Path (Join-Path $dataRoot "builds") $stamp
    $workRoot = Join-Path (Join-Path $dataRoot "build-work") $stamp
    $distRoot = Join-Path $script:BuildRoot "dist"
    New-Item -ItemType Directory -Force -Path $distRoot, $workRoot | Out-Null

    $files = New-Object System.Collections.Generic.List[object]
    $components = New-Object System.Collections.Generic.List[string]
    foreach ($module in @($registry.modules | Where-Object { $_.enabled -eq $true } | Sort-Object @{ Expression = { if ($null -eq $_.build_order) { 1000 } else { [int]$_.build_order } } }, id)) {
        $moduleId = [string]$module.id
        $moduleName = [string]$module.display_name
        $specPath = Join-Path $Root ([string]$module.spec)
        $moduleWork = Join-Path $workRoot $moduleId
        $expectedRelative = ([string]$module.expected_executable).Replace("/", [string][IO.Path]::DirectorySeparatorChar)
        $expectedPath = Join-Path $distRoot $expectedRelative

        Write-Step ("Building {0} from {1}" -f $moduleName, $module.spec)
        & $script:PythonPath -m PyInstaller --noconfirm --clean --distpath $distRoot --workpath $moduleWork $specPath 2>&1 | Out-Host
        Assert-NativeSuccess ("PyInstaller build for module " + $moduleId)

        if (-not (Test-Path -LiteralPath $expectedPath -PathType Leaf)) {
            throw ("Expected executable for module {0} was not produced: {1}" -f $moduleId, $expectedPath)
        }
        $item = Get-Item -LiteralPath $expectedPath
        $hash = Get-FileHash -LiteralPath $expectedPath -Algorithm SHA256
        $relativePath = $item.FullName.Substring($distRoot.Length).TrimStart([char[]]@([char]92, [char]47))
        $files.Add([ordered]@{
            module_id = $moduleId
            module_name = $moduleName
            path = $relativePath
            size_bytes = $item.Length
            sha256 = $hash.Hash.ToLowerInvariant()
        })
        $components.Add($moduleName)

        if (-not [string]::IsNullOrWhiteSpace([string]$module.bundle_into_core)) {
            $bundleDestination = Join-Path $Root ([string]$module.bundle_into_core)
            $bundleParent = Split-Path -Parent $bundleDestination
            New-Item -ItemType Directory -Force -Path $bundleParent | Out-Null
            $existingBundle = Get-Item -LiteralPath $bundleDestination -Force -ErrorAction SilentlyContinue
            if ($existingBundle -and ($existingBundle.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                throw "Refusing to replace a reparse-point module bundle: $bundleDestination"
            }

            $bundleStage = $bundleDestination + ".stage-" + $stamp
            $bundleBackup = $bundleDestination + ".backup-" + $stamp
            if (Test-Path -LiteralPath $bundleStage) { Remove-Item -LiteralPath $bundleStage -Recurse -Force }
            New-Item -ItemType Directory -Force -Path $bundleStage | Out-Null
            $bundleSource = Split-Path -Parent $expectedPath
            Copy-Item -Path (Join-Path $bundleSource "*") -Destination $bundleStage -Recurse -Force
            $stagedExecutable = Join-Path $bundleStage (Split-Path -Leaf $expectedPath)
            if (-not (Test-Path -LiteralPath $stagedExecutable -PathType Leaf)) {
                throw "Staged module executable is missing: $stagedExecutable"
            }

            if (Test-Path -LiteralPath $bundleBackup) { throw "Timestamped module backup already exists; refusing to overwrite it: $bundleBackup" }
            $hadBundle = Test-Path -LiteralPath $bundleDestination
            if ($hadBundle) { Move-Item -LiteralPath $bundleDestination -Destination $bundleBackup }
            try {
                Move-Item -LiteralPath $bundleStage -Destination $bundleDestination
            }
            catch {
                if (Test-Path -LiteralPath $bundleDestination) { Remove-Item -LiteralPath $bundleDestination -Recurse -Force }
                if ($hadBundle -and (Test-Path -LiteralPath $bundleBackup)) {
                    Move-Item -LiteralPath $bundleBackup -Destination $bundleDestination
                }
                throw
            }
            if ($hadBundle) {
                Write-Host ("Previous bundled module retained for rollback at: {0}" -f $bundleBackup) -ForegroundColor Yellow
            }
            Write-Host ("Staged {0} into Core package source: {1}" -f $moduleName, $bundleDestination) -ForegroundColor Green
        }
    }

    $bundledFiles = New-Object System.Collections.Generic.List[object]
    foreach ($module in @($registry.modules | Where-Object { $_.enabled -eq $true -and -not [string]::IsNullOrWhiteSpace([string]$_.bundle_into_core) })) {
        $coreInternal = Join-Path $distRoot "Олег\_internal"
        $embeddedPath = Join-Path (Join-Path $coreInternal ([string]$module.bundle_into_core)) (Split-Path -Leaf ([string]$module.expected_executable))
        if (-not (Test-Path -LiteralPath $embeddedPath -PathType Leaf)) {
            throw ("Core package is missing bundled module {0}: {1}" -f $module.id, $embeddedPath)
        }
        $embeddedItem = Get-Item -LiteralPath $embeddedPath
        $embeddedHash = Get-FileHash -LiteralPath $embeddedPath -Algorithm SHA256
        $embeddedRelative = $embeddedPath.Substring($distRoot.Length).TrimStart([char[]]@([char]92, [char]47))
        $bundledFiles.Add([ordered]@{
            module_id = [string]$module.id
            module_name = [string]$module.display_name
            path = $embeddedRelative
            size_bytes = $embeddedItem.Length
            sha256 = $embeddedHash.Hash.ToLowerInvariant()
        })
    }

    $runtimeAssets = Invoke-PackagedRuntimeVerification -Root $Root -DistRoot $distRoot

    $manifest = [ordered]@{
        product = [string]$registry.product
        build_id = $stamp
        created_utc = (Get-Date).ToUniversalTime().ToString("o")
        source_branch = (& git -C $Root branch --show-current 2>$null | Out-String).Trim()
        source_commit = (& git -C $Root rev-parse HEAD 2>$null | Out-String).Trim()
        python_version = (& $script:PythonPath --version 2>&1 | Out-String).Trim()
        registry_schema_version = $registry.schema_version
        video_runtime_status = $script:RuntimeProvisioningStatus
        deskdive_runtime_status = $script:DeskDiveProvisioningStatus
        uiax_runtime_status = $script:UIAXProvisioningStatus
        components = @($components.ToArray())
        executables = @($files.ToArray())
        bundled_executables = @($bundledFiles.ToArray())
        runtime_assets = @($runtimeAssets)
        runtime_note = "Video, DeskDive and UIA-X runtime provisioning statuses are recorded separately. A successful PyInstaller build alone is not a verified Windows release or GUI/worker acceptance."
    }
    $manifestPath = Join-Path $script:BuildRoot "build-manifest.json"
    $manifest | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $manifestPath -Encoding UTF8
    $hashManifest = Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256

    Write-Host ""
    Write-Host "BUILD CANDIDATE CREATED" -ForegroundColor Green
    Write-Host ("Output: {0}" -f $distRoot)
    Write-Host ("Manifest: {0}" -f $manifestPath)
    Write-Host ("Manifest SHA-256: {0}" -f $hashManifest.Hash.ToLowerInvariant())
    Write-Host ("Packaged modules: {0}" -f ($components -join ", "))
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
    $entries = @($manifest.executables) + @($manifest.bundled_executables) + @($manifest.runtime_assets)
    foreach ($entry in $entries) {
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
            if ($Action -eq "FullBuild" -or $Action -eq "Update") {
                Invoke-ProjectTests -Root $repoRoot
            } elseif ($Action -eq "Build") {
                Write-Host "Build action skips pytest. Use FullBuild or Update for test-gated builds." -ForegroundColor Yellow
            }
            Invoke-VideoRuntimeProvisioning -Root $repoRoot
            Invoke-DeskDiveProvisioning -Root $repoRoot
            Invoke-UIAXProvisioning -Root $repoRoot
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
