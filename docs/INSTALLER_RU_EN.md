# Установка исходного кода Олега / Oleg source installation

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

По умолчанию исходники размещаются в D:\OpenAI\Oleg-GitHub.
Параметры можно изменить при прямом запуске скрипта: -InstallRoot и -Ref.

## RU — Политика обновления и данных

- GitHub — источник исходного кода; рабочая копия получает выбранную ветку.
- Повторный запуск выполняет только fast-forward обновление.
- При локальных изменениях, неотслеживаемых файлах, локальных коммитах или другом Git remote установщик останавливается.
- Локальные резервные копии не создаются.
- Файлы, отсутствующие в GitHub, не удаляются; git reset --hard и git clean не используются.
- Каталог с посторонними файлами не очищается и не переиспользуется.
- Git submodules инициализируются отдельно.
- Зависимости Python/Node, Ollama и модели на этом этапе автоматически не устанавливаются.

Для приватного репозитория нужна авторизация GitHub CLI. Не вставляй PAT, пароль или токен в командную строку и не сохраняй их в скрипте.

## EN — First run

Requirements: Windows PowerShell 5.1 or PowerShell 7, Git for Windows, and GitHub CLI (gh).
Authenticate once with gh auth login, then paste the one-line bootstrap command above into Windows Terminal. It retrieves the installer from GitHub and runs it. The default source workspace is D:\OpenAI\Oleg-GitHub.

## EN — Update and data policy

- GitHub is the source of truth; the working copy checks out the selected branch.
- Re-runs use fast-forward-only updates.
- The installer stops if it detects local modifications, untracked files, local-only commits, or a different Git remote.
- No local backup copies are created.
- It never deletes files missing from GitHub and never runs git reset --hard or git clean.
- A non-empty unrelated directory is never cleaned or reused.
- Git submodules are initialized separately.
- Python/Node dependencies, Ollama, and model weights are not installed automatically in this source-checkout phase.

GitHub CLI authentication is required for this private repository. Never paste a PAT/password/token into the command or store credentials in the script.
