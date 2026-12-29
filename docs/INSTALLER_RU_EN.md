# Установка и обновление Олега / Oleg install and update

## RU — Первый запуск

Требуются Windows PowerShell 5.1 или PowerShell 7, Git for Windows и GitHub CLI (gh).
Репозиторий приватный, поэтому сначала один раз выполни:

~~~powershell
gh auth login
~~~

Затем вставь в Windows Terminal одну команду:

~~~powershell
$ErrorActionPreference='Stop'; gh auth status; $p=Join-Path $env:TEMP 'Install-Oleg.ps1'; $b=gh api 'repos/tamertim2013-del/oleg-assistant/contents/scripts/Install-Oleg.ps1?ref=feat/windows-terminal-bootstrap-installer' --jq .content; [IO.File]::WriteAllBytes($p,[Convert]::FromBase64String(($b -join '').Trim())); powershell.exe -NoProfile -ExecutionPolicy Bypass -File $p
~~~

По умолчанию:
- исходники: D:\OpenAI\Oleg-GitHub;
- приложение: D:\OpenAI\Oleg;
- ярлык: Oleg.lnk на системном рабочем столе Windows (путь определяется через Windows Shell, включая перенаправление Desktop в OneDrive).

## RU — Обновление приложения и данные

- Скрипт получает исходники из указанной ветки GitHub.
- Затем проверяет последний опубликованный GitHub Release и ищет asset Oleg-Windows-x64.zip.
- До установки проверяет SHA-256 digest архива, опубликованный GitHub.
- В архиве должен находиться ровно один Олег.exe.
- Если Олег запущен из целевого каталога, скрипт останавливается и просит закрыть приложение; принудительно процесс не завершает.
- Файлы приложения копируются поверх каталога установки. Устаревшие файлы автоматически не удаляются.
- Постоянные пользовательские данные в %LOCALAPPDATA%\OlegAssistant не изменяются: база, настройки, модели и профиль браузера остаются вне каталога приложения.
- Ярлык Oleg.lnk создаётся на фактическом рабочем столе Windows и указывает на установленный Олег.exe.
- Локальные резервные копии не создаются. git reset --hard и git clean не используются.
- Если GitHub Release или asset отсутствует, обновление приложения пропускается; существующий exe используется для ярлыка, если найден. Если exe ещё не существует, ярлык создаётся для будущего целевого пути и заработает после первой установки Release.
- На момент подготовки этой версии в репозитории ещё нет опубликованных GitHub Releases. Поэтому автоматическое обновление приложения станет активным после публикации первого проверенного Windows Release с именем Oleg-Windows-x64.zip и SHA-256 digest.

Параметры:
~~~powershell
.\Install-Oleg.ps1 -SourceRoot 'D:\OpenAI\Oleg-GitHub' -SourceRef 'feat/windows-terminal-bootstrap-installer' -AppInstallRoot 'D:\OpenAI\Oleg'
~~~

Чтобы только получить исходники и создать/обновить ярлык, не запуская поиск Release:
~~~powershell
.\Install-Oleg.ps1 -SkipAppUpdate
~~~

## EN — First run

Requirements: Windows PowerShell 5.1 or PowerShell 7, Git for Windows, and GitHub CLI (gh). Authenticate once with gh auth login, then paste the one-line bootstrap command above into Windows Terminal.

Defaults:
- source checkout: D:\OpenAI\Oleg-GitHub;
- application install: D:\OpenAI\Oleg;
- shortcut: Oleg.lnk on the actual Windows Desktop, resolved through Windows Shell (including OneDrive redirection).

## EN — Application updates and user data

- Retrieves source code from the selected GitHub branch.
- Checks the latest published GitHub Release for Oleg-Windows-x64.zip.
- Verifies the archive against the SHA-256 digest published by GitHub before deployment.
- Requires exactly one Олег.exe in the archive.
- If Oleg is running from the target install directory, the installer stops and asks the user to close it; it never force-kills the process.
- Copies application files over the install directory; it does not automatically delete stale files.
- Does not modify persistent user data under %LOCALAPPDATA%\OlegAssistant (database, settings, models, browser profile).
- Creates or refreshes Oleg.lnk on the actual Windows Desktop, pointing to the installed executable.
- Creates no local backups and never runs git reset --hard or git clean.
- If no Release or matching asset exists, app deployment is skipped. An existing executable is used for the shortcut when found; otherwise the shortcut points to the future install path and becomes usable after the first Release installation.
- At the time of this revision, the repository has no published GitHub Releases. App auto-update becomes active after the first verified Windows Release containing Oleg-Windows-x64.zip and a GitHub SHA-256 digest.

