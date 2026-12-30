[CmdletBinding()]
param(
    [ValidateSet("Repo", "AppData")]
    [string]$Target = "AppData"
)

$ErrorActionPreference = "Stop"
# FFmpeg writes informational licence/build output to stderr. Handle native exit codes explicitly.
$PSNativeCommandUseErrorActionPreference = $false
$ProgressPreference = "SilentlyContinue"


function Invoke-NativeCommandCapture {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [string[]]$Arguments = @()
    )

    # Windows PowerShell 5.1 turns native stderr into ErrorRecords. With
    # ErrorActionPreference=Stop this aborts even when the native exit code is 0.
    # Temporarily use Continue only for the native invocation, then restore policy.
    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        $captured = @(& $FilePath @Arguments 2>&1)
        $exitCode = $LASTEXITCODE
        $outputText = ($captured | ForEach-Object { "$_" }) -join [Environment]::NewLine
        return [pscustomobject]@{
            ExitCode = $exitCode
            Output = $outputText
        }
    }
    finally {
        $ErrorActionPreference = $previousPreference
    }
}

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

$targetRoot = if ($Target -eq "Repo") {
    $repoRoot
} else {
    Join-Path $env:LOCALAPPDATA "OlegAssistant"
}
$toolsRoot = Join-Path $targetRoot "tools"
$tempRoot = Join-Path $env:TEMP ("OlegVideoBundleSetup-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ"))
$transactionId = [IO.Path]::GetFileName($tempRoot).Substring("OlegVideoBundleSetup-".Length)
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
    param([string]$Stage, [string]$Destination, [string]$TransactionId)

    $backup = "$Destination.backup-$TransactionId"
    $hadDestination = Test-Path -LiteralPath $Destination
    if (Test-Path -LiteralPath $backup) {
        throw "Runtime transaction backup path already exists; refusing to overwrite it: $backup"
    }
    if ($hadDestination) {
        Move-Item -LiteralPath $Destination -Destination $backup | Out-Null
    }
    try {
        Move-Item -LiteralPath $Stage -Destination $Destination | Out-Null
    }
    catch {
        if (Test-Path -LiteralPath $Destination) {
            Remove-Item -LiteralPath $Destination -Recurse -Force
        }
        if ($hadDestination -and (Test-Path -LiteralPath $backup)) {
            Move-Item -LiteralPath $backup -Destination $Destination | Out-Null
        }
        throw
    }
    return [pscustomobject]@{
        Destination = $Destination
        Backup = if ($hadDestination) { $backup } else { "" }
    }
}

if ($Target -eq "AppData") {
    $runningOleg = Get-Process -Name "Олег" -ErrorAction SilentlyContinue
    if ($runningOleg) {
        throw "Close Oleg before updating its per-user video runtimes. No running process was stopped."
    }
}

$filmScript = Join-Path $repoRoot "third_party\explainer-video\skills\make\scripts\film\film.mjs"
if (!(Test-Path -LiteralPath $filmScript)) {
    throw "Pinned explainer-video film.mjs is missing. Run git submodule update --init --recursive first."
}

