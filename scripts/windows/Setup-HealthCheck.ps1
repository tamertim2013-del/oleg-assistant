[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$InstallDir,
    [int]$StartupWindowSeconds = 15
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$exe = Join-Path ([IO.Path]::GetFullPath($InstallDir)) "Олег.exe"
if (!(Test-Path -LiteralPath $exe -PathType Leaf)) {
    [Console]::Error.WriteLine("Installed executable is missing: $exe")
    exit 10
}
if ((Get-Item -LiteralPath $exe).Length -lt 1MB) {
    [Console]::Error.WriteLine("Installed executable is unexpectedly small; refusing to commit update.")
    exit 11
}
if ($StartupWindowSeconds -lt 5 -or $StartupWindowSeconds -gt 120) {
    [Console]::Error.WriteLine("StartupWindowSeconds must be between 5 and 120.")
    exit 12
}

$process = $null
$exitCode = 0
try {
    $process = Start-Process -FilePath $exe -WorkingDirectory $InstallDir -PassThru -WindowStyle Hidden
    Start-Sleep -Seconds $StartupWindowSeconds
    $process.Refresh()
    if ($process.HasExited) {
        [Console]::Error.WriteLine("Олег.exe exited during startup smoke test (exit code $($process.ExitCode)).")
        $exitCode = 13
    }
    else {
        Write-Output "Startup smoke test passed; process remained alive for $StartupWindowSeconds seconds."
    }
}
catch {
    [Console]::Error.WriteLine("Startup smoke test could not complete: $($_.Exception.Message)")
    $exitCode = 14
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
exit $exitCode
