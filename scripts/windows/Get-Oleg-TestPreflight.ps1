[CmdletBinding()]
param(
    [string]$InstallDrive = "D:",
    [string]$TemporaryDrive = $env:TEMP
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Get-VolumeSnapshot([string]$Path) {
    $root = [IO.Path]::GetPathRoot([IO.Path]::GetFullPath($Path))
    if (-not $root) { return [ordered]@{ path = $Path; ready = $false; free_bytes = 0; error = "Could not resolve volume root" } }
    try {
        $drive = [IO.DriveInfo]::new($root)
        return [ordered]@{
            path = $Path
            root = $root
            ready = $drive.IsReady
            free_bytes = if ($drive.IsReady) { [long]$drive.AvailableFreeSpace } else { 0 }
            total_bytes = if ($drive.IsReady) { [long]$drive.TotalSize } else { 0 }
        }
    }
    catch {
        return [ordered]@{ path = $Path; root = $root; ready = $false; free_bytes = 0; error = $_.Exception.Message }
    }
}

$os = Get-CimInstance Win32_OperatingSystem
$computer = Get-CimInstance Win32_ComputerSystem
$processor = Get-CimInstance Win32_Processor | Select-Object -First 1
$video = @(Get-CimInstance Win32_VideoController | ForEach-Object {
    [ordered]@{
        name = $_.Name
        adapter_ram_bytes = if ($_.AdapterRAM) { [long]$_.AdapterRAM } else { $null }
        driver_version = $_.DriverVersion
    }
})
$install = Get-VolumeSnapshot ($InstallDrive + "\")
$temp = Get-VolumeSnapshot $TemporaryDrive
$running = @(Get-Process -Name "Олег" -ErrorAction SilentlyContinue)

$build = [int]$os.BuildNumber
$ram = [long]$computer.TotalPhysicalMemory
$arch = [string]$os.OSArchitecture
$checks = [ordered]@{
    supported_windows_build = ($os.Caption -match "Windows 10|Windows 11") -and $build -ge 19045
    x64 = $arch -match "64"
    ram_4_gib = $ram -ge 4GB
    install_volume_4_gib = $install.ready -and $install.free_bytes -ge 4GB
    temp_volume_2_gib = $temp.ready -and $temp.free_bytes -ge 2GB
    oleg_closed = ($running.Count -eq 0)
}
$failed = @($checks.Keys | Where-Object { -not $checks[$_] })
[ordered]@{
    result = if ($failed.Count -eq 0) { "READY_FOR_CONTROLLED_TEST" } else { "PREFLIGHT_BLOCKED" }
    captured_local = [DateTime]::Now.ToString("o")
    computer_name = $env:COMPUTERNAME
    os_caption = $os.Caption
    os_version = $os.Version
    os_build = $build
    architecture = $arch
    physical_memory_bytes = $ram
    cpu_name = $processor.Name
    cpu_cores = $processor.NumberOfCores
    cpu_logical_processors = $processor.NumberOfLogicalProcessors
    gpu = $video
    install_volume = $install
    temporary_volume = $temp
    oleg_process_count = $running.Count
    checks = $checks
    failed_checks = $failed
    note = "Read-only preflight. It does not install, stop, delete or modify anything."
} | ConvertTo-Json -Depth 6
