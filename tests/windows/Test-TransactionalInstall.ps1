[CmdletBinding()]
param([Parameter(Mandatory = $true)][string]$RepositoryRoot)

$ErrorActionPreference = "Stop"
$helper = Join-Path $RepositoryRoot "scripts\windows\Transactional-Install.ps1"
function Get-TestFileSha256([string]$Path) {
    $stream = [IO.File]::OpenRead($Path)
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        return [BitConverter]::ToString($sha.ComputeHash($stream)).Replace("-", "").ToLowerInvariant()
    }
    finally {
        $sha.Dispose()
        $stream.Dispose()
    }
}
if (!(Test-Path -LiteralPath $helper)) { throw "Transactional installer helper missing: $helper" }

function Write-HealthScript([string]$Path, [bool]$Pass) {
    if ($Pass) {
        $scriptText = 'param([string]$InstallDir)' + "`r`n" +
            'if (!(Test-Path -LiteralPath (Join-Path $InstallDir "Олег.exe"))) { exit 21 }' + "`r`n" +
            'exit 0'
    }
    else {
        $scriptText = 'param([string]$InstallDir)' + "`r`n" + 'exit 42'
    }
    Set-Content -LiteralPath $Path -Value $scriptText -Encoding UTF8
}

function Invoke-Transaction([string]$Stage, [string]$Install, [string]$Backups, [string]$Data, [string]$Health, [string]$SuccessMarkerPath = "", [string]$LogPath = "") {
    $arguments = @(
        "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", $helper,
        "-StageDir", $Stage, "-InstallDir", $Install, "-BackupRoot", $Backups,
        "-DataDir", $Data, "-HealthCheckScript", $Health
    )
    if ($SuccessMarkerPath) { $arguments += @("-SuccessMarkerPath", $SuccessMarkerPath) }
    if ($LogPath) { $arguments += @("-LogPath", $LogPath) }
    $stdoutPath = Join-Path $env:TEMP ("oleg-transaction-" + [Guid]::NewGuid().ToString("N") + ".out")
    $stderrPath = Join-Path $env:TEMP ("oleg-transaction-" + [Guid]::NewGuid().ToString("N") + ".err")
    try {
        $argumentLine = ($arguments | ForEach-Object {
            '"' + ([string]$_).Replace('"', '\"') + '"'
        }) -join " "
        $process = Start-Process -FilePath (Join-Path $PSHOME "powershell.exe") -ArgumentList $argumentLine -PassThru -Wait -NoNewWindow -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath
        foreach ($path in @($stdoutPath, $stderrPath)) {
            if (Test-Path -LiteralPath $path) {
                Get-Content -LiteralPath $path | ForEach-Object { Write-Host $_ }
            }
        }
        return [int]$process.ExitCode
    }
    finally {
        Remove-Item -LiteralPath $stdoutPath,$stderrPath -Force -ErrorAction SilentlyContinue
    }
}

