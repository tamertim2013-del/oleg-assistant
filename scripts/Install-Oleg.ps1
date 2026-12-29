[CmdletBinding()]
param(
    [string]$InstallRoot = 'D:\OpenAI\Oleg-GitHub',
    [string]$Ref = 'feat/windows-terminal-bootstrap-installer'
)
$ErrorActionPreference = 'Stop'
$Repo = 'tamertim2013-del/oleg-assistant'
$ExpectedRemote = 'https://github.com/tamertim2013-del/oleg-assistant.git'
function Write-Step([string]$Message) { Write-Host "[OLEG] $Message" -ForegroundColor Cyan }
function Stop-Install([string]$Message) { throw $Message }
try {
    Write-Step 'Проверка инструментов / Checking prerequisites'
    if (-not (Get-Command gh -ErrorAction SilentlyContinue)) { Stop-Install 'GitHub CLI (gh) не найден. Установи: https://cli.github.com/' }
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Stop-Install 'Git не найден. Установи: https://git-scm.com/download/win' }
    & gh auth status
    if ($LASTEXITCODE -ne 0) { Stop-Install 'Нет авторизации GitHub CLI. Выполни gh auth login.' }
    $parent = Split-Path -Parent $InstallRoot
    if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
    if (-not (Test-Path -LiteralPath $InstallRoot)) {
        Write-Step "Клонирование $Repo в $InstallRoot"
        & gh repo clone $Repo $InstallRoot
        if ($LASTEXITCODE -ne 0) { Stop-Install 'Не удалось клонировать репозиторий.' }
    } else {
        if (-not (Test-Path -LiteralPath (Join-Path $InstallRoot '.git'))) {
            $items = @(Get-ChildItem -LiteralPath $InstallRoot -Force -ErrorAction SilentlyContinue)
            if ($items.Count -gt 0) { Stop-Install "Каталог существует и не является Git-репозиторием: $InstallRoot. Ничего не изменено." }
            Remove-Item -LiteralPath $InstallRoot -Force
            & gh repo clone $Repo $InstallRoot
            if ($LASTEXITCODE -ne 0) { Stop-Install 'Не удалось клонировать репозиторий.' }
        }
    }
    Push-Location $InstallRoot
    try {
        $remote = (& git remote get-url origin 2>$null)
        if ($LASTEXITCODE -ne 0) { Stop-Install 'В каталоге нет Git remote origin.' }
        $normalizedRemote = ($remote -replace '^git@github\.com:', 'https://github.com/' -replace '\.git$', '').TrimEnd('/')
        $normalizedExpected = ($ExpectedRemote -replace '\.git$', '').TrimEnd('/')
        if ($normalizedRemote -ne $normalizedExpected) { Stop-Install "Каталог принадлежит другому репозиторию ($remote). Ничего не изменено." }
        $dirty = @(& git status --porcelain)
        if ($dirty.Count -gt 0) { Stop-Install 'Есть локальные изменения или неотслеживаемые файлы. Обновление остановлено; ничего не удалено и не перезаписано.' }
        Write-Step "Получение ветки $Ref"
        & git fetch --prune origin
        if ($LASTEXITCODE -ne 0) { Stop-Install 'Не удалось получить изменения с GitHub.' }
        & git show-ref --verify --quiet "refs/heads/$Ref"
        $localBranchExists = ($LASTEXITCODE -eq 0)
        if ($localBranchExists) {
            $current = (& git branch --show-current).Trim()
            if ($current -ne $Ref) { Stop-Install "Текущая локальная ветка '$current' отличается от целевой '$Ref'. Автопереключение запрещено." }
            $aheadBehind = ((& git rev-list --left-right --count "HEAD...origin/$Ref").Trim() -split '\s+')
            if ([int]$aheadBehind[0] -gt 0) { Stop-Install 'Локальная ветка содержит коммиты, которых нет на GitHub. Автоматический сброс запрещён.' }
            & git merge --ff-only "origin/$Ref"
            if ($LASTEXITCODE -ne 0) { Stop-Install 'Fast-forward обновление не удалось.' }
        } else {
            & git checkout -b $Ref "origin/$Ref"
            if ($LASTEXITCODE -ne 0) { Stop-Install "Не удалось переключиться на ветку $Ref." }
        }
        Write-Step 'Инициализация Git submodules'
        & git submodule update --init --recursive
        if ($LASTEXITCODE -ne 0) { Write-Warning 'Не все submodules удалось загрузить; проверь доступность внешних репозиториев.' }
        $head = (& git rev-parse HEAD).Trim()
        $branch = (& git branch --show-current).Trim()
        $trackedCount = @(& git ls-files).Count
        Write-Host ''
        Write-Host 'OLEG SOURCE WORKSPACE READY' -ForegroundColor Green
        Write-Host "Путь: $InstallRoot"
        Write-Host "Ветка: $branch"
        Write-Host "Commit: $head"
        Write-Host "Tracked files: $trackedCount"
        Write-Host 'Исходники получены. Зависимости и модели автоматически не устанавливались.'
    } finally { Pop-Location }
} catch {
    Write-Host "[OLEG ERROR] $($_.Exception.Message)" -ForegroundColor Red
    Write-Host 'Локальные резервные копии не создавались; пользовательские файлы автоматически не удалялись.' -ForegroundColor Yellow
    exit 1
}
