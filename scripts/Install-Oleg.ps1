[CmdletBinding()]
param(
    [string]$SourceRoot = 'D:\OpenAI\Oleg-GitHub',
    [string]$SourceRef = 'feat/windows-terminal-bootstrap-installer',
    [string]$AppInstallRoot = 'D:\OpenAI\Oleg',
    [string]$ReleaseAssetName = 'Oleg-Windows-x64.zip',
    [switch]$SkipAppUpdate
)
$ErrorActionPreference = 'Stop'
$Repo = 'tamertim2013-del/oleg-assistant'
$ExpectedRemote = 'https://github.com/tamertim2013-del/oleg-assistant.git'
$AppExeName = 'Олег.exe'

function Write-Step([string]$Message) { Write-Host "[OLEG] $Message" -ForegroundColor Cyan }
function Stop-Install([string]$Message) { throw $Message }

function Update-OlegApplication {
    param([string]$InstallPath, [string]$AssetName)
    Write-Step 'Проверка опубликованного Windows Release'
    $releaseJson = & gh api "repos/$Repo/releases/latest" 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $releaseJson) {
        Write-Warning 'Опубликованный GitHub Release не найден. Обновление приложения пропущено; исходники и ярлык будут обработаны отдельно.'
        return $null
    }
    $release = $releaseJson | ConvertFrom-Json
    $asset = @($release.assets | Where-Object { $_.name -eq $AssetName } | Select-Object -First 1)
    if ($asset.Count -eq 0) {
        Write-Warning "В последнем Release нет обязательного файла $AssetName. Приложение не изменено."
        return $null
    }
    if (-not $asset[0].digest -or $asset[0].digest -notmatch '^sha256:[0-9a-fA-F]{64}$') {
        Write-Warning 'У архива Release отсутствует проверяемый SHA-256 digest. Приложение не изменено.'
        return $null
    }

    $exePath = Join-Path $InstallPath $AppExeName
    $running = @(Get-CimInstance Win32_Process -Filter "Name='$AppExeName'" -ErrorAction SilentlyContinue |
        Where-Object { $_.ExecutablePath -and $_.ExecutablePath -ieq $exePath })
    if ($running.Count -gt 0) {
        Stop-Install 'Олег сейчас запущен. Закрой приложение и повтори команду; работающий процесс не будет принудительно завершён.'
    }

    $tempRoot = Join-Path ([IO.Path]::GetTempPath()) ("Oleg-Update-" + [guid]::NewGuid().ToString('N'))
    $zipPath = Join-Path $tempRoot $AssetName
    $extractPath = Join-Path $tempRoot 'extracted'
    New-Item -ItemType Directory -Path $tempRoot,$extractPath -Force | Out-Null
    try {
        Write-Step "Загрузка Release $($release.tag_name)"
        & gh release download $release.tag_name --repo $Repo --pattern $AssetName --dir $tempRoot
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $zipPath)) {
            Stop-Install "Не удалось загрузить $AssetName из GitHub Release."
        }
        $actualHash = (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
        $expectedHash = ($asset[0].digest -replace '^sha256:','').ToLowerInvariant()
        if ($actualHash -ne $expectedHash) { Stop-Install 'SHA-256 архива не совпадает с GitHub Release. Обновление отменено.' }

        Expand-Archive -LiteralPath $zipPath -DestinationPath $extractPath -Force
        $exeFiles = @(Get-ChildItem -LiteralPath $extractPath -Filter $AppExeName -File -Recurse)
        if ($exeFiles.Count -ne 1) { Stop-Install "В архиве ожидался ровно один $AppExeName, найдено: $($exeFiles.Count). Обновление отменено." }
        $payloadRoot = $exeFiles[0].Directory.FullName
        $payloadExe = Join-Path $payloadRoot $AppExeName

        if (-not (Test-Path -LiteralPath $InstallPath)) {
            New-Item -ItemType Directory -Path $InstallPath -Force | Out-Null
        }
        Write-Step "Установка проверенной сборки в $InstallPath"
        & robocopy $payloadRoot $InstallPath /E /COPY:DAT /DCOPY:DAT /R:2 /W:2 /NFL /NDL /NP
        $copyExit = $LASTEXITCODE
        if ($copyExit -ge 8) { Stop-Install "Ошибка копирования файлов приложения (robocopy exit $copyExit)." }
        if (-not (Test-Path -LiteralPath $exePath)) { Stop-Install "После обновления не найден $exePath." }
        Write-Step "Установлена версия $($release.tag_name)"
        return $exePath
    }
    finally {
        if (Test-Path -LiteralPath $tempRoot) {
            Remove-Item -LiteralPath $tempRoot -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
}

function New-OlegDesktopShortcut {
    param([string]$TargetPath)
    $desktop = [Environment]::GetFolderPath('Desktop')
    if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) {
        Stop-Install 'Не удалось определить существующую папку рабочего стола Windows.'
    }
    $shortcutPath = Join-Path $desktop 'Oleg.lnk'
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = $TargetPath
    $shortcut.WorkingDirectory = Split-Path -Parent $TargetPath
    $shortcut.Description = 'Oleg AI Assistant'
    $shortcut.IconLocation = "$TargetPath,0"
    $shortcut.Save()
    Write-Step "Ярлык создан: $shortcutPath"
}

