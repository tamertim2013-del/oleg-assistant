[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$CompilerPath
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
if (-not (Test-Path -LiteralPath $CompilerPath -PathType Leaf)) {
    throw "Inno Setup compiler not found: $CompilerPath"
}

$root = Join-Path $env:RUNNER_TEMP ("OlegInnoExitCode-" + [Guid]::NewGuid().ToString("N"))
$output = Join-Path $root "output"
$install = Join-Path $root "install"
New-Item -ItemType Directory -Path $output -Force | Out-Null
try {
    $fixture = Join-Path $PSScriptRoot "InnoCustomExitCodeFixture.iss"
    & $CompilerPath "/Qp" ("/O" + $output) $fixture
    if ($LASTEXITCODE -ne 0) { throw "Inno fixture compilation failed with exit code $LASTEXITCODE." }

    $setup = Join-Path $output "Oleg-Inno-Exit-Code-Fixture.exe"
    if (-not (Test-Path -LiteralPath $setup -PathType Leaf)) { throw "Compiled Inno exit-code fixture is missing." }

    $process = Start-Process -FilePath $setup -ArgumentList @(
        "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", ('/DIR="' + $install + '"')
    ) -Wait -PassThru
    if ($process.ExitCode -ne 42) {
        throw "Expected Inno custom setup exit code 42 after the intentional callback failure; received $($process.ExitCode)."
    }
    Write-Host "PASS: Inno Setup returns custom non-zero exit code 42 when the transaction callback fails."
}
finally {
    if (Test-Path -LiteralPath $root) {
        Remove-Item -LiteralPath $root -Recurse -Force -ErrorAction SilentlyContinue
    }
}
