$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$dataRoot = Join-Path $env:LOCALAPPDATA 'OlegAssistant'
$toolsRoot = Join-Path $dataRoot 'tools'
$venv = Join-Path $toolsRoot 'video-python'
$python = Join-Path $venv 'Scripts\python.exe'
$requirements = Join-Path $repoRoot 'requirements-video.txt'

New-Item -ItemType Directory -Force -Path $toolsRoot | Out-Null
if (!(Test-Path -LiteralPath $requirements)) {
    throw "Video Agent requirements file is missing: $requirements"
}

if (Test-Path -LiteralPath $python) {
    & $python -c "import av, faster_whisper, piper_tts; assert av.__version__ == '18.0.0', f'Expected PyAV 18.0.0, got {av.__version__}'; print('Video voice runtime already ready:', av.__version__, faster_whisper.__version__)"
    if ($LASTEXITCODE -eq 0) {
        Write-Host "Video voice runtime is ready at $venv"
        exit 0
    }
    throw "An existing Video Agent venv is incompatible. Preserve it, inspect it, and move it aside manually before rerunning this setup."
}

$pyLauncher = Get-Command 'py.exe' -ErrorAction SilentlyContinue
if ($null -ne $pyLauncher) {
    & $pyLauncher.Source -3.12 -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version"
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 is required for the Video Agent voice runtime.' }
    & $pyLauncher.Source -3.12 -m venv $venv
} else {
    $pythonCommand = Get-Command 'python.exe' -ErrorAction SilentlyContinue
    if ($null -eq $pythonCommand) { throw 'Python 3.12 was not found. Install Python 3.12 and rerun this script.' }
    & $pythonCommand.Source -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version"
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 is required for the Video Agent voice runtime.' }
    & $pythonCommand.Source -m venv $venv
}
if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $python)) {
    throw 'Failed to create the isolated Video Agent Python environment.'
}

& $python -m pip install --disable-pip-version-check --upgrade pip
if ($LASTEXITCODE -ne 0) { throw 'Failed to upgrade pip in the Video Agent venv.' }
& $python -m pip install --disable-pip-version-check --no-warn-script-location -r $requirements
if ($LASTEXITCODE -ne 0) { throw 'Failed to install pinned Video Agent voice dependencies.' }
& $python -c "import av, faster_whisper, piper_tts; assert av.__version__ == '18.0.0', f'Expected PyAV 18.0.0, got {av.__version__}'; print('Video voice runtime ready:', av.__version__, faster_whisper.__version__)"
if ($LASTEXITCODE -ne 0) { throw 'Video Agent voice runtime verification failed.' }
Write-Host "Video voice runtime installed at $venv"
