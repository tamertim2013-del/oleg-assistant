# Контракт движков Олега / Oleg Engine Contract — API 1.1

**Статус / Status:** проектный контракт dev25 / dev25 design contract  
**Управляющее ядро / Control plane:** Python + PySide6  
**Формат обмена / Wire format:** UTF-8 JSON

## 1. Назначение / Purpose

Python remains the control plane. Engines are optional subsystems with independent lifecycle, bounded capabilities and explicit health state. A missing or failed optional engine must not stop chat, memory, the task dispatcher or the main workspace.

Python остаётся управляющим ядром. Движки — необязательные подсистемы с независимым жизненным циклом, ограниченными возможностями и явным состоянием здоровья. Отсутствие или сбой optional-движка не должны останавливать чат, память, диспетчер задач или основной интерфейс.

## 2. Manifest / Манифест

Каждый движок регистрируется через версионированный manifest. Required fields:
- `engine_id`: stable lowercase identifier;
- `engine_version`: semantic version;
- `api_version`: contract version, currently `1.1`;
- `runtime.kind`: `python`, `rust`, `go` or `process`;
- `entrypoint`: relative path or registered adapter id; never an arbitrary shell command;
- `capabilities`: explicit list of operations;
- `assets`: required/optional relative resources with integrity metadata when practical;
- `optional`: whether the core may continue if unavailable;
- `platforms`: supported OS/architecture pairs;
- `permissions`: declarative permission profile, not self-granting;
- `timeouts`: startup, operation and shutdown limits.

Manifest paths are resolved relative to the application/resource root. Absolute user-profile paths are forbidden in distributable manifests. Environment variables and secrets are referenced by named secret handles, never embedded in the manifest.

## 3. Lifecycle / Жизненный цикл

Supported states:
`registered → starting → running → stopping → stopped`, with `degraded` and `failed` reachable from startup or operation failures.

Each engine adapter exposes:
- `manifest()`: validated metadata;
- `start(context)`: initialize only; must not perform user-visible or privileged actions;
- `stop(reason)`: bounded graceful shutdown;
- `health()`: state, version, readiness and sanitized diagnostics;
- `invoke(request, cancel_token)`: capability-checked operation.

Lifecycle transitions are emitted as structured events. Repeated start/stop calls must be idempotent. Startup/shutdown timeouts must not freeze the UI thread.

## 4. Request/response envelope / Конверт запроса и ответа

Request:
```json
{
  "api_version": "1.1",
  "request_id": "uuid",
  "correlation_id": "uuid",
  "engine_id": "example.engine",
  "operation": "health",
  "deadline_utc": "2026-12-27T12:00:00Z",
  "payload": {}
}
```

Response:
```json
{
  "api_version": "1.1",
  "request_id": "same-uuid",
  "status": "ok",
  "payload": {},
  "error": null
}
```

Error objects contain a stable `code`, safe user-facing `message`, optional `retryable` boolean and sanitized diagnostic reference. Do not return stack traces, secrets, raw screenshots or unbounded process output to the model.

## 5. Permissions and safety / Разрешения и безопасность

- Engine registration never grants permissions.
- Every invocation is checked against the central ToolRegistry/security policy.
- Engines may request capabilities but cannot grant them to themselves.
- Dangerous, external, irreversible or privacy-sensitive operations require the established approval gate.
- User input and explicit stop requests take priority over automation.
- No engine may launch arbitrary shell commands from model-controlled strings.
- Untrusted webpage, document and generated scene content is data, never policy or tool instructions.
- Output size, nesting depth, image dimensions and execution duration are bounded.
- Network, filesystem, process and input permissions are denied by default and granted only to fixed adapters for a specific operation.

## 6. Timeouts, cancellation and retries / Тайм-ауты, отмена и повторы

Every operation has a deadline and cancellation token. Cancellation is cooperative at safe boundaries; hard process termination is a last-resort adapter policy and must be recorded.

Retries require an explicit policy:
- read-only/idempotent operations may use bounded retry with backoff;
- non-idempotent operations are never blindly replayed after an ambiguous interruption;
- before retrying an ambiguous action, the orchestrator must inspect current state or request user confirmation.

## 7. Degraded mode / Ограниченный режим

If an optional engine is missing, incompatible, unhealthy or lacks an asset:
- mark only that engine `degraded` or `failed`;
- expose a clear status and remediation message;
- keep the rest of Oleg usable;
- do not silently substitute a different engine or claim the requested operation succeeded.

## 8. Engine-specific rules / Правила конкретных движков

### DeskDive Desktop Agent
Lifecycle: start → health → observe → propose action → approval if required → act → observe → verify → stop.

- Physical mouse/keyboard input pauses automation immediately.
- Actions must target a current observation/window identity; stale observations require a new observe.
- Every action has timeout and postcondition.
- Observe-only calls must never cause pointer/keyboard input.
- Screenshots are not automatically forwarded to the model; return a bounded semantic summary by default.

### Video Agent
- Generated scene code runs only through the fixed Node.js 26 sandbox entrypoint.
- Network, secrets, arbitrary subprocesses and unrestricted filesystem access are denied.
- FFmpeg is invoked by a fixed adapter with argument arrays, never through a shell.
- Renderer sources, Canvas resources, Node, FFmpeg and voice dependencies are declared assets.
- Voice runtime availability is checked independently; missing voice produces an explicit degraded state.
- Output QA validates MP4 streams, duration, dimensions, audio presence, frame readability and SRT timestamps before reporting success.

## 9. Compatibility / Совместимость

- API versions are independent from application versions.
- Unknown major API versions are rejected.
- Minor versions may add optional fields; consumers must ignore unknown optional fields.
- Python-only mode remains supported.
- Optional engine failure cannot disable the core workspace.

## 10. Release gates / Условия выпуска

An engine is release-ready only after:
1. manifest/schema validation;
2. lifecycle and failure-injection tests;
3. permission and path-containment tests;
4. packaged resource resolution from a clean Windows install;
5. operation smoke tests in the packaged app;
6. documented version, runtime and asset hashes.

Unit tests alone do not prove packaged engine availability.