$root = Join-Path $env:RUNNER_TEMP ("OlegTransactionAcceptance-" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $root -Force | Out-Null
try {
    # Invalid path relationships must be rejected before creating transaction directories.
    $preflightStage = Join-Path $root "preflight-stage"
    $preflightInstall = Join-Path $root "preflight-install"
    $preflightData = Join-Path $root "preflight-data"
    $invalidBackupRoot = Join-Path $preflightInstall "nested-backups"
    $preflightHealth = Join-Path $root "preflight-health.ps1"
    New-Item -ItemType Directory -Path $preflightStage,$preflightInstall,$preflightData -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $preflightStage "Олег.exe") -Value "candidate"
    Write-HealthScript $preflightHealth $true
    $preflightLog = Join-Path $root "preflight-transaction.log"
    $exitCode = Invoke-Transaction $preflightStage $preflightInstall $invalidBackupRoot $preflightData $preflightHealth "" $preflightLog
    if ($exitCode -eq 0) { throw "Invalid nested backup path was unexpectedly accepted." }
    if (Test-Path -LiteralPath $invalidBackupRoot) {
        throw "Preflight created the invalid backup directory before rejecting its path."
    }
    if ((Get-Content -LiteralPath $preflightLog -Raw) -notmatch "FATAL") { throw "Preflight failure was not recorded in the transaction log." }
    Write-Host "PASS: invalid transaction paths are rejected before filesystem mutation and logged."

    # Failed health check must restore the exact previous installation and preserve user data.
    $stage = Join-Path $root "rollback-stage"
    $install = Join-Path $root "rollback-install"
    $backups = Join-Path $root "rollback-backups"
    $data = Join-Path $root "rollback-data"
    $health = Join-Path $root "health-fail.ps1"
    New-Item -ItemType Directory -Path $stage,$install,$data -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $stage "Олег.exe") -Value "new-binary"
    Set-Content -LiteralPath (Join-Path $stage "payload.txt") -Value "new"
    Set-Content -LiteralPath (Join-Path $install "old-version.txt") -Value "old-version"
    Set-Content -LiteralPath (Join-Path $install "unins000.dat") -Value "inno-uninstall-log"
    Set-Content -LiteralPath (Join-Path $data "user-data-sentinel.txt") -Value "keep"
    Write-HealthScript $health $false

    $rollbackMarker = Join-Path $root "rollback-committed.marker"
    $rollbackLog = Join-Path $root "rollback-transaction.log"
    $exitCode = Invoke-Transaction $stage $install $backups $data $health $rollbackMarker $rollbackLog
    if ($exitCode -eq 0) { throw "Rollback scenario unexpectedly returned success." }
    if (!(Test-Path -LiteralPath (Join-Path $install "old-version.txt"))) { throw "Previous version was not restored." }
    if (Test-Path -LiteralPath (Join-Path $install "payload.txt")) { throw "Failed new payload remained installed." }
    if ((Get-Content -LiteralPath (Join-Path $data "user-data-sentinel.txt") -Raw).Trim() -ne "keep") {
        throw "User data sentinel was changed or removed during rollback."
    }
    if (!(Test-Path -LiteralPath (Join-Path $install "unins000.dat"))) { throw "Inno uninstall log was not preserved." }
    if (Test-Path -LiteralPath $rollbackMarker) { throw "Failed transaction incorrectly created a success marker." }
    $rollbackLogText = if (Test-Path -LiteralPath $rollbackLog -PathType Leaf) { Get-Content -LiteralPath $rollbackLog -Raw } else { "<missing>" }
    if ($rollbackLogText -notmatch "ROLLBACK_COMPLETE") {
        $journalPath = Join-Path $backups "update-transaction.json"
        $journalText = if (Test-Path -LiteralPath $journalPath -PathType Leaf) { Get-Content -LiteralPath $journalPath -Raw } else { "<missing>" }
        throw ("Rollback completion was not recorded in the transaction log. Details: " + $rollbackLogText + " Journal: " + $journalText)
    }
    Write-Host "PASS: failed health-check restores previous binaries, preserves user data and never emits a success marker."

    # A successful transaction activates the new payload and retains a backup of the old one.
    $stage2 = Join-Path $root "success-stage"
    $install2 = Join-Path $root "success-install"
    $backups2 = Join-Path $root "success-backups"
    $data2 = Join-Path $root "success-data"
    $health2 = Join-Path $root "health-pass.ps1"
    New-Item -ItemType Directory -Path $stage2,$install2,$data2 -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $stage2 "Олег.exe") -Value "new-binary"
    Set-Content -LiteralPath (Join-Path $stage2 "version.txt") -Value "4.3.0"
    $hiddenPayload = Join-Path $stage2 ".hidden-runtime-config"
    Set-Content -LiteralPath $hiddenPayload -Value "hidden-payload"
    $hiddenItem = Get-Item -LiteralPath $hiddenPayload
    $hiddenItem.Attributes = $hiddenItem.Attributes -bor [IO.FileAttributes]::Hidden
    Set-Content -LiteralPath (Join-Path $install2 "old-version.txt") -Value "old-version"
    Write-HealthScript $health2 $true

    $successMarker = Join-Path $root "success-committed.marker"
    $successLog = Join-Path $root "success-transaction.log"
    $exitCode = Invoke-Transaction $stage2 $install2 $backups2 $data2 $health2 $successMarker $successLog
    if ($exitCode -ne 0) { throw "Successful transaction returned exit code $exitCode." }
    if (!(Test-Path -LiteralPath $successMarker -PathType Leaf)) { throw "Successful transaction did not emit its commit marker." }
    if ((Get-Content -LiteralPath $successMarker -Raw) -notmatch "UPDATE_COMMITTED") { throw "Commit marker content is invalid." }
    $successLogText = Get-Content -LiteralPath $successLog -Raw
    if ($successLogText -notmatch "COMMITTED" -or $successLogText -notmatch "SUCCESS_MARKER") { throw "Successful transaction log omitted commit evidence." }
    if (!(Test-Path -LiteralPath (Join-Path $install2 "Олег.exe"))) { throw "New executable was not activated." }
    if (Test-Path -LiteralPath (Join-Path $install2 "old-version.txt")) { throw "Old binary remained in the new install." }
    $installedHiddenPayload = Join-Path $install2 ".hidden-runtime-config"
    if (!(Test-Path -LiteralPath $installedHiddenPayload -PathType Leaf)) {
        throw "Hidden runtime payload was not copied into the candidate installation."
    }
    if ((Get-Content -LiteralPath $installedHiddenPayload -Raw).Trim() -ne "hidden-payload") {
        throw "Hidden runtime payload changed during staging."
    }
    $retained = @(Get-ChildItem -LiteralPath $backups2 -Directory -ErrorAction SilentlyContinue)
    if ($retained.Count -ne 1) {
        throw "Successful update did not create exactly one previous-version backup."
    }
    if (!(Test-Path -LiteralPath (Join-Path $retained[0].FullName "old-version.txt"))) {
        throw "Previous-version backup is missing its original file."
    }
    Write-Host "PASS: successful transaction activates new payload and retains rollback backup."

    # Simulate power loss after activation but before the journal was committed.
    $stage3 = Join-Path $root "recovery-stage"
    $install3 = Join-Path $root "recovery-install"
    $backups3 = Join-Path $root "recovery-backups"
    $data3 = Join-Path $root "recovery-data"
    $health3 = Join-Path $root "recovery-health.ps1"
    $interruptedBackup = Join-Path $backups3 "interrupted-old"
    New-Item -ItemType Directory -Path $stage3,$install3,$interruptedBackup,$data3 -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $stage3 "Олег.exe") -Value "recovery-new-binary"
    Set-Content -LiteralPath (Join-Path $install3 "bad-new-version.txt") -Value "incomplete"
    Set-Content -LiteralPath (Join-Path $interruptedBackup "old-version.txt") -Value "recover-me"
    $journal = [ordered]@{
        schema = 1
        state = "new_version_activated"
        install_dir = $install3
        backup_dir = $interruptedBackup
        candidate_dir = (Join-Path $root "missing-candidate")
        updated_utc = [DateTime]::UtcNow.ToString("o")
        reason = "simulated power loss"
        previous_version_existed = $true
        previous_version_manifest_sha256 = [BitConverter]::ToString(
            ([Security.Cryptography.SHA256]::Create()).ComputeHash(
                [Text.Encoding]::UTF8.GetBytes("old-version.txt=" + (Get-TestFileSha256 (Join-Path $interruptedBackup "old-version.txt")))
            )
        ).Replace("-", "").ToLowerInvariant()
    }
    $journal | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $backups3 "update-transaction.json") -Encoding UTF8
    Write-HealthScript $health3 $true

    $recoveryMarker = Join-Path $root "recovery-committed.marker"
    $recoveryLog = Join-Path $root "recovery-transaction.log"
    $exitCode = Invoke-Transaction $stage3 $install3 $backups3 $data3 $health3 $recoveryMarker $recoveryLog
    if ($exitCode -ne 0) { throw "Interruption recovery transaction returned exit code $exitCode." }
    if (!(Test-Path -LiteralPath $recoveryMarker -PathType Leaf)) { throw "Recovered transaction did not emit its commit marker." }
    if (!(Test-Path -LiteralPath (Join-Path $install3 "Олег.exe"))) { throw "New payload was not installed after recovery." }
    $recoveryJournal = Get-Content -LiteralPath (Join-Path $backups3 "update-transaction.json") -Raw | ConvertFrom-Json
    if ($recoveryJournal.state -ne "committed") { throw "Recovery transaction did not reach committed state." }
    $recoveredOld = @(Get-ChildItem -LiteralPath $backups3 -Directory -Recurse | Where-Object {
        Test-Path -LiteralPath (Join-Path $_.FullName "old-version.txt")
    })
    if ($recoveredOld.Count -lt 1) { throw "Interrupted previous version was not retained through recovery." }
    Write-Host "PASS: interrupted activation is recovered from journal before next update."
}
finally {
    Remove-Item -LiteralPath $root -Recurse -Force -ErrorAction SilentlyContinue
}
