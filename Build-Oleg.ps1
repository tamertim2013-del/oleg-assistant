[CmdletBinding()]
param(
    [ValidateSet("Prepare", "Build", "Update", "FullBuild", "Deploy", "Rollback", "Verify")]
    [string]$Action = "FullBuild",
    [switch]$SkipTests,
    [switch]$KeepBuildWork,
    [switch]$SkipVideoRuntimeProvisioning,
    [switch]$VideoAgentAcceptance,
    [string]$InstallPath
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
# Native tools may write normal diagnostics to stderr; each call is gated by Assert-NativeSuccess.
$PSNativeCommandUseErrorActionPreference = $false
$ProgressPreference = "SilentlyContinue"
$script:ExitCode = 0
$script:LogPath = $null
$script:BuildRoot = $null
$script:PythonPath = $null
$script:RuntimeProvisioningStatus = "not-run"
$script:DeskDiveProvisioningStatus = "not-run"
$script:UIAXProvisioningStatus = "not-run"
$script:VideoAgentSmokeStatus = "not-run"
$script:VideoAgentSmokeReport = $null
$script:SourceBranch = $null
$script:SourceCommit = $null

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
    param(
        [switch]$AllowSourceSnapshot,
        [string]$ScriptRoot
    )

    $candidates = @()
    if (-not [string]::IsNullOrWhiteSpace($ScriptRoot)) { $candidates += $ScriptRoot }
    if ($PSScriptRoot) { $candidates += $PSScriptRoot }
    $candidates += (Get-Location).Path
    $candidates = @($candidates | Where-Object { -not [string]::IsNullOrWhiteSpace($_) } | Select-Object -Unique)

    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath (Join-Path $candidate ".git")) {
            return (Resolve-Path -LiteralPath $candidate).Path
        }
    }

    # Acceptance-only mode may run from a ZIP source snapshot without .git.
    # The permission and script directory are passed explicitly from the entry point.
    if ($AllowSourceSnapshot) {
        $requiredFiles = @(
            "pyproject.toml",
            "tests/test_video_first_render_application.py",
            "tests/test_video_render_jobs.py",
            "tests/test_video_render_worker.py",
            "tests/test_video_rendering_subtitles.py",
            "tests/test_video_voiceover.py",
            "tests/test_first_render_worker_recovery.py",
            "tests/test_tool_registry.py",
            "scripts/video_agent_narrated_smoke.py"
        )
        $diagnostics = New-Object System.Collections.Generic.List[string]
        foreach ($candidate in $candidates) {
            $missing = @($requiredFiles | Where-Object {
                -not (Test-Path -LiteralPath (Join-Path $candidate $_) -PathType Leaf)
            })
            if ($missing.Count -eq 0) {
                $resolved = (Resolve-Path -LiteralPath $candidate).Path
                Write-Host "Git metadata not found; using validated source snapshot: $resolved" -ForegroundColor Yellow
                return $resolved
            }
            $diagnostics.Add(("{0}: missing [{1}]" -f $candidate, ($missing -join ", ")))
        }
        throw ("Acceptance-only source snapshot validation failed. Checked: " + ($diagnostics -join " | "))
    }

    throw "Run this script from the root of a Git checkout of tamertim2013-del/oleg-assistant."
}