if ($Target -eq "Repo") {
    # Patch the pinned upstream renderer to use the verified LGPL Windows encoder.
    # The upstream CLI hard-codes libx264 (GPL) while this bundle intentionally ships
    # h264_mf (LGPL-compatible). Keep the upstream submodule untouched in Git history;
    # apply this deterministic, idempotent compatibility patch before packaging.
    $filmScript = Join-Path $repoRoot "third_party\explainer-video\skills\make\scripts\film\film.mjs"
    if (!(Test-Path -LiteralPath $filmScript)) {
        throw "Pinned explainer-video film.mjs is missing. Run git submodule update --init --recursive first."
    }
    $filmSource = [System.IO.File]::ReadAllText($filmScript)
    $oldFilterArgs = '"-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"'
    $newFilterArgs = '...filterArgs'
    $oldEncoderArgs = '"-c:v", "libx264", "-preset", "medium", "-crf", "16", "-maxrate", "30M", "-bufsize", "60M"'
    $newEncoderArgs = '...codecArgs'
    $codecDeclaration = @'
        const encoder = process.env.FFMPEG_VIDEO_ENCODER || "libx264";
        const pixelFormat = encoder === "h264_mf" ? "nv12" : "yuv420p";
        const filterArgs = ["-vf", "scale=out_color_matrix=bt709:out_range=tv,format=" + pixelFormat];
        const qualityPreset = process.env.OLEG_VIDEO_QUALITY_PRESET || "high";
        const qualityLevels = {
          draft: { mf: "60", x264: "28", nvenc: "30", mpeg4: "8" },
          standard: { mf: "75", x264: "23", nvenc: "25", mpeg4: "5" },
          high: { mf: "85", x264: "18", nvenc: "20", mpeg4: "3" },
          maximum: { mf: "95", x264: "14", nvenc: "16", mpeg4: "1" }
        };
        const quality = qualityLevels[qualityPreset] || qualityLevels.high;
        const codecArgs = encoder === "h264_mf"
          ? ["-c:v", "h264_mf", "-rate_control", "quality", "-quality", quality.mf]
          : encoder === "libx264"
            ? ["-c:v", "libx264", "-preset", "medium", "-crf", quality.x264, "-maxrate", "30M", "-bufsize", "60M"]
            : encoder === "h264_nvenc"
              ? ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", quality.nvenc]
              : ["-c:v", "mpeg4", "-q:v", quality.mpeg4];
'@
    if ($filmSource.Contains('const codecArgs = encoder === "h264_mf"') -and $filmSource.Contains('const qualityPreset = process.env.OLEG_VIDEO_QUALITY_PRESET || "high";') -and $filmSource.Contains("const qualityLevels = {") -and $filmSource.Contains($newEncoderArgs) -and $filmSource.Contains($newFilterArgs) -and $filmSource.Contains('const pixelFormat = encoder === "h264_mf" ? "nv12" : "yuv420p";') -and $filmSource.Contains('const filterArgs = ["-vf", "scale=out_color_matrix=bt709:out_range=tv,format=" + pixelFormat];')) {
        Write-Host "Explainer-video encoder compatibility patch already applied."
    }
    elseif (
        $filmSource.Contains('const codecArgs = encoder === "h264_mf"') -and
        $filmSource.Contains("...codecArgs") -and
        $filmSource.Contains("...filterArgs") -and
        !$filmSource.Contains('const qualityPreset = process.env.OLEG_VIDEO_QUALITY_PRESET || "high";')
    ) {
        # Upgrade the previously patched renderer in place; keep repeated provisioning idempotent.
        $legacyStart = '        const encoder = process.env.FFMPEG_VIDEO_ENCODER || "libx264";'
        $legacyEnd = '              : ["-c:v", "mpeg4", "-q:v", "3"];'
        $startIndex = $filmSource.IndexOf($legacyStart)
        $endIndex = if ($startIndex -ge 0) { $filmSource.IndexOf($legacyEnd, $startIndex) } else { -1 }
        if ($startIndex -lt 0 -or $endIndex -lt $startIndex) {
            throw "Existing encoder patch is recognized but its declaration cannot be safely upgraded."
        }
        $endIndex += $legacyEnd.Length
        $filmSource = $filmSource.Remove($startIndex, $endIndex - $startIndex).Insert($startIndex, $codecDeclaration.TrimEnd())
        [System.IO.File]::WriteAllText($filmScript, $filmSource, [System.Text.UTF8Encoding]::new($false))
        Write-Host "Upgraded the existing encoder patch with quality-preset controls."
    }
    elseif ($filmSource.Contains($oldEncoderArgs) -and $filmSource.Contains($oldFilterArgs) -and $filmSource.Contains('    const ff = spawn("ffmpeg",')) {
        $filmSource = $filmSource.Replace($oldEncoderArgs, $newEncoderArgs)
        $filmSource = $filmSource.Replace($oldFilterArgs, $newFilterArgs)
        $filmSource = $filmSource.Replace('    const ff = spawn("ffmpeg",', $codecDeclaration + '    const ff = spawn("ffmpeg",')
        [System.IO.File]::WriteAllText($filmScript, $filmSource, [System.Text.UTF8Encoding]::new($false))
        Write-Host "Applied Windows LGPL FFmpeg encoder compatibility patch."
    }
    else {
        throw "Unexpected explainer-video renderer source. Refusing to apply an unverified patch."
    }

    # Add frame-aligned, absolute-timestamp segment rendering to the pinned renderer.
    # This is deliberately source-checked: a changed upstream implementation must be reviewed.
    $segmentStart = '    const n = Math.round(film.duration * film.fps), t0 = Date.now(), to = look("picture.mp4");'
    $segmentFrames = '      await crew.run(Array.from({ length: n }, (_, i) => ({ t: i / film.fps, blur })), async a => {'
    $segmentStartPatched = @(
        '    const fromFlag = flags.find(a => a.startsWith("--from="));',
        '    const toFlag = flags.find(a => a.startsWith("--to="));',
        '    const segmentFlag = flags.find(a => a.startsWith("--segment="));',
        '    const segmentFrom = fromFlag ? Number(fromFlag.slice(7)) : 0;',
        '    const segmentTo = toFlag ? Number(toFlag.slice(5)) : film.duration;',
        '    const segmentId = segmentFlag ? segmentFlag.slice(10) : null;',
        '    if (!Number.isFinite(segmentFrom) || !Number.isFinite(segmentTo) || segmentFrom < 0 || segmentTo <= segmentFrom || segmentTo > film.duration + 1e-6) throw new Error("invalid video segment range");',
        '    const firstFrame = Math.round(segmentFrom * film.fps), endFrame = Math.round(segmentTo * film.fps);',
        '    if (Math.abs(firstFrame / film.fps - segmentFrom) > 1e-6 || Math.abs(endFrame / film.fps - segmentTo) > 1e-6) throw new Error("segment bounds must align to frame boundaries");',
        '    if (segmentId && !/^(draft|final)-\d{4,6}$/.test(segmentId)) throw new Error("invalid segment output id");',
        '    const n = endFrame - firstFrame, t0 = Date.now();',
        '    const to = segmentId ? outFile(dir, "render_segments", segmentId + ".mp4") : look("picture.mp4");'
    ) -join [Environment]::NewLine
    $segmentFramesPatched = '      await crew.run(Array.from({ length: n }, (_, i) => ({ t: (firstFrame + i) / film.fps, blur })), async a => {'
    $segmentEnd = '    console.log(`${to}: ${n} frames in ${((Date.now() - t0) / 1000).toFixed(0)} s`);'
    $segmentEndPatched = '    console.log(`${to}: frames ${firstFrame}–${endFrame - 1} (absolute timeline), ${n} frames in ${((Date.now() - t0) / 1000).toFixed(0)} s`);'
    $segmentMarkers = @(
        'const segmentFrom = fromFlag ? Number(fromFlag.slice(7)) : 0;',
        'const firstFrame = Math.round(segmentFrom * film.fps), endFrame = Math.round(segmentTo * film.fps);',
        'if (segmentId && !/^(draft|final)-\d{4,6}$/.test(segmentId))',
        't: (firstFrame + i) / film.fps',
        'render_segments'
    )
    $missingSegmentMarkers = @($segmentMarkers | Where-Object { !$filmSource.Contains($_) })
    $badSegmentRegex = 'if (segmentId && !/^(draft|final)-\\d{4,6}$/.test(segmentId))'
    $goodSegmentRegex = 'if (segmentId && !/^(draft|final)-\d{4,6}$/.test(segmentId))'
    if ($missingSegmentMarkers.Count -eq 0) {
        Write-Host "Explainer-video absolute-timestamp segment renderer patch already applied."
    }
    elseif ($filmSource.Contains($badSegmentRegex)) {
        $filmSource = $filmSource.Replace($badSegmentRegex, $goodSegmentRegex)
        [System.IO.File]::WriteAllText($filmScript, $filmSource, [System.Text.UTF8Encoding]::new($false))
        Write-Host "Corrected the escaped segment ID validation expression."
    }
    elseif ($filmSource.Contains($segmentStart) -and $filmSource.Contains($segmentFrames) -and $filmSource.Contains($segmentEnd)) {
        $filmSource = $filmSource.Replace($segmentStart, $segmentStartPatched.TrimEnd())
        $filmSource = $filmSource.Replace($segmentFrames, $segmentFramesPatched)
        $filmSource = $filmSource.Replace($segmentEnd, $segmentEndPatched)
        [System.IO.File]::WriteAllText($filmScript, $filmSource, [System.Text.UTF8Encoding]::new($false))
        Write-Host "Applied absolute-timestamp segment rendering patch."
    }
    else {
        throw "Unexpected explainer-video segment renderer source. Refusing to provision a bundle without verified segment support."
    }
    # Preserve an explicit captions=false choice in the pinned score parser.
    $scoreScript = Join-Path $repoRoot "third_party\explainer-video\skills\make\scripts\film\score.mjs"
    if (!(Test-Path -LiteralPath $scoreScript)) { throw "Pinned explainer-video score.mjs is missing." }
    $scoreSource = [System.IO.File]::ReadAllText($scoreScript)
    $oldCaptionExpression = "phrases: phrases(words, score.captions || {}),"
    $newCaptionExpression = "phrases: score.captions === false ? [] : phrases(words, score.captions || {}),"
    if ($scoreSource.Contains($newCaptionExpression)) {
        Write-Host "Explainer-video explicit caption-disable patch already applied."
    }
    elseif ($scoreSource.Contains($oldCaptionExpression)) {
        $scoreSource = $scoreSource.Replace($oldCaptionExpression, $newCaptionExpression)
        [System.IO.File]::WriteAllText($scoreScript, $scoreSource, [System.Text.UTF8Encoding]::new($false))
        Write-Host "Applied explicit caption-disable patch."
    }
    else {
        throw "Unexpected explainer-video score parser source. Refusing to apply an unverified caption patch."
    }

}
else {
    # AppData provisioning must never mutate the installed application bundle.
    # The encoder patch is applied before packaging with -Target Repo.
    $filmSource = [System.IO.File]::ReadAllText($filmScript)
    $scoreScript = Join-Path $repoRoot "third_party\explainer-video\skills\make\scripts\film\score.mjs"
    if (!(Test-Path -LiteralPath $scoreScript)) { throw "Pinned explainer-video score.mjs is missing." }
    $scoreSource = [System.IO.File]::ReadAllText($scoreScript)
    if (!$scoreSource.Contains("phrases: score.captions === false ? [] : phrases(words, score.captions || {}),")) {
        throw "This Oleg build does not contain the verified caption-disable patch. Rebuild the app after running scripts/provision_video_bundle.ps1 -Target Repo."
    }
    $requiredPatchMarkers = @(
        'const codecArgs = encoder === "h264_mf"',
        'const pixelFormat = encoder === "h264_mf" ? "nv12" : "yuv420p";',
        'const filterArgs = ["-vf", "scale=out_color_matrix=bt709:out_range=tv,format=" + pixelFormat];',
        'const qualityPreset = process.env.OLEG_VIDEO_QUALITY_PRESET || "high";',
        "const qualityLevels = {",
        'const segmentFrom = fromFlag ? Number(fromFlag.slice(7)) : 0;',
        "t: (firstFrame + i) / film.fps",
        'outFile(dir, "render_segments", segmentId + ".mp4")',
        "...codecArgs",
        "...filterArgs"
    )
    $missingPatchMarkers = @($requiredPatchMarkers | Where-Object { !$filmSource.Contains($_) })
    if ($missingPatchMarkers.Count -gt 0) {
        throw "This Oleg build does not contain the verified LGPL encoder patch. Rebuild the app after running scripts/provision_video_bundle.ps1 -Target Repo."
    }
    Write-Host "Packaged LGPL encoder compatibility patch verified; installed source was not modified."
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
$nodeProbe = Invoke-NativeCommandCapture -FilePath $stagedNode -Arguments @("--version")
if ($nodeProbe.ExitCode -ne 0) { throw "Node.js version probe failed with exit code $($nodeProbe.ExitCode): $($nodeProbe.Output)" }
$nodeActualVersion = $nodeProbe.Output.Trim()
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
$licenseProbe = Invoke-NativeCommandCapture -FilePath $stagedFfmpeg -Arguments @("-L")
if ($licenseProbe.ExitCode -ne 0) { throw "FFmpeg license probe failed with exit code $($licenseProbe.ExitCode): $($licenseProbe.Output)" }
$licenseText = $licenseProbe.Output
if ($licenseText -notmatch "GNU Lesser General Public License" -or $licenseText -match "GNU General Public License version 3") {
    throw "FFmpeg license verification failed; expected LGPL-only build."
}
$buildConfigProbe = Invoke-NativeCommandCapture -FilePath $stagedFfmpeg -Arguments @("-buildconf")
if ($buildConfigProbe.ExitCode -ne 0) { throw "FFmpeg build configuration probe failed with exit code $($buildConfigProbe.ExitCode): $($buildConfigProbe.Output)" }
$buildConfig = $buildConfigProbe.Output
if ($buildConfig -match "--enable-gpl" -or $buildConfig -match "--enable-nonfree") {
    throw "Refusing to bundle a GPL/nonfree FFmpeg build."
}
$encoderProbe = Invoke-NativeCommandCapture -FilePath $stagedFfmpeg -Arguments @("-hide_banner", "-encoders")
if ($encoderProbe.ExitCode -ne 0) { throw "FFmpeg encoder probe failed with exit code $($encoderProbe.ExitCode): $($encoderProbe.Output)" }
$encoderText = $encoderProbe.Output
if ($encoderText -notmatch "h264_mf") { throw "FFmpeg build does not expose the required h264_mf encoder." }
$ffmpegVersionProbe = Invoke-NativeCommandCapture -FilePath $stagedFfmpeg -Arguments @("-version")
if ($ffmpegVersionProbe.ExitCode -ne 0) { throw "FFmpeg version probe failed with exit code $($ffmpegVersionProbe.ExitCode): $($ffmpegVersionProbe.Output)" }
$ffmpegVersionText = $ffmpegVersionProbe.Output
$ffmpegVersionLine = ($ffmpegVersionText -split "`r?`n" | Select-Object -First 1).Trim()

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
    $npmProbe = Invoke-NativeCommandCapture -FilePath $npmCmd -Arguments @("ci", "--ignore-scripts", "--no-audit", "--no-fund")
    if ($npmProbe.ExitCode -ne 0) { throw "npm ci failed with exit code $($npmProbe.ExitCode): $($npmProbe.Output)" }
    $canvasProbe = Invoke-NativeCommandCapture -FilePath $stagedNode -Arguments @("-e", "const c=require('@napi-rs/canvas'); const x=c.createCanvas(16,16); console.log(x.width === 16 ? 'CANVAS_OK' : 'CANVAS_FAILED')")
    if ($canvasProbe.ExitCode -ne 0 -or $canvasProbe.Output -notmatch "CANVAS_OK") { throw "Canvas native module smoke test failed (exit $($canvasProbe.ExitCode)): $($canvasProbe.Output)" }
}
finally {
    Pop-Location
}

