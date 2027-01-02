[CmdletBinding()]
param(
    [string]$RepositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$root = Join-Path $env:RUNNER_TEMP ("oleg-test-utilities-" + [Guid]::NewGuid().ToString("N"))
$data = Join-Path $root "profile\OlegAssistant"
$backupRoot = Join-Path $root "verified-backups"
$preflightScript = Join-Path $RepositoryRoot "scripts\windows\Get-Oleg-TestPreflight.ps1"
$backupScript = Join-Path $RepositoryRoot "scripts\windows\Prepare-Oleg-TestBackup.ps1"

try {
    New-Item -ItemType Directory -Path (Join-Path $data "nested") -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $data "settings.json") -Value '{"test":true}' -Encoding UTF8
    Set-Content -LiteralPath (Join-Path $data "nested\knowledge.db") -Value "test-database-fixture" -Encoding UTF8
    $hiddenPath = Join-Path $data ".hidden-test-file"
    Set-Content -LiteralPath $hiddenPath -Value "hidden-payload" -Encoding UTF8
    $hiddenItem = Get-Item -LiteralPath $hiddenPath -Force
    $hiddenItem.Attributes = $hiddenItem.Attributes -bor [IO.FileAttributes]::Hidden

    $preflightOutput = (& $preflightScript -InstallDrive $env:SystemDrive -TemporaryDrive $env:TEMP | Out-String)
    if ($LASTEXITCODE -ne 0) { throw "Read-only preflight script failed with exit code $LASTEXITCODE" }
    $preflight = $preflightOutput | ConvertFrom-Json
    foreach ($field in @("os_build", "architecture", "physical_memory_bytes", "cpu_name", "gpu", "checks", "failed_checks")) {
        if ($null -eq $preflight.$field) { throw "Preflight report omitted required field: $field" }
    }
    if ($preflight.note -notmatch "does not install, stop, delete or modify") {
        throw "Preflight report did not declare its read-only behavior."
    }
    Write-Host "PASS: read-only target-machine preflight report executed."

    $backupOutput = (& $backupScript -DataDir $data -BackupRoot $backupRoot | Out-String)
    if ($LASTEXITCODE -ne 0) { throw "Verified backup script failed with exit code $LASTEXITCODE" }
    $backupReport = $backupOutput | ConvertFrom-Json
    if ($backupReport.result -ne "BACKUP_VERIFIED") { throw "Backup helper did not report BACKUP_VERIFIED." }
    if ($backupReport.file_count -ne 3) { throw "Expected 3 backed-up files, got $($backupReport.file_count)." }
    if ($backupReport.verification -ne "sha256_match") { throw "Backup helper did not report SHA-256 verification." }

    $manifestPath = [string]$backupReport.manifest_path
    if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) { throw "Backup manifest was not created." }
    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    if ($manifest.file_count -ne 3 -or $manifest.verification -ne "sha256_match") {
        throw "Backup manifest content does not match verified result."
    }
    $backupHidden = Join-Path ([string]$backupReport.backup_path) ".hidden-test-file"
    if (-not (Test-Path -LiteralPath $backupHidden -PathType Leaf)) {
        throw "Backup omitted the hidden fixture file."
    }
    if ((Get-Content -LiteralPath (Join-Path $data "settings.json") -Raw) -notmatch '"test":true') {
        throw "Original source profile was unexpectedly modified."
    }
    Write-Host "PASS: verified backup copied normal, nested and hidden files without modifying source."
}
finally {
    if (Test-Path -LiteralPath $root) {
        Remove-Item -LiteralPath $root -Recurse -Force -ErrorAction SilentlyContinue
    }
}
