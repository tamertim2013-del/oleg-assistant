[CmdletBinding()]
param(
    [ValidateSet("Repo", "AppData")]
    [string]$Target = "AppData"
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$targetRoot = if ($Target -eq "Repo") {
    $repoRoot
} else {
    Join-Path $env:LOCALAPPDATA "OlegAssistant"
}
$toolsRoot = Join-Path $targetRoot "tools"
$tempRoot = Join-Path $env:TEMP ("OlegVideoBundleSetup-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ"))
New-Item -ItemType Directory -Force -Path $toolsRoot, $tempRoot | Out-Null

$nodeVersion = "26.15.1"
$nodeArchiveName = "node-v$nodeVersion-win-x64.zip"
$nodeUrl = "https://nodejs.org/dist/v$nodeVersion/$nodeArchiveName"
$nodeSha256 = "d2547f11d5f9b9d227c73ae32ce7c47ea9acfdf1fe77421268909c5e0c37de1e"

$ffmpegArchiveName = "ffmpeg-n9.1-63-g97bfcd7fe3-win64-lgpl-shared-9.1.zip"
$ffmpegUrl = "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-12-26-12-40/$ffmpegArchiveName"
$ffmpegSha256 = "c87b9288b5b292f679f3da9ee9a2db9a32fada9166c6f491326b463c5e375494"

function Get-VerifiedDownload {
    param([string]$Url, [string]$Path, [string]$ExpectedSha256)

    if (-not (Test-Path -LiteralPath $Path)) {
        Invoke-WebRequest -Uri $Url -OutFile $Path -UseBasicParsing
    }
    $actual = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $ExpectedSha256) {
        Remove-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
        throw "SHA-256 mismatch for $([IO.Path]::GetFileName($Path)): expected $ExpectedSha256, got $actual"
    }
    return $Path
}

function Replace-DirectorySafely {
    param([string]$Stage, [string]$Destination)

    $backup = $Destination + ".backup-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ")
    $hadDestination = Test-Path -LiteralPath $Destination
    if (Test-Path -LiteralPath $backup) {
        throw "Timestamped runtime backup path already exists; refusing to overwrite it: $backup"
    }
    if ($hadDestination) {
        Move-Item -LiteralPath $Destination -Destination $backup
    }
    try {
        Move-Item -LiteralPath $Stage -Destination $Destination
    }
    catch {
        if (Test-Path -LiteralPath $Destination) {
            Remove-Item -LiteralPath $Destination -Recurse -Force
        }
        if ($hadDestination -and (Test-Path -LiteralPath $backup)) {
            Move-Item -LiteralPath $backup -Destination $Destination
        }
        throw
    }
    if ($hadDestination) {
        Write-Host "Previous runtime retained for rollback at: $backup" -ForegroundColor Yellow
    }
}

if ($Target -eq "AppData") {
    $runningOleg = Get-Process -Name "Олег" -ErrorAction SilentlyContinue
    if ($runningOleg) {
        throw "Close Oleg before updating its per-user video runtimes. No running process was stopped."
    }
}

# Node.js: official Windows x64 distribution, pinned by the upstream SHASUMS256.txt hash.
$nodeZip = Get-VerifiedDownload -Url $nodeUrl -Path (Join-Path $tempRoot $nodeArchiveName) -ExpectedSha256 $nodeSha256
$nodeExtract = Join-Path $tempRoot "node-extract"
if (Test-Path $nodeExtract) { Remove-Item $nodeExtract -Recurse -Force }
Expand-Archive -LiteralPath $nodeZip -DestinationPath $nodeExtract -Force
$nodeSource = Join-Path $nodeExtract "node-v$nodeVersion-win-x64"
if (-not (Test-Path (Join-Path $nodeSource "node.exe"))) { throw "Node.js archive is missing node.exe: $nodeSource" }
$nodeStage = Join-Path $toolsRoot "node26.stage"
if (Test-Path $nodeStage) { Remove-Item $nodeStage -Recurse -Force }
New-Item -ItemType Directory -Force -Path $nodeStage | Out-Null
Copy-Item -Path (Join-Path $nodeSource "*") -Destination $nodeStage -Recurse -Force
$stagedNode = Join-Path $nodeStage "node.exe"
$nodeActualVersion = (& $stagedNode --version).Trim()
if ($nodeActualVersion -ne "v$nodeVersion") { throw "Unexpected Node.js version: $nodeActualVersion" }

