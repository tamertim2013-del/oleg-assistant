[CmdletBinding()]
param(
    [string]$RepositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path,
    [string]$CompilerPath,
    [ValidateRange(60, 1800)]
    [int]$CompilerTimeoutSeconds = 600
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest
$root = (Resolve-Path -LiteralPath $RepositoryRoot).Path
$spec = Join-Path $root "oleg.spec"
$exe = Join-Path $root "dist\Олег\Олег.exe"
$iss = Join-Path $root "Oleg_Setup.iss"
$pyproject = Join-Path $root "pyproject.toml"

foreach ($required in @($spec, $exe, $iss, $pyproject)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) {
        throw "Required installer input is missing: $required"
    }
}

if ([string]::IsNullOrWhiteSpace($CompilerPath)) {
    $command = Get-Command "ISCC.exe" -ErrorAction SilentlyContinue
    if ($null -ne $command) { $CompilerPath = $command.Source }
}
if ([string]::IsNullOrWhiteSpace($CompilerPath)) {
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe"),
        (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe")
    ) | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf) }
    if ($candidates.Count -gt 0) { $CompilerPath = $candidates[0] }
}
if ([string]::IsNullOrWhiteSpace($CompilerPath) -or -not (Test-Path -LiteralPath $CompilerPath -PathType Leaf)) {
    throw "Inno Setup 6 compiler (ISCC.exe) is required. Install Inno Setup 6 or pass -CompilerPath."
}

$versionLine = Select-String -LiteralPath $pyproject -Pattern '^version\s*=\s*"([^"]+)"' | Select-Object -First 1
if ($null -eq $versionLine) { throw "Could not read the application version from pyproject.toml." }
$version = $versionLine.Matches[0].Groups[1].Value
$issText = Get-Content -LiteralPath $iss -Raw -Encoding UTF8
$issVersion = [regex]::Match($issText, '(?m)^#define MyAppVersion "([^"]+)"').Groups[1].Value
if ($issVersion -ne $version) {
    throw "Installer version mismatch: pyproject.toml=$version, Oleg_Setup.iss=$issVersion."
}

$installerDir = Join-Path $root "dist\installer"
New-Item -ItemType Directory -Force -Path $installerDir | Out-Null
$installer = Join-Path $installerDir "Oleg-Setup-$version-x64.exe"
if (Test-Path -LiteralPath $installer) { Remove-Item -LiteralPath $installer -Force }

$compilerLogId = [guid]::NewGuid().ToString("N")
$stdoutLog = Join-Path $env:TEMP ("oleg-inno-setup-" + $compilerLogId + ".stdout.log")
$stderrLog = Join-Path $env:TEMP ("oleg-inno-setup-" + $compilerLogId + ".stderr.log")
$compilerProcess = $null
try {
    $compilerProcess = Start-Process -FilePath $CompilerPath -ArgumentList @("/Qp", ('"' + $iss + '"')) -WorkingDirectory $root -RedirectStandardOutput $stdoutLog -RedirectStandardError $stderrLog -PassThru
    if (-not $compilerProcess.WaitForExit($CompilerTimeoutSeconds * 1000)) {
        Stop-Process -Id $compilerProcess.Id -Force -ErrorAction SilentlyContinue
        $stdoutTail = if (Test-Path -LiteralPath $stdoutLog) { (Get-Content -LiteralPath $stdoutLog -Tail 30 | Out-String) } else { "" }
        $stderrTail = if (Test-Path -LiteralPath $stderrLog) { (Get-Content -LiteralPath $stderrLog -Tail 30 | Out-String) } else { "" }
        throw ("Inno Setup compilation timed out after {0} seconds. stdout: {1} stderr: {2}" -f $CompilerTimeoutSeconds, $stdoutTail, $stderrTail)
    }
    $compilerProcess.Refresh()
    $stdout = if (Test-Path -LiteralPath $stdoutLog) { Get-Content -LiteralPath $stdoutLog -Raw } else { "" }
    $stderr = if (Test-Path -LiteralPath $stderrLog) { Get-Content -LiteralPath $stderrLog -Raw } else { "" }
    if (-not [string]::IsNullOrWhiteSpace($stdout)) { Write-Host $stdout }
    if (-not [string]::IsNullOrWhiteSpace($stderr)) { Write-Host $stderr }
    if ($compilerProcess.ExitCode -ne 0) {
        throw ("Inno Setup compilation failed with exit code {0}. stderr: {1}" -f $compilerProcess.ExitCode, $stderr)
    }
}
finally {
    Remove-Item -LiteralPath $stdoutLog, $stderrLog -Force -ErrorAction SilentlyContinue
}

if (-not (Test-Path -LiteralPath $installer -PathType Leaf)) {
    throw "Inno Setup returned success but the expected installer was not created: $installer"
}
if ((Get-Item -LiteralPath $installer).Length -le 0) { throw "The generated installer is empty." }

$hash = (Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $(Split-Path -Leaf $installer)" | Set-Content -LiteralPath "$installer.sha256" -Encoding ASCII
Write-Host "Installer: $installer"
Write-Host "SHA256:    $hash"
