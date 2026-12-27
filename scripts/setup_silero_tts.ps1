$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$dataRoot = Join-Path $env:LOCALAPPDATA 'OlegAssistant'
$toolsRoot = Join-Path $dataRoot 'tools'
$venv = Join-Path $toolsRoot 'voice-python'
$python = Join-Path $venv 'Scripts\python.exe'
$worker = Join-Path $repoRoot 'app\core\silero_tts_worker.py'
$model = Join-Path $dataRoot 'models\silero\v5_cis_base.pt'
$smoke = Join-Path $dataRoot 'voice\silero-setup-smoke.wav'
$payloadFile = Join-Path $dataRoot 'voice\silero-setup-payload.json'

if (!(Test-Path -LiteralPath $worker)) { throw "Silero worker is missing: $worker" }
New-Item -ItemType Directory -Force -Path $toolsRoot | Out-Null
New-Item -ItemType Directory -Force -Path (Split-Path $payloadFile) | Out-Null

if (!(Test-Path -LiteralPath $python)) {
    $launcher = Get-Command 'py.exe' -ErrorAction SilentlyContinue
    if ($null -eq $launcher) { throw 'Python 3.12 launcher was not found. Install Python 3.12 first.' }
    & $launcher.Source -3.12 -m venv --system-site-packages $venv
    if ($LASTEXITCODE -ne 0) { throw 'Failed to create the isolated Silero runtime.' }
}

& $python -c "import torch, numpy; print('PyTorch:', torch.__version__); print('CUDA:', torch.cuda.is_available()); print('NumPy:', numpy.__version__)" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Installing CPU-only PyTorch (GPU is not required)...'
    & $python -m pip install --disable-pip-version-check torch==2.16.0 --index-url https://download.pytorch.org/whl/cpu
    if ($LASTEXITCODE -ne 0) { throw 'CPU PyTorch installation failed.' }
}

$text = [System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('0J/RgNC40LLQtdGCISDQn9GA0L7QstC10YDQutCwINGA0YPRgdGB0LrQvtC5INC+0LfQstGD0YfQutC4INCe0LvQtdCz0LAg0L3QsCDQtNCy0LjQttC60LUgU2lsZXJvLg=='))
$payload = @{
    model_path = $model
    output_path = $smoke
    chunks = @($text)
    speaker = 'ru_roman'
} | ConvertTo-Json -Compress
[System.IO.File]::WriteAllText($payloadFile, $payload, [System.Text.UTF8Encoding]::new($false))
& $python $worker $payloadFile
if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $smoke)) {
    throw 'Silero model setup or CPU inference test failed.'
}
$wav = Get-Item -LiteralPath $smoke
if ($wav.Length -le 44) { throw 'Silero produced an empty WAV file.' }
Remove-Item -LiteralPath $smoke -Force
Remove-Item -LiteralPath $payloadFile -Force
Write-Host "Silero TTS is ready. Python: $python"
Write-Host "Model: $model"
Write-Host 'Engine: Silero v5 CIS Base / ru_roman / CPU / MIT model license'