$canvasDestination = Join-Path $toolsRoot "video-node-cache\canvas"
$nodeFinal = Join-Path $toolsRoot "node26\node.exe"
$ffmpegFinal = Join-Path $toolsRoot "ffmpeg\bin\ffmpeg.exe"
$canvasFinal = Join-Path $toolsRoot "video-node-cache\canvas"
$installedDestinations = [System.Collections.Generic.List[object]]::new()
try {
    $nodeDestination = Join-Path $toolsRoot "node26"
    $ffmpegDestination = Join-Path $toolsRoot "ffmpeg"
    $installedDestinations.Add((Replace-DirectorySafely -Stage $nodeStage -Destination $nodeDestination -TransactionId $transactionId))
    $installedDestinations.Add((Replace-DirectorySafely -Stage $ffmpegStage -Destination $ffmpegDestination -TransactionId $transactionId))
    $installedDestinations.Add((Replace-DirectorySafely -Stage $canvasStage -Destination $canvasDestination -TransactionId $transactionId))

    Push-Location $canvasDestination
    try {
        $finalCanvasProbe = Invoke-NativeCommandCapture -FilePath $nodeFinal -Arguments @("-e", "const c=require('@napi-rs/canvas'); console.log(c.createCanvas(16,16).width)")
        $finalCanvas = $finalCanvasProbe.Output
        if ($finalCanvasProbe.ExitCode -ne 0 -or "$finalCanvas".Trim() -ne "16") { throw "Final Canvas runtime verification failed (exit $($finalCanvasProbe.ExitCode)): $finalCanvas" }
    }
    finally {
        Pop-Location
    }

    $finalNodeProbe = Invoke-NativeCommandCapture -FilePath $nodeFinal -Arguments @("--version")
    $finalNodeVersion = $finalNodeProbe.Output.Trim()
    if ($finalNodeProbe.ExitCode -ne 0 -or $finalNodeVersion -ne "v$nodeVersion") {
        throw "Final Node.js runtime verification failed (exit $($finalNodeProbe.ExitCode)): $finalNodeVersion"
    }
    $finalFfmpegProbe = Invoke-NativeCommandCapture -FilePath $ffmpegFinal -Arguments @("-version")
    $finalFfmpegVersion = $finalFfmpegProbe.Output
    if ($finalFfmpegProbe.ExitCode -ne 0) { throw "Final FFmpeg runtime verification failed (exit $($finalFfmpegProbe.ExitCode)): $finalFfmpegVersion" }
    $finalFfmpegLine = ($finalFfmpegVersion -split "`r?`n" | Select-Object -First 1).Trim()

    $manifestPath = Join-Path $toolsRoot "VIDEO_RUNTIME_MANIFEST_RU_EN.txt"
    $manifestStage = Join-Path $tempRoot "VIDEO_RUNTIME_MANIFEST_RU_EN.txt.stage"
    @"
Target: $Target
Node.js: $finalNodeVersion
Node archive SHA-256: $nodeSha256
FFmpeg: $finalFfmpegLine
FFmpeg license: LGPL v3+
FFmpeg archive SHA-256: $ffmpegSha256
Canvas: @napi-rs/canvas 1.2.1 (MIT)
Canvas smoke: $("$finalCanvas".Trim())
"@ | Set-Content -LiteralPath $manifestStage -Encoding UTF8
    if (!(Test-Path -LiteralPath $manifestStage) -or (Get-Item -LiteralPath $manifestStage).Length -lt 64) {
        throw "Runtime manifest staging failed; refusing to commit the runtime transaction."
    }
    $manifestBackup = "$manifestPath.backup-$transactionId"
    if (Test-Path -LiteralPath $manifestBackup) {
        throw "Runtime manifest backup already exists; refusing to overwrite it: $manifestBackup"
    }
    $hadManifest = Test-Path -LiteralPath $manifestPath
    if ($hadManifest) { Move-Item -LiteralPath $manifestPath -Destination $manifestBackup | Out-Null }
    try {
        Move-Item -LiteralPath $manifestStage -Destination $manifestPath | Out-Null
    }
    catch {
        if ($hadManifest -and (Test-Path -LiteralPath $manifestBackup)) {
            Move-Item -LiteralPath $manifestBackup -Destination $manifestPath | Out-Null
        }
        throw
    }
    $installedDestinations.Add([pscustomobject]@{
        Destination = $manifestPath
        Backup = if ($hadManifest) { $manifestBackup } else { "" }
    })
}
catch {
    for ($i = $installedDestinations.Count - 1; $i -ge 0; $i--) {
        $entry = $installedDestinations[$i]
        if (Test-Path -LiteralPath $entry.Destination) {
            Remove-Item -LiteralPath $entry.Destination -Recurse -Force
        }
        if ($entry.Backup -and (Test-Path -LiteralPath $entry.Backup)) {
            Move-Item -LiteralPath $entry.Backup -Destination $entry.Destination | Out-Null
        }
    }
    throw
}

# Retain previous runtimes until all three components and the manifest have passed verification.
foreach ($entry in $installedDestinations) {
    if ($entry.Backup -and (Test-Path -LiteralPath $entry.Backup)) {
        Remove-Item -LiteralPath $entry.Backup -Recurse -Force
    }
}

Write-Output "VIDEO_RUNTIME_READY"
Write-Output "TARGET_ROOT=$targetRoot"
Write-Output "NODE=$finalNodeVersion"
Write-Output "FFMPEG=$finalFfmpegLine"
Write-Output "CANVAS=$("$finalCanvas".Trim())"

Remove-Item -LiteralPath $tempRoot -Recurse -Force
