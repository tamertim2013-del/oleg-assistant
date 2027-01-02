[CmdletBinding()]
param(
    [string]$RepositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path,
    [string]$CompilerPath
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

$payloadRoot = Join-Path $root "dist\Олег"
if (-not (Test-Path -LiteralPath $payloadRoot -PathType Container)) {
    throw "Frozen application payload directory is missing: $payloadRoot"
}

# Inno Setup's wildcard file enumeration omits Windows Hidden entries and does not
# support an "includehidden" [Files] flag. The frozen dist tree is disposable build
# output, so clear only the Hidden attribute before packaging; preserve every path,
# filename, byte and all other file attributes.
$hiddenAttribute = [IO.FileAttributes]::Hidden
$normalizedHiddenCount = 0
$payloadEntries = @((Get-Item -LiteralPath $payloadRoot -Force)) +
    @(Get-ChildItem -LiteralPath $payloadRoot -Force -Recurse)
foreach ($entry in $payloadEntries) {
    if (([int]$entry.Attributes -band [int]$hiddenAttribute) -ne 0) {
        $entry.Attributes = [IO.FileAttributes](
            [int]$entry.Attributes -band (-bnot [int]$hiddenAttribute)
        )
        $normalizedHiddenCount++
    }
}
Write-Host "Normalized Windows Hidden attributes on $normalizedHiddenCount frozen payload entries; names and contents are unchanged."

$installerDir = Join-Path $root "dist\installer"
New-Item -ItemType Directory -Force -Path $installerDir | Out-Null
$installer = Join-Path $installerDir "Oleg-Setup-$version-x64.exe"
if (Test-Path -LiteralPath $installer) { Remove-Item -LiteralPath $installer -Force }

Push-Location $root
try {
    & $CompilerPath "/Qp" $iss
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed with exit code $LASTEXITCODE." }
}
finally {
    Pop-Location
}

if (-not (Test-Path -LiteralPath $installer -PathType Leaf)) {
    throw "Inno Setup returned success but the expected installer was not created: $installer"
}
if ((Get-Item -LiteralPath $installer).Length -le 0) { throw "The generated installer is empty." }

$hash = (Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $(Split-Path -Leaf $installer)" | Set-Content -LiteralPath "$installer.sha256" -Encoding ASCII
Write-Host "Installer: $installer"
Write-Host "SHA256:    $hash"
