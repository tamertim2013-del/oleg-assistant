function New-OlegBuildWorkspace {
    [CmdletBinding()]
    param([Parameter(Mandatory)][string]$SourceRoot)

    $gitCommand = Get-Command git.exe -ErrorAction SilentlyContinue
    if ($null -eq $gitCommand) { $gitCommand = Get-Command git -ErrorAction SilentlyContinue }
    if ($null -eq $gitCommand) { throw "Git is required to create the isolated Oleg build workspace." }
    $git = $gitCommand.Source
    $source = (Resolve-Path -LiteralPath $SourceRoot).Path

    $branch = (& $git -C $source branch --show-current 2>&1 | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($branch)) {
        throw "The source checkout must be on a named Git branch before building."
    }
    $commit = (& $git -C $source rev-parse HEAD 2>&1 | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or $commit -notmatch '^[0-9a-fA-F]{40}$') {
        throw "Could not resolve the source checkout commit."
    }

    $expectedPatch = @(
        " M skills/make/scripts/film/film.mjs",
        " M skills/make/scripts/film/score.mjs",
        " M skills/make/scripts/render.mjs"
    ) | Sort-Object

    $sourceStatus = @(& $git -C $source status --porcelain)
    if ($LASTEXITCODE -ne 0) { throw "Could not inspect source checkout status." }
    if ($sourceStatus.Count -gt 0) {
        $allowed = $sourceStatus.Count -eq 1 -and ([string]$sourceStatus[0]).TrimEnd() -eq " m third_party/explainer-video"
        if ($allowed) {
            $submodule = Join-Path $source "third_party\explainer-video"
            $submoduleStatus = @(& $git -C $submodule status --porcelain)
            if ($LASTEXITCODE -ne 0) { throw "Could not inspect the source Video Agent submodule." }
            $actual = @($submoduleStatus | ForEach-Object { ([string]$_).TrimEnd() } | Sort-Object)
            $allowed = ($actual -join "|") -eq ($expectedPatch -join "|")
        }
        if (-not $allowed) {
            throw "Source checkout has local changes outside the known pinned Video Agent patch. Preserve or commit them before building."
        }
        Write-Warning "Known Video Agent patch detected in source checkout; it will be reapplied only inside the isolated build worktree."
    }

    $workspaceRoot = Join-Path $env:LOCALAPPDATA "OlegAssistant\source-workspaces"
    New-Item -ItemType Directory -Force -Path $workspaceRoot | Out-Null
    $workspace = Join-Path $workspaceRoot $commit
    $reused = Test-Path -LiteralPath $workspace

    if ($reused) {
        if (-not (Test-Path -LiteralPath (Join-Path $workspace ".git"))) {
            throw "A non-Git directory already occupies the managed build workspace path: $workspace"
        }
        $workspaceCommit = (& $git -C $workspace rev-parse HEAD 2>&1 | Out-String).Trim()
        if ($LASTEXITCODE -ne 0 -or $workspaceCommit -ne $commit) {
            throw "Existing managed build workspace does not match source commit $commit: $workspace"
        }
        $workspaceStatus = @(& $git -C $workspace status --porcelain)
        if ($LASTEXITCODE -ne 0) { throw "Could not inspect the existing build workspace." }
        if ($workspaceStatus.Count -gt 0) {
            $allowed = $workspaceStatus.Count -eq 1 -and ([string]$workspaceStatus[0]).TrimEnd() -eq " m third_party/explainer-video"
            if ($allowed) {
                $submodule = Join-Path $workspace "third_party\explainer-video"
                $submoduleStatus = @(& $git -C $submodule status --porcelain)
                if ($LASTEXITCODE -ne 0) { throw "Could not inspect the build Video Agent submodule." }
                $actual = @($submoduleStatus | ForEach-Object { ([string]$_).TrimEnd() } | Sort-Object)
                $allowed = ($actual -join "|") -eq ($expectedPatch -join "|")
            }
            if (-not $allowed) {
                throw "Existing build workspace contains unexpected source changes; refusing to reuse it: $workspace"
            }
        }
        Write-Host "Reusing isolated build workspace for commit $($commit.Substring(0, 12))." -ForegroundColor Green
    } else {
        Write-Host "Creating isolated build worktree for $branch at $($commit.Substring(0, 12))." -ForegroundColor Cyan
        & $git -C $source worktree add --detach $workspace $commit 2>&1 | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "Could not create isolated Git build worktree." }
    }

    & $git -C $workspace submodule update --init --recursive 2>&1 | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "Could not initialize pinned submodules in the isolated build worktree." }

    return [pscustomobject]@{
        Path = $workspace
        Branch = $branch
        Commit = $commit
        Reused = $reused
    }
}