function Get-BuildRegistry {
    param([string]$Root)
    $registryPath = Join-Path $Root "build-modules.json"
    if (-not (Test-Path -LiteralPath $registryPath)) { throw "Build module registry is missing: $registryPath" }
    try { $registry = Get-Content -LiteralPath $registryPath -Raw | ConvertFrom-Json }
    catch { throw "Build module registry is not valid JSON: $($_.Exception.Message)" }
    if ($registry.schema_version -ne 2) { throw "Unsupported build registry schema_version: $($registry.schema_version)" }
    if ($registry.python_version -ne "3.12") { throw "This Windows build currently requires registry Python version 3.12." }

    $extras = @($registry.python_extras)
    if ($extras.Count -eq 0) { throw "Build registry must declare at least one Python extra." }
    foreach ($extra in $extras) {
        if ([string]$extra -notmatch '^[A-Za-z0-9_-]+$') { throw "Invalid Python extra name in build registry: $extra" }
    }

    $allModules = @($registry.modules)
    if ($allModules.Count -eq 0) { throw "Build registry contains no modules." }
    $seen = @{}
    $seenExecutables = @{}
    $windowsModules = New-Object System.Collections.Generic.List[object]
    $allowedKinds = @("pyinstaller_spec", "runtime_bundle", "python_package", "in_process", "android_gradle")

    foreach ($module in $allModules) {
        $id = [string]$module.id
        if ($id -notmatch '^[a-z0-9][a-z0-9-]*$') { throw "Invalid build module id: $id" }
        if ($seen.ContainsKey($id)) { throw "Duplicate build module id: $id" }
        $seen[$id] = $true
        if ([string]::IsNullOrWhiteSpace([string]$module.display_name)) { throw "Build module $id must declare a display_name." }
        if ($module.kind -notin $allowedKinds) { throw "Unsupported build module kind '$($module.kind)' for $id." }

        $platforms = @($module.platforms)
        if ($platforms.Count -eq 0) { throw "Build module $id must declare at least one platform." }
        foreach ($platform in $platforms) {
            if ([string]$platform -notin @("windows", "android")) { throw "Unsupported platform '$platform' for build module $id." }
        }

        switch ([string]$module.kind) {
            "pyinstaller_spec" {
                $executableKey = ([string]$module.expected_executable).Replace("/", "\").ToLowerInvariant()
                if ([string]::IsNullOrWhiteSpace($executableKey)) { throw "Module $id must declare expected_executable." }
                if ($seenExecutables.ContainsKey($executableKey)) { throw "Duplicate expected executable path in build registry: $($module.expected_executable)" }
                $seenExecutables[$executableKey] = $true
                foreach ($relative in @([string]$module.spec, [string]$module.expected_executable)) {
                    if ([string]::IsNullOrWhiteSpace($relative) -or [IO.Path]::IsPathRooted($relative) -or $relative -match '(^|[\\/])\.\.([\\/]|$)') {
                        throw "Unsafe or empty relative path in build registry for module ${id}: $relative"
                    }
                }
                if (-not (Test-Path -LiteralPath (Join-Path $Root $module.spec) -PathType Leaf)) {
                    throw "Build spec for module $id is missing: $($module.spec)"
                }
                if ($null -ne $module.build_order) {
                    $parsedOrder = 0
                    if (-not [int]::TryParse([string]$module.build_order, [ref]$parsedOrder) -or $parsedOrder -lt 0) {
                        throw "build_order must be a non-negative integer for module $id."
                    }
                }
                if (-not [string]::IsNullOrWhiteSpace([string]$module.bundle_into_core)) {
                    $bundlePath = [string]$module.bundle_into_core
                    if ([IO.Path]::IsPathRooted($bundlePath) -or $bundlePath -match '(^|[\\/])\.\.([\\/]|$)') {
                        throw "Unsafe bundle_into_core path for module ${id}: $bundlePath"
                    }
                }
            }
            "runtime_bundle" {
                if ([string]$module.handler -notin @("video", "deskdive", "uiax")) {
                    throw "Runtime bundle $id has an unsupported handler: $($module.handler)"
                }
            }
            "python_package" {
                $relative = [string]$module.path
                if ([string]::IsNullOrWhiteSpace($relative) -or [IO.Path]::IsPathRooted($relative) -or $relative -match '(^|[\\/])\.\.([\\/]|$)') {
                    throw "Unsafe Python package path for module ${id}: $relative"
                }
                if (-not (Test-Path -LiteralPath (Join-Path (Join-Path $Root $relative) "pyproject.toml") -PathType Leaf)) {
                    throw "Python package project metadata is missing for module ${id}: $relative"
                }
                if ([string]::IsNullOrWhiteSpace([string]$module.package_name)) { throw "Python package module $id must declare package_name." }
                foreach ($extra in @($module.extras)) {
                    if ([string]$extra -notmatch '^[A-Za-z0-9_-]+$') { throw "Invalid package extra '$extra' for module $id." }
                }
            }
            "in_process" {
                $sources = @($module.source_paths)
                if ($sources.Count -eq 0) { throw "In-process component $id must declare source_paths." }
                foreach ($relative in $sources) {
                    $path = [string]$relative
                    if ([string]::IsNullOrWhiteSpace($path) -or [IO.Path]::IsPathRooted($path) -or $path -match '(^|[\\/])\.\.([\\/]|$)') {
                        throw "Unsafe source path for in-process component ${id}: $path"
                    }
                    if (-not (Test-Path -LiteralPath (Join-Path $Root $path))) {
                        throw "Source path for in-process component $id is missing: $path"
                    }
                }
            }
            "android_gradle" {
                $projectDir = [string]$module.project_dir
                $artifact = [string]$module.artifact_path
                if ([string]::IsNullOrWhiteSpace($projectDir) -or [IO.Path]::IsPathRooted($projectDir) -or $projectDir -match '(^|[\\/])\.\.([\\/]|$)') {
                    throw "Unsafe Android project path for module $id."
                }
                if ([string]::IsNullOrWhiteSpace($artifact) -or [IO.Path]::IsPathRooted($artifact) -or $artifact -match '(^|[\\/])\.\.([\\/]|$)') {
                    throw "Unsafe Android artifact path for module $id."
                }
                if (-not (Test-Path -LiteralPath (Join-Path $Root $projectDir) -PathType Container)) {
                    throw "Android project directory is missing for module ${id}: $projectDir"
                }
                if ([string]::IsNullOrWhiteSpace([string]$module.gradle_task)) { throw "Android module $id must declare gradle_task." }
            }
        }

        if ($module.enabled -eq $true -and $platforms -contains "windows") {
            $windowsModules.Add($module)
        }
    }

    if (@($windowsModules | Where-Object { $_.kind -eq "pyinstaller_spec" }).Count -eq 0) {
        throw "Build registry has no enabled Windows PyInstaller modules."
    }
    $moduleById = @{}
    $windowsIds = @{}
    $inDegree = @{}
    $dependents = @{}
    foreach ($module in $allModules) { $moduleById[[string]$module.id] = $module }
    foreach ($module in $windowsModules) {
        $id = [string]$module.id
        $windowsIds[$id] = $true
        $inDegree[$id] = 0
        $dependents[$id] = New-Object System.Collections.Generic.List[string]
    }
    foreach ($module in $windowsModules) {
        $id = [string]$module.id
        foreach ($dependency in @($module.depends_on)) {
            $dependencyId = [string]$dependency
            if ([string]::IsNullOrWhiteSpace($dependencyId)) { continue }
            if (-not $moduleById.ContainsKey($dependencyId)) {
                throw "Build module $id references unknown dependency $dependencyId."
            }
            if (-not $windowsIds.ContainsKey($dependencyId)) {
                throw "Windows build module $id depends on a disabled or non-Windows component $dependencyId."
            }
            if ($dependencyId -eq $id) { throw "Build dependency cycle detected: $id depends on itself." }
            $inDegree[$id] = [int]$inDegree[$id] + 1
            $dependents[$dependencyId].Add($id)
        }
    }

    $ready = New-Object System.Collections.Generic.List[object]
    foreach ($module in $windowsModules) {
        if ([int]$inDegree[[string]$module.id] -eq 0) { $ready.Add($module) }
    }
    $ordered = New-Object System.Collections.Generic.List[object]
    while ($ready.Count -gt 0) {
        $next = @($ready.ToArray() | Sort-Object @{ Expression = { if ($null -eq $_.build_order) { 1000 } else { [int]$_.build_order } } }, id)[0]
        [void]$ready.Remove($next)
        $ordered.Add($next)
        foreach ($dependentId in $dependents[[string]$next.id]) {
            $inDegree[$dependentId] = [int]$inDegree[$dependentId] - 1
            if ([int]$inDegree[$dependentId] -eq 0) { $ready.Add($moduleById[$dependentId]) }
        }
    }
    if ($ordered.Count -ne $windowsModules.Count) {
        $blocked = @($windowsModules | Where-Object { [int]$inDegree[[string]$_.id] -gt 0 } | ForEach-Object { [string]$_.id })
        throw "Build dependency cycle detected among: $($blocked -join ', ')."
    }
    $registry | Add-Member -NotePropertyName windows_modules -NotePropertyValue $windowsModules.ToArray() -Force
    $registry | Add-Member -NotePropertyName windows_build_order -NotePropertyValue $ordered.ToArray() -Force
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
                    " M skills/make/scripts/film/score.mjs"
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
    foreach ($package in @($registry.windows_modules | Where-Object { $_.kind -eq "python_package" })) {
        $packageRoot = Join-Path $Root ([string]$package.path)
        $packageSpec = $packageRoot
        $packageExtras = @($package.extras)
        if ($packageExtras.Count -gt 0) { $packageSpec += "[" + ($packageExtras -join ",") + "]" }
        & $python -m pip install --disable-pip-version-check $packageSpec 2>&1 | Out-Host
        Assert-NativeSuccess ("Python package installation for " + [string]$package.id)
    }
    $script:PythonPath = $python
}
function Invoke-ProjectTests {
    param([string]$Root)
    $script:UnitTestsPassed = $false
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
    $script:UnitTestsPassed = $true
}

function New-CandidateManifest {
    param([string]$Root, [object]$Registry, [object]$BuildManifest, [string]$BuildRoot)
    $pyproject = Get-Content -LiteralPath (Join-Path $Root "pyproject.toml") -Raw
    $versionMatch = [regex]::Match($pyproject, '(?m)^version\s*=\s*"([^"]+)"')
    if (-not $versionMatch.Success) { throw "Cannot determine candidate version from pyproject.toml." }
    $candidateVersion = $versionMatch.Groups[1].Value
    $remote = (& git -C $Root remote get-url origin 2>$null | Out-String).Trim()
    if ([string]::IsNullOrWhiteSpace($remote)) { throw "Cannot determine the Core repository remote for candidate manifest." }
    $repository = $remote
    if ($remote -match 'github\.com[:/](?<repo>[^/]+/[^/.]+)(?:\.git)?$') { $repository = $Matches.repo }
    $commit = [string]$BuildManifest.source_commit
    if ($commit -notmatch '^[0-9a-fA-F]{40}$') { throw "Candidate source commit is not a full Git SHA." }

    $services = @(
        foreach ($component in @($BuildManifest.registered_components | Where-Object { $_.enabled -eq $true })) {
            [ordered]@{
                name = [string]$component.id
                version = $candidateVersion
                repository = $repository
                ref = [string]$BuildManifest.source_branch
                commit = $commit
                contract_version = ("build-registry-v{0}" -f $BuildManifest.registry_schema_version)
            }
        }
    )
    if ($services.Count -eq 0) { throw "Candidate manifest cannot be created without registered services." }

    $artifacts = New-Object System.Collections.Generic.List[object]
    foreach ($entry in @($BuildManifest.executables)) {
        $artifacts.Add([ordered]@{
            name = ("executable-{0}" -f $entry.module_id)
            path = ("dist/" + ([string]$entry.path).Replace("\", "/"))
            sha256 = [string]$entry.sha256
        })
    }
    foreach ($entry in @($BuildManifest.bundled_executables)) {
        $artifacts.Add([ordered]@{
            name = ("bundled-{0}" -f $entry.module_id)
            path = ("dist/" + ([string]$entry.path).Replace("\", "/"))
            sha256 = [string]$entry.sha256
        })
    }
    $runtimeIndex = 0
    foreach ($entry in @($BuildManifest.runtime_assets)) {
        $runtimeIndex++
        $artifacts.Add([ordered]@{
            name = ("runtime-asset-{0}" -f $runtimeIndex)
            path = ("dist/" + ([string]$entry.path).Replace("\", "/"))
            sha256 = [string]$entry.sha256
        })
    }
    if ($artifacts.Count -eq 0) { throw "Candidate manifest has no verified artifacts." }

    $notRun = [ordered]@{ status = "not_run" }
    $checks = [ordered]@{
        unit_tests = $(if ($script:UnitTestsPassed -eq $true) {
            [ordered]@{ status = "passed"; evidence = ("pytest log: " + [string]$script:LogPath) }
        } else { [ordered]@{ status = "not_run" } })
        contract_tests = $notRun
        integration_tests = $notRun
        security_checks = $notRun
        lifecycle_recovery = $notRun
        packaged_smoke = $notRun
        end_to_end = $notRun
    }
    $candidate = [ordered]@{
        schema_version = 1
        candidate_version = $candidateVersion
        created_at = [string]$BuildManifest.created_utc
        core = [ordered]@{
            repository = $repository
            ref = [string]$BuildManifest.source_branch
            commit = $commit
        }
        services = $services
        contracts = @(
            [ordered]@{ name = "build-module-registry"; version = [string]$BuildManifest.registry_schema_version; commit = $commit },
            [ordered]@{ name = "build-manifest"; version = "1"; commit = $commit }
        )
        checks = $checks
        artifacts = @($artifacts.ToArray())
        rollback = [ordered]@{
            previous_candidate = "not-deployed"
            backup_ref = "not-deployed"
        }
        acceptance = [ordered]@{ status = "candidate" }
    }
    $candidatePath = Join-Path $BuildRoot "candidate-manifest.json"
    $candidate | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $candidatePath -Encoding UTF8
    $validator = Join-Path $Root "tools\build_candidate_manifest.py"
    if (-not (Test-Path -LiteralPath $validator -PathType Leaf)) { throw "Candidate manifest validator is missing: $validator" }
    & $script:PythonPath $validator $candidatePath 2>&1 | Out-Host
    Assert-NativeSuccess "candidate manifest validation"
    return $candidatePath
}


function Invoke-VideoRuntimeProvisioning {
    param([string]$Root)
    if ($SkipVideoRuntimeProvisioning) {
        $script:RuntimeProvisioningStatus = "skipped-by-user"
        Write-Host "Video runtime provisioning skipped by explicit user request." -ForegroundColor Yellow
        return
    }

    $bundleScript = Join-Path $Root "scripts\provision_video_bundle.ps1"
    $voiceSetupScript = Join-Path $Root "scripts\setup_video_runtime.ps1"
    foreach ($path in @($bundleScript, $voiceSetupScript)) {
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
            throw "Required Video Agent runtime provisioning script is missing: $path"
        }
    }

    Write-Step "Provisioning pinned Node.js, LGPL FFmpeg and Canvas runtime"
    & $bundleScript -Target Repo
    Assert-NativeSuccess "Video runtime bundle provisioning"

    $voicePython = Join-Path (Join-Path $env:LOCALAPPDATA "OlegAssistant\tools") "video-python\Scripts\python.exe"
    if (Test-Path -LiteralPath $voicePython -PathType Leaf) {
        & $voicePython -c "import av, faster_whisper, piper_tts; assert av.__version__ == '18.0.0', av.__version__; print('VIDEO_VOICE_RUNTIME_OK', av.__version__, faster_whisper.__version__)" 2>&1 | Out-Host
        if ($LASTEXITCODE -ne 0) {
            throw "An existing Video Agent voice runtime is incompatible. It was preserved; inspect it before replacing it."
        }
    } else {
        Write-Step "Provisioning isolated Video Agent voice runtime"
        & $voiceSetupScript
        Assert-NativeSuccess "Video Agent voice runtime provisioning"
    }

    $required = @(
        (Join-Path $Root "tools\node26\node.exe"),
        (Join-Path $Root "tools\ffmpeg\bin\ffmpeg.exe"),
        (Join-Path $Root "tools\ffmpeg\bin\ffprobe.exe"),
        (Join-Path $Root "tools\video-node-cache\canvas\package.json"),
        (Join-Path $Root "tools\VIDEO_RUNTIME_MANIFEST_RU_EN.txt"),
        $voicePython
    )
    foreach ($path in $required) {
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
            throw "Video runtime provisioning did not produce a required file: $path"
        }
    }
    $script:RuntimeProvisioningStatus = "passed"
    Write-Host "Video runtime provisioning completed and required assets are present." -ForegroundColor Green
}

function Invoke-DeskDiveProvisioning {
    param([string]$Root)
    $version = "0.5.2"
    $archiveName = "deskdive-x86_64-pc-windows-msvc.zip"
    $archiveUrl = "https://github.com/lymvista/DeskDive/releases/download/v$version/$archiveName"
    $expectedSha256 = "87f4403df4c82e10c890abe1c32ebd64fa3e3fb4b57b97002eb52a923bbed8b1"
    $stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
    $tempRoot = Join-Path $env:TEMP ("OlegDeskDive-" + $stamp)
    $toolsRoot = Join-Path $Root "tools"
    $extractRoot = Join-Path $tempRoot "extract"
    $stageRoot = Join-Path $toolsRoot ("deskdive.stage-" + $stamp)
    $destination = Join-Path $toolsRoot "deskdive"
    $backup = "$destination.backup-$stamp"
    New-Item -ItemType Directory -Force -Path $tempRoot, $toolsRoot, $stageRoot | Out-Null
    try {
        $archivePath = Join-Path $tempRoot $archiveName
        Invoke-WebRequest -Uri $archiveUrl -OutFile $archivePath -UseBasicParsing
        $actualSha256 = (Get-FileHash -LiteralPath $archivePath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actualSha256 -ne $expectedSha256) {
            throw "DeskDive archive SHA-256 mismatch: expected $expectedSha256, got $actualSha256"
        }
        Expand-Archive -LiteralPath $archivePath -DestinationPath $extractRoot -Force
        $sourceExe = Get-ChildItem -LiteralPath $extractRoot -Filter "deskdive.exe" -File -Recurse |
            Select-Object -First 1
        if ($null -eq $sourceExe) { throw "Pinned DeskDive archive does not contain deskdive.exe." }
        $stagedExe = Join-Path $stageRoot "deskdive.exe"
        Copy-Item -LiteralPath $sourceExe.FullName -Destination $stagedExe -Force
        @"
DeskDive Windows runtime
Version: $version
Archive: $archiveUrl
Archive SHA-256: $expectedSha256
License: MIT OR Apache-2.0
Upstream: https://github.com/lymvista/DeskDive
"@ | Set-Content -LiteralPath (Join-Path $stageRoot "NOTICE_RU_EN.txt") -Encoding UTF8

        $smokeScript = Join-Path $Root "scripts\smoke_deskdive_mcp.py"
        if (-not (Test-Path -LiteralPath $smokeScript -PathType Leaf)) {
            throw "DeskDive MCP smoke script is missing: $smokeScript"
        }
        $previousExecutable = $env:OLEG_DESKDIVE_EXECUTABLE
        try {
            $env:OLEG_DESKDIVE_EXECUTABLE = $stagedExe
            Push-Location $Root
            try {
                & $script:PythonPath $smokeScript 2>&1 | Out-Host
                Assert-NativeSuccess "DeskDive staged MCP handshake"
            }
            finally { Pop-Location }
        }
        finally {
            if ($null -eq $previousExecutable) {
                Remove-Item Env:OLEG_DESKDIVE_EXECUTABLE -ErrorAction SilentlyContinue
            } else {
                $env:OLEG_DESKDIVE_EXECUTABLE = $previousExecutable
            }
        }

        $existing = Get-Item -LiteralPath $destination -Force -ErrorAction SilentlyContinue
        if ($existing -and ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Refusing to replace a reparse-point DeskDive runtime directory: $destination"
        }
        if (Test-Path -LiteralPath $backup) { throw "DeskDive backup already exists; refusing to overwrite it: $backup" }
        $hadPrevious = Test-Path -LiteralPath $destination
        if ($hadPrevious) { Move-Item -LiteralPath $destination -Destination $backup | Out-Null }
        try {
            Move-Item -LiteralPath $stageRoot -Destination $destination | Out-Null
        }
        catch {
            if ($hadPrevious -and (Test-Path -LiteralPath $backup)) {
                Move-Item -LiteralPath $backup -Destination $destination | Out-Null
            }
            throw
        }
        if ($hadPrevious -and (Test-Path -LiteralPath $backup)) {
            Remove-Item -LiteralPath $backup -Recurse -Force -ErrorAction SilentlyContinue
        }
        $script:DeskDiveProvisioningStatus = "passed"
        Write-Host "Pinned DeskDive runtime installed and MCP handshake verified." -ForegroundColor Green
    }
    finally {
        if (Test-Path -LiteralPath $stageRoot) {
            Remove-Item -LiteralPath $stageRoot -Recurse -Force -ErrorAction SilentlyContinue
        }
        if (Test-Path -LiteralPath $tempRoot) {
            Remove-Item -LiteralPath $tempRoot -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
}

function Invoke-UIAXProvisioning {
    param([string]$Root)
    $setupScript = Join-Path $Root "scripts\setup_uiax.ps1"
    $smokeScript = Join-Path $Root "scripts\smoke_uiax_mcp.py"
    foreach ($path in @($setupScript, $smokeScript)) {
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
            throw "Required UIA-X provisioning file is missing: $path"
        }
    }
    $destination = Join-Path $Root "tools\uiax"
    $backup = $destination + ".backup-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
    $existing = Get-Item -LiteralPath $destination -Force -ErrorAction SilentlyContinue
    if ($existing -and ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Refusing to replace a reparse-point UIA-X runtime directory: $destination"
    }
    if (Test-Path -LiteralPath $backup) {
        throw "UIA-X runtime backup already exists; refusing to overwrite it: $backup"
    }
    $hadPrevious = Test-Path -LiteralPath $destination
    if ($hadPrevious) { Move-Item -LiteralPath $destination -Destination $backup | Out-Null }
    try {
        Write-Step "Building UIA-X MCP sidecar in the isolated build workspace"
        & $setupScript -PythonPath $script:PythonPath -TargetRoot $Root
        Assert-NativeSuccess "UIA-X runtime provisioning"
        $executable = Join-Path $destination "uiax-server.exe"
        if (-not (Test-Path -LiteralPath $executable -PathType Leaf)) {
            throw "UIA-X provisioning did not produce its MCP executable: $executable"
        }
        Push-Location $Root
        try {
            & $script:PythonPath $smokeScript --executable $executable 2>&1 | Out-Host
            Assert-NativeSuccess "UIA-X staged MCP handshake"
        }
        finally { Pop-Location }
        if ($hadPrevious -and (Test-Path -LiteralPath $backup)) {
            Remove-Item -LiteralPath $backup -Recurse -Force
        }
        $script:UIAXProvisioningStatus = "passed"
        Write-Host "UIA-X MCP sidecar provisioned and verified." -ForegroundColor Green
    }
    catch {
        if (Test-Path -LiteralPath $destination) {
            Remove-Item -LiteralPath $destination -Recurse -Force -ErrorAction SilentlyContinue
        }
        if ($hadPrevious -and (Test-Path -LiteralPath $backup)) {
            Move-Item -LiteralPath $backup -Destination $destination -ErrorAction SilentlyContinue
        }
        throw
    }
}

function Invoke-RegisteredRuntimeProvisioning {
    param([string]$Root)
    $registry = Get-BuildRegistry -Root $Root
    $runtimeModules = @($registry.windows_build_order | Where-Object { $_.kind -eq "runtime_bundle" })
    foreach ($module in $runtimeModules) {
        switch ([string]$module.handler) {
            "video" { Invoke-VideoRuntimeProvisioning -Root $Root }
            "deskdive" { Invoke-DeskDiveProvisioning -Root $Root }
            "uiax" { Invoke-UIAXProvisioning -Root $Root }
            default { throw "No runtime provisioner is registered for handler '$($module.handler)'." }
        }
    }
}

function Invoke-PackagedRuntimeVerification {
    param([string]$Root, [string]$DistRoot)
    $runtimeAssets = New-Object System.Collections.Generic.List[object]
    $runtimeDirectories = @(
        [pscustomobject]@{ Relative = "tools\deskdive"; Required = $true },
        [pscustomobject]@{ Relative = "tools\uiax"; Required = $true },
        [pscustomobject]@{ Relative = "tools\node26"; Required = ($script:RuntimeProvisioningStatus -eq "passed") },
        [pscustomobject]@{ Relative = "tools\ffmpeg"; Required = ($script:RuntimeProvisioningStatus -eq "passed") },
        [pscustomobject]@{ Relative = "tools\video-node-cache\canvas"; Required = ($script:RuntimeProvisioningStatus -eq "passed") }
    )
    foreach ($entry in $runtimeDirectories) {
        $sourceDirectory = Join-Path $Root $entry.Relative
        if (-not (Test-Path -LiteralPath $sourceDirectory -PathType Container)) {
            if ($entry.Required) { throw "Required runtime directory is missing: $sourceDirectory" }
            continue
        }
        $directoryItem = Get-Item -LiteralPath $sourceDirectory -Force
        if ($directoryItem.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw "Runtime directory cannot be a reparse point: $sourceDirectory"
        }
        $nestedDirectories = @(Get-ChildItem -LiteralPath $sourceDirectory -Directory -Recurse -Force)
        foreach ($nestedDirectory in $nestedDirectories) {
            if ($nestedDirectory.Attributes -band [IO.FileAttributes]::ReparsePoint) {
                throw "Runtime subdirectory cannot be a reparse point: $($nestedDirectory.FullName)"
            }
        }
        $files = @(Get-ChildItem -LiteralPath $sourceDirectory -File -Recurse -Force)
        if ($files.Count -eq 0 -and $entry.Required) {
            throw "Required runtime directory is empty: $sourceDirectory"
        }
        foreach ($file in $files) {
            if ($file.Attributes -band [IO.FileAttributes]::ReparsePoint) {
                throw "Runtime file cannot be a reparse point: $($file.FullName)"
            }
            $relativeSource = $file.FullName.Substring($Root.Length).TrimStart([char[]]@([char]92, [char]47))
            $packageRelative = Join-Path "Олег\_internal" $relativeSource
            $packagedPath = Join-Path $DistRoot $packageRelative
            if (-not (Test-Path -LiteralPath $packagedPath -PathType Leaf)) {
                throw "Packaged runtime asset is missing: $packagedPath"
            }
            $sourceHash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
            $packagedHash = (Get-FileHash -LiteralPath $packagedPath -Algorithm SHA256).Hash.ToLowerInvariant()
            if ($sourceHash -ne $packagedHash) {
                throw "Packaged runtime asset hash mismatch: $packagedPath"
            }
            $runtimeAssets.Add([ordered]@{
                path = $packageRelative.Replace("\", "/")
                size_bytes = $file.Length
                sha256 = $packagedHash
            })
        }
    }

    if ($script:RuntimeProvisioningStatus -eq "passed") {
        $manifestSource = Join-Path $Root "tools\VIDEO_RUNTIME_MANIFEST_RU_EN.txt"
        $manifestPackaged = Join-Path $DistRoot "Олег\_internal\tools\VIDEO_RUNTIME_MANIFEST_RU_EN.txt"
        if (-not (Test-Path -LiteralPath $manifestSource -PathType Leaf) -or
            -not (Test-Path -LiteralPath $manifestPackaged -PathType Leaf)) {
            throw "Video runtime manifest is missing from source or packaged application."
        }
        $sourceHash = (Get-FileHash -LiteralPath $manifestSource -Algorithm SHA256).Hash.ToLowerInvariant()
        $packagedHash = (Get-FileHash -LiteralPath $manifestPackaged -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($sourceHash -ne $packagedHash) { throw "Packaged Video runtime manifest hash mismatch." }
        $runtimeAssets.Add([ordered]@{
            path = "Олег/_internal/tools/VIDEO_RUNTIME_MANIFEST_RU_EN.txt"
            size_bytes = (Get-Item -LiteralPath $manifestSource).Length
            sha256 = $packagedHash
        })
        $packagedTools = Join-Path $DistRoot "Олег\_internal\tools"
        $packagedNode = Join-Path $packagedTools "node26\node.exe"
        $packagedFfmpeg = Join-Path $packagedTools "ffmpeg\bin\ffmpeg.exe"
        $packagedFfprobe = Join-Path $packagedTools "ffmpeg\bin\ffprobe.exe"
        $packagedCanvas = Join-Path $packagedTools "video-node-cache\canvas"
        foreach ($runtimeExecutable in @($packagedNode, $packagedFfmpeg, $packagedFfprobe)) {
            if (-not (Test-Path -LiteralPath $runtimeExecutable -PathType Leaf)) {
                throw "Packaged Video Agent executable is missing: $runtimeExecutable"
            }
        }
        & $packagedNode --version 2>&1 | Out-Host
        Assert-NativeSuccess "Packaged Node.js runtime smoke"
        & $packagedFfmpeg -version 2>&1 | Out-Host
        Assert-NativeSuccess "Packaged FFmpeg runtime smoke"
        & $packagedFfprobe -version 2>&1 | Out-Host
        Assert-NativeSuccess "Packaged ffprobe runtime smoke"
        Push-Location $packagedCanvas
        try {
            & $packagedNode -e "const c=require('@napi-rs/canvas'); console.log(c.createCanvas(16,16).width)"
            Assert-NativeSuccess "Packaged Canvas runtime smoke"
        }
        finally { Pop-Location }
    }

    $packagedUIAX = Join-Path $DistRoot "Олег\_internal\tools\uiax\uiax-server.exe"
    $uiaxSmoke = Join-Path $Root "scripts\smoke_uiax_mcp.py"
    if (-not (Test-Path -LiteralPath $packagedUIAX -PathType Leaf)) {
        throw "Packaged UIA-X sidecar is missing: $packagedUIAX"
    }
    Write-Step "Packaged UIA-X MCP smoke test"
    Push-Location $Root
    try {
        & $script:PythonPath $uiaxSmoke --executable $packagedUIAX 2>&1 | Out-Host
        Assert-NativeSuccess "Packaged UIA-X MCP smoke test"
    }
    finally { Pop-Location }

    $packagedDeskDive = Join-Path $DistRoot "Олег\_internal\tools\deskdive\deskdive.exe"
    $deskDiveSmoke = Join-Path $Root "scripts\smoke_deskdive_mcp.py"
    if (-not (Test-Path -LiteralPath $packagedDeskDive -PathType Leaf)) {
        throw "Packaged DeskDive runtime is missing: $packagedDeskDive"
    }
    $previousExecutable = $env:OLEG_DESKDIVE_EXECUTABLE
    try {
        $env:OLEG_DESKDIVE_EXECUTABLE = $packagedDeskDive
        Push-Location $Root
        try {
            & $script:PythonPath $deskDiveSmoke 2>&1 | Out-Host
            Assert-NativeSuccess "Packaged DeskDive MCP smoke test"
        }
        finally { Pop-Location }
    }
    finally {
        if ($null -eq $previousExecutable) {
            Remove-Item Env:OLEG_DESKDIVE_EXECUTABLE -ErrorAction SilentlyContinue
        } else {
            $env:OLEG_DESKDIVE_EXECUTABLE = $previousExecutable
        }
    }
    return $runtimeAssets.ToArray()
}

function Invoke-VideoAgentRuntimeSmoke {
    param([string]$Root)
    if ($SkipVideoRuntimeProvisioning) {
        $script:VideoAgentSmokeStatus = "skipped-by-user"
        $script:VideoAgentSmokeReport = $null
        Write-Host "Video Agent runtime smoke skipped by explicit -SkipVideoRuntimeProvisioning; this candidate is not a verified Video Agent build." -ForegroundColor Yellow
        return
    }

    $silentScript = Join-Path $Root "scripts\video_agent_render_smoke.py"
    $soundScript = Join-Path $Root "scripts\video_agent_sound_smoke.py"
    foreach ($path in @($silentScript, $soundScript)) {
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
            throw "Required Video Agent runtime smoke script is missing: $path"
        }
    }

    $stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
    $smokeRoot = Join-Path (Join-Path $env:LOCALAPPDATA "OlegAssistant\smoke-runs") $stamp
    $silentOutput = Join-Path $smokeRoot "silent"
    $soundOutput = Join-Path $smokeRoot "sound"
    New-Item -ItemType Directory -Force -Path $silentOutput, $soundOutput | Out-Null

    Write-Step "Running integrated Video Agent silent MP4 smoke"
    & $script:PythonPath $silentScript --output-dir $silentOutput 2>&1 | Out-Host
    Assert-NativeSuccess "Video Agent silent MP4 smoke"

    Write-Step "Running integrated Video Agent procedural sound and MP4 audio smoke"
    & $script:PythonPath $soundScript --output-dir $soundOutput 2>&1 | Out-Host
    Assert-NativeSuccess "Video Agent procedural sound smoke"

    $script:VideoAgentSmokeStatus = "passed"
    $script:VideoAgentSmokeReport = $smokeRoot
    Write-Host ("Video Agent runtime smoke reports: {0}" -f $smokeRoot) -ForegroundColor Green
}


function Invoke-VideoAgentAcceptance {
    param([string]$Root)

    $stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
    $acceptanceRoot = Join-Path (Join-Path $env:LOCALAPPDATA "OlegAssistant\acceptance\video-agent") $stamp
    $artifactRoot = Join-Path $acceptanceRoot "artifacts"
    New-Item -ItemType Directory -Force -Path $artifactRoot | Out-Null

    $pythonCandidates = @(
        (Join-Path $Root ".build-venv\Scripts\python.exe"),
        (Join-Path $Root ".venv\Scripts\python.exe"),
        (Join-Path $Root "venv\Scripts\python.exe")
    )
    $python = $pythonCandidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
    if (-not $python) { $python = Get-Python312 }
    $python = (Resolve-Path -LiteralPath $python).Path

    $report = [ordered]@{
        schema_version = 1
        acceptance = "Oleg Video Agent local acceptance"
        started_at_utc = (Get-Date).ToUniversalTime().ToString("o")
        repository = $Root
        python = $python
        python_version = $null
        branch = $null
        commit = $null
        contract_tests = [ordered]@{ status = "not-run"; exit_code = $null; selection = @(
            "tests/test_video_first_render_application.py",
            "tests/test_video_render_jobs.py",
            "tests/test_video_render_worker.py",
            "tests/test_video_rendering_subtitles.py",
            "tests/test_video_voiceover.py",
            "tests/test_first_render_worker_recovery.py",
            "tests/test_tool_registry.py"
        ) }
        narrated_render = [ordered]@{ status = "not-run"; report = $null; mp4 = $null; sha256 = $null; size_bytes = $null }
        first_render_remotion = [ordered]@{ status = "not-run"; report = $null; mp4 = $null; sha256 = $null; size_bytes = $null }
        result = "failed"
        notes = @(
            "This mode does not build, install, deploy, or modify the Oleg executable.",
            "The legacy narrated smoke validates the integrated VideoEngine / explainer-video path.",
            "The separate First Render smoke validates FirstRenderApplication, durable queue, isolated Piper, Remotion render, MP4 audio/subtitle streams and ffprobe acceptance."
        )
        report_path = (Join-Path $acceptanceRoot "acceptance-report.json")
    }

    Push-Location $Root
    try {
        if (Test-Path -LiteralPath (Join-Path $Root ".git")) {
            $git = Get-CommandPath "git.exe"
            if (-not $git) { $git = Get-CommandPath "git" }
            if ($git) {
                $report.branch = (& $git -C $Root rev-parse --abbrev-ref HEAD 2>$null | Out-String).Trim()
                $report.commit = (& $git -C $Root rev-parse HEAD 2>$null | Out-String).Trim()
            }
        } else {
            $report.notes += "Source snapshot has no Git metadata; branch and commit are unavailable."
        }
        $report.python_version = (& $python --version 2>&1 | Out-String).Trim()

        Write-Step "Running focused First Render contract and recovery tests"
        $testPaths = @($report.contract_tests.selection)
        & $python -m pytest -q @testPaths 2>&1 | Out-Host
        $testExit = $LASTEXITCODE
        $report.contract_tests.exit_code = $testExit
        $report.contract_tests.status = if ($testExit -eq 0) { "passed" } else { "failed" }
        if ($testExit -ne 0) { throw "First Render contract tests failed with exit code $testExit." }

        # A clean clone does not contain initialized submodule contents or the
        # repository-local Node/FFmpeg/Canvas bundle. Prepare these prerequisites
        # through the same cumulative build orchestrator before running the smoke.
        $filmScript = Join-Path $Root "third_party\explainer-video\skills\make\scripts\film\film.mjs"
        if (-not (Test-Path -LiteralPath $filmScript -PathType Leaf)) {
            if (-not (Test-Path -LiteralPath (Join-Path $Root ".git"))) {
                throw "The source snapshot has no initialized explainer-video submodule. Use a Git checkout and run git submodule update --init --recursive."
            }
            $git = Get-CommandPath "git.exe"
            if (-not $git) { $git = Get-CommandPath "git" }
            if (-not $git) { throw "Git is required to initialize the pinned explainer-video submodule." }
            Write-Step "Initializing the pinned explainer-video Git submodule"
            # Windows PowerShell 5.1 can promote native stderr text (including
            # Git's informational "registered for path" line) to a terminating
            # ErrorRecord when ErrorActionPreference is Stop. Capture both native
            # streams through Start-Process and judge success by the real exit code.
            $submoduleLogRoot = Join-Path ([IO.Path]::GetTempPath()) ("oleg-submodule-" + [guid]::NewGuid().ToString("N"))
            $submoduleStdout = $submoduleLogRoot + ".stdout.log"
            $submoduleStderr = $submoduleLogRoot + ".stderr.log"
            try {
                $gitArguments = @(
                    "-C",
                    ('"{0}"' -f $Root),
                    "submodule",
                    "update",
                    "--init",
                    "--recursive",
                    "--progress"
                )
                $gitProcess = Start-Process -FilePath $git -ArgumentList $gitArguments -Wait -PassThru -NoNewWindow -RedirectStandardOutput $submoduleStdout -RedirectStandardError $submoduleStderr
                if (Test-Path -LiteralPath $submoduleStdout -PathType Leaf) {
                    Get-Content -LiteralPath $submoduleStdout | Out-Host
                }
                if (Test-Path -LiteralPath $submoduleStderr -PathType Leaf) {
                    Get-Content -LiteralPath $submoduleStderr | Out-Host
                }
                if ($gitProcess.ExitCode -ne 0) {
                    throw ("explainer-video submodule initialization failed with exit code {0}." -f $gitProcess.ExitCode)
                }
            }
            finally {
                Remove-Item -LiteralPath $submoduleStdout, $submoduleStderr -Force -ErrorAction SilentlyContinue
            }
        }
        if (-not (Test-Path -LiteralPath $filmScript -PathType Leaf)) {
            throw "Pinned explainer-video source is still missing after submodule initialization: $filmScript"
        }

        Write-Step "Provisioning pinned Node.js 26, LGPL FFmpeg, Canvas and checking voice runtime"
        Invoke-VideoRuntimeProvisioning -Root $Root
        if ($script:RuntimeProvisioningStatus -ne "passed") {
            throw "Video runtime provisioning is required for narrated MP4 acceptance; status: $script:RuntimeProvisioningStatus"
        }

        $smokeScript = Join-Path $Root "scripts\video_agent_narrated_smoke.py"
        if (-not (Test-Path -LiteralPath $smokeScript -PathType Leaf)) {
            throw "Narrated Video Agent smoke script is missing: $smokeScript"
        }
        Write-Step "Running a real local Piper + Whisper narrated MP4 smoke"
        & $python $smokeScript --output-dir $artifactRoot --data-dir (Join-Path $env:LOCALAPPDATA "OlegAssistant") 2>&1 | Out-Host
        $smokeExit = $LASTEXITCODE
        if ($smokeExit -ne 0) { throw "Narrated MP4 smoke failed with exit code $smokeExit." }

        $smokeReportPath = Join-Path $artifactRoot "narrated-render-report.json"
        if (-not (Test-Path -LiteralPath $smokeReportPath -PathType Leaf)) {
            throw "Narrated render did not produce its acceptance report: $smokeReportPath"
        }
        $smokeReport = Get-Content -LiteralPath $smokeReportPath -Raw | ConvertFrom-Json
        if ($smokeReport.status -ne "verified") { throw "Narrated render report is not verified." }
        $mp4Path = [string]$smokeReport.video_path
        if (-not (Test-Path -LiteralPath $mp4Path -PathType Leaf)) { throw "Verified MP4 is missing: $mp4Path" }
        $mp4Item = Get-Item -LiteralPath $mp4Path
        if ($mp4Item.Length -lt 2048) { throw "Verified MP4 is unexpectedly small." }
        $hash = (Get-FileHash -LiteralPath $mp4Path -Algorithm SHA256).Hash.ToLowerInvariant()

        $report.narrated_render.status = "verified"
        $report.narrated_render.report = $smokeReportPath
        $report.narrated_render.mp4 = $mp4Path
        $report.narrated_render.sha256 = $hash
        $report.narrated_render.size_bytes = $mp4Item.Length

        $firstRenderSmokeScript = Join-Path $Root "scripts\video_agent_first_render_smoke.py"
        if (-not (Test-Path -LiteralPath $firstRenderSmokeScript -PathType Leaf)) {
            throw "First Render Remotion smoke script is missing: $firstRenderSmokeScript"
        }
        $firstRenderOutputRoot = Join-Path $artifactRoot "first-render-remotion"
        New-Item -ItemType Directory -Force -Path $firstRenderOutputRoot | Out-Null
        Write-Step "Running a real FirstRenderApplication + Piper + Remotion durable-queue MP4 smoke"
        & $python $firstRenderSmokeScript --output-dir $firstRenderOutputRoot --data-dir (Join-Path $env:LOCALAPPDATA "OlegAssistant") 2>&1 | Out-Host
        $firstRenderExit = $LASTEXITCODE
        if ($firstRenderExit -ne 0) { throw "First Render Remotion smoke failed with exit code $firstRenderExit." }

        $firstRenderReportPath = Join-Path $firstRenderOutputRoot "first-render-remotion-report.json"
        if (-not (Test-Path -LiteralPath $firstRenderReportPath -PathType Leaf)) {
            throw "First Render Remotion smoke did not produce its report: $firstRenderReportPath"
        }
        $firstRenderReport = Get-Content -LiteralPath $firstRenderReportPath -Raw | ConvertFrom-Json
        if ($firstRenderReport.status -ne "verified") { throw "First Render Remotion report is not verified." }
        $firstRenderMp4Path = [string]$firstRenderReport.video_path
        if (-not (Test-Path -LiteralPath $firstRenderMp4Path -PathType Leaf)) {
            throw "Verified First Render Remotion MP4 is missing: $firstRenderMp4Path"
        }
        $firstRenderMp4Item = Get-Item -LiteralPath $firstRenderMp4Path
        if ($firstRenderMp4Item.Length -lt 2048) { throw "First Render Remotion MP4 is unexpectedly small." }
        $firstRenderHash = (Get-FileHash -LiteralPath $firstRenderMp4Path -Algorithm SHA256).Hash.ToLowerInvariant()

        $report.first_render_remotion.status = "verified"
        $report.first_render_remotion.report = $firstRenderReportPath
        $report.first_render_remotion.mp4 = $firstRenderMp4Path
        $report.first_render_remotion.sha256 = $firstRenderHash
        $report.first_render_remotion.size_bytes = $firstRenderMp4Item.Length
        $report.result = "passed"
    }
    catch {
        $report.result = "failed"
        $report.failure = $_.Exception.Message
        throw
    }
    finally {
        $report.finished_at_utc = (Get-Date).ToUniversalTime().ToString("o")
        $json = $report | ConvertTo-Json -Depth 8
        $json | Set-Content -LiteralPath $report.report_path -Encoding UTF8
        Write-Host ("Video Agent acceptance report: {0}" -f $report.report_path) -ForegroundColor Cyan
        Pop-Location
    }

    Write-Host "Video Agent local acceptance passed." -ForegroundColor Green
    Write-Host ("MP4: {0}" -f $report.narrated_render.mp4)
    Write-Host ("SHA-256: {0}" -f $report.narrated_render.sha256)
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
    foreach ($module in @($registry.windows_build_order | Where-Object { $_.kind -eq "pyinstaller_spec" })) {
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
    foreach ($module in @($registry.windows_modules | Where-Object { $_.kind -eq "pyinstaller_spec" -and -not [string]::IsNullOrWhiteSpace([string]$_.bundle_into_core) })) {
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

    $registeredComponents = @(
        foreach ($component in @($registry.modules)) {
            $componentState = "not-selected"
            if ($component.kind -eq "android_gradle" -and $component.enabled -ne $true) {
                $componentState = "declared-but-disabled-pending-gradle-target"
            } elseif ($component.enabled -ne $true) {
                $componentState = "disabled"
            } else {
                switch ([string]$component.kind) {
                    "pyinstaller_spec" { $componentState = "built-separately" }
                    "python_package" { $componentState = "installed-in-build-environment" }
                    "in_process" { $componentState = "included-in-core-source" }
                    "runtime_bundle" {
                        switch ([string]$component.handler) {
                            "video" { $componentState = $script:RuntimeProvisioningStatus }
                            "deskdive" { $componentState = $script:DeskDiveProvisioningStatus }
                            "uiax" { $componentState = $script:UIAXProvisioningStatus }
                        }
                    }
                }
            }
            [ordered]@{
                id = [string]$component.id
                display_name = [string]$component.display_name
                kind = [string]$component.kind
                enabled = [bool]$component.enabled
                platforms = @($component.platforms)
                state = $componentState
            }
        }
    )

    $manifest = [ordered]@{
        product = [string]$registry.product
        build_id = $stamp
        created_utc = (Get-Date).ToUniversalTime().ToString("o")
        source_branch = $script:SourceBranch
        source_commit = (& git -C $Root rev-parse HEAD 2>$null | Out-String).Trim()
        python_version = (& $script:PythonPath --version 2>&1 | Out-String).Trim()
        registry_schema_version = $registry.schema_version
        dependency_order = @($registry.windows_build_order | ForEach-Object { [string]$_.id })
        registered_components = @($registeredComponents)
        video_runtime_status = $script:RuntimeProvisioningStatus
        video_runtime_smoke_status = [string]$script:VideoAgentSmokeStatus
        video_runtime_smoke_report = [string]$script:VideoAgentSmokeReport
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
    $candidateManifestPath = New-CandidateManifest -Root $Root -Registry $registry -BuildManifest $manifest -BuildRoot $script:BuildRoot
    $hashManifest = Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256

    Write-Host ""
    Write-Host "BUILD CANDIDATE CREATED" -ForegroundColor Green
    Write-Host ("Output: {0}" -f $distRoot)
    Write-Host ("Manifest: {0}" -f $manifestPath)
    Write-Host ("Candidate manifest: {0}" -f $candidateManifestPath)
    Write-Host ("Manifest SHA-256: {0}" -f $hashManifest.Hash.ToLowerInvariant())
    Write-Host ("Packaged modules: {0}" -f ($components -join ", "))
    Write-Host "The current installed Oleg application and user data were not replaced."
    Write-Host "This is a build candidate, not a verified Windows release or an installed update."
    if (-not $KeepBuildWork) { Remove-Item -LiteralPath $workRoot -Recurse -Force }
}


function Test-OlegBuildCandidate {
    param([string]$BuildRoot)
    $manifestPath = Join-Path $BuildRoot "build-manifest.json"
    $distRoot = Join-Path $BuildRoot "dist"
    if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) { throw "Build manifest is missing: $manifestPath" }
    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    $entries = @($manifest.executables) + @($manifest.bundled_executables) + @($manifest.runtime_assets)
    if ($entries.Count -eq 0) { throw "Build manifest contains no verifiable artifacts." }
    foreach ($entry in $entries) {
        $relative = ([string]$entry.path).Replace("/", [string][IO.Path]::DirectorySeparatorChar)
        if ([string]::IsNullOrWhiteSpace($relative) -or [IO.Path]::IsPathRooted($relative) -or $relative -match '(^|[\\/])\.\.([\\/]|$)') { throw "Unsafe artifact path: $($entry.path)" }
        $path = Join-Path $distRoot $relative
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Build artifact is missing: $path" }
        $actual = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actual -ne ([string]$entry.sha256).ToLowerInvariant()) { throw "SHA-256 mismatch: $path" }
    }
    $core = Join-Path $distRoot "Олег"
    if (-not (Test-Path -LiteralPath (Join-Path $core "Олег.exe") -PathType Leaf)) { throw "Oleg desktop executable is missing." }
    return $core
}

function Invoke-OlegDeploy {
    param([string]$BuildRoot, [string]$DestinationRoot)
    if ([string]::IsNullOrWhiteSpace($DestinationRoot)) { throw "-InstallPath is required for -Action Deploy." }
    $source = (Resolve-Path -LiteralPath (Test-OlegBuildCandidate $BuildRoot)).Path
    $destination = [IO.Path]::GetFullPath($DestinationRoot).TrimEnd([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar)
    if ($destination -eq [IO.Path]::GetPathRoot($destination).TrimEnd('\')) { throw "InstallPath must be a dedicated application directory." }
    $buildFull = [IO.Path]::GetFullPath($BuildRoot).TrimEnd('\')
    $repoFull = [IO.Path]::GetFullPath((Get-RepoRoot)).TrimEnd('\')
    if ($destination.Equals($source, [StringComparison]::OrdinalIgnoreCase) -or
        $destination.StartsWith(($buildFull + '\'), [StringComparison]::OrdinalIgnoreCase) -or
        $buildFull.StartsWith(($destination + '\'), [StringComparison]::OrdinalIgnoreCase) -or
        $destination.Equals($repoFull, [StringComparison]::OrdinalIgnoreCase) -or
        $destination.StartsWith(($repoFull + '\'), [StringComparison]::OrdinalIgnoreCase) -or
        $repoFull.StartsWith(($destination + '\'), [StringComparison]::OrdinalIgnoreCase)) {
        throw "InstallPath must be a dedicated directory outside the source checkout and build workspace."
    }
    if (Test-Path -LiteralPath $destination -PathType Leaf) { throw "InstallPath points to a file." }
    $stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
    $backupDir = Join-Path (Join-Path $env:LOCALAPPDATA "OlegAssistant\install-backups") $stamp
    $backupCopy = Join-Path $backupDir "previous-install"
    $staging = $destination + ".oleg-staging-" + $stamp
    $swap = $destination + ".oleg-swap-" + $stamp
    $hadPrevious = Test-Path -LiteralPath $destination -PathType Container
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $destination), $backupDir | Out-Null
    try {
        if ($hadPrevious) {
            Copy-Item -LiteralPath $destination -Destination $backupCopy -Recurse -Force
            if (-not (Test-Path -LiteralPath (Join-Path $backupCopy "Олег.exe") -PathType Leaf)) { throw "Previous install backup is incomplete." }
        }
        Copy-Item -LiteralPath $source -Destination $staging -Recurse -Force
        if (-not (Test-Path -LiteralPath (Join-Path $staging "Олег.exe") -PathType Leaf)) { throw "Staged install is incomplete." }
        $metadata = [ordered]@{ schema_version=1; state="prepared"; destination_path=$destination; backup_path=$(if ($hadPrevious) {$backupCopy} else {$null}); had_previous=$hadPrevious; installed_at_utc=(Get-Date).ToUniversalTime().ToString("o"); build_root=[IO.Path]::GetFullPath($BuildRoot) }
        $metadata | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $backupDir "backup.json") -Encoding UTF8
        if ($hadPrevious) { Move-Item -LiteralPath $destination -Destination $swap }
        try { Move-Item -LiteralPath $staging -Destination $destination }
        catch { if ($hadPrevious -and (Test-Path -LiteralPath $swap)) { Move-Item -LiteralPath $swap -Destination $destination }; throw }
        $metadata.state = "installed"
        $metadata | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $backupDir "backup.json") -Encoding UTF8
        $candidateManifestPath = Join-Path $BuildRoot "candidate-manifest.json"
        if (Test-Path -LiteralPath $candidateManifestPath -PathType Leaf) {
            $candidate = Get-Content -LiteralPath $candidateManifestPath -Raw | ConvertFrom-Json
            if ($hadPrevious) {
                $candidate.rollback.previous_candidate = [string]$backupCopy
                $candidate.rollback.backup_ref = [string]$backupDir
            } else {
                $candidate.rollback.previous_candidate = "none"
                $candidate.rollback.backup_ref = "no-previous-install"
            }
            $candidate | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $candidateManifestPath -Encoding UTF8
            $validator = Join-Path (Get-RepoRoot) "tools\build_candidate_manifest.py"
            & $script:PythonPath $validator $candidateManifestPath 2>&1 | Out-Host
            Assert-NativeSuccess "post-deploy candidate manifest validation"
        }
        if (Test-Path -LiteralPath $swap) { Remove-Item -LiteralPath $swap -Recurse -Force -ErrorAction SilentlyContinue }
        Write-Host ("Oleg installed transactionally to {0}" -f $destination) -ForegroundColor Green
        if ($hadPrevious) { Write-Host ("Previous version retained at {0}" -f $backupCopy) -ForegroundColor Green }
        Write-Host "User data under AppData was not replaced or deleted."
    } catch {
        if (Test-Path -LiteralPath $staging) { Remove-Item -LiteralPath $staging -Recurse -Force -ErrorAction SilentlyContinue }
        if ($hadPrevious -and (Test-Path -LiteralPath $swap)) {
            if (Test-Path -LiteralPath $destination) { Remove-Item -LiteralPath $destination -Recurse -Force -ErrorAction SilentlyContinue }
            Move-Item -LiteralPath $swap -Destination $destination -ErrorAction SilentlyContinue
        } elseif (-not $hadPrevious -and (Test-Path -LiteralPath $destination) -and (Test-Path -LiteralPath (Join-Path $backupDir "backup.json"))) {
            Remove-Item -LiteralPath $destination -Recurse -Force -ErrorAction SilentlyContinue
        }
        throw
    }
}

function Invoke-OlegRollback {
    param([string]$DestinationRoot)
    if ([string]::IsNullOrWhiteSpace($DestinationRoot)) { throw "-InstallPath is required for -Action Rollback." }
    $destination = [IO.Path]::GetFullPath($DestinationRoot).TrimEnd([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar)
    $backupRoot = Join-Path $env:LOCALAPPDATA "OlegAssistant\install-backups"
    if (-not (Test-Path -LiteralPath $backupRoot -PathType Container)) { throw "No Oleg install backups exist." }
    $selected = $null
    foreach ($directory in (Get-ChildItem -LiteralPath $backupRoot -Directory | Sort-Object Name -Descending)) {
        $metadataPath = Join-Path $directory.FullName "backup.json"
        if (-not (Test-Path -LiteralPath $metadataPath -PathType Leaf)) { continue }
        try { $metadata = Get-Content -LiteralPath $metadataPath -Raw | ConvertFrom-Json } catch { continue }
        if ($metadata.state -eq "installed" -and $metadata.had_previous -eq $true -and ([string]$metadata.destination_path).Equals($destination, [StringComparison]::OrdinalIgnoreCase) -and (Test-Path -LiteralPath $metadata.backup_path -PathType Container)) { $selected = $metadata; break }
    }
    if ($null -eq $selected) { throw "No restorable previous Oleg version was found for $destination" }
    $stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
    $staging = $destination + ".oleg-rollback-staging-" + $stamp
    $swap = $destination + ".oleg-rollback-swap-" + $stamp
    try {
        Copy-Item -LiteralPath $selected.backup_path -Destination $staging -Recurse -Force
        if (-not (Test-Path -LiteralPath (Join-Path $staging "Олег.exe") -PathType Leaf)) { throw "Rollback backup is incomplete." }
        if (Test-Path -LiteralPath $destination) { Move-Item -LiteralPath $destination -Destination $swap }
        try { Move-Item -LiteralPath $staging -Destination $destination }
        catch { if (Test-Path -LiteralPath $swap) { Move-Item -LiteralPath $swap -Destination $destination }; throw }
        if (Test-Path -LiteralPath $swap) { Remove-Item -LiteralPath $swap -Recurse -Force }
        Write-Host ("Oleg rolled back to {0}" -f $destination) -ForegroundColor Green
        Write-Host ("Backup retained: {0}" -f $selected.backup_path)
        Write-Host "User data under AppData was not modified."
    } catch {
        if (Test-Path -LiteralPath $staging) { Remove-Item -LiteralPath $staging -Recurse -Force -ErrorAction SilentlyContinue }
        if (-not (Test-Path -LiteralPath $destination) -and (Test-Path -LiteralPath $swap)) { Move-Item -LiteralPath $swap -Destination $destination -ErrorAction SilentlyContinue }
        throw
    }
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
    $candidateManifestPath = Join-Path $latest.FullName "candidate-manifest.json"
    if (Test-Path -LiteralPath $candidateManifestPath -PathType Leaf) {
        $python = Get-Command python -ErrorAction SilentlyContinue
        if ($null -eq $python) { throw "Python is required to verify candidate-manifest.json." }
        $validator = Join-Path (Get-RepoRoot) "tools\build_candidate_manifest.py"
        & $python.Source $validator $candidateManifestPath 2>&1 | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "Candidate manifest validation failed." }
    } else {
        Write-Host "Legacy build candidate has no candidate-manifest.json; SHA-256 checks above remain valid." -ForegroundColor Yellow
    }
    Write-Host ("Verified candidate files, SHA-256 and candidate manifest: {0}" -f $latest.FullName) -ForegroundColor Green
    Write-Host "This checks file presence and integrity only; it does not launch the GUI or render a video."
}

try {
    if ($env:OS -ne "Windows_NT") { throw "This script must run on Windows." }
    if (-not [Environment]::Is64BitOperatingSystem) { throw "Oleg Windows build requires 64-bit Windows." }
    if ($PSVersionTable.PSVersion -lt [version]"5.1") { throw "Windows PowerShell 5.1 or PowerShell 7+ is required." }

    $repoRoot = Get-RepoRoot -AllowSourceSnapshot:$VideoAgentAcceptance -ScriptRoot $PSScriptRoot
    $transcriptRoot = Join-Path $env:LOCALAPPDATA "OlegAssistant\logs"
    New-Item -ItemType Directory -Force -Path $transcriptRoot | Out-Null
    $script:LogPath = Join-Path $transcriptRoot ("build-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ") + ".log")
    Start-Transcript -LiteralPath $script:LogPath -Force | Out-Null

    Write-Host "OLEG CUMULATIVE WINDOWS BUILD / UPDATE" -ForegroundColor Cyan
    Write-Host ("Action: {0}" -f $Action)
    Write-Host ("Repository: {0}" -f $repoRoot)
    Write-Host ("Log: {0}" -f $script:LogPath)

    if ($VideoAgentAcceptance) {
        Invoke-VideoAgentAcceptance -Root $repoRoot
    } elseif ($Action -eq "Verify") {
        Invoke-VerifyLatest
    } elseif ($Action -eq "Rollback") {
        Invoke-OlegRollback -DestinationRoot $InstallPath
    } else {
        if ($Action -eq "Deploy" -and [string]::IsNullOrWhiteSpace($InstallPath)) { throw "-InstallPath is required for -Action Deploy." }
        if ($Action -eq "Update") {
            Write-Step "Safely updating the current Git branch"
            Invoke-GitUpdate -Root $repoRoot
        }
        $workspaceHelper = Join-Path $repoRoot "scripts\windows\Build-Oleg.Workspace.ps1"
        if (-not (Test-Path -LiteralPath $workspaceHelper -PathType Leaf)) {
            throw "Isolated build workspace helper is missing: $workspaceHelper"
        }
        . $workspaceHelper
        $workspace = New-OlegBuildWorkspace -SourceRoot $repoRoot
        $script:SourceBranch = $workspace.Branch
        $script:SourceCommit = $workspace.Commit
        $buildRoot = $workspace.Path
        Write-Host ("Build workspace: {0}" -f $buildRoot) -ForegroundColor DarkGray
        Initialize-BuildEnvironment -Root $buildRoot
        if ($Action -eq "Prepare") {
            Write-Host "Isolated build environment is prepared and retained for this source commit. No application files were built or installed." -ForegroundColor Green
        } else {
            if ($Action -eq "FullBuild" -or $Action -eq "Update" -or $Action -eq "Deploy") {
                Invoke-ProjectTests -Root $buildRoot
            } elseif ($Action -eq "Build") {
                Write-Host "Build action skips pytest. Use FullBuild, Update or Deploy for test-gated builds." -ForegroundColor Yellow
            }
            Invoke-RegisteredRuntimeProvisioning -Root $buildRoot
            Invoke-VideoAgentRuntimeSmoke -Root $buildRoot
            Invoke-FullBuild -Root $buildRoot
            if ($Action -eq "Deploy" -or ($Action -eq "Update" -and -not [string]::IsNullOrWhiteSpace($InstallPath))) { Invoke-OlegDeploy -BuildRoot $script:BuildRoot -DestinationRoot $InstallPath }
        }
    }
    Write-Host ""
    if ($Action -eq "Deploy") { Write-Host "Build, artifact verification and transactional deployment completed." -ForegroundColor Green }
    elseif ($Action -eq "Rollback") { Write-Host "Rollback completed." -ForegroundColor Green }
    else { Write-Host "Completed. Review the build manifest and log before any installation step." -ForegroundColor Green }
} catch {
    Write-Host ""
    Write-Host ("FAILED: " + $_.Exception.Message) -ForegroundColor Red
    Write-Host "No existing installed Oleg application or user database was intentionally modified." -ForegroundColor Yellow
    $script:ExitCode = 1
} finally {
    if ($script:LogPath) { try { Stop-Transcript | Out-Null } catch {} }
}
if ($script:ExitCode -ne 0) { exit $script:ExitCode }
