[CmdletBinding()]
param(
    [ValidateSet("AppData")]
    [string]$Target = "AppData"
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$PSNativeCommandUseErrorActionPreference = $false

$dataRoot = Join-Path $env:LOCALAPPDATA "OlegAssistant"
$modelRoot = Join-Path (Join-Path $dataRoot "models") "piper"
$modelName = "ru_RU-dmitri-medium.onnx"
$configName = "$modelName.json"
$revision = "a31bce3ed50c05399b2a830efd1c607df03cf4b5"
$modelUrl = "https://huggingface.co/rhasspy/piper-voices/resolve/$revision/ru/ru_RU/dmitri/medium/$modelName"
$configUrl = "https://huggingface.co/rhasspy/piper-voices/resolve/$revision/ru/ru_RU/dmitri/medium/$configName"
$expectedModelSha256 = "f073356ebc4bd0f80c5af58df2953a5988bd5bdab1eb38635ce960b071fbefcb"
$expectedModelBytes = 63201294

New-Item -ItemType Directory -Force -Path $modelRoot | Out-Null
$modelPath = Join-Path $modelRoot $modelName
$configPath = Join-Path $modelRoot $configName
$validExisting = $false

if ((Test-Path -LiteralPath $modelPath) -or (Test-Path -LiteralPath $configPath)) {
    if ((Test-Path -LiteralPath $modelPath -PathType Leaf) -and (Test-Path -LiteralPath $configPath -PathType Leaf)) {
        $existingHash = (Get-FileHash -LiteralPath $modelPath -Algorithm SHA256).Hash.ToLowerInvariant()
        $existingConfig = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
        $existingBytes = (Get-Item -LiteralPath $modelPath).Length
        $existingSampleRate = 0
        if ($null -ne $existingConfig -and $null -ne $existingConfig.audio) {
            $existingSampleRate = [int]$existingConfig.audio.sample_rate
        }
        if ($existingHash -eq $expectedModelSha256 -and $existingBytes -eq $expectedModelBytes -and $existingConfig -is [System.Management.Automation.PSCustomObject] -and $existingSampleRate -ge 8000 -and $existingSampleRate -le 192000) {
            $validExisting = $true
        }
    }
    if (-not $validExisting) {
        throw "An existing Piper model pair is incomplete or fails pinned integrity checks. It was preserved for inspection: $modelRoot"
    }
}

if ($validExisting) {
    Write-Host "Pinned Piper Dmitri model is already installed and verified." -ForegroundColor Green
    return
}

$stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
$stage = Join-Path $modelRoot ".dmitri-stage-$stamp"
New-Item -ItemType Directory -Path $stage | Out-Null
try {
    $stagedModel = Join-Path $stage $modelName
    $stagedConfig = Join-Path $stage $configName
    Invoke-WebRequest -Uri $modelUrl -OutFile $stagedModel -UseBasicParsing -TimeoutSec 600
    Invoke-WebRequest -Uri $configUrl -OutFile $stagedConfig -UseBasicParsing -TimeoutSec 120

    $actualBytes = (Get-Item -LiteralPath $stagedModel).Length
    $actualHash = (Get-FileHash -LiteralPath $stagedModel -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actualBytes -ne $expectedModelBytes -or $actualHash -ne $expectedModelSha256) {
        throw "Piper model integrity check failed. Expected $expectedModelBytes bytes / $expectedModelSha256; got $actualBytes / $actualHash."
    }
    $config = Get-Content -LiteralPath $stagedConfig -Raw | ConvertFrom-Json
    $sampleRate = 0
    if ($null -ne $config -and $null -ne $config.audio) {
        $sampleRate = [int]$config.audio.sample_rate
    }
    if ($null -eq $config -or $config -isnot [System.Management.Automation.PSCustomObject] -or $sampleRate -lt 8000 -or $sampleRate -gt 192000) {
        throw "Downloaded Piper model config is not a valid voice configuration with a supported audio.sample_rate."
    }

    # Publish each file only after both downloads and validation succeed.
    if (Test-Path -LiteralPath $modelPath) { throw "Piper model destination appeared during provisioning: $modelPath" }
    if (Test-Path -LiteralPath $configPath) { throw "Piper config destination appeared during provisioning: $configPath" }
    Move-Item -LiteralPath $stagedModel -Destination $modelPath
    try {
        Move-Item -LiteralPath $stagedConfig -Destination $configPath
    } catch {
        Remove-Item -LiteralPath $modelPath -Force -ErrorAction SilentlyContinue
        throw
    }
    Write-Host "Pinned Piper Dmitri model installed and SHA-256 verified." -ForegroundColor Green
    Write-Host "Model: $modelPath"
    Write-Host "Config: $configPath"
} finally {
    if (Test-Path -LiteralPath $stage) {
        Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
    }
}
