[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$InstallDir,
    [int]$StartupWindowSeconds = 15
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$exe = Join-Path ([IO.Path]::GetFullPath($InstallDir)) "Олег.exe"
if (!(Test-Path -LiteralPath $exe -PathType Leaf)) {
    Write-Error "Installed executable is missing: $exe"
    exit 10
}
if ((Get-Item -LiteralPath $exe).Length -lt 1MB) {
    Write-Error "Installed executable is unexpectedly small; refusing to commit update."
    exit 11
}
if ($StartupWindowSeconds -lt 5 -or $StartupWindowSeconds -gt 120) {
    Write-Error "StartupWindowSeconds must be between 5 and 120."
    exit 12
}

$process = $null
try {
    $process = Start-Process -FilePath $exe -WorkingDirectory $InstallDir -PassThru -WindowStyle Hidden
    Start-Sleep -Seconds $StartupWindowSeconds
    $process.Refresh()
    if ($process.HasExited) {
        Write-Error "Олег.exe exited during startup smoke test (exit code $($process.ExitCode))."
        exit 13
    }
    Write-Output "Startup smoke test passed; process remained alive for $StartupWindowSeconds seconds."
    exit 0
}
finally {
    if ($null -ne $process) {
        $process.Refresh()
        if (!$process.HasExited) {
            Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
            $process.WaitForExit(10000) | Out-Null
        }
    }
}
