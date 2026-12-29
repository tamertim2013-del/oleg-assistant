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
- FullBuild and Update run pytest unless -SkipTests is explicitly supplied; Build skips pytest but still provisions and smoke-tests the Video Agent runtime.
- FullBuild/Build/Update initialize the pinned explainer-video submodule, apply the encoder patch idempotently, verify Node.js 26.15.1, LGPL FFmpeg and Canvas, provision the isolated Video Agent voice runtime, and run a short silent MP4 smoke render generated from a validated two-scene storyboard through the Video Agent Worker.
- The same default path downloads DeskDive v0.5.2 only after verifying its pinned archive SHA-256, stages it with a retained rollback copy, and runs an actual MCP initialize/tools-list smoke check before Core packaging.
- After packaging, the orchestrator verifies critical bundled runtime asset paths and hashes, launches the packaged Video Agent Worker, performs scenario save/select/validate and animation code generation, reads back the generated film.mjs, renders a silent MP4 and requires frame QA to pass; it then performs the additional Worker health check and DeskDive MCP handshake.
- Existing runtime directories are retained as timestamped rollback backups when replacement is necessary.
- Timestamped build output and SHA-256 manifest under %LOCALAPPDATA%\OlegAssistant\builds; the manifest covers standalone EXEs, the Worker embedded in Core and critical packaged runtime assets.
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

# Build without pytest (runtime setup and smoke test still run) / Сборка без pytest (подготовка runtime и smoke-тест выполняются)
.\Build-Oleg.ps1 -Action Build

# Fetch and fast-forward the current clean branch, then test and build / Обновить текущую чистую ветку, проверить и собрать
.\Build-Oleg.ps1 -Action Update

# Prepare the isolated build environment only / Только подготовить окружение
.\Build-Oleg.ps1 -Action Prepare

# Verify the latest build manifest, executables and runtime asset hashes / Проверить манифест, EXE и runtime SHA-256
.\Build-Oleg.ps1 -Action Verify
~~~

If script execution policy blocks a local script, use a process-scoped bypass only for this invocation:

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Build-Oleg.ps1 -Action FullBuild
~~~

The policy is not changed permanently.

## Update safety / Безопасность обновления

Update does not switch branches. It requires a configured upstream and a clean worktree, with one narrow exception: the exact two-file encoder patch applied by this orchestrator inside the pinned explainer-video submodule. That patch is validated before it is allowed; any other local change stops the update. The script creates a local backup branch, fetches remote changes and uses git pull --ff-only. If the pinned submodule revision changed, the script reverses only its own known patch, synchronizes the recorded submodule revision, then reapplies the patch. It never rebases, force-resets or overwrites unrelated local work.

Update не переключает ветки. Требует настроенную upstream-ветку и чистое рабочее дерево; единственное исключение — ровно два изменённых файла закреплённого explainer-video submodule, созданные собственным encoder-патчем оркестратора. Скрипт проверяет, что это именно его патч; любые другие локальные изменения блокируют обновление. Создаётся локальная резервная ветка, выполняется fetch и только git pull --ff-only. Если закреплённая версия submodule изменилась, скрипт откатывает только свой патч, синхронизирует submodule с версией из репозитория и применяет патч заново. Rebase, force-reset и перезапись посторонних изменений запрещены.

Build output is written to a new timestamped directory. The current installed application, %LOCALAPPDATA%\OlegAssistant user data, databases, models and credentials are not replaced. The script does not yet activate/install a new release; installation and rollback activation require a separately verified release installer and Windows acceptance.

Сборка записывается в новую папку с временной меткой. Текущая установленная программа, пользовательские данные, базы, модели и учётные данные не заменяются. Скрипт пока не активирует и не устанавливает новую версию: для этого необходимы проверенный установщик и приёмка на Windows.

## Video Agent runtime / Runtime Video Agent

The default build path initializes the pinned explainer-video submodule, applies the checked-in FFmpeg encoder compatibility patch only when needed, provisions Node.js 26.15.1, the pinned LGPL FFmpeg build and Canvas, installs the isolated Python voice runtime from requirements-video.txt, then runs scripts/smoke_video_runtime.py before packaging. Existing runtime directories are moved to timestamped backup folders before replacement; they are not silently deleted. If all pinned assets pass version and smoke checks, downloads and replacement are skipped.

Путь сборки по умолчанию инициализирует закреплённый submodule explainer-video, идемпотентно применяет патч совместимости FFmpeg, подготавливает Node.js 26.15.1, закреплённую LGPL-сборку FFmpeg и Canvas, устанавливает отдельное Python-окружение озвучки из requirements-video.txt и запускает scripts/smoke_video_runtime.py до упаковки. При замене старые runtime-папки сохраняются в резервных каталогах с временной меткой, а не удаляются. Если все компоненты уже проходят проверки версий и smoke-тест, повторные скачивание и замена пропускаются.

For an advanced build that intentionally omits runtime setup, pass -SkipVideoRuntimeProvisioning. The build manifest records this as skipped-by-user; such a candidate must not be treated as a complete Video Agent package.

Для специальной сборки без подготовки runtime можно явно передать -SkipVideoRuntimeProvisioning. Манифест отметит этот этап как skipped-by-user; такой кандидат нельзя считать полноценным пакетом Video Agent.

## Current limitations / Текущие ограничения

- Windows execution has not yet been performed for this new script.
- PyInstaller builds, GUI startup, packaged worker startup, render approval and real video rendering must be accepted on the target Windows PC.
- The script produces a build candidate; it does not claim a verified release or perform an in-place application upgrade.
- The DeskDive executable is packaged and MCP-smoke-tested, but full desktop observe/act scenarios, GUI readiness, installer/atomic activation and rollback remain separate release gates.
- Installer version metadata in the existing Inno Setup file must be aligned with the release version before installer packaging is enabled.

Новый скрипт пока не запускался в Windows. Необходимо проверить PyInstaller-сборки, запуск GUI и Worker, подтверждение рендера и реальный видеорендер на целевом ПК. Скрипт создаёт кандидат сборки, но не объявляет релиз проверенным и не обновляет приложение на месте. Перед включением установщика нужно согласовать версию в существующем Inno Setup-файле.

## Extension rule / Правило расширения

Every new Windows-packaged module must add a validated entry to build-modules.json with a unique ID, display name, packaging kind, spec path and expected executable path. The registry currently supports PyInstaller spec modules; additional packaging kinds require an explicit orchestrator handler and tests. Also declare dependencies, runtime provisioning, verification and rollback constraints in the bilingual roadmap. Keep one user-facing command.

Каждый новый упаковываемый Windows-модуль получает запись в build-modules.json: уникальный ID, имя, тип сборки, путь к spec и ожидаемый EXE. Сейчас реестр поддерживает PyInstaller spec; новые типы сборки подключаются только после добавления отдельного обработчика и тестов. Каждый модуль также должен описывать зависимости, подготовку runtime, проверки и откат. Пользовательская точка входа остаётся одна.
