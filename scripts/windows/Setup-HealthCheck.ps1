[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$InstallDir,
    [int]$StartupWindowSeconds = 15
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$olegExecutableName = [string]::Concat([char]0x041E, [char]0x043B, [char]0x0435, [char]0x0433, ".exe")
$exe = Join-Path ([IO.Path]::GetFullPath($InstallDir)) $olegExecutableName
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

# Never run the smoke test against the user's real profile or database.
$healthRoot = Join-Path $env:TEMP ("Oleg-Setup-HealthCheck-" + [Guid]::NewGuid().ToString("N"))
$healthProfile = Join-Path $healthRoot "Profile"
$healthLocal = Join-Path $healthRoot "Local"
$healthRoaming = Join-Path $healthRoot "Roaming"
$healthTemp = Join-Path $healthRoot "Temp"
$previousEnvironment = @{
    USERPROFILE = $env:USERPROFILE
    LOCALAPPDATA = $env:LOCALAPPDATA
    APPDATA = $env:APPDATA
    TEMP = $env:TEMP
    TMP = $env:TMP
}
$process = $null
$exitCode = 0
try {
    New-Item -ItemType Directory -Path $healthProfile,$healthLocal,$healthRoaming,$healthTemp -Force | Out-Null
    $env:USERPROFILE = $healthProfile
    $env:LOCALAPPDATA = $healthLocal
    $env:APPDATA = $healthRoaming
    $env:TEMP = $healthTemp
    $env:TMP = $healthTemp

    $process = Start-Process -FilePath $exe -WorkingDirectory $InstallDir -PassThru -WindowStyle Hidden
    Start-Sleep -Seconds $StartupWindowSeconds
    $process.Refresh()
    if ($process.HasExited) {
        [Console]::Error.WriteLine("Application executable exited during startup smoke test (exit code $($process.ExitCode)).")
        $exitCode = 13
    }
    else {
        Write-Output "Startup smoke test passed; process remained alive for $StartupWindowSeconds seconds in an isolated profile."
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
            $taskkill = Join-Path $env:SystemRoot "System32\taskkill.exe"
            & $taskkill /PID $process.Id /T /F | Out-Null
            $process.WaitForExit(10000) | Out-Null
        }
    }
    $env:USERPROFILE = $previousEnvironment.USERPROFILE
    $env:LOCALAPPDATA = $previousEnvironment.LOCALAPPDATA
    $env:APPDATA = $previousEnvironment.APPDATA
    $env:TEMP = $previousEnvironment.TEMP
    $env:TMP = $previousEnvironment.TMP
    Remove-Item -LiteralPath $healthRoot -Recurse -Force -ErrorAction SilentlyContinue
}
exit $exitCode
