# Core Worker Contract v1 / Контракт Worker ядра v1

**Status / Статус:** implemented as an in-process gateway slice; not yet an out-of-process microservice transport.
**Branch / Ветка:** `feat/core-worker-gateway-video-agent`  
**Core baseline / Базовый снимок ядра:** `dev/4.3.0-dev29-core-baseline` (snapshot of PR #24 head; PR #24 itself remains unchanged)

## RU — Назначение

Олег сохраняет одно доверенное ядро. Worker — изолируемый исполнитель конкретных возможностей, а не второй агент с собственной политикой доступа.

### Контракт вызова

- `WorkerCall`: имя Worker, capability, JSON-аргументы, request ID и correlation ID.
- `WorkerResponse`: request ID, Worker, capability, JSON-результат и версия API.
- `WorkerGateway`: проверяет уже выданное Core-разрешение, регистрацию Worker, наличие capability в manifest и ограничения размера JSON payload.
- `EngineManager`: остаётся единственным владельцем регистрации, запуска, health и остановки Engine/Worker.
- `SecurityManager`: остаётся единственным источником решения allow / approval_required / denied. Gateway не создаёт и не подменяет подтверждения.

### Первый Worker — Video Agent

Существующие инструменты Video Agent теперь направляются через Worker Gateway:
- `video.runtime_preflight`
- `video.guide`
- `video.project.create`
- `video.project.write`
- `video.project.inspect`
- `video.project.list`
- `video.render`

Рендер по-прежнему запускается только после успешного решения SecurityManager и успешного старта `video-agent` через EngineManager. Gateway не обходит одноразовое подтверждение для опасного рендера.

### Ограничения текущего этапа

- Первый транспорт — вызов Python-адаптера в том же процессе. Это **контракт и граница диспетчеризации**, но ещё не отдельный OS-процесс.
- Лимиты payload: 1 MiB на запрос и 1 MiB на ответ по умолчанию.
- Worker обязан возвращать JSON-объект; произвольные Python-объекты запрещены.
- Таймауты, отмена долгих задач, heartbeat, process isolation, crash restart и streaming progress должны быть добавлены в следующем транспортном слое. Текущий gateway не обещает принудительную отмену Python-вызова.
- Общая БД и секреты остаются под управлением Core. Worker не получает прямых прав на произвольные инструменты.

## EN — Purpose

Oleg retains one trusted Core. A Worker executes a narrow declared capability; it is not a second agent or an independent security authority.

### Invocation contract

- `WorkerCall`: worker name, capability, JSON arguments, request ID and correlation ID.
- `WorkerResponse`: request ID, worker, capability, JSON result and API version.
- `WorkerGateway`: checks the Core authorization decision, worker registration, manifest capability and JSON payload size.
- `EngineManager`: remains the single owner of engine/worker registration, startup, health and shutdown.
- `SecurityManager`: remains the only source of allow / approval_required / denied decisions. The gateway cannot mint or bypass approvals.

### First Worker — Video Agent

All existing Video Agent tools are routed through the gateway: runtime preflight, guide, project create/write/inspect/list and render. Rendering still requires an allowed SecurityManager decision and a successful EngineManager lifecycle start. The gateway does not bypass one-time approval for dangerous rendering.

### Current limitations

- The first transport invokes a Python adapter in the same process. This establishes the contract and dispatch boundary, but is not yet an OS-process microservice.
- Default payload limits: 1 MiB request and 1 MiB response.
- Workers must return JSON objects; arbitrary Python objects are rejected.
- Timeouts, long-running cancellation, heartbeat, process isolation, crash restart and streaming progress belong to the next transport layer. The current gateway does not claim to forcibly cancel a Python call.
- Core retains ownership of shared persistence and secrets; workers receive no unrestricted tool access.
