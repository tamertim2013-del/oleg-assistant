# Oleg cumulative Windows build / Единая сборка Олега для Windows

## Purpose / Назначение

Build-Oleg.ps1 is the single cumulative entry point for preparing, building, updating and verifying Oleg on Windows. New modules are added to this orchestrator instead of creating independent user-facing installers.

Build-Oleg.ps1 — единая накопительная точка входа для подготовки, сборки, обновления и проверки Олега под Windows. Новые модули подключаются к этому оркестратору, а не получают отдельные пользовательские установщики.

## Current scope / Текущий охват

- Declarative module registry: build-modules.json (module ID, display name, PyInstaller spec, expected executable, enabled flag).
- Oleg Core: oleg.spec.
- Video Agent process worker: video_agent_worker.spec.
- New Windows-packaged modules are added to build-modules.json; the orchestrator validates and builds every enabled registry entry.
- Python 3.12 x64 and repository-declared build/voice/automation/dev extras.
- FullBuild and Update run pytest unless -SkipTests is explicitly supplied; Build is a faster packaging-only action.
- Timestamped build output and SHA-256 manifest under %LOCALAPPDATA%\OlegAssistant\builds.
- Build logs under %LOCALAPPDATA%\OlegAssistant\logs.
- Existing installation, user database, models and credentials are not replaced.

## Prerequisites / Требования

- Windows 10/11 x64 (Windows 11 is the target platform).
- Windows PowerShell 5.1 or PowerShell 7+.
- Git; an upstream-tracking branch is additionally required for -Action Update.
- Python 3.12 x64 and Python Launcher (py.exe).
- Network access to the configured Python package index.

## Usage / Запуск

Place Build-Oleg.ps1 in the repository root, next to pyproject.toml, oleg.spec and video_agent_worker.spec. Open Windows Terminal in that folder.

Помести файл Build-Oleg.ps1 в корень репозитория рядом с pyproject.toml, oleg.spec и video_agent_worker.spec. Открой Windows Terminal в этой папке.

~~~powershell
# Full build with tests / Полная сборка с тестами
.\Build-Oleg.ps1 -Action FullBuild

# Packaging only, without pytest / Только сборка без pytest
.\Build-Oleg.ps1 -Action Build

# Fetch and fast-forward the current clean branch, then test and build / Обновить текущую чистую ветку, проверить и собрать
.\Build-Oleg.ps1 -Action Update

# Prepare the isolated build environment only / Только подготовить окружение
.\Build-Oleg.ps1 -Action Prepare

# Verify the latest build manifest and executable hashes / Проверить последнюю сборку и SHA-256
.\Build-Oleg.ps1 -Action Verify
~~~

If script execution policy blocks a local script, use a process-scoped bypass only for this invocation:

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Build-Oleg.ps1 -Action FullBuild
~~~

The policy is not changed permanently.

## Update safety / Безопасность обновления

Update does not switch branches. It requires a clean worktree and a configured upstream, creates a local backup branch, fetches remote changes and uses git pull --ff-only. It stops rather than rebasing, force-resetting or overwriting local work.

Update не переключает ветки. Требует чистого рабочего дерева и настроенной upstream-ветки, создаёт локальную резервную ветку, получает изменения и выполняет только git pull --ff-only. При локальных изменениях останавливается; rebase, force-reset и перезапись пользовательской работы не выполняются.

Build output is written to a new timestamped directory. The current installed application, %LOCALAPPDATA%\OlegAssistant user data, databases, models and credentials are not replaced. The script does not yet activate/install a new release; installation and rollback activation require a separately verified release installer and Windows acceptance.

Сборка записывается в новую папку с временной меткой. Текущая установленная программа, пользовательские данные, базы, модели и учётные данные не заменяются. Скрипт пока не активирует и не устанавливает новую версию: для этого необходимы проверенный установщик и приёмка на Windows.

## Video Agent runtime note / Примечание о runtime Video Agent

The worker executable is built separately from the GUI. The Video Agent also relies on external Node.js 26, FFmpeg, Canvas and an isolated voice runtime. These assets are intentionally not downloaded or overwritten by the first orchestrator slice. Existing provisioning scripts and pinned requirements remain separate internal steps; the orchestrator will call them only after their version, licensing, checksum and rollback behavior are consolidated.

Исполняемый файл Worker собирается отдельно от графического приложения. Для Video Agent также требуются Node.js 26, FFmpeg, Canvas и изолированное голосовое окружение. На первом этапе эти ресурсы намеренно не скачиваются и не перезаписываются. Существующие provisioning-скрипты и закреплённые зависимости сохраняются как внутренние этапы; оркестратор подключит их после унификации версий, лицензий, контрольных сумм и отката.

## Current limitations / Текущие ограничения

- Windows execution has not yet been performed for this new script.
- PyInstaller builds, GUI startup, packaged worker startup, render approval and real video rendering must be accepted on the target Windows PC.
- The script produces a build candidate; it does not claim a verified release or perform an in-place application upgrade.
- Installer version metadata in the existing Inno Setup file must be aligned with the release version before installer packaging is enabled.

Новый скрипт пока не запускался в Windows. Необходимо проверить PyInstaller-сборки, запуск GUI и Worker, подтверждение рендера и реальный видеорендер на целевом ПК. Скрипт создаёт кандидат сборки, но не объявляет релиз проверенным и не обновляет приложение на месте. Перед включением установщика нужно согласовать версию в существующем Inno Setup-файле.

## Extension rule / Правило расширения

Every new Windows-packaged module must add a validated entry to build-modules.json with a unique ID, display name, packaging kind, spec path and expected executable path. The registry currently supports PyInstaller spec modules; additional packaging kinds require an explicit orchestrator handler and tests. Also declare dependencies, runtime provisioning, verification and rollback constraints in the bilingual roadmap. Keep one user-facing command.

Каждый новый упаковываемый Windows-модуль получает запись в build-modules.json: уникальный ID, имя, тип сборки, путь к spec и ожидаемый EXE. Сейчас реестр поддерживает PyInstaller spec; новые типы сборки подключаются только после добавления отдельного обработчика и тестов.

Каждый новый модуль должен описывать входные файлы сборки, зависимости, PyInstaller spec или hook, требования runtime, команду проверки и ограничения отката. После этого он подключается к оркестратору и двуязычной дорожной карте. Пользовательская точка входа остаётся одна.
