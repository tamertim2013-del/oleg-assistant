# Oleg implementation workstreams / Потоки разработки Олега

**Updated / Обновлено:** 2026-12-27  
**Integration base / База интеграции:** `dev/4.3.0-dev29-video-agent-full`

## Delivery strategy / Стратегия поставки

Work is grouped by shared data contracts and runtime dependencies, not by isolated UI features. Each workstream should be developed and tested independently, then integrated at explicit gates. Parallel branches must not edit the same shared files unless one branch is deliberately rebased after the other.

Работа группируется по общим контрактам данных и зависимостям runtime, а не по отдельным элементам интерфейса. Каждый поток разрабатывается и тестируется независимо, затем интегрируется через контрольные точки. Параллельные ветки не должны одновременно менять одни и те же общие файлы без последующей согласованной интеграции.

## Workstreams / Потоки

| ID | Cluster / Группа | Included work / Состав | Shared dependencies / Общие зависимости | Parallelization / Параллельность |
|---|---|---|---|---|
| A | Core, safety and runtime / Ядро, безопасность и runtime | Dispatcher, EngineManager, event bus, authorization, audit, shutdown, packaging | SQLite contracts, SecurityManager, Windows runtime | Foundation lane; changes here are coordinated first because other lanes depend on it. |
| B | Tasks, reminders and calendar / Задачи, напоминания и календарь | CRUD, DAG dependencies, retries/checkpoints, due-time handling, notifications, calendar events | Task schema, timezone contract, event bus, UI bridge | Tasks/reminders can progress in parallel with memory and finance once DB contracts are stable; calendar provider comes after local event semantics. |
| C | Memory, RAG and Knowledge Graph / Память, RAG и граф знаний | Explicit memory, semantic extraction, document indexing, vector retrieval, graph projections, graph UI | Memory/RAG schema, source identity, embedding model contract | Independent of B at feature level; coordinate only shared database migrations and UI bridge changes. |
| D | Voice input and output / Голосовой ввод и вывод | GigaAM primary, Whisper fallback, voice session lifecycle, optional TTS, cancellation, audio QA | Runtime packaging, model paths, event bus, speech UI bridge | Can run alongside B/C; finance dictation joins D through a stable draft contract. |
| E | Finance and Sheets / Финансы и Google Sheets | Ledger, categories, summaries, CSV/XLSX, voice drafts, OAuth, Sheets sync | Finance schema, currency/amount contract, OAuth storage, voice draft interface | Mostly independent of B/C; integrate with D only at the reviewed-draft boundary. |
| F | Desktop and creative integrations / Desktop и творческие интеграции | DeskDive observe/approve/act/verify, browser, Figma, Photoshop, mail | Security approval, EngineManager, desktop interruption, provider credentials | Build on A; provider adapters can be implemented independently behind explicit tool contracts. |
| G | Android companion / Android-компаньон | Kotlin/Compose chat client, TLS-pinned private-LAN gateway, pairing/device revocation; next: QR, voice, push, offline sync | Stable chat API and per-device auth implemented in Draft PR #22; backend tests, Gradle build, Windows LAN/TLS and physical-device acceptance remain | First text-chat vertical is in code; do not claim Android MVP support until real-device acceptance and remaining capability gates pass. |

## Active parallel PRs / Активные параллельные PR

