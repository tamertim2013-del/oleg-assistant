# OLEG Modular Core Architecture Audit / Архитектурный аудит модульного ядра Олега

**Date / Дата:** 2026-12-28  
**Audited source / Проверенная база:** `feat/android-companion-gateway` at `70d446b10b00a1729e8c82c902760834f63ae471` (PR #22, Draft)  
**Status / Статус:** Architecture decision plus first composition-root implementation slice in Draft PR #24. Runtime tests and Windows acceptance remain unverified.  
**Decision / Решение:** Adopt **Modular Core + Managed Workers**, not a distributed microservice fleet.

---

## 1. Executive decision / Краткое решение

**RU.** Олег должен быть модульным приложением с единым доверенным Core и отдельными Workers только там, где это оправдано изоляцией, ресурсами, независимым жизненным циклом или платформой. На первом этапе Core остаётся одним локальным процессом Windows и использует SQLite. Workers могут быть отдельными локальными процессами или удалёнными адаптерами; их транспорт выбирается по необходимости (stdio/MCP, локальный HTTP, системный IPC), а не ради моды.

Не превращать каждый skill, интеграцию или экран в микросервис. Не вводить Kubernetes, брокер сообщений и распределённую БД для локального desktop-продукта.

**EN.** Oleg should be a modular application with one trusted Core and separate Workers only when isolation, resource usage, independent lifecycle, or platform boundaries justify them. Initially, Core remains one local Windows process backed by SQLite. Workers may be local processes or remote adapters, using the narrowest suitable transport (stdio/MCP, local HTTP, or OS IPC).

Do not turn every skill, integration, or UI screen into a microservice. Do not introduce Kubernetes, a message broker, or a distributed database for a local desktop product.

## 2. Evidence from the current repository / Что подтверждено аудитом

The following are static observations from the audited branch, not runtime verification:

| Area | Observed state | Architectural implication |
|---|---|---|
| Composition root | `app/ui/main_window.py` is about 96 KB and directly constructs Database, EventBus, EngineManager, agents, voice, task engine, SecurityManager, ToolRegistry, MobileGateway and UI pages. | Startup composition and UI lifecycle are too tightly colocated; extract an application composition root. |
| Tool surface | `app/core/tool_registry.py` is about 76 KB and imports Windows automation, developer tools, Google Workspace, Figma, Photoshop, Video Agent and skill registry concerns. | Split registration/adapters by domain; preserve one execution-time authorization boundary. |
| Agent execution | AgentRuntime, AgentOrchestrator and AgentTaskDispatcher are separate modules; plans route through ToolRegistry. | Keep these as Core application services; define explicit ports around model, storage and tools. |
| Engine lifecycle | EngineManager + EngineManifest/EngineHealth/EngineState exist. MainWindow registers DeskDive and VideoAgent engines. | Reuse this lifecycle contract as the foundation for managed workers; do not invent a second lifecycle system. |
| Process/MCP | McpStdioClient and DeskDiveEngine provide a process-backed MCP adapter. ManagedProcess is also present as a small argv-only supervisor. | Standardize process ownership, readiness, health, timeouts, stop and restart behavior. |
| Eventing | `app/core/event_bus.py` is an in-process bus used by the desktop application. `app/core/oleg_core/event_bus.py` is a second event implementation in a separate package. | Choose one canonical event contract before expanding cross-module event usage. |
| Persistence | Database is a broad SQLite facade used by chat, tasks, reminders, memory, finance and mobile conversation paths. Mobile shares an in-process conversation lock. | Keep SQLite for MVP; define repository interfaces and transaction ownership before any storage split. |
| Parallel Core package | `app/core/oleg_core/` exports a second set of models, policy, audit, hooks, tool broker, model runtime, resource manager and developer-agent capabilities. MainWindow's active composition imports the legacy `app.core.*` services and does not import this package in its composition imports. | Treat it as a parallel foundation/prototype, not yet as the production Core. Reconcile or retire overlapping abstractions deliberately; do not wire both policy/tool buses blindly. |
| Skills | SkillRegistry reads declarative manifests and maps skill tools; video and desktop skills have runtime adapters. | A Skill is a capability package/manifest + adapter, not inherently a process. |
| Android | MobileGateway is hosted inside the desktop process and exposes a narrow HTTPS LAN API. Android is a client, not a second authority for desktop tools. | Keep Android as a client/gateway adapter; preserve desktop SecurityManager as the privileged-action authority. |
| Model & voice | OllamaClient is a direct local HTTP client; voice capture/STT is in the core package; speech output has a separate service boundary. | Model runtime and voice are strong candidates for isolated workers later, but need not be split before measured need. |
| Integrations | Google Sheets and Google Workspace are direct adapter modules with tool registration in the broad ToolRegistry. | Move provider-specific code behind Integration ports/adapters; keep OAuth credentials and approval policy in trusted Core. |

## 3. Target logical architecture / Целевая логическая архитектура

```text
Windows UI / Web UI / Android Companion / Voice UI
                    |
             Application API
                    |
+--------------------------------------------------+
|                 OLEG CORE                        |
|                                                  |
| Agent Runtime + Planner + Orchestrator           |
| Task Engine + Scheduler + Workflow state         |
| Security Manager + Approval + Audit              |
| Memory / RAG / Knowledge Graph                   |
| Skill & Tool Catalog + Capability Policy         |
| Canonical Event Bus + Health / Lifecycle         |
| Application Services + SQLite repositories       |
+-------------------------+------------------------+
                          |
                 Worker Gateway / Ports
                          |
      +-------------------+-------------------+
      |                   |                   |
 Model Worker       Desktop/Browser       Integration
 (Ollama, etc.)     Worker                Workers
      |             (MCP / OS APIs)       (Google etc.)
      |
 Voice Worker       Creative Workers      Optional
 (STT/TTS)           (Video, Figma,        Android API
                     Photoshop)
```

**Trust boundary:** Workers execute only the narrow capability they are assigned. They do not own user identity, global policy, approval state, or unrestricted database access. Core validates requests before dispatch and validates results before they enter memory or the agent context.

## 4. Responsibility boundaries / Границы ответственности

### Core owns / Ядро отвечает за
- User/session identity, conversation and task state.
- Planning, orchestration, checkpoints, cancellation and retry decisions.
- Capability catalog, default-deny policy, SecurityManager approval and audit.
- Memory/RAG/Knowledge Graph policy and provenance.
- Canonical event schema, correlation IDs and lifecycle/health state.
- SQLite transactions and migration coordination during MVP.
- Worker registration, capability assignment, health checks and shutdown order.

### Adapters and Workers own / Адаптеры и Workers отвечают за
- Provider-specific protocols, SDKs and local process details.
- Narrow input/output contracts; bounded timeouts and payload sizes.
- Their own process resources and temporary files.
- Worker-local health and diagnostic details.
- No independent approval bypass, no arbitrary tool execution endpoint, and no direct writes to Core-owned state.

### UI clients own / Клиенты интерфейса отвечают за
- Rendering, input collection and user-visible status.
- Sending typed commands to Application API.
- Showing approval prompts and worker health.
- No direct provider calls and no duplicated business rules.

## 5. Concrete mapping / Карта существующих компонентов

| Current component | Target role | Action |
|---|---|---|
| `main_window.py` | Windows UI + composition root | Keep UI behavior; progressively move construction/wiring to `app/bootstrap/` or `app/application/`. |
| `agent_runtime.py`, `agent_orchestrator.py`, `agent_dispatcher.py` | Core agent application services | Keep; introduce explicit interfaces for model, memory and tool execution. |
| `task_engine.py`, `task_spec.py` | Core task/workflow domain | Keep in Core; avoid moving task truth into workers. |
| `security.py`, `tool_registry.py` | Core policy and capability gateway | Keep SecurityManager as authority; split ToolRegistry by domain behind a single execution gateway. |
| `database.py`, `memory.py`, `knowledge_graph.py` | Core persistence and knowledge services | Keep SQLite; define repository boundaries gradually, not a DB-per-service. |
| `engine_manager.py`, `engine_contracts.py` | Worker lifecycle manager/contracts | Extend carefully with protocol versioning, readiness, restart policy and structured health. |
| `mcp_stdio.py`, `deskdive_engine.py` | Desktop Worker transport/adapter | Keep as a process boundary; make all calls pass through Core policy. |
| `ollama_client.py` | Model adapter | First isolate behind a ModelProvider interface; extract to process only if resource/crash isolation is needed. |
| `voice.py`, `speech_output.py` | Voice adapter / optional Voice Worker | Separate capture, recognition and playback contracts; preserve optional TTS and cancellation. |
| `google_sheets.py`, `google_workspace.py` | Integration adapters | Move registration into a Google integration module; Core owns OAuth consent state and approval policy. |
| `app/skills/*` + `skill_registry.py` | Skill packages + manifests | Keep skills declarative; each skill declares capabilities and adapter contract. |
| `video_agent/runtime.py` | Managed Creative Worker adapter | Keep independent lifecycle; move heavy renderer/runtime into a worker boundary only if needed. |
| `mobile_gateway.py` | Client-facing API adapter | Keep narrow; Core remains authority and gateway must not expose raw tool execution. |
| `app/core/oleg_core/*` | Candidate future Core primitives | Audit each overlap; select/reuse/retire one implementation at a time. No parallel policy/event/tool authority. |

## 6. Main risks and decisions / Главные риски и решения

1. **Two overlapping Core foundations.** The active application uses `app.core.*` services while `app.core.oleg_core` contains overlapping EventBus, ToolRegistry/ToolBroker, policy, models and model runtime. Establish an explicit disposition matrix before adopting any of it.
2. **Composition-root concentration.** MainWindow constructs most runtime services. Extract bootstrap wiring without changing behavior first; then UI becomes a client of application services.
3. **God ToolRegistry.** Its imports and constructor span many domains. Split tool definitions/registration into domain modules, but retain one central policy-enforced executor.
4. **Database coupling.** Many modules depend on Database directly. Add repository ports around stable aggregates; keep one SQLite file and migrations for MVP.
5. **Event semantics.** The current desktop EventBus is in-process and synchronous; it is not a durable distributed broker. Durable outbox/recovery remains a persistence concern. Do not treat in-memory publish as cross-process delivery.
6. **Worker lifecycle gaps.** Engine contracts exist, but the current manager registers only selected engines. Define readiness, protocol handshake, bounded restart/backoff, cancellation, graceful shutdown and failure isolation before expanding workers.
7. **Security boundary drift.** All worker calls must be authorized in Core at execution time. Workers must not self-grant capabilities or accept approval claims from an untrusted client.
8. **Mobile authority.** Android remains a client. No remote endpoint may bypass desktop approval for sensitive actions.

## 7. Migration plan / Этапы перехода

| Phase | Scope | Acceptance gate |
|---|---|---|
| 0. Baseline | This ADR, dependency map, current contracts and duplicate-foundation inventory. | Architecture decision reviewed; no runtime behavior changed. |
| 1. Composition root | Initial extraction implemented in Draft PR #24: `app/bootstrap/runtime.py` exposes a two-stage foundation/completion factory; MainWindow builds the foundation, initializes local voice services, then completes the agent graph. | Focused wiring, startup-order and partial-start rollback tests authored but not run; startup/shutdown behavior and Windows smoke test still require verification. |
| 2. Capability modules | Split ToolRegistry registration into finance, memory, desktop, browser, Google, creative and system modules. | One executor and SecurityManager remain authoritative; registry parity tests. |
| 3. Canonical contracts | Select one event model; define typed command/result, worker manifest, health and error contracts. | Contract tests; compatibility/version policy documented. |
| 4. Repository ports | Introduce repositories for conversations, tasks, finance, memory and audit while retaining SQLite. | Migration and transaction tests; no data loss; legacy DB compatibility. |
| 5. Worker gateway | Add a single Core-owned dispatcher for process/stdio/HTTP workers with timeout, cancellation, correlation, idempotency and health. | Worker contract tests, failure/restart tests, security tests. |
| 6. First extraction | Keep DeskDive as process worker; evaluate Video renderer or STT as next extraction based on crash/resource evidence. | End-to-end Windows acceptance and clean shutdown. |
| 7. Further extraction | Split only proven bottlenecks: model runtime, voice, browser, integrations, creative workloads. | Measured benefit justifies maintenance and IPC cost. |

**Do not combine phases 1–5 into one refactor.** Each phase should be a small reviewable PR, with no merge before required tests and user approval.

## 8. Worker contract (minimum) / Минимальный контракт Worker

Every worker adapter must expose:
- Manifest: `name`, `version`, `api_version`, declared capabilities, runtime and optionality.
- Lifecycle: `start`, `health`, `stop`; readiness must mean the worker can actually accept a request.
- Request envelope: `request_id`, `correlation_id`, `capability`, `deadline`, typed payload.
- Result envelope: same IDs, success/error code, bounded output and diagnostics reference.
- Controls: timeout, cancellation, idempotency for side effects, bounded retries only when safe.
- Security: Core-issued capability context; execution-time policy check; no worker-controlled approval.
- Observability: structured lifecycle events, duration, health and sanitized errors.

A worker must never receive the full SQLite connection or unrestricted Core object graph.

## 9. Explicit non-goals / Что не делаем сейчас

- No Kubernetes, service mesh, distributed tracing platform or message broker.
- No database-per-worker and no distributed database.
- No network exposure of local desktop tools.
- No automatic execution of arbitrary skill manifest entrypoints.
- No large-scale rewrite of MainWindow, ToolRegistry or database in one PR.
- No migration of Android into a privileged server-side agent.

## 10. Verification status / Статус проверки

- Static repository inspection: **performed for the listed files**.
- Composition-root extraction: **code authored in Draft PR #24**; this is not yet a verified runtime result.
- Focused tests: **authored in `tests/test_runtime_bootstrap.py`, not run**.
- GitHub Actions: **not considered passing**; the repository has a previously documented hosted-runner startup blocker.
- Windows runtime, Android build/device and live integrations: **not verified by this architecture audit**.
- This document is a proposal for review, not evidence that the architecture refactor is complete.

## 11. ToolRegistry modularization / Декомпозиция ToolRegistry\n\nThe static inventory found 72 unique tool schemas across 12 domains. The proposed extraction order, exact tool-name inventory, compatibility gates and central authorization invariants are documented in [TOOL_REGISTRY_MODULARIZATION_RU_EN.md](TOOL_REGISTRY_MODULARIZATION_RU_EN.md). The schema inventory is not a runtime refactor; no ToolRegistry code changed in this PR.\n\n## 12. Sources inspected / Проверенные файлы

- `app/ui/main_window.py`
- `app/bootstrap/runtime.py`, `tests/test_runtime_bootstrap.py` (PR #24 implementation slice; staged to preserve voice startup ordering)\n- `docs/TOOL_REGISTRY_MODULARIZATION_RU_EN.md` (72-schema static inventory and extraction plan)
- `app/core/agent_runtime.py`, `agent_orchestrator.py`, `agent_dispatcher.py`
- `app/core/tool_registry.py`, `security.py`, `skill_registry.py`
- `app/core/engine_manager.py`, `engine_contracts.py`, `managed_process.py`, `mcp_stdio.py`, `shutdown_coordinator.py`
- `app/core/event_bus.py`, `database.py`, `memory.py`, `knowledge_graph.py`
- `app/core/oleg_core/__init__.py`, `models.py`, `policy.py`, `tool_broker.py`, `audit_store.py`, `model_runtime.py`
- `app/core/ollama_client.py`, `voice.py`, `speech_output.py`, `mobile_gateway.py`
- `app/core/google_sheets.py`, `google_workspace.py`
- `app/skills/desktop_agent/deskdive_engine.py`, `app/skills/video_agent/runtime.py`
- `android/app/src/main/java/ru/oleg/companion/MainActivity.kt`

---
**Decision requested / Требуемое решение:** Review the proposed target architecture before any broad refactor. The audit branch itself changes documentation only.
