# Video Agent Process Worker — Architecture Decision / Архитектурное решение

**Status / Статус:** first process-worker implementation committed; Windows packaged acceptance is pending.
**Parent / Родительская линия:** `feat/core-worker-gateway-video-agent` (PR #47)
**Implementation branch / Ветка реализации:** `feat/video-agent-process-worker`

## RU — Решение

### 1. Транспорт

Использовать существующий `app.core.mcp_stdio.McpStdioClient` как транспорт отдельного процесса: JSON-RPC over stdio, handshake, correlation по request ID, bounded message size и управляемое завершение.

Не использовать `ManagedProcess` как RPC-транспорт: он намеренно направляет stdin/stdout/stderr в DEVNULL и не предоставляет двусторонний канал. Не создавать второй собственный JSONL-протокол.

### 2. Граница процессов

Core остаётся доверенным владельцем:
- SecurityManager и решений allow / approval_required / denied;
- WorkerGateway и allowlist capability;
- EngineManager lifecycle;
- пользовательского approval перед опасным render;
- общей БД, секретов, задач и аудита.

Video Worker получает только минимальный набор путей к своему workspace/data и один узкий MCP tool `video.invoke` (capability + JSON arguments + request/correlation IDs). Не передавать в дочерний процесс объект SecurityManager, соединение с БД, токены интеграций или произвольный доступ к ToolRegistry.

Родительский WorkerGateway обязан проверить authorization, регистрацию worker, capability manifest и JSON payload limits **до** отправки IPC. Дочерний процесс повторно проверяет точный allowlist capability и форму аргументов. Worker не принимает собственные решения о правах пользователя.

### 3. Упаковка Windows

Для Worker создан отдельный `video_agent_worker.spec` и entrypoint. `oleg.spec` включает подготовленную папку Worker в desktop bundle. Windows CI сначала собирает Worker, проверяет его MCP handshake, затем упаковывает его вместе с Олегом. Поставляемый executable:

`tools/video-agent-worker/video-agent-worker.exe`

Отдельный PyInstaller build target использует тот же Python 3.12 и контролируемый набор модулей. Worker должен находить Node/FFmpeg/Canvas относительно install root, а не текущей рабочей директории. Не запускать второй экземпляр GUI приложения в режиме worker и не полагаться на наличие системного Python у пользователя.

### 4. MCP contract

Минимальный протокол:
- `initialize` / `notifications/initialized` — handshake;
- `tools/list` — только объявленный `video.invoke`;
- `tools/call(video.invoke)` — один capability-вызов;
- `ping` — liveness;
- `shutdown` / `exit` — штатное завершение.

Stdout зарезервирован только для JSON-RPC. Диагностика — stderr. Все сообщения ограничены по размеру. Неправильный JSON, неожиданный tool name, неизвестная capability, некорректная структура ответа или падение процесса должны переводить вызов в контролируемую ошибку, а не возвращать частичный успех.

### 5. Долгие задачи, отмена и восстановление

Длительный render теперь отправляется как persistent job: submit → job ID → progress/status → result. Core получает job_id быстро, а Video Worker выполняет рендер в background thread. Прогресс хранится в JSON job record и отражает крупные этапы пайплайна (озвучка, timeline, draft frames, QA, final render, mux, poster/probe); это stage-level progress, не точный процент каждого кадра. Статус доступен через polling. Одновременно разрешён один render job на общий renderer/workspace; второй submit отклоняется как busy, чтобы избежать гонок файлов и FFmpeg.

Отмена должна иметь два уровня:
1. cooperative cancel для job, если renderer поддерживает безопасную отмену;
2. terminate/kill дочернего процесса как аварийный fallback с пометкой job как interrupted/failed, а не completed.

EngineManager владеет lifecycle, а managed Worker запускает периодический MCP ping heartbeat (настраиваемый интервал, по умолчанию 15 секунд). При потере процесса heartbeat закрывает stale client/Job Object и пытается поднять Worker заново; ошибка восстановления остаётся видимой в health state. Heartbeat не прерывает активный IPC-вызов: lifecycle и вызовы сериализованы общей блокировкой. Незавершённый render после crash помечается interrupted и не объявляется успешным; resume с checkpoint пока не поддерживается.

### 6. Критерии приёмки

- [ ] Worker запускается отдельным процессом на Windows из packaged build без системного Python.
- [ ] Handshake, capability dispatch и JSON schema проверены unit + integration tests.
- [ ] Core блокирует неавторизованный render до IPC.
- [ ] Worker не видит Core DB, credentials или произвольные инструменты.
- [ ] Timeout, crash, malformed stdout и forced termination возвращают контролируемую ошибку.
- [ ] EngineManager корректно start/health/stop/restart; shutdown не закрывает общие ресурсы при незавершённом Worker.
- [ ] Managed heartbeat обнаруживает crash, восстанавливает процесс и корректно останавливается вместе с Worker.
- [ ] Длительный render работает через job ID, progress, result и cancel.
- [ ] Windows CI собирает worker executable; Windows E2E создаёт проект, рендерит MP4, проверяет артефакт и завершает процесс.
- [ ] Все новые документы и пользовательские интерфейсы синхронизированы RU/EN.

## EN — Decision

Use the existing `McpStdioClient` as the sole process transport (JSON-RPC over stdio). Do not use `ManagedProcess` for RPC because it redirects all standard streams to DEVNULL; do not introduce a competing custom JSONL protocol.

Core remains the only trusted security and orchestration boundary: SecurityManager, WorkerGateway, EngineManager, approvals, shared database, credentials, task state and audit. The child receives only its workspace/data paths and a narrow `video.invoke` MCP tool. The parent validates authorization, worker registration, capability allowlist and payload limits before IPC; the child independently validates capability and argument shape.

The current PyInstaller `oleg.spec` builds only the GUI application. Ship a dedicated `video-agent-worker.exe` using a separate spec/build target; do not spawn another GUI instance or rely on system Python. Resolve Node/FFmpeg/Canvas relative to the installation root.

The MCP surface is intentionally small: initialize, tools/list, video.invoke, ping, shutdown and exit. The declared Video Agent capability set includes the scenario workflow, `video.animation.generate` and `video.project.read`; Core exposes `generate_explainer_video_animation_code` and `read_explainer_video_project_file` under sensitive, audited policies. Project reads are limited to a fixed allowlist of UTF-8 project files with a 250 KiB cap and no symlink/path traversal. Stdout is JSON-RPC only; diagnostics go to stderr. Long renders now use a persistent job API (submit/job ID/stage-level progress/status/result), so Core returns quickly while the child renders in a background thread. Cancellation uses a shared event checked at subprocess boundaries; on Windows the MCP worker is assigned to a kill-on-close Job Object so Node/FFmpeg descendants are reaped with it; taskkill /T /F is the renderer's cooperative-cancel fallback. Job records are persisted; queued/running jobs found after worker restart are marked interrupted, never successful. Only one render is admitted at a time for the shared renderer/workspace. Resume from a checkpoint is not yet supported.

Acceptance gates are listed above. Implemented in the current feature branch: a restricted MCP stdio worker server, a Core-side EngineManager adapter, source-mode child-process launch, capability allowlist, request/correlation propagation, per-call timeout bounds, health probe, periodic managed heartbeat with crash recovery, transient process cleanup, persistent render jobs, stage-level progress, cooperative cancellation, interrupted-job recovery marking, dedicated PyInstaller spec, and Windows CI packaging/handshake steps. Not yet implemented or accepted: checkpoint-based render resume, restricted-token security sandboxing (the Windows Job Object is used only for process-tree cleanup, not privilege reduction), and full packaged MP4 E2E. The worker is a separate process under the same Windows user token; it is not a security sandbox. Tests have been added but remain unverified until CI runners execute them.
