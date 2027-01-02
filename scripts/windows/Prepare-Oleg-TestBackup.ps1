[CmdletBinding()]
param(
    [string]$DataDir = (Join-Path $env:LOCALAPPDATA "OlegAssistant"),
    [string]$BackupRoot = (Join-Path $env:USERPROFILE "Oleg-Test-Backups")
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Get-NormalizedPath([string]$Path) {
    return [IO.Path]::GetFullPath($Path).TrimEnd([IO.Path]::DirectorySeparatorChar)
}

function Test-PathWithin([string]$Path, [string]$Parent) {
    $candidate = Get-NormalizedPath $Path
    $root = Get-NormalizedPath $Parent
    return $candidate.Equals($root, [StringComparison]::OrdinalIgnoreCase) -or
        $candidate.StartsWith($root + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)
}

function Get-RelativeFileMap([string]$Root) {
    $base = (Get-NormalizedPath $Root) + [IO.Path]::DirectorySeparatorChar
    $map = @{}
    foreach ($file in Get-ChildItem -LiteralPath $Root -File -Recurse -Force) {
        $relative = $file.FullName.Substring($base.Length).Replace("\", "/")
        $map[$relative] = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    }
    return $map
}

if (-not (Test-Path -LiteralPath $DataDir -PathType Container)) {
    throw "Oleg user-data directory was not found: $DataDir. No files were changed."
}

$running = @(Get-Process -Name "Олег" -ErrorAction SilentlyContinue)
if ($running.Count -gt 0) {
    throw "Oleg is running. Close it normally and rerun this script; the script will not terminate the application."
}

$data = Get-NormalizedPath $DataDir
$backupBase = Get-NormalizedPath $BackupRoot
if (Test-PathWithin $backupBase $data) {
    throw "BackupRoot must be outside the Oleg user-data directory."
}

$sourceFiles = @(Get-ChildItem -LiteralPath $data -File -Recurse -Force)
$totalBytes = [long](($sourceFiles | Measure-Object -Property Length -Sum).Sum)
if ($totalBytes -lt 0) { $totalBytes = 0 }

$backupDrive = [IO.Path]::GetPathRoot($backupBase)
if (-not $backupDrive) { throw "Could not determine backup destination volume." }
$driveInfo = [IO.DriveInfo]::new($backupDrive)
if (-not $driveInfo.IsReady) { throw "Backup destination volume is not ready: $backupDrive" }
if ($driveInfo.AvailableFreeSpace -lt ($totalBytes + 512MB)) {
    throw "Insufficient backup space. Need at least $([math]::Ceiling(($totalBytes + 512MB) / 1GB)) GiB free including safety margin."
}

New-Item -ItemType Directory -Path $backupBase -Force | Out-Null
$stamp = [DateTime]::Now.ToString("yyyyMMdd-HHmmss")
$backup = Join-Path $backupBase ("Oleg-Test-Backup-" + $stamp)
if (Test-Path -LiteralPath $backup) { throw "Backup destination already exists: $backup" }
New-Item -ItemType Directory -Path $backup | Out-Null

$robocopy = Get-Command robocopy.exe -ErrorAction Stop
& $robocopy.Source $data $backup /E /COPY:DAT /DCOPY:DAT /R:2 /W:2 /XJ /NFL /NDL /NJH /NJS | Out-Null
$copyExitCode = $LASTEXITCODE
if ($copyExitCode -ge 8) {
    throw "Robocopy failed with exit code $copyExitCode. Original user data was not modified; inspect partial backup: $backup"
}

$sourceMap = Get-RelativeFileMap $data
$backupMap = Get-RelativeFileMap $backup
$missing = @($sourceMap.Keys | Where-Object { -not $backupMap.ContainsKey($_) })
$extra = @($backupMap.Keys | Where-Object { -not $sourceMap.ContainsKey($_) })
$mismatched = @($sourceMap.Keys | Where-Object { $backupMap.ContainsKey($_) -and $sourceMap[$_] -ne $backupMap[$_] })
if ($missing.Count -or $extra.Count -or $mismatched.Count) {
    throw "Backup verification failed. Missing=$($missing.Count), extra=$($extra.Count), hashMismatch=$($mismatched.Count). Original user data was not modified; preserve backup for diagnosis: $backup"
}

$manifest = [ordered]@{
    schema = 1
    created_local = [DateTime]::Now.ToString("o")
    source = $data
    backup = $backup
    file_count = $sourceMap.Count
    total_bytes = $totalBytes
    files = $sourceMap
    verification = "sha256_match"
}
$manifestPath = Join-Path $backup "backup-manifest.json"
$manifest | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $manifestPath -Encoding UTF8

$os = Get-CimInstance Win32_OperatingSystem
$computer = Get-CimInstance Win32_ComputerSystem
[ordered]@{
    result = "BACKUP_VERIFIED"
    backup_path = $backup
    manifest_path = $manifestPath
    file_count = $sourceMap.Count
    total_bytes = $totalBytes
    verification = "sha256_match"
    os_caption = $os.Caption
    os_version = $os.Version
    os_build = $os.BuildNumber
    architecture = $os.OSArchitecture
    physical_memory_bytes = [long]$computer.TotalPhysicalMemory
} | ConvertTo-Json -Depth 4