# FFmpeg: shared LGPL build (not the GPL libx264 build). It includes h264_mf for Windows encoding.
$ffmpegZip = Get-VerifiedDownload -Url $ffmpegUrl -Path (Join-Path $tempRoot $ffmpegArchiveName) -ExpectedSha256 $ffmpegSha256
$ffmpegExtract = Join-Path $tempRoot "ffmpeg-extract"
if (Test-Path $ffmpegExtract) { Remove-Item $ffmpegExtract -Recurse -Force }
Expand-Archive -LiteralPath $ffmpegZip -DestinationPath $ffmpegExtract -Force
$ffmpegExeSource = Get-ChildItem -LiteralPath $ffmpegExtract -Filter "ffmpeg.exe" -Recurse | Select-Object -First 1
if (-not $ffmpegExeSource) { throw "Verified FFmpeg archive does not contain ffmpeg.exe." }
$ffmpegSourceBin = Split-Path -Parent $ffmpegExeSource.FullName
if (-not (Test-Path (Join-Path $ffmpegSourceBin "ffprobe.exe"))) { throw "Verified FFmpeg archive is missing ffprobe.exe." }
$ffmpegSourceRoot = Split-Path -Parent $ffmpegSourceBin
$ffmpegStage = Join-Path $toolsRoot "ffmpeg.stage"
if (Test-Path $ffmpegStage) { Remove-Item $ffmpegStage -Recurse -Force }
New-Item -ItemType Directory -Force -Path (Join-Path $ffmpegStage "bin") | Out-Null
Copy-Item -Path (Join-Path $ffmpegSourceBin "*") -Destination (Join-Path $ffmpegStage "bin") -Recurse -Force
$licenseSource = Join-Path $ffmpegSourceRoot "LICENSE.txt"
if (-not (Test-Path $licenseSource)) { throw "FFmpeg LGPL license file is missing from the verified archive." }
Copy-Item -LiteralPath $licenseSource -Destination (Join-Path $ffmpegStage "LICENSE.txt") -Force
@"
FFmpeg Windows shared LGPL build
Version: n9.1-63-g97bfcd7fe3-20261226
License: GNU Lesser General Public License v3 or later
Archive: $ffmpegUrl
Archive SHA-256: $ffmpegSha256
Build source: https://github.com/FFmpeg-Builds/FFmpeg-Builds
The executable is a separate process; this distribution does not link FFmpeg libraries into Oleg.
"@ | Set-Content -LiteralPath (Join-Path $ffmpegStage "NOTICE_RU_EN.txt") -Encoding UTF8
$stagedFfmpeg = Join-Path $ffmpegStage "bin\ffmpeg.exe"
$licenseText = (& $stagedFfmpeg -L 2>&1 | Out-String)
if ($licenseText -notmatch "GNU Lesser General Public License" -or $licenseText -match "GNU General Public License version 3") {
    throw "FFmpeg license verification failed; expected LGPL-only build."
}
$buildConfig = (& $stagedFfmpeg -buildconf 2>&1 | Out-String)
if ($buildConfig -match "--enable-gpl" -or $buildConfig -match "--enable-nonfree") {
    throw "Refusing to bundle a GPL/nonfree FFmpeg build."
}
$encoderText = (& $stagedFfmpeg -hide_banner -encoders 2>&1 | Out-String)
if ($encoderText -notmatch "h264_mf") { throw "FFmpeg build does not expose the required h264_mf encoder." }

# Canvas: npm lockfile is checked into the repository; lifecycle scripts are disabled.
$canvasSource = Join-Path $repoRoot "runtime\video-canvas"
$canvasStage = Join-Path $toolsRoot "video-node-cache\canvas.stage"
if (Test-Path $canvasStage) { Remove-Item $canvasStage -Recurse -Force }
New-Item -ItemType Directory -Force -Path $canvasStage | Out-Null
Copy-Item -LiteralPath (Join-Path $canvasSource "package.json") -Destination $canvasStage -Force
Copy-Item -LiteralPath (Join-Path $canvasSource "package-lock.json") -Destination $canvasStage -Force
$npmCmd = Join-Path $nodeStage "npm.cmd"
Push-Location $canvasStage
try {
    & $npmCmd ci --ignore-scripts --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) { throw "npm ci failed with exit code $LASTEXITCODE" }
    $canvasCheck = & $stagedNode -e "const c=require('@napi-rs/canvas'); const x=c.createCanvas(16,16); console.log(x.width === 16 ? 'CANVAS_OK' : 'CANVAS_FAILED')"
    if ($canvasCheck -notmatch "CANVAS_OK") { throw "Canvas native module smoke test failed: $canvasCheck" }
}
finally {
    Pop-Location
}

Replace-DirectorySafely -Stage $nodeStage -Destination (Join-Path $toolsRoot "node26")
Replace-DirectorySafely -Stage $ffmpegStage -Destination (Join-Path $toolsRoot "ffmpeg")
$canvasDestination = Join-Path $toolsRoot "video-node-cache\canvas"
Replace-DirectorySafely -Stage $canvasStage -Destination $canvasDestination

$nodeFinal = Join-Path $toolsRoot "node26\node.exe"
$ffmpegFinal = Join-Path $toolsRoot "ffmpeg\bin\ffmpeg.exe"
$canvasFinal = Join-Path $toolsRoot "video-node-cache\canvas"
Push-Location $canvasDestination
try {
    $finalCanvas = & $nodeFinal -e "const c=require('@napi-rs/canvas'); console.log(c.createCanvas(16,16).width)"
    if ($LASTEXITCODE -ne 0 -or "$finalCanvas".Trim() -ne "16") { throw "Final Canvas runtime verification failed." }
}
finally {
    Pop-Location
}

@"
Target: $Target
Node.js: $(& $nodeFinal --version)
Node archive SHA-256: $nodeSha256
FFmpeg: $((& $ffmpegFinal -version | Select-Object -First 1).Trim())
FFmpeg license: LGPL v3+
FFmpeg archive SHA-256: $ffmpegSha256
Canvas: @napi-rs/canvas 1.2.1 (MIT)
Canvas smoke: $("$finalCanvas".Trim())
"@ | Set-Content -LiteralPath (Join-Path $toolsRoot "VIDEO_RUNTIME_MANIFEST_RU_EN.txt") -Encoding UTF8

Write-Output "VIDEO_RUNTIME_READY"
Write-Output "TARGET_ROOT=$targetRoot"
Write-Output "NODE=$(& $nodeFinal --version)"
Write-Output "FFMPEG=$((& $ffmpegFinal -version | Select-Object -First 1).Trim())"
Write-Output "CANVAS=$("$finalCanvas".Trim())"

Remove-Item -LiteralPath $tempRoot -Recurse -Force