| PR | Lane / Поток | Scope / Состав | State / Состояние |
|---|---|---|---|
| [#15](https://github.com/tamertim2013-del/oleg-assistant/pull/15) | D + E + Video Agent | Voice, finance, Sheets and video candidate | Draft; exact current head ef2c86f passed Windows tests + build in CI #113; target-PC acceptance still open |
| [#16](https://github.com/tamertim2013-del/oleg-assistant/pull/16) | C | Knowledge Graph, stale projections and source recovery | Draft; phase-7 CI passed on an earlier exact tree; source-recovery HEAD still needs fresh CI |
| [#17](https://github.com/tamertim2013-del/oleg-assistant/pull/17) | B | UTC reminder storage, local datetime UI, legacy compatibility | Draft; backend/UI tests added; current CI runner has not started test steps |
| [#18](https://github.com/tamertim2013-del/oleg-assistant/pull/18) | B | DAG dependency state guardrails | Draft; focused regression tests added; current CI runner has not started test steps |

These PRs are intentionally kept separate so the database/timezone work in #17 and the task-engine state work in #18 can be reviewed and validated independently. Do not merge until both are validated and the user explicitly approves.

Эти PR намеренно разделены: изменения базы/часовых поясов в #17 и изменения состояний DAG в #18 можно независимо проверять и принимать. Не объединять до завершения проверок и прямого разрешения пользователя.

## Integration overlap and safe sequencing / Пересечения и безопасная интеграция

Parallel development is useful, but these current PRs are not all independently mergeable because several touch shared integration files.

| PR | Shared files / Общие файлы | Integration note / Примечание |
|---|---|---|
| #15 | `database.py`, `main_window.py`, `web_bridge.py`, `app.js`, `index.html`, `styles.css`, `test_web_ui.py`, roadmap | Foundation candidate; based on DEV28 and is the base for the DEV29 worktree line. |
| #16 | `database.py`, `main_window.py`, `web_bridge.py`, `app.js`, `index.html`, `styles.css`, `test_web_ui.py`, roadmap | Shares integration surfaces with #15 and #17; requires sequential integration/rebase. |
| #17 | `database.py`, `main_window.py`, `app.js`, `index.html`, `styles.css`, `test_web_ui.py`, roadmap | Shares database and UI surfaces with #15/#16; requires sequential integration/rebase. |
| #18 | `task_engine.py`, dedicated tests and documentation | Production-code lane is isolated from #15–#17; can be reviewed in parallel, then rebased onto the final integration head. |

**Safe sequence once approval and CI are available:** establish the DEV29 base from #15; integrate #16 and #17 one at a time with conflict review and full regression CI; then apply #18 to the resulting integration head. Do not merge any PR automatically. Keep the original PR branches intact until the integrated tree is validated.

Параллельная разработка не означает одновременное слияние. PR #16 и #17 пересекаются по SQLite и UI-файлам; сначала нужно получить стабильную базу DEV29 из #15, затем последовательно интегрировать #16 и #17 с разрешением конфликтов и полным CI. PR #18 изолирован по production-коду и может проверяться параллельно, после чего переносится на итоговую интеграционную ветку. Исходные ветки сохраняются; автоматического merge нет.

## Dependency order / Порядок зависимостей

1. Stabilize shared contracts in A: task lifecycle, event payloads, security decisions, storage ownership.
2. Run B, C, D and E as parallel feature lanes. Avoid cross-editing the same files; use adapters and tests at boundaries.
3. Build F against A's approval and interruption contracts while B/C/D/E continue.
4. Define G's API/auth/sync contract early, but defer end-to-end acceptance until local data and identity semantics are stable.
5. Integrate in small batches: unit tests → Windows CI → packaged smoke tests → target-PC acceptance.

1. Стабилизировать общие контракты в A: жизненный цикл задач, payload событий, решения безопасности и владение данными.
2. Вести B, C, D и E параллельно. Не редактировать одни и те же файлы из разных потоков; использовать адаптеры и тесты на границах.
3. Разрабатывать F на базе контрактов подтверждения и прерывания из A, пока продолжаются B/C/D/E.
4. Заранее определить API/auth/sync для G, но полную приёмку отложить до стабилизации локальных данных и идентификации.
5. Интегрировать небольшими партиями: unit-тесты → Windows CI → smoke-тесты сборки → приёмка на целевом ПК.

## Integration rules / Правила интеграции

- One feature cluster per branch/PR where practical; PRs stay Draft until automated checks and review evidence are complete.
- Never mark work complete from code presence alone: record test, CI, packaging and manual-acceptance states separately.
- Database schema changes must be additive and backward-compatible; data migrations need explicit tests.
- Cross-stream interfaces must be documented before parallel implementation.
- No PR is merged without the user's explicit instruction.

- По возможности — одна функциональная группа на ветку/PR; PR остаются Draft до завершения проверок и документирования результатов.
- Наличие кода само по себе не означает завершение: отдельно фиксируются тесты, CI, сборка и ручная приёмка.
- Изменения SQLite-схемы должны быть аддитивными и обратно совместимыми; миграции данных требуют отдельных тестов.
- Интерфейсы между потоками документируются до параллельной реализации.
- Ни один PR не объединяется без прямого указания пользователя.


## Current integration overlap / Текущие пересечения веток

| Branch / PR | Shared files / Общие файлы | Integration rule / Правило интеграции |
|---|---|---|
| `feat/knowledge-graph-visual-memory` / #16 | `app/core/database.py`, `app/ui/main_window.py`, `app/ui/web_bridge.py`, `app/webui/app.js`, `app/webui/index.html`, `app/webui/styles.css` | Integrate the graph/database changes before the reminder UI/database changes, then run combined graph + reminder tests. |
| `fix/reminder-timezone-normalization` / #17 | `app/core/database.py`, `app/ui/main_window.py`, `app/webui/app.js`, `app/webui/index.html`, `app/webui/styles.css`; additionally `app/core/task_engine.py` for the durable outbox | Keep the reminder branch as the source of timezone/outbox semantics; rebase/resolve UI and DB overlaps after graph integration. |
| `fix/task-dependency-state-guardrails` / #18 | `app/core/task_engine.py` | Integrate DAG guardrails with the reminder outbox changes in one coordinated TaskEngine pass; run both task DAG and reminder delivery tests together. |

**RU:** Функциональные потоки развиваются параллельно, но интеграция должна быть последовательной там, где пересекаются общие файлы. Приоритет интеграции: базовые контракты → Knowledge Graph/DB → reminder/timezone/outbox UI → TaskEngine DAG/retry hardening → полный combined test suite. До разрешения конфликтов PR остаются Draft.

**EN:** Feature streams proceed in parallel, but integration must be serialized where shared files overlap. Integration order: shared contracts → Knowledge Graph/database → reminder/timezone/outbox UI → TaskEngine DAG/retry hardening → combined test suite. PRs remain Draft until conflicts and combined tests are resolved.


## Architecture workstream / Архитектурный поток

**A0 — Modular Core + Managed Workers / Модульное ядро и управляемые Workers**

- **Current / Сейчас:** static audit and architecture proposal documented in [ARCHITECTURE_MODULAR_CORE_RU_EN.md](ARCHITECTURE_MODULAR_CORE_RU_EN.md). No runtime code was changed by the audit.
- **Observed priorities / Приоритеты по аудиту:** (1) extract composition wiring from `main_window.py`; (2) split domain tool registration out of the oversized `tool_registry.py` while retaining one SecurityManager execution gate; (3) reconcile duplicate abstractions in `app/core/oleg_core` with active `app/core`; (4) define one canonical event/worker contract; (5) introduce repository ports while retaining SQLite.
- **Sequencing / Порядок:** architecture review → composition root → modular tool registration → canonical contracts → repository ports → worker gateway → measured worker extraction.
- **Safety / Безопасность:** no broad refactor, no parallel policy authorities, no direct worker access to Core database, and no PR merge without user approval.
- **Verification / Проверка:** each phase requires focused tests and a Windows acceptance gate; static inspection is not runtime verification.


### A0.1 — Composition Root extraction / Выделение Composition Root

- **Code / Код:** Draft PR #24 adds `app/bootstrap/runtime.py` and `RuntimeServices`; `MainWindow` uses `create_runtime_foundation()` for Database/EventBus/EngineManager/domain services, initializes its local voice components, then calls `complete_runtime_services()` for ToolRegistry, dispatcher, AgentRuntime and MobileGateway.
- **Compatibility / Совместимость:** the existing service instances and UI-facing attributes are preserved on MainWindow; the two-stage factory preserves the previous voice-before-dispatcher startup order, engine registration and dispatcher lifecycle.
- **Tests / Тесты:** `tests/test_runtime_bootstrap.py` adds focused wiring, model-setting migration, startup-order and partial-start rollback tests. Authored, not executed. The completion stage attempts coordinated shutdown if dispatcher/gateway initialization fails.
- **Gate / Контрольная точка:** review diff, run focused pytest + full suite on a working runner, then Windows startup/chat/task/voice/mobile-gateway/shutdown smoke tests. No runtime acceptance is claimed yet.
- **Next / Далее:** inspect the new composition boundary for rollback/partial-start handling, then split ToolRegistry registration by domain behind the same SecurityManager gate.


### A0.2 — ToolRegistry domain inventory / Инвентаризация доменов ToolRegistry

- **Finding / Вывод:** `app/core/tool_registry.py` combines provider construction, 72 schemas, skill gating, authorization, approval, idempotency, dispatch, audit and shutdown in one ~1,230-line module.
- **Inventory / Инвентаризация:** all 72 schema names were statically mapped to 12 domains: system, notes, tasks, windows, browser, agent, developer, video, figma, google, photoshop and skills. No missing or duplicate names in the grouping.
- **Plan / План:** [TOOL_REGISTRY_MODULARIZATION_RU_EN.md](TOOL_REGISTRY_MODULARIZATION_RU_EN.md) defines a staged extraction, exact schema-order parity, handler contracts and acceptance gates.
- **Security invariant / Инвариант безопасности:** one central default-deny SecurityManager authorization, approval, idempotency and audit pipeline must remain authoritative. Domain handlers may not self-authorize or bypass it.
- **Code status / Статус кода:** inventory/documentation only. No ToolRegistry runtime changes in PR #24; extraction starts only after Composition Root tests and runtime acceptance are available.
