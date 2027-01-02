[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$StageDir,
    [Parameter(Mandatory = $true)][string]$InstallDir,
    [Parameter(Mandatory = $true)][string]$BackupRoot,
    [Parameter(Mandatory = $true)][string]$DataDir,
    [Parameter(Mandatory = $true)][string]$HealthCheckScript,
    [int]$HealthCheckTimeoutSeconds = 60
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Get-NormalizedPath([string]$Path) {
    return [IO.Path]::GetFullPath($Path).TrimEnd([IO.Path]::DirectorySeparatorChar)
}

function Test-PathWithin([string]$Path, [string]$Parent) {
    $normalizedPath = Get-NormalizedPath $Path
    $normalizedParent = Get-NormalizedPath $Parent
    if ($normalizedPath.Equals($normalizedParent, [StringComparison]::OrdinalIgnoreCase)) {
        return $true
    }
    $parentPrefix = $normalizedParent + [IO.Path]::DirectorySeparatorChar
    return $normalizedPath.StartsWith($parentPrefix, [StringComparison]::OrdinalIgnoreCase)
}

function Get-FileSha256([string]$Path) {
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

function Get-TreeManifest([string]$Root) {
    $base = (Get-NormalizedPath $Root) + [IO.Path]::DirectorySeparatorChar
    $manifest = @{}
    foreach ($file in Get-ChildItem -LiteralPath $Root -File -Recurse -Force) {
        $relative = $file.FullName.Substring($base.Length).Replace("\", "/")
        $manifest[$relative] = Get-FileSha256 $file.FullName
    }
    return $manifest
}

function Get-TreeManifestHash([string]$Root) {
    $manifest = Get-TreeManifest $Root
    $lines = @($manifest.Keys | Sort-Object | ForEach-Object { "$_=$($manifest[$_])" })
    $payload = [Text.Encoding]::UTF8.GetBytes(($lines -join "`n"))
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        return [BitConverter]::ToString($sha.ComputeHash($payload)).Replace("-", "").ToLowerInvariant()
    }
    finally {
        $sha.Dispose()
    }
}

function Write-Journal([string]$Path, [string]$State, [string]$Install, [string]$Backup, [string]$Candidate, [string]$Reason = "") {
    $record = [ordered]@{
        schema = 1
        state = $State
        install_dir = $Install
        backup_dir = $Backup
        candidate_dir = $Candidate
        updated_utc = [DateTime]::UtcNow.ToString("o")
        reason = $Reason
        previous_version_existed = [bool]$script:HadPreviousInstall
        previous_version_manifest_sha256 = [string]$script:PreviousVersionManifestHash
    }
    $temporary = "$Path.tmp"
    $record | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $temporary -Encoding UTF8
    Move-Item -LiteralPath $temporary -Destination $Path -Force
}

$data = $null
$stage = $null
$install = $null

try {
$stage = Get-NormalizedPath $StageDir
$install = Get-NormalizedPath $InstallDir
$backupBase = Get-NormalizedPath $BackupRoot
$data = Get-NormalizedPath $DataDir
$health = Get-NormalizedPath $HealthCheckScript

if (-not (Test-Path -LiteralPath $stage -PathType Container)) { throw "Stage directory does not exist: $stage" }
$olegExecutableName = [string]::Concat([char]0x041E, [char]0x043B, [char]0x0435, [char]0x0433, ".exe")
if (-not (Test-Path -LiteralPath (Join-Path $stage $olegExecutableName) -PathType Leaf)) { throw "Staged application executable is missing" }
if (-not (Test-Path -LiteralPath $health -PathType Leaf)) { throw "Health-check script is missing: $health" }
if ($HealthCheckTimeoutSeconds -lt 5 -or $HealthCheckTimeoutSeconds -gt 600) { throw "Health-check timeout must be between 5 and 600 seconds" }

$installParent = Split-Path -Parent $install

# Validate every path relationship before creating or modifying any directory.
if ((Test-PathWithin $data $install) -or (Test-PathWithin $install $data)) {
    throw "User data and application binaries must be in separate directory trees"
}
if ((Test-PathWithin $backupBase $install) -or
    $backupBase.Equals($install, [StringComparison]::OrdinalIgnoreCase) -or
    $backupBase.StartsWith($install.TrimEnd([IO.Path]::DirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw "BackupRoot '$backupBase' cannot be inside or equal to InstallDir '$install'"
}
if (Test-PathWithin $stage $install) {
    throw "StageDir cannot be inside or equal to InstallDir"
}
if ([IO.Path]::GetPathRoot($backupBase) -ne [IO.Path]::GetPathRoot($install)) {
    throw "BackupRoot must be on the same volume as InstallDir for atomic directory renames"
}
if ((Test-PathWithin $backupBase $stage) -or (Test-PathWithin $stage $backupBase)) {
    throw "BackupRoot and StageDir must not overlap"
}

# Filesystem changes begin only after all static path and payload checks pass.
if (-not (Test-Path -LiteralPath $installParent -PathType Container)) {
    New-Item -ItemType Directory -Path $installParent -Force | Out-Null
}
New-Item -ItemType Directory -Path $backupBase -Force | Out-Null
New-Item -ItemType Directory -Path $data -Force | Out-Null

$transactionId = [Guid]::NewGuid().ToString("N")
$backup = Join-Path $backupBase ("backup-" + $transactionId)
$candidate = Join-Path $installParent (".oleg-stage-" + $transactionId)
$journal = Join-Path $backupBase "update-transaction.json"
$healthOutput = Join-Path $data ("update-health-" + $transactionId + ".log")
$healthError = Join-Path $data ("update-health-" + $transactionId + ".err.log")
$failureReport = Join-Path $data "update-last-failure.log"
$script:HadPreviousInstall = Test-Path -LiteralPath $install -PathType Container
$script:PreviousVersionManifestHash = if ($script:HadPreviousInstall) { Get-TreeManifestHash $install } else { "" }

# Recover conservatively if power loss interrupted the previous directory swap.
if (Test-Path -LiteralPath $journal -PathType Leaf) {
    $previous = Get-Content -LiteralPath $journal -Raw | ConvertFrom-Json
    $previousState = [string]$previous.state
    if ($previousState -notin @("committed", "rolled_back", "recovered_after_interruption")) {
        if ((Get-NormalizedPath ([string]$previous.install_dir)) -ne $install) {
            throw "Update journal install path does not match the selected installation directory"
        }
        $previousBackup = [string]$previous.backup_dir
        $previousCandidate = [string]$previous.candidate_dir
        if ($previousBackup) {
            $previousBackup = Get-NormalizedPath $previousBackup
            if (-not $previousBackup.StartsWith($backupBase + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
                throw "Update journal backup path is outside the configured backup root"
            }
        }
        if ($previousCandidate) {
            $previousCandidate = Get-NormalizedPath $previousCandidate
            if (-not $previousCandidate.StartsWith($installParent + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
                throw "Update journal candidate path is outside the installation parent"
            }
        }
        if ($previousBackup -and (Test-Path -LiteralPath $previousBackup -PathType Container)) {
            if (Test-Path -LiteralPath $install -PathType Container) {
                Remove-Item -LiteralPath $install -Recurse -Force
            }
            Move-Item -LiteralPath $previousBackup -Destination $install
        }
        elseif ([bool]$previous.previous_version_existed) {
            $expectedPreviousHash = [string]$previous.previous_version_manifest_sha256
            $currentInstallExists = Test-Path -LiteralPath $install -PathType Container
            $currentInstallMatchesPrevious = $false
            if ($currentInstallExists -and $expectedPreviousHash) {
                $currentInstallMatchesPrevious = (Get-TreeManifestHash $install) -eq $expectedPreviousHash
            }
            if (-not $currentInstallMatchesPrevious) {
                throw "Interrupted update has no backup and the current installation does not match the recorded previous-version manifest. Refusing unsafe recovery. Inspect journal: $journal"
            }
        }
        elseif ($previousState -in @("new_version_activated", "rollback_failed")) {
            if (Test-Path -LiteralPath $install -PathType Container) {
                Remove-Item -LiteralPath $install -Recurse -Force
            }
        }
        if ($previousCandidate -and (Test-Path -LiteralPath $previousCandidate)) {
            Remove-Item -LiteralPath $previousCandidate -Recurse -Force
        }
        $script:HadPreviousInstall = Test-Path -LiteralPath $install -PathType Container
        $script:PreviousVersionManifestHash = if ($script:HadPreviousInstall) { Get-TreeManifestHash $install } else { "" }
        Write-Journal $journal "recovered_after_interruption" $install $previousBackup $previousCandidate "Recovered before starting a new update"
    }
}
$script:HadPreviousInstall = Test-Path -LiteralPath $install -PathType Container
$script:PreviousVersionManifestHash = if ($script:HadPreviousInstall) { Get-TreeManifestHash $install } else { "" }

$oldMoved = $false
$newActivated = $false

try {
    Write-Journal $journal "preparing" $install $backup $candidate

    # Stage onto the destination volume so directory renames are same-volume operations.
    New-Item -ItemType Directory -Path $candidate -Force | Out-Null
    Get-ChildItem -LiteralPath $stage -Force | Copy-Item -Destination $candidate -Recurse -Force
    $sourceManifest = Get-TreeManifest $stage
    $candidateManifest = Get-TreeManifest $candidate
    if ($sourceManifest.Count -ne $candidateManifest.Count) { throw "Staged payload file count changed while copying" }
    foreach ($key in $sourceManifest.Keys) {
        if (-not $candidateManifest.ContainsKey($key) -or $candidateManifest[$key] -ne $sourceManifest[$key]) {
            throw "Staged payload SHA-256 mismatch: $key"
        }
    }

    # Keep Inno Setup's uninstall registration files with the new installation.
    if (Test-Path -LiteralPath $install -PathType Container) {
        Get-ChildItem -LiteralPath $install -Force -File |
            Where-Object { $_.Name -match '^unins\d*\.(exe|dat)$' } |
            Copy-Item -Destination $candidate -Force
    }

    Write-Journal $journal "candidate_verified" $install $backup $candidate
    if (Test-Path -LiteralPath $install -PathType Container) {
        Move-Item -LiteralPath $install -Destination $backup
        $oldMoved = $true
    }
    Write-Journal $journal "previous_version_backed_up" $install $backup $candidate

    Move-Item -LiteralPath $candidate -Destination $install
    $newActivated = $true
    Write-Journal $journal "new_version_activated" $install $backup $candidate

    $healthArguments = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $health + '" -InstallDir "' + $install + '"'
    $healthStartInfo = New-Object System.Diagnostics.ProcessStartInfo
    $healthStartInfo.FileName = Join-Path $PSHOME "powershell.exe"
    $healthStartInfo.Arguments = $healthArguments
    $healthStartInfo.UseShellExecute = $false
    $healthStartInfo.CreateNoWindow = $true
    $healthStartInfo.RedirectStandardOutput = $true
    $healthStartInfo.RedirectStandardError = $true
    $healthProcess = New-Object System.Diagnostics.Process
    $healthProcess.StartInfo = $healthStartInfo
    if (-not $healthProcess.Start()) {
        throw "Post-install health-check process could not be started."
    }
    $healthStdoutTask = $healthProcess.StandardOutput.ReadToEndAsync()
    $healthStderrTask = $healthProcess.StandardError.ReadToEndAsync()
    if (-not $healthProcess.WaitForExit($HealthCheckTimeoutSeconds * 1000)) {
        $taskkill = Join-Path $env:SystemRoot "System32\\taskkill.exe"
        & $taskkill /PID $healthProcess.Id /T /F | Out-Null
        $healthProcess.WaitForExit()
        $healthStdout = $healthStdoutTask.GetAwaiter().GetResult()
        $healthStderr = $healthStderrTask.GetAwaiter().GetResult()
        [IO.File]::WriteAllText($healthOutput, $healthStdout, [Text.Encoding]::UTF8)
        [IO.File]::WriteAllText($healthError, $healthStderr, [Text.Encoding]::UTF8)
        throw "Post-install health check timed out after $HealthCheckTimeoutSeconds seconds. See $healthOutput and $healthError"
    }
    $healthProcess.WaitForExit()
    $healthStdout = $healthStdoutTask.GetAwaiter().GetResult()
    $healthStderr = $healthStderrTask.GetAwaiter().GetResult()
    [IO.File]::WriteAllText($healthOutput, $healthStdout, [Text.Encoding]::UTF8)
    [IO.File]::WriteAllText($healthError, $healthStderr, [Text.Encoding]::UTF8)
    $healthExitCode = [int]$healthProcess.ExitCode
    $healthProcess.Dispose()
    if ($healthExitCode -ne 0) {
        throw "Post-install health check failed with exit code $healthExitCode. See $healthOutput and $healthError"
    }

    Write-Journal $journal "committed" $install $backup $candidate
    Write-Output "UPDATE_COMMITTED"
    Write-Output "BACKUP=$backup"
    exit 0
}
catch {
    $failure = $_.Exception.Message
    try {
        $diagnosticLines = @("Update failure: $failure")
        foreach ($diagnosticPath in @($healthOutput, $healthError)) {
            if (Test-Path -LiteralPath $diagnosticPath -PathType Leaf) {
                $diagnosticContent = [string](Get-Content -LiteralPath $diagnosticPath -Raw -ErrorAction SilentlyContinue)
                if (-not [string]::IsNullOrEmpty($diagnosticContent) -and $diagnosticContent.Length -gt 3500) {
                    $diagnosticContent = $diagnosticContent.Substring(0, 3500) + "`n[diagnostic output truncated]"
                }
                $diagnosticLines += ("--- " + (Split-Path -Leaf $diagnosticPath) + " ---")
                $diagnosticLines += $diagnosticContent
            }
        }
        [IO.File]::WriteAllText($failureReport, ($diagnosticLines -join [Environment]::NewLine), [Text.Encoding]::UTF8)
    }
    catch {
        # Diagnostics are best-effort and must never prevent restoration of the previous install.
        $failure = $failure + " | diagnostic report unavailable: " + $_.Exception.Message
    }
    try {
        if ($newActivated -and (Test-Path -LiteralPath $install -PathType Container)) {
            Remove-Item -LiteralPath $install -Recurse -Force
        }
        if ($oldMoved -and (Test-Path -LiteralPath $backup -PathType Container)) {
            Move-Item -LiteralPath $backup -Destination $install
        }
        if (Test-Path -LiteralPath $candidate) {
            Remove-Item -LiteralPath $candidate -Recurse -Force
        }
        Write-Journal $journal "rolled_back" $install $backup $candidate $failure
    }
    catch {
        Write-Journal $journal "rollback_failed" $install $backup $candidate ($failure + " | rollback: " + $_.Exception.Message)
        throw "Update failed and automatic rollback also failed. Preserve $backup and inspect $journal. Original error: $failure"
    }
    throw "Update failed; previous version restored. Reason: $failure"
}

}
catch {
    $failure = $_.Exception.Message
    $reportRoot = if (-not [string]::IsNullOrWhiteSpace([string]$data)) {
        $data
    } else {
        Join-Path $env:LOCALAPPDATA "OlegAssistant"
    }
    $reportText = @(
        "Transactional installer failed before commit."
        "Error: $failure"
        "StageDir: $StageDir"
        "InstallDir: $InstallDir"
        "BackupRoot: $BackupRoot"
        "DataDir: $DataDir"
        "HealthCheckScript: $HealthCheckScript"
        "ScriptStackTrace: $($_.ScriptStackTrace)"
    ) -join [Environment]::NewLine
    try {
        New-Item -ItemType Directory -Path $reportRoot -Force | Out-Null
        $failurePath = Join-Path $reportRoot "update-last-failure.log"
        [IO.File]::WriteAllText($failurePath, $reportText, [Text.Encoding]::UTF8)
    }
    catch {
        # Preserve a second diagnostic outside the application data directory.
        try {
            $fallback = Join-Path $env:TEMP ("Oleg-Transactional-Install-Failure-" + [Guid]::NewGuid().ToString("N") + ".log")
            [IO.File]::WriteAllText($fallback, ($reportText + [Environment]::NewLine + "Report write error: " + $_.Exception.Message), [Text.Encoding]::UTF8)
        }
        catch {
            # Never mask the original transactional failure with diagnostic I/O.
        }
    }
    throw
}