try {
    Write-Step 'Проверка инструментов / Checking prerequisites'
    if (-not (Get-Command gh -ErrorAction SilentlyContinue)) { Stop-Install 'GitHub CLI (gh) не найден. Установи: https://cli.github.com/' }
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Stop-Install 'Git не найден. Установи: https://git-scm.com/download/win' }
    & gh auth status
    if ($LASTEXITCODE -ne 0) { Stop-Install 'Нет авторизации GitHub CLI. Выполни gh auth login.' }

    $parent = Split-Path -Parent $SourceRoot
    if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
    if (-not (Test-Path -LiteralPath $SourceRoot)) {
        Write-Step "Клонирование $Repo в $SourceRoot"
        & gh repo clone $Repo $SourceRoot
        if ($LASTEXITCODE -ne 0) { Stop-Install 'Не удалось клонировать репозиторий.' }
    } elseif (-not (Test-Path -LiteralPath (Join-Path $SourceRoot '.git'))) {
        $items = @(Get-ChildItem -LiteralPath $SourceRoot -Force -ErrorAction SilentlyContinue)
        if ($items.Count -gt 0) { Stop-Install "Каталог существует и не является Git-репозиторием: $SourceRoot. Ничего не изменено." }
        Remove-Item -LiteralPath $SourceRoot -Force
        & gh repo clone $Repo $SourceRoot
        if ($LASTEXITCODE -ne 0) { Stop-Install 'Не удалось клонировать репозиторий.' }
    }

    Push-Location $SourceRoot
    try {
        $remote = (& git remote get-url origin 2>$null)
        if ($LASTEXITCODE -ne 0) { Stop-Install 'В каталоге нет Git remote origin.' }
        $normalizedRemote = ($remote -replace '^git@github\.com:', 'https://github.com/' -replace '\.git$', '').TrimEnd('/')
        $normalizedExpected = ($ExpectedRemote -replace '\.git$', '').TrimEnd('/')
        if ($normalizedRemote -ne $normalizedExpected) { Stop-Install "Каталог принадлежит другому репозиторию ($remote). Ничего не изменено." }
        $dirty = @(& git status --porcelain)
        if ($dirty.Count -gt 0) { Stop-Install 'Есть локальные изменения или неотслеживаемые файлы. Обновление исходников остановлено; ничего не удалено.' }
        Write-Step "Получение ветки $SourceRef"
        & git fetch --prune origin
        if ($LASTEXITCODE -ne 0) { Stop-Install 'Не удалось получить изменения с GitHub.' }
        & git show-ref --verify --quiet "refs/heads/$SourceRef"
        $localBranchExists = ($LASTEXITCODE -eq 0)
        if ($localBranchExists) {
            $current = (& git branch --show-current).Trim()
            if ($current -ne $SourceRef) { Stop-Install "Текущая локальная ветка '$current' отличается от целевой '$SourceRef'. Автопереключение запрещено." }
            $aheadBehind = ((& git rev-list --left-right --count "HEAD...origin/$SourceRef").Trim() -split '\s+')
            if ([int]$aheadBehind[0] -gt 0) { Stop-Install 'Локальная ветка содержит коммиты, которых нет на GitHub. Автоматический сброс запрещён.' }
            & git merge --ff-only "origin/$SourceRef"
            if ($LASTEXITCODE -ne 0) { Stop-Install 'Fast-forward обновление исходников не удалось.' }
        } else {
            & git checkout -b $SourceRef "origin/$SourceRef"
            if ($LASTEXITCODE -ne 0) { Stop-Install "Не удалось переключиться на ветку $SourceRef." }
        }
        Write-Step 'Инициализация Git submodules'
        & git submodule update --init --recursive
        if ($LASTEXITCODE -ne 0) { Write-Warning 'Не все submodules удалось загрузить; проверь доступность внешних репозиториев.' }
    } finally { Pop-Location }

    $installedExe = $null
    if (-not $SkipAppUpdate) {
        $installedExe = Update-OlegApplication -InstallPath $AppInstallRoot -AssetName $ReleaseAssetName
    }
    if (-not $installedExe) {
        $candidatePaths = @(
            (Join-Path $AppInstallRoot $AppExeName),
            'D:\OpenAI\oleg_4_2\dist\Олег\Олег.exe',
            'D:\OpenAI\oleg_build\dist\Олег\Олег.exe'
        )
        $installedExe = $candidatePaths | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    }
    if (-not $installedExe) {
        $installedExe = Join-Path $AppInstallRoot $AppExeName
        Write-Warning "Ярлык будет создан для целевого пути $installedExe. Он заработает после публикации и установки первого Windows Release."
    }
    New-OlegDesktopShortcut -TargetPath $installedExe

    Push-Location $SourceRoot
    try {
        $head = (& git rev-parse HEAD).Trim()
        $branch = (& git branch --show-current).Trim()
        $trackedCount = @(& git ls-files).Count
    } finally { Pop-Location }
    Write-Host ''
    Write-Host 'OLEG UPDATE FINISHED' -ForegroundColor Green
    Write-Host "Исходники: $SourceRoot"
    Write-Host "Ветка: $branch"
    Write-Host "Commit: $head"
    Write-Host "Tracked files: $trackedCount"
    Write-Host "Приложение: $installedExe"
    Write-Host 'Постоянные пользовательские данные в %LOCALAPPDATA%\OlegAssistant не изменяются.'
} catch {
    Write-Host "[OLEG ERROR] $($_.Exception.Message)" -ForegroundColor Red
    Write-Host 'Автоматическое удаление пользовательских данных и локальные резервные копии не выполнялись.' -ForegroundColor Yellow
    exit 1
}
