[CmdletBinding()]
param(
    [string]$OlegExePath = ""
)

$ErrorActionPreference = "Continue"
$localAppData = [Environment]::GetFolderPath("LocalApplicationData")
$dataDir = Join-Path $localAppData "OlegAssistant"
$failed = 0

function Write-Check {
    param([string]$Name, [bool]$Ok, [string]$Detail, [bool]$Required = $false)
    if ($Ok) {
        Write-Host ("[PASS] {0}: {1}" -f $Name, $Detail) -ForegroundColor Green
    } elseif ($Required) {
        Write-Host ("[FAIL] {0}: {1}" -f $Name, $Detail) -ForegroundColor Red
        $script:failed++
    } else {
        Write-Host ("[WARN] {0}: {1}" -f $Name, $Detail) -ForegroundColor Yellow
    }
}

Write-Host "Oleg 4.3.0 release candidate preflight (read-only)" -ForegroundColor Cyan
Write-Host ("Data directory: {0}" -f $dataDir)

$python = Get-Command py -ErrorAction SilentlyContinue
$pythonOk = $false
$pythonDetail = "Python Launcher (py.exe) not found"
if ($python) {
    $versionOutput = & py -3.12 --version 2>&1
    $pythonOk = ($LASTEXITCODE -eq 0)
    $pythonDetail = [string]$versionOutput
}
Write-Check "Python 3.12" $pythonOk $pythonDetail $true

$dbPath = Join-Path $dataDir "oleg.sqlite3"
Write-Check "Local database" (Test-Path $dbPath) $dbPath $true

$piperModel = Join-Path $dataDir "models\piper\ru_RU-dmitri-medium.onnx"
Write-Check "Piper fallback model" (Test-Path $piperModel) $piperModel

$tokenFile = Join-Path $dataDir "google_workspace_token.json"
$sheetsConfig = Join-Path $dataDir "google_sheets_config.json"
Write-Check "Google Sheets OAuth config" (Test-Path $sheetsConfig) "Configuration file present; contents not read"
Write-Check "Google Workspace OAuth token" (Test-Path $tokenFile) "Separate Gmail/Calendar token present; token contents not read"

try {
    $voice = New-Object -ComObject SAPI.SpVoice
    $rhvoiceTokens = @($voice.GetVoices()) | Where-Object {
        $description = [string]$_.GetDescription()
        $language = [string]$_.GetAttribute("Language")
        (($description + " " + [string]$_.Id) -match "(?i)RHVoice") -and
            ($language -match "(?i)(^|[;,\s])0?419([;,\s]|$)")
    }
    Write-Check "RHVoice Russian SAPI5" ($rhvoiceTokens.Count -gt 0) ("Matching voices: {0}" -f $rhvoiceTokens.Count)
} catch {
    Write-Check "RHVoice Russian SAPI5" $false $_.Exception.Message
}

$ollama = Get-Command ollama -ErrorAction SilentlyContinue
Write-Check "Ollama CLI" ([bool]$ollama) ($(if ($ollama) { $ollama.Source } else { "ollama.exe not found in PATH" }))
try {
    $tags = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 3
    $modelNames = @($tags.models | ForEach-Object { $_.name })
    Write-Check "Ollama API" $true ("Reachable; models: " + ($modelNames -join ", "))
} catch {
    Write-Check "Ollama API" $false "Not reachable at 127.0.0.1:11434"
}

$node = Get-Command node -ErrorAction SilentlyContinue
Write-Check "Node.js" ([bool]$node) ($(if ($node) { (& node --version 2>&1) } else { "node.exe not found in PATH" }))
$ffmpeg = Get-Command ffmpeg -ErrorAction SilentlyContinue
Write-Check "FFmpeg" ([bool]$ffmpeg) ($(if ($ffmpeg) { $ffmpeg.Source } else { "ffmpeg.exe not found in PATH" }))

try {
    $bridge = Invoke-RestMethod -Uri "http://127.0.0.1:8765/health" -TimeoutSec 2
    Write-Check "Figma local bridge" ($bridge.status -eq "ready") ([string]$bridge.status)
} catch {
    Write-Check "Figma local bridge" $false "Not running (expected until Oleg starts)"
}

$adb = Get-Command adb -ErrorAction SilentlyContinue
if ($adb) {
    $devices = @(& adb devices 2>$null | Select-Object -Skip 1 | Where-Object { $_ -match "\\sdevice$" })
    Write-Check "Android device via ADB" ($devices.Count -gt 0) ($(if ($devices.Count) { $devices -join "; " } else { "No authorized device connected" }))
} else {
    Write-Check "Android SDK / ADB" $false "adb.exe not found in PATH"
}

$photoshopCom = Test-Path "Registry::HKEY_CLASSES_ROOT\Photoshop.Application\CLSID"
$photoshop = Get-Command Photoshop.exe -ErrorAction SilentlyContinue
$photoshopDetail = if ($photoshop) { $photoshop.Source } elseif ($photoshopCom) { "Photoshop COM ProgID registered" } else { "Photoshop COM ProgID not registered" }
Write-Check "Photoshop COM automation" $photoshopCom $photoshopDetail

if ($OlegExePath) {
    Write-Check "Oleg executable" (Test-Path $OlegExePath) $OlegExePath $true
}

Write-Host ""
if ($failed -gt 0) {
    Write-Host ("Preflight completed with {0} required blocker(s)." -f $failed) -ForegroundColor Red
    exit 1
}
Write-Host "Preflight completed. Review WARN items before acceptance tests." -ForegroundColor Cyan
exit 0
