[CmdletBinding()]
param([string]$PythonExecutable)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$PSNativeCommandUseErrorActionPreference = $false

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$dataRoot = Join-Path $env:LOCALAPPDATA 'OlegAssistant'
$toolsRoot = Join-Path $dataRoot 'tools'
$venv = Join-Path $toolsRoot 'video-python'
$stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssfffZ')
$stageVenv = Join-Path $toolsRoot ("video-python.stage-" + $stamp)
$python = Join-Path $venv 'Scripts\python.exe'
$stagedPython = Join-Path $stageVenv 'Scripts\python.exe'
$requirements = Join-Path $repoRoot 'requirements-video.txt'

New-Item -ItemType Directory -Force -Path $toolsRoot | Out-Null
if (!(Test-Path -LiteralPath $requirements -PathType Leaf)) {
    throw "Video Agent requirements file is missing: $requirements"
}

if (Test-Path -LiteralPath $python -PathType Leaf) {
    & $python -c "import av, faster_whisper, piper_tts; assert av.__version__ == '18.0.0', f'Expected PyAV 18.0.0, got {av.__version__}'; print('Video voice runtime already ready:', av.__version__, faster_whisper.__version__)" 2>&1 | Out-Host
    if ($LASTEXITCODE -eq 0) {
        Write-Host "Video voice runtime is ready at $venv"
        return
    }
    throw "An existing Video Agent venv is incompatible. It was preserved; inspect it before replacing it."
}
if (Test-Path -LiteralPath $venv) {
    throw "An existing Video Agent runtime path is not a valid venv. It was preserved: $venv"
}
if (Test-Path -LiteralPath $stageVenv) {
    throw "Video Agent staging venv already exists; refusing to overwrite it: $stageVenv"
}

try {
    $pythonCommandPath = $PythonExecutable
    if ([string]::IsNullOrWhiteSpace($pythonCommandPath)) {
        $pyLauncher = Get-Command 'py.exe' -ErrorAction SilentlyContinue
        if ($null -ne $pyLauncher) {
            & $pyLauncher.Source -3.12 -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version"
            if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 is required for the Video Agent voice runtime.' }
            & $pyLauncher.Source -3.12 -m venv $stageVenv
        } else {
            $pythonCommand = Get-Command 'python.exe' -ErrorAction SilentlyContinue
            if ($null -eq $pythonCommand) { throw 'Python 3.12 was not found. Install Python 3.12 and rerun this script.' }
            $pythonCommandPath = $pythonCommand.Source
        }
    }
    if (-not [string]::IsNullOrWhiteSpace($pythonCommandPath)) {
        if (-not (Test-Path -LiteralPath $pythonCommandPath -PathType Leaf)) {
            throw "Configured Python executable does not exist: $pythonCommandPath"
        }
        & $pythonCommandPath -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version"
        if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 is required for the Video Agent voice runtime.' }
        & $pythonCommandPath -m venv $stageVenv
    }
    if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $stagedPython -PathType Leaf)) {
        throw 'Failed to create the isolated Video Agent Python staging environment.'
    }

    & $stagedPython -m pip install --disable-pip-version-check --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw 'Failed to upgrade pip in the Video Agent staging venv.' }
    & $stagedPython -m pip install --disable-pip-version-check --no-warn-script-location -r $requirements
    if ($LASTEXITCODE -ne 0) { throw 'Failed to install pinned Video Agent voice dependencies.' }
    & $stagedPython -c "import av, faster_whisper, piper_tts; assert av.__version__ == '18.0.0', f'Expected PyAV 18.0.0, got {av.__version__}'; print('Video voice runtime ready:', av.__version__, faster_whisper.__version__)" 2>&1 | Out-Host
    if ($LASTEXITCODE -ne 0) { throw 'Video Agent voice runtime verification failed.' }

    if (Test-Path -LiteralPath $venv) {
        throw "Video Agent runtime destination appeared during provisioning; refusing to overwrite it: $venv"
    }
    Move-Item -LiteralPath $stageVenv -Destination $venv
    Write-Host "Video voice runtime installed transactionally at $venv"
}
finally {
    if (Test-Path -LiteralPath $stageVenv) {
        Remove-Item -LiteralPath $stageVenv -Recurse -Force -ErrorAction SilentlyContinue
    }
}
