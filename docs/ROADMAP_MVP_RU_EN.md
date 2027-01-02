# Oleg 4.3.0 MVP Roadmap / Дорожная карта MVP Олега 4.3.0

**Last updated / Обновлено:** 2026-12-28
**Active integration branch / Активная ветка интеграции:** `dev/4.3.0-dev29-video-agent-full` (based on DEV28 / на основе DEV28)
**DEV28 base draft PR:** [#12](https://github.com/tamertim2013-del/oleg-assistant/pull/12)
**DEV29 draft PR / Черновик PR DEV29:** [#15](https://github.com/tamertim2013-del/oleg-assistant/pull/15)
**Integrated validation candidate / Интеграционный кандидат:** [PR #19](https://github.com/tamertim2013-del/oleg-assistant/pull/19) — PR #16 Knowledge Graph + PR #17 Reminders/Recovery + PR #18 Task DAG; still Draft, not merged.
**Runner blocker / Блокировка runner:** [Issue #20](https://github.com/tamertim2013-del/oleg-assistant/issues/20) — both `ubuntu-latest` and `windows-latest` jobs fail before step 1 with `runner_id=0`; no tests have run on the integrated candidate.
**Android Companion draft / Черновик Android Companion:** [PR #22](https://github.com/tamertim2013-del/oleg-assistant/pull/22) — TLS gateway, one-time pairing and Kotlin mobile chat client; Draft, not merged.
**Architecture audit / Архитектурный аудит:** [Modular Core + Managed Workers RU/EN](ARCHITECTURE_MODULAR_CORE_RU_EN.md) — architecture decision and phased migration plan. [ToolRegistry modularization plan](TOOL_REGISTRY_MODULARIZATION_RU_EN.md) inventories all 72 tool schemas across 12 domains.
**Implementation / Реализация:** [PR #24 — Composition Root](https://github.com/tamertim2013-del/oleg-assistant/pull/24) — first runtime extraction in Draft; focused tests authored, execution and Windows acceptance pending.
**Parallel workstreams / Параллельные потоки:** [Implementation Workstreams RU/EN](IMPLEMENTATION_WORKSTREAMS_RU_EN.md)

## Architecture direction / Архитектурное направление

**RU:** целевой подход — Modular Core + Managed Workers. Олег остаётся локальным модульным приложением с единым SecurityManager и SQLite; отдельные процессы выделяются по фактической необходимости. Первый шаг Composition Root реализован в коде отдельного Draft PR #24: сборка сервисов перенесена в двухэтапный `app/bootstrap/runtime.py`: Core foundation создаётся до локальных voice-сервисов, а dispatcher/AgentRuntime/MobileGateway — после них. Добавлены тесты связности, порядка запуска и отката частичного старта, но они ещё не запускались; Windows smoke test ожидает локальной приёмки.

**EN:** the target is Modular Core + Managed Workers. Oleg remains a local modular application with one SecurityManager authority and SQLite; processes are extracted only when justified. The first Composition Root slice is implemented in Draft PR #24: service wiring has moved into a two-stage `app/bootstrap/runtime.py`: the Core foundation is built before local voice services, while dispatcher/AgentRuntime/MobileGateway are completed afterward. Focused wiring, startup-order and partial-start rollback tests have been authored but not run; Windows smoke acceptance is pending.

See [architecture decision and migration map](ARCHITECTURE_MODULAR_CORE_RU_EN.md) and [PR #24](https://github.com/tamertim2013-del/oleg-assistant/pull/24).

## Product delivery target: 31 December 2026 / Цель выпуска: 31 декабря 2026

**RU — цель, а не обещание:** цель — полноценный продукт Олега к 31 декабря 2026 года, включая Windows и Android. На 28 декабря остаётся три полных дня до целевой даты (31 декабря). Текущий репозиторий содержит сильный Windows feature candidate, но полный продукт ещё требует интеграции веток, повторного CI, приёмки на целевом ПК и Android-устройстве, а также пользовательских действий для OAuth/голоса. Поэтому честно гарантировать полную готовность к указанной дате нельзя; риск особенно высок для Android и внешних интеграций. Я буду работать на эту цель и одновременно добиваться максимально завершённого, проверенного Windows release candidate к 31 декабря, не выдавая незакрытые проверки за готовность.

**EN — target, not a promise:** the goal is a complete Oleg product by December 31, 2026, including Windows and Android. As of December 28, three full days remain before the target date (December 31). The repository has a substantial Windows feature candidate, but the full product still requires branch integration, fresh CI, target-PC and Android-device acceptance, plus user actions for OAuth/voice. A complete release by the target date cannot honestly be guaranteed; Android and external integrations are especially high risk. Work will continue toward the full goal while also targeting the most complete, verified Windows release candidate by December 31, without treating unverified checks as done.

### Critical path / Критический путь

| Window / Срок | Parallel lanes / Параллельные потоки | Exit gate / Критерий выхода |
|---|---|---|
| Dec 28 | A: core contracts and CI recovery; B: tasks/reminders/calendar semantics; C: memory/RAG/Knowledge Graph consistency; E: finance/Sheets offline hardening | Candidate branches have focused regression tests and runner-backed Windows CI where runners are available; no unreviewed schema break |
| Dec 28–29 | D: voice input/output integration; F: Desktop Agent approval/interrupt/recovery; B+C+E: cross-feature scenarios | End-to-end tests for voice→draft→approval, task/reminder lifecycle, memory retrieval and graph projection |
| Dec 29–30 | Packaging, clean-profile startup, logs, crash recovery, permissions, export/import and documentation | Fresh Windows build artifact, startup/readiness/shutdown checks, regression suite and SHA256 |
| Dec 30–31 | Release candidate review, known-issues list, install/rollback instructions, user acceptance | Release only for features with evidence; unresolved external/user-dependent items remain explicitly listed |

### Release scope / Объём релиза

- **Must-have for Windows release:** reliable startup/shutdown, chat and local model routing, safe tool permissions, task/reminder lifecycle with correct timezone behavior, memory search, finance ledger and export, voice input/output with explicit toggle, recoverable local storage, diagnostics and installer/archive.
- **Integration-dependent:** Google Sheets OAuth, mail/calendar providers, browser and Figma/Photoshop adapters. Code can be prepared in parallel, but live account authorization and provider acceptance require the user.
- **Separate platform milestone:** Android Companion source implementation is now tracked in Draft PR #22 and documented in [ANDROID_COMPANION_RU_EN.md](ANDROID_COMPANION_RU_EN.md). Kotlin client, HTTPS LAN gateway, pairing and device revocation are in code; Android build, backend tests, Windows LAN/TLS and physical-device acceptance remain open. Basic Android system speech input and optional reply TTS are in source but unverified; QR, streamed audio, push, offline queue and file sync are not implemented. It must not be declared complete from shared backend code alone.

### Release rule / Правило выпуска

A feature is release-ready only when its code is integrated, tests pass on a real CI runner, packaging succeeds where applicable, and required manual acceptance is recorded. Any item blocked by the user's physical presence or account authorization stays yellow until completed.

Функция считается готовой к релизу только после интеграции кода, успешных тестов на реальном CI runner, успешной сборки (если применимо) и фиксации необходимой ручной приёмки. Всё, что требует присутствия пользователя или авторизации аккаунта, остаётся жёлтым до завершения.

## Status legend / Обозначения статусов

- ⚪ **Not started / Не начато** — work has not started; no implementation is claimed.
- 🔵 **In progress / В работе** — active implementation, review or integration is underway.
- ⏸️ **Paused / На паузе** — deliberately deferred; the reason is recorded in Notes.
- 🟢 **Completed / Выполнено** — the defined scope is implemented and supported by the stated evidence. Product-level acceptance may still be a separate gate.
- 🟡 **Awaiting verification / Ожидает проверки** — code or tests exist, but the required execution, integration or manual acceptance has not been confirmed.
- 🔴 **Blocked / Заблокировано** — progress depends on an external blocker or prerequisite; the blocker is named in Notes.
- 🟠 **Partially completed / Частично выполнено** — a useful subset is done, while the rest remains open; Notes define the boundary.

A build artifact is a **candidate**, not a release, until the Windows runtime and acceptance gates pass. Statuses reflect evidence, not optimism: authored tests are not passed tests, and CI is successful only when a real runner completes the workflow.

## Current master roadmap / Актуальная сводная дорожная карта

**As of / По состоянию на:** 2026-12-28  
**Scope / Объём:** Oleg 4.3.0 MVP — Windows Core, Android Companion and external integrations.  
**How to read / Как читать:** this is the current executive view; detailed evidence, historical CI records and implementation notes remain in the sections below.

| Направление / Workstream | Статус | Примечания / Notes |
|---|---|---|
| Репозиторий, базовая Windows-сборка и исторический CI / Repository, baseline Windows build and historical CI | 🟡 Ожидает проверки | DEV28 имеет подтверждённые успешные CI-запуски и feature-candidate artifact. Это не доказывает готовность текущего DEV29 интеграционного кандидата. |
| GitHub Actions runner infrastructure | 🔴 Заблокировано | Issue [#20](https://github.com/tamertim2013-del/oleg-assistant/issues/20): известные hosted-runner запуски останавливались до первого шага (runner_id=0). Не выдавать отсутствие запусков за провал тестов. |
| Modular Core architecture decision | 🟢 Выполнено | Принят подход Modular Core + Managed Workers: модульный Core, отдельные процессы только для изолированных/тяжёлых workers, единые SecurityManager и SQLite. |
| Composition Root extraction | 🔵 В работе | Draft PR [#24](https://github.com/tamertim2013-del/oleg-assistant/pull/24). Двухэтапная сборка RuntimeFoundation/RuntimeServices подготовлена; тесты написаны, запуск и Windows-приёмка не подтверждены. |
| ToolRegistry schema baseline — 72 tools / 12 domains | 🔵 В работе | Draft PR [#25](https://github.com/tamertim2013-del/oleg-assistant/pull/25). Canonical schema snapshot и проверка dispatch inventory подготовлены; тесты не запускались. |
| Tool execution contracts | 🟢 Выполнено | Draft PR [#26](https://github.com/tamertim2013-del/oleg-assistant/pull/26) документирует текущий порядок security gates, idempotency, audit и целевые границы Core/handlers. Это документация контракта, не runtime extraction. |
| Typed Tool Domain Contracts — C1 | 🟡 Ожидает проверки | Draft PR [#27](https://github.com/tamertim2013-del/oleg-assistant/pull/27): типы ToolCall/ToolContext и Protocol-контракты добавлены; focused tests подготовлены, но не запускались. |
| Core security-gate baseline — C2a | 🟡 Ожидает проверки | Draft PR [#28](https://github.com/tamertim2013-del/oleg-assistant/pull/28): целевые регрессионные сценарии — disabled Skill, default-deny, pending/one-time approval, authorization-before-cache, привязку одноразового approval к correlation_id, отсутствие cache entry после dispatch exception, live replacement SecurityManager/EventBus/schema allow-list/completed-call cache, а также call identity: одинаковые аргументы с тем же call_index идемпотентны, разные индексы в одном correlation scope — разные вызовы; некорректный call_index отклоняется. Fingerprint включает correlation_id + call_index + tool name + canonical arguments. В cache попадают только терминальные успешные результаты replay-safe операций; все live read-only handlers (включая get_current_datetime, engine status, задачи, файлы, Skill-каталог, browser/windows, планы, Figma/Photoshop и Google reads) читают актуальное состояние и не кэшируются. Failed и временные статусы (paused/waiting_resource/approval_required) остаются повторяемыми; такие вызовы не вытесняют старые успешные записи из bounded cache. Добавлены регрессионные тесты на эти сценарии. Всего 52 test functions в tests/test_tool_registry.py; ToolRegistry отклоняет пустые, нестроковые и длиннее 256 символов correlation_id. Вместе с 72-schema snapshot и AST dispatch inventory это защищает совместимость до извлечения Core Gateway. Дополнительно закрыта отмена во время in-flight tool: результат текущего вызова сохраняется, задача становится cancelled, следующие шаги не запускаются (включая отмену на последнем шаге); добавлен dispatcher regression test. При отмене во время явного ToolExecutionError/ValueError/TypeError или результата `success=false` задача также становится cancelled, автоматический retry не планируется, а checkpoint сохраняет failed outcome. Добавлены parameterized orchestrator regression tests для exception/result. Неожиданные исключения остаются interrupted из-за возможного внешнего эффекта. Тесты не запускались; workflow runs для актуального head не обнаружены. |
| Core Execution Gateway extraction — C2 | ⚪ Не начато | Следующий runtime-этап. Заблокирован контрольным условием: сначала нужно реально выполнить и проверить C2a baseline; до этого ToolRegistry runtime не переписывать. |
| Центральная безопасность и E2E | 🟡 Ожидает проверки | Базовые политики, approvals и audit существуют. Нужны интеграционные сценарии, конкурентная нагрузка, shutdown, path containment, redaction и recovery. |
| Windows Desktop Agent | 🟡 Ожидает проверки | MCP transport, DeskDive adapter и authorization foundation реализованы. Остаются реальный GUI E2E, semantic UI-tree, физическое прерывание автоматизации и Engine UI. |
| Tasks, Reminders and recovery | 🟡 Ожидает проверки | CRUD и lifecycle foundation есть. Напоминания, timezone, durable outbox, restart recovery и acknowledgement требуют запуска интеграционных тестов и приёмки; восстановление checkpoint running → interrupted и явное разрешение retry/mark_completed добавлены, включая обработку stale dispatcher_state=running при task status=waiting_resource до фильтрации очереди; при отсутствии локального worker неоднозначный шаг переводится в interrupted, dispatcher marker фиксируется как interrupted, а безопасная задача без начатых шагов может быть повторно поставлена в очередь. Всё ещё ожидает запуска тестов. |
| Task DAG and dependency guardrails | 🟡 Ожидает проверки | Защитные проверки состояний зависимостей и отмены prerequisite добавлены; выполнение регрессионных тестов не подтверждено. |
| Knowledge Graph | 🟡 Ожидает проверки | Базовая схема, визуализация, source projection и evidence-backed suggestions реализованы; отдельные этапы проходили CI. Новые privacy/stale-source изменения и полная UI-приёмка ещё требуют проверки. |
| Oleg Memory and RAG | 🟡 Ожидает проверки | Поиск заметок и RAG foundation есть. Усилены границы доверия и приватности; новые регрессионные проверки и интеграция ожидают запуска. |
| Local finance ledger and voice entry | 🟢 Выполнено | Локальный финансовый учёт и голосовой ввод реализованы ранее; дальнейшая приёмка относится к полному пользовательскому сценарию и внешней синхронизации. |
| Google Sheets OAuth and sync | 🟡 Ожидает проверки | Адаптер и OAuth worker подготовлены. Нужны локальная авторизация пользователя, live API validation, проверка разрешений и ошибок. OAuth JSON остаётся локально. |
| Voice input/output and packaging | 🟡 Ожидает проверки | GigaAM v4 primary / Whisper fallback и Piper pipeline подготовлены. RHVoice installation/runtime и реальная запись/воспроизведение на Windows требуют проверки; озвучка должна оставаться отключаемой. |
| Video Agent | 🟡 Ожидает проверки | Renderer, voice pipeline, project tools и packaged runtime имеют исторические проверки. Нужна актуальная интеграционная и пользовательская приёмка текущего кандидата. |
| Gmail and Google Calendar | 🟡 Ожидает проверки | REST operations, отдельный OAuth manager и approval-gated writes подготовлены. Нужны OAuth consent, live provider tests и настройки пользователя; отправка писем не открыта. |
| Browser automation and network boundary | 🟡 Ожидает проверки | Controlled browser и route guard реализованы; остаются DNS rebinding/TOCTOU review и Windows/Playwright runtime acceptance. |
| Figma | 🟡 Ожидает проверки | REST metadata/read path и allow-listed local bridge подготовлены. Полный сценарий создания/изменения дизайна и Windows acceptance открыты. |
| Photoshop | 🟡 Ожидает проверки | Ограниченный Windows COM adapter и базовые операции подготовлены; требуется реальная проверка на целевой установке Photoshop. |
| Skills and Plugins | 🟡 Ожидает проверки | Draft PR [#29](https://github.com/tamertim2013-del/oleg-assistant/pull/29): единый каталог built-in/user Skills и Plugins; install/update/uninstall через строгие JSON manifests, default-disabled (discovery принудительно игнорирует `enabled=true` в user manifest), Core allow-list/unique ownership, disable gate и UI. User Skills поддерживают последовательные цепочки до 20 Core tool steps через Agent Plan (checkpoints/recovery/security); disable/update/uninstall запрашивает отмену активных цепочек. Fail-closed hardening: повторяющиеся JSON-ключи отклоняются как при discovery с диска, так и во всех четырёх UI-путях install/update (общий parser; update parsing до cancellation); повторная установка не может унаследовать старое enabled-состояние; удаление сначала сохраняет disabled gate, атомарно переносит каталог за пределы discovery root и обновляет реестр до физической очистки; при ошибке очистки расширение остаётся отключённым и невидимым; при сбое отката manifest после неудачного update возвращается отдельная ошибка, а execution gate остаётся закрытым; если установка завершается ошибкой после записи manifest, частичный каталог сначала изолируется за пределами discovery root и только затем рекурсивно очищается, а при сбое очистки остаётся отключённым и невидимым. Дополнительный статический аудит выполнен: цепочка Web UI → WebBridge → MainWindow сверена для всех 9 действий расширений; некорректный JSON/не-объект manifest при update отклоняется до отмены активной цепочки; ToolRegistry сохраняет enablement gate, AgentOrchestrator повторно валидирует шаги и исполняет их через ToolRegistry; dispatcher cancellation path проверен — активный вызов может завершиться, но отмена проверяется до следующего шага. В SkillRegistry не обнаружен dynamic import пользовательского кода; oversized manifest отклоняется по размеру файла до чтения/JSON parsing; все четыре UI install/update пути также проверяют фактический UTF-8 byte length до JSON parsing и отмены активных планов, oversized multibyte update блокируется без side effects. Статическая проверка опубликованных артефактов выполнена: manifest schema JSON разбирается, `additionalProperties=false`, разрешены только kind skill/plugin, предел цепочки — 20 шагов; canonical ToolRegistry fixture содержит ровно 72 записи с 72 уникальными именами. 34 registry test functions и 8 UI integration test functions прошли в исходной ветке PR #29 (453 passed, 3 skipped); согласованная интеграция PR #146 на актуальном PR #28 head также прошла Linux и Windows CI: run #53315820875, 509 passed, 3 skipped. Приёмка на целевом ПК остаётся открытой. Marketplace/signatures, external worker code, dependency resolution и visual DAG/branching/output mapping вне safe MVP. |
| Autonomy and self-improvement | 🔵 В работе | Agent Runtime, plans, checkpoints, dispatcher, approval and recovery foundation есть. Нужны cross-feature E2E, cancellation/idempotency и контролируемый workflow предложений улучшений. |
| Android Companion core | 🟡 Ожидает проверки | Draft PR [#22](https://github.com/tamertim2013-del/oleg-assistant/pull/22): Kotlin client, HTTPS LAN gateway, pairing, token revocation, per-device request serialization, durable request identity and synchronized lifecycle gate. 18 backend regression test functions prepared, including deterministic revocation-before-admission, stale `processing` quarantine after Gateway reconstruction, interrupted-request HTTP 409 (no automatic replay), in-flight revocation semantics and legacy SQLite migration; tests not run. Android UI now distinguishes the server's interrupted-execution HTTP 409 detail from transient device/conversation conflicts and request-ID payload mismatches. Only the interrupted case clears the quarantined ID, preserves the text as an encrypted local draft and fresh-submission marker across app restarts, warns about possible prior side effects and offers an explicit new submission with a fresh ID; other 409 cases retain the pending identity. Draft/marker clear atomically when the new request identity is durably stored or on unlink. Keyboard edits and speech-recognized additions both update the encrypted interrupted draft while a fresh request ID is required; save failure is surfaced. While an uncertain request ID is pending, the Android message field is locked so edits cannot silently discard the original payload and create a new ID that might duplicate external side effects; editing is re-enabled only after completion or explicit interrupted-state quarantine. Kotlin source and docs published; Gradle/build/device verification pending. Revocation rejects requests that have not crossed the durable admission boundary; accepted in-flight AgentRuntime work is not forcibly cancelled. Backend tests, Gradle build, TLS/LAN и физическое сопряжение не подтверждены. |
| Android advanced capabilities | ⚪ Не начато | QR pairing, streamed audio, push notifications, offline queue/sync и file sync не реализованы в текущем scope. |
| Windows packaging, installer and recovery | 🟡 Ожидает проверки | DEV28 candidate существует. Для текущего релиза нужны актуальная сборка, clean-profile startup, graceful shutdown, logs, archive integrity и SHA256. |
| Final MVP acceptance and release | ⚪ Не начато | Требуются закрытие критического пути, evidence-based known-issues list, инструкции установки/отката и приёмка Windows; Android остаётся отдельным платформенным gate. |

**Status discipline / Правило статусов:** “Выполнено” относится только к явно указанному объёму строки. Если код существует, но тесты не запускались или ручная проверка не сделана, ставится “Ожидает проверки”, а не “Выполнено”. “На паузе” используется только для сознательно отложенной работы, а “Не начато” — для ещё не начатого объёма.

## 1. Repository and CI foundation / Основа репозитория и CI

| Status | Work item / Задача | Evidence / Подтверждение |
|---|---|---|
| 🟢 | Windows CI: Python 3.12, compileall, JS syntax, whitespace and full pytest / Windows CI и полный набор тестов | DEV28 runs [#69](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52061442965) and [#70](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52061447977): **237 tests passed** in 41.58s and 39.35s; compileall, JS syntax and diff check passed |
| 🟢 | Build Windows one-folder feature candidate / Сборка Windows-кандидата | Both runs #69 and #70 completed; latest artifact [17957335806](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52061447977/artifacts/17957335806), uploaded size 421,885,922 bytes; expires 2027-01-03 |
| 🟢 | Verify DeskDive release download with pinned SHA-256 / Проверка скачивания DeskDive по SHA-256 | Verified in DEV28 build job |
| 🟢 | Re-run CI after the latest MCP test commit / Повторно прогнать CI после последних тестов MCP | Runs [#69](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52061442965) and [#70](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52061447977): both test and build jobs succeeded |
| 🟢 | Frozen EXE startup smoke test / Проверка запуска собранного EXE | Both runs #69 and #70: `Олег.exe` remained alive for 15 seconds; process-liveness only, not UI-ready verification |
| 🟢 | Real DeskDive MCP initialize + tools/list smoke test / Реальный MCP handshake и обнаружение инструментов DeskDive | Both runs #69 and #70 completed the actual DeskDive MCP initialize and required tool discovery step successfully |
| 🟡 | Collect startup logs, verify UI readiness and graceful shutdown / Сбор логов, готовность UI и корректное завершение | Current 15-second process-liveness check is intentionally not a UI-ready or graceful-close test |

## 2. Core architecture and safety / Архитектура и безопасность

| Status | Work item / Задача | Evidence / Подтверждение |
|---|---|---|
| 🟢 | Single persistent task dispatcher baseline / Единый постоянный диспетчер задач | Present in MVP integration branch; 224-test Windows run recorded earlier |
| 🟢 | Dispatcher lifecycle hardening and shutdown coordinator / Управление жизненным циклом диспетчера и координация остановки | Code and tests in MVP integration branch; Windows CI passed |
| 🟢 | EngineManager lifecycle foundation / Основа жизненного цикла EngineManager | Explicit registration, health and stop behavior implemented and unit-tested |
| 🟢 | Tool execution-time authorization foundation / Проверка разрешений при исполнении инструментов | ToolRegistry/SecurityManager policies and approval flow present |
| 🟡 | Complete Windows concurrency and shutdown E2E under real workloads / Полный E2E тест конкурентности и остановки на Windows | Unit coverage exists; full application stress/GUI validation remains |
| 🟡 | Physical user input must immediately interrupt DeskDive automation / Физический ввод пользователя должен немедленно прерывать DeskDive | Must be verified with the actual binary and physical desktop |
| 🟡 | Audit, secret redaction, path containment and ambiguous-side-effect recovery E2E / E2E аудит, защита секретов, путей и неоднозначных операций | Individual foundations exist; consolidated acceptance run remains |

## 3. Desktop Agent / Агент рабочего стола

| Status | Work item / Задача | Evidence / Подтверждение |
|---|---|---|
| 🟢 | MCP stdio transport and JSON-RPC handshake implementation / Реализация MCP stdio и JSON-RPC handshake | `app/core/mcp_stdio.py` |
| 🟢 | DeskDive adapter, allow-list and authorization requirement for `desktop_act` / Адаптер DeskDive, allow-list и обязательное разрешение для `desktop_act` | `app/skills/desktop_agent/deskdive_engine.py` |
| 🟢 | DeskDive v0.5.2 pinned download and hash verification / Закреплённая версия DeskDive и проверка хеша | DEV28 Windows build job |
| 🟢 | New fake-server tests for handshake, discovery, calls and authorization / Новые тесты handshake, обнаружения, вызовов и авторизации | Included in run [#63](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52060458015); full suite passed, 237 tests |
| 🟡 | Actual binary screenshot and semantic UI-tree observation / Скриншот и semantic UI tree реального бинарного файла | Read-only desktop_observe screenshot captured on target PC; active-browser semantic tree returned one unknown root node and was marked truncated. Visual capture works; richer semantic tree and other-app validation remain open. |
| 🟡 | Image-to-vision forwarding / Передача изображения в vision-модель | Intentionally not implemented |
| 🟡 | Confirm/act/verify workflow and physical-intervention stop / Цикл подтверждение-действие-проверка и остановка при вмешательстве пользователя | Real desktop E2E pending |
| 🟡 | Engine-management UI / UI управления движками | Not yet implemented |

## 4. Video Agent / Видеоагент

| Status | Work item / Задача | Evidence / Подтверждение |
|---|---|---|
| 🟢 | Portable runtime preflight for Node 26, FFmpeg, Canvas, isolated Python and local models / Проверка переносимого runtime | `app/skills/video_agent/engine.py`; DEV29 local runtime checks |
| 🟢 | Explicit degraded state when core runtime is incomplete / Корректный degraded state при неполном runtime | `VideoAgentEngine`; tests in DEV29 |
| 🟢 | Pin upstream explainer-video source / Закрепить исходный код explainer-video | Submodule commit `56058a4269a597c82ff85068898982161429ed1c` |
| 🟢 | Port local dev24 renderer and voice pipeline into DEV29 / Перенести renderer и voice pipeline dev24 в DEV29 | `app/skills/video_agent/engine.py`, `voice_pipeline.py`, `SKILL.md` |
| 🟢 | Project create/write/inspect/list and render tools in ToolRegistry / Инструменты проекта и рендера в ToolRegistry | Seven tools with explicit Security policies; render requires approval |
| 🟢 | Isolated Python 3.12 voice runtime with PyAV 18.0.0 / Изолированный Python 3.12 для озвучки с PyAV 18.0.0 | `requirements-video.txt`; `scripts/setup_video_runtime.ps1`; setup check passed |
| 🟢 | Russian Piper TTS, Whisper word alignment, MP4/SRT/poster / Piper TTS, синхронизация Whisper, MP4/SRT/poster | Real DEV29 render: 1920×1080, 3.05 s, audio=true, quality_check_passed=true |
| 🟢 | Silent MP4 export without requiring voice models / Беззвучный MP4 без обязательной установки голосовых моделей | Real DEV29 render: 1920×1080, 3.0 s, audio=false, quality_check_passed=true |
| 🟢 | Video QA for hook, contrast, frames and output integrity / QA hook, контраста, кадров и целостности | Starter scene passes: `clean: 90 frames, 0 cues, 0 words` |
| 🟢 | Provision Node 26, FFmpeg and Canvas in CI/release builds / Подготовить Node 26, FFmpeg и Canvas в CI и релизной сборке | CI #96 provisioned Node.js 26.15.1, FFmpeg 9.1 shared LGPL and Canvas 1.2.1 with SHA-256 verification; packaged runtime checks, pre-package and post-package Video Agent renders passed |
| 🟡 | Verify render approval through the actual UI and AgentRuntime / Проверить подтверждение рендера через UI и AgentRuntime | Tool policy and unit tests exist; UI/E2E still pending |
| 🟢 | Build and inspect frozen EXE with the complete Video runtime / Собрать и проверить EXE со всем Video runtime | CI #96 PyInstaller build passed; packaged runtime contents verified; post-package Video Agent render passed against _internal; frozen Олег.exe alive for 15 seconds; bilingual concept comparison included; ZIP/SHA artifact #17973681337 uploaded |

## 5. Main application and user workflows / Приложение и пользовательские сценарии

| Status | Work item / Задача | Evidence / Подтверждение |
|---|---|---|
| 🟢 | Tasks/reminders CRUD foundation and tests / Основа CRUD задач и напоминаний | Included in MVP branch |
| 🟡 | Reminder delivery and crash recovery: UTC, local datetime dialog, durable outbox, restart retry, recovery gate, checkpoint review, explicit acknowledgement, legacy event-ID repair, visible recovery notice and duplicate-signal guard / Напоминания и восстановление: UTC, локальный ввод, outbox, повтор, блокировка, контрольные точки, подтверждение, legacy event ID, видимое уведомление и защита от дублей | Integrated candidate PR [#19](https://github.com/tamertim2013-del/oleg-assistant/pull/19), sourced from PR #17; regression tests added. Hosted runners blocked; Windows acceptance pending |
| 🟡 | Task DAG dependency-state guardrails / Защита состояний зависимостей задач | Integrated candidate PR [#19](https://github.com/tamertim2013-del/oleg-assistant/pull/19), sourced from PR #18; tests present, hosted runner unavailable and manual acceptance pending |
| 🟡 | Knowledge Graph, privacy filtering, source projection and semantic suggestions / Граф знаний, фильтрация приватности, проекция источников и семантические предложения | Integrated candidate PR [#19](https://github.com/tamertim2013-del/oleg-assistant/pull/19), sourced from PR #16; prior phase CI exists, combined regression and integration acceptance pending || 🟢 | Local notes/search foundation / Основа локальных заметок и поиска | Existing ToolRegistry and tests |
| 🟡 | Complete Oleg Memory user interface and acceptance / Завершить интерфейс памяти и приёмку | Full UX acceptance pending |
| 🟡 | Voice packaging: GigaAM v4 primary, Whisper Small fallback, optional RHVoice SAPI5 → Piper TTS / Упаковка голоса: GigaAM v4, Whisper Small, RHVoice SAPI5 → Piper | 251 local tests pass; real Piper audio + Whisper alignment produced H.264/AAC MP4 and UTF-8 SRT; RHVoice UAC was cancelled, so RHVoice installation and RHVoice-specific playback remain pending |
| 🟡 | Figma full workflow E2E / Полный E2E сценарий Figma | Integration foundation exists; real design test pending |
| 🟡 | Photoshop Agent / Агент Photoshop | Implementation and acceptance pending |
| 🟡 | Excel and Google Sheets finance workflow / Финансовый сценарий Excel и Google Sheets | End-to-end implementation and provider validation pending |
| 🟡 | Mail, messages and calendar provider workflows / Почта, сообщения и календарь | Provider-specific integrations and permission tests pending |
| 🟡 | Research-to-file workflow with evidence and verification / Исследование → файл → проверка результата | Full cross-app E2E pending |
| 🟡 | Skills/plugins lifecycle UI and chained skills acceptance / UI навыков/плагинов и проверка цепочек | Unified lifecycle and acceptance pending |
| 🟡 | Self-improvement research and proposal workflow / Исследование новых инструментов и предложения улучшений | Scheduling and proposal UX pending |

## 6. Workstation integration, release and Android / Рабочая станция, релиз и Android

| Status | Work item / Задача | Evidence / Подтверждение |
|---|---|---|
| 🟢 | Workstation online and authorized remote session / ПК онлайн и удалённая сессия разрешена | Device `Shishkin_TN` reported Online; read-only inspection and local tests completed |
| 🟢 | Reconcile local dev24 renderer and voice sources without overwriting the original worktree / Перенести renderer и voice dev24 без перезаписи исходной рабочей копии | Original `D:\\OpenAI\\oleg_ui_dev` preserved; isolated `D:\\OpenAI\\oleg_dev29` worktree created from DEV28; Video Agent source, runtime assets and spec changes integrated locally |
| 🟡 | Full target-PC Windows GUI/E2E acceptance / Полная GUI/E2E приёмка на ПК пользователя | Pending |
| 🟡 | Verify clean DEV29 EXE launch, graceful shutdown, logs and archive integrity / Проверить запуск DEV29 EXE, остановку, логи и архив | DEV28 candidate exists; DEV29 package build and runtime acceptance are pending |
| 🟡 | Final deliverables: EXE, verified archive, SHA256, Russian guide, bilingual release notes and done/partial/not-done comparison / Итоговая поставка и сравнение концепции | Pending final acceptance |
| 🟡 | Android Companion: Kotlin/Compose client, HTTPS LAN gateway, one-time pairing and chat API in Draft PR #22; Gradle build, backend tests and physical-device pairing remain unverified. Basic system speech input and optional TTS are implemented in source but unverified; QR, streamed audio, push and offline sync remain. |
| 🟡 | MVP release gate review and final sign-off / Проверка всех критериев и финальный выпуск MVP | Blocked until all required gates pass |

## 7. Immediate next steps / Ближайшие шаги

1. 🟡 Finish DEV29 source review, commit the integrated Video Agent and push the branch; open a draft PR against the DEV28/MVP integration line.
2. 🟡 Trigger and pass fresh DEV29 Windows CI; preserve all security and runtime checks.
3. 🟡 Provision and verify Node 26, FFmpeg and Canvas in CI/release builds so the artifact contains the complete Video runtime.
4. 🟡 Build the DEV29 frozen EXE with staged runtime assets; verify launch, UI readiness and graceful shutdown.
5. 🟡 Verify render approval through the actual UI and run a complete AgentRuntime video workflow.
6. 🟡 Complete remaining Desktop, voice, Figma and cross-app E2E; close all release gates and publish the bilingual done/partial/not-done comparison.

## 8. Definition of “full MVP” / Что считается полноценным MVP

The full MVP is achieved only when the required Windows capabilities are integrated, packaged and verified on the user's target PC; safety and recovery tests pass; the EXE and archive are reproducible and integrity-checked; and every feature is honestly classified as done, partial or not done. Android remains a separately gated target and must not be claimed as supported without real-device validation.

Полноценный MVP достигнут только после интеграции, упаковки и проверки обязательных Windows-возможностей на ПК пользователя; прохождения тестов безопасности и восстановления; воспроизводимой сборки EXE и архива с проверкой целостности; и честной классификации каждой функции как «сделано», «частично» или «не сделано». Android остаётся отдельным критерием и не объявляется поддерживаемым без проверки на реальном устройстве.

## CI verification record / Журнал проверок CI

**2026-12-27 / 27.12.2026 — DEV28 runs [#69](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52061442965) and [#70](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52061447977):** both test and build jobs completed successfully. Each run passed **237 tests** (41.58s and 39.35s), Python compileall, JavaScript syntax and patch whitespace checks; verified the DeskDive v0.5.2 download by SHA-256; completed actual DeskDive MCP initialize and required-tool discovery; built the Windows one-folder application with PyInstaller; kept the frozen `Олег.exe` process alive for the 15-second smoke-test window; created a ZIP and SHA-256 sidecar; and uploaded the artifact.

Latest artifact: [17957335806](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52061447977/artifacts/17957335806). Uploaded artifact size: 421,885,922 bytes. Inner candidate ZIP SHA-256: `657180C6E32C467F6E6A0D244AE4194DD4E8F0911D3166322F23FE9CD6A7DE30`. GitHub uploaded-artifact digest: `6c26bdd677695c3aaa78faaa29e0bebaee000ee774c1235e499777944ed86501`. Artifact expires 2027-01-03.

This remains a feature candidate, not a release: the smoke test proves only process liveness for 15 seconds, not UI readiness, graceful shutdown, user-desktop interaction, or feature-level E2E. PyInstaller still reports the Qt QML assetdownloader plugin warning and pywinauto requests STA COM threading mode; these warnings remain open.

**27.12.2026 / 2026-12-27 — DEV28 [запуски №69](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52061442965) и [№70](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52061447977):** оба задания тестирования и сборки завершились успешно. Каждый запуск прошёл **237 тестов** (41,58 с и 39,35 с), compileall, проверку синтаксиса JavaScript и diff whitespace; скачивание DeskDive v0.5.2 с проверкой SHA-256; реальный MCP initialize и обнаружение обязательных инструментов; сборку Windows-приложения через PyInstaller; 15-секундную проверку жизни процесса `Олег.exe`; создание ZIP и файла SHA-256; загрузку артефакта.

Последний артефакт: [17957335806](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52061447977/artifacts/17957335806). Размер загруженного артефакта: 421 885 922 байта. SHA-256 внутреннего ZIP-кандидата: `657180C6E32C467F6E6A0D244AE4194DD4E8F0911D3166322F23FE9CD6A7DE30`. Digest загруженного GitHub-артефакта: `6c26bdd677695c3aaa78faaa29e0bebaee000ee774c1235e499777944ed86501`. Срок хранения артефакта — до 03.01.2027.

Это всё ещё кандидат, а не релиз: smoke-тест доказывает только жизнь процесса в течение 15 секунд, но не готовность интерфейса, корректное завершение, работу с рабочим столом пользователя или E2E функций. PyInstaller по-прежнему сообщает предупреждение об отсутствующем Qt QML assetdownloader plugin, а pywinauto — о необходимости STA COM threading; эти замечания остаются открытыми.

## DEV29 local verification / Локальная проверка DEV29

**2026-12-27 / 27.12.2026 — Windows workstation / Рабочая станция Windows:** the isolated DEV29 worktree was created from DEV28 while preserving the original dev24 worktree. The local suite passed **251 tests, 2 skipped**; `compileall` and `git diff --check` passed. The Video Agent preflight found Node.js 26.15.1, FFmpeg 9.1, Canvas 1.2.1, the isolated Python 3.12 voice venv, Piper Dmitri and Whisper Small. The runtime was then re-provisioned with pinned Node.js 26.15.1, FFmpeg 9.1 shared LGPL and Canvas 1.2.1; the LGPL build exposes h264_mf and the engine selects it when libx264 is absent. The setup script's existing-venv verification passed when invoked with `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup_video_runtime.ps1` (no machine-wide execution policy was changed).

Real local render evidence:
- Silent: 1920×1080, 3.0 seconds, no audio stream, `quality_check_passed=true`.
- Russian narration: 1920×1080, 3.050667 seconds, audio present, SRT and poster generated, `quality_check_passed=true`.
- Starter-scene QA: `clean: 91 frames, 0 cues, 3 words` for the narrated render and `clean: 90 frames, 0 cues, 0 words` for the silent render.
- Additional LGPL runtime smoke: silent render passed; narrated local render produced a 1920×1080 H.264/AAC MP4 (2.048 s), UTF-8 SRT and poster using Piper Dmitri + Whisper alignment; the SRT text was checked in UTF-8.

Voice output was updated locally: RHVoice SAPI5 is the Windows primary candidate with Piper Dmitri fallback. The full local suite passes **251 tests, 2 skipped**; a real Piper fallback WAV played through Realtek Audio, and narrated Video Agent output with Whisper alignment generated H.264/AAC MP4 plus UTF-8 SRT. Packaged-runtime narrated rendering also passed using the frozen app's actual `_internal` Node/FFmpeg/Canvas runtime and the AppData Piper/Whisper venv. RHVoice installation was not completed because UAC elevation was cancelled. The previous local PyInstaller build in `dist_dev29_rhvoice` used the old GPL FFmpeg and is not distributable. The new LGPL build in `dist_dev29_lgpl` completed: `Олег.exe` is 67,197,232 bytes, SHA-256 `DC6B0EC3ECF71604A9DD99AC33AB9B826ADABEE865652286DFA2F5B1E5FE0A1A`; it launched with a visible/responding window, stayed alive for 15 seconds and closed gracefully.

DEV29 is published in Draft PR [#15](https://github.com/tamertim2013-del/oleg-assistant/pull/15). Initial Windows CI [#84](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52080808102) exposed setuptools package discovery; commit `edb6408` fixed it. Windows CI [#85](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52081071618) passed 250 tests but its artifact was core-only. Updated Windows CI [#96](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52102437992) is fully successful: **255 passed**, Node 26.15.1 + FFmpeg 9.1 shared LGPL + Canvas 1.2.1 provisioned and SHA-256 verified, DeskDive MCP initialize/tools/list passed, real silent Video Agent render passed, PyInstaller build and packaged-runtime/document verification passed, post-package Video Agent render against the frozen app's `_internal` runtime passed, frozen EXE remained alive for 15 seconds, bilingual concept comparison included, and ZIP/SHA uploaded. [Download the complete Windows feature candidate](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52102437992/artifacts/17973681337). Inner ZIP SHA-256: `DBB3B038A850DE1AED9640B7532C635BB1E05B83D68822A6D97E2AD09A6288CC`; artifact digest: `acbb509798cb1ed3e744a19c2f6de2ca6ce101ea923975d1c01f5cca25761e07`; size 639,072,842 bytes; expires 2027-01-03. RHVoice installation and RHVoice-specific playback remain unverified; clean-machine narrated voice provisioning, full Desktop Agent E2E and Android acceptance remain open.

**27.12.2026 / 2026-12-27 — Windows workstation / Рабочая станция Windows:** создана изолированная рабочая копия DEV29 на основе DEV28; исходная рабочая копия dev24 сохранена без перезаписи. Локальный набор прошёл **251 тест, 2 пропущено**; `compileall` и `git diff --check` завершились успешно. Preflight Video Agent обнаружил Node.js 26.15.1, FFmpeg 9.1, Canvas 1.2.1, изолированный Python 3.12 venv, Piper Dmitri и Whisper Small. Затем runtime повторно подготовлен на закреплённых версиях Node.js 26.15.1, FFmpeg 9.1 shared LGPL и Canvas 1.2.1; в LGPL-сборке доступен h264_mf, который выбирается при отсутствии libx264. Проверка setup script для существующего окружения прошла через `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup_video_runtime.ps1`; системная ExecutionPolicy не менялась.

Результаты реального локального рендера:
- Без диктора: 1920×1080, 3,0 секунды, аудиодорожки нет, `quality_check_passed=true`.
- С русской озвучкой: 1920×1080, 3,050667 секунды, аудио присутствует, созданы SRT и poster, `quality_check_passed=true`.
- QA стартовой сцены: `clean: 91 frames, 0 cues, 3 words` для озвученного ролика и `clean: 90 frames, 0 cues, 0 words` для беззвучного.
- Дополнительный smoke test LGPL runtime: беззвучный рендер прошёл; локальный озвученный рендер создал H.264/AAC MP4 1920×1080 (2,048 с), UTF-8 SRT и poster с Piper Dmitri + Whisper alignment; текст SRT проверен в UTF-8.

Локально обновлено озвучивание: RHVoice SAPI5 — основной кандидат для Windows, Piper Dmitri — резерв. Полный локальный набор проходит **251 тест, 2 пропущено**; реальный WAV Piper воспроизведён через Realtek Audio, а озвученный Video Agent с Whisper alignment создал H.264/AAC MP4 и UTF-8 SRT. RHVoice не установлен, поскольку запрос UAC был отменён. Предыдущая локальная сборка PyInstaller в `dist_dev29_rhvoice` использовала старый GPL FFmpeg и не предназначена для распространения. Новая локальная сборка с проверенным LGPL runtime выполняется.

DEV29 опубликована в Draft PR [#15](https://github.com/tamertim2013-del/oleg-assistant/pull/15). Первый Windows CI [#84](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52080808102) выявил ошибку setuptools package discovery; commit `edb6408` её исправил. Windows CI [#85](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52081071618) прошёл 250 тестов, но его артефакт был только core candidate. Обновлённый Windows CI [#96](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52102437992) полностью завершился успешно: **255 тестов**, Node 26.15.1 + FFmpeg 9.1 shared LGPL + Canvas 1.2.1 подготовлены и проверены по SHA-256, DeskDive MCP initialize/tools/list прошёл, беззвучный Video Agent render прошёл, PyInstaller и проверка runtime/документации внутри пакета успешны, post-package Video Agent render через реальную папку `_internal` прошёл, frozen EXE оставался живым 15 секунд, двуязычное сравнение концепции включено, ZIP/SHA загружены. [Скачать полный Windows feature candidate](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52102437992/artifacts/17973681337). SHA-256 внутреннего ZIP: `DBB3B038A850DE1AED9640B7532C635BB1E05B83D68822A6D97E2AD09A6288CC`; digest артефакта: `acbb509798cb1ed3e744a19c2f6de2ca6ce101ea923975d1c01f5cca25761e07`; размер 639 072 842 байт; хранение до 03.01.2027. Установка RHVoice и RHVoice-specific playback не подтверждены; озвученный voice runtime на чистой машине, полный Desktop Agent E2E и Android-приёмка остаются открытыми.

## Security approval UI / Интерфейс подтверждения безопасности

- EN: The HTML Security page renders pending approval cards with one-time Approve/Reject controls. Both decisions pass through Qt WebChannel to a native Python confirmation dialog; approval is hash-bound, one-time, expires after five minutes, and never executes the action by itself.
- RU: HTML-страница «Безопасность» отображает карточки ожидающих запросов с одноразовыми кнопками «Одобрить» и «Отклонить». Решение передаётся через Qt WebChannel в нативный диалог подтверждения Python; одобрение привязано к хэшу, действует один раз, истекает через пять минут и само по себе не запускает действие.
- EN: Full Desktop Agent E2E remains pending the user's explicit approval and DeskDive's local Confirm/Stop.
- RU: Полный E2E Desktop Agent остаётся незавершённым до явного подтверждения пользователя и отдельного локального Confirm/Stop в DeskDive.

### Google Sheets integration / Интеграция Google Sheets

- RU: Добавлен OAuth Desktop flow через браузер, локальное хранение токена и конфигурации в `%LOCALAPPDATA%\OlegAssistant`, создание таблицы «Oleg Finance» при первом подключении и полная замена листа «Операции» текущим снимком локального реестра. Пользователь выбирает OAuth client JSON из Google Cloud Console; учётные данные не хранятся в репозитории. Три unit-теста Google Sheets проходят. Живая авторизация и облачная синхронизация не проверены до получения JSON и согласия пользователя.
- EN: Added the browser-based OAuth Desktop flow, local token/config storage under `%LOCALAPPDATA%\OlegAssistant`, first-run creation of an “Oleg Finance” spreadsheet, and full replacement of the “Operations” worksheet with the current local ledger snapshot. The user selects an OAuth client JSON downloaded from Google Cloud Console; credentials are not stored in the repository. Three Google Sheets unit tests pass. Live authorization and cloud sync remain unverified until an OAuth client JSON and user consent are provided.


## CI #100 and finance voice-entry / CI #100
EN: CI #100 passed for commit 0a7d05bef48b6f2a0c07907d0a9e86f4326514d0. Windows feature-candidate build, DeskDive MCP, silent and packaged Video Agent renders, frozen EXE startup and ZIP upload passed. Artifact Oleg-Windows-Feature-Candidate, ID 17975306511, size 644974520 bytes, digest sha256:509901c3d61c7d121b7494982056a31cc85cfb3f1360fef04a4b1423b0f83695; expires 2027-01-03. Workflow: https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52105528023.
RU: CI #100 успешно завершил Windows-тесты и сборку: проверены DeskDive MCP, Video Agent до и после упаковки, запуск EXE и публикация ZIP. Артефакт Oleg-Windows-Feature-Candidate, ID 17975306511, размер 644 974 520 байт, digest sha256:509901c3d61c7d121b7494982056a31cc85cfb3f1360fef04a4b1423b0f83695; срок хранения до 03.01.2027.

EN: Added conservative Russian finance-utterance parsing and a Finance-page voice-entry action. It extracts income/expense intent, amount, supported category aliases and relative dates. Ambiguous phrases are rejected. Recognized values populate a draft only; nothing is persisted until the user reviews and submits the form. Local validation: 264 passed, 2 skipped; Python compilation, JavaScript syntax and diff checks passed. Live microphone/UI acceptance remains pending.
RU: Добавлен консервативный разбор русских голосовых фраз для создания черновика финансовой операции. Распознаются тип операции, сумма, поддерживаемые категории и относительные даты; неоднозначные фразы отклоняются. Данные не сохраняются, пока пользователь не проверит и не отправит форму. Локальная проверка: 264 теста прошли, 2 пропущены; compileall, синтаксис JavaScript и diff check успешны. Проверка с реальным микрофоном и приёмка интерфейса остаются незавершёнными.


## CI #102 — подтверждённая сборка DEV29 / Verified DEV29 build

**RU**
- CI #102 для head commit `179a2c0160d5af4813d28d743022aa45dc7ab097` завершился полностью успешно: Windows test job и build job — success.
- Полный локальный набор тестов на Windows / Python 3.12.10: **264 passed, 2 skipped**.
- Build проверил DeskDive MCP initialize/tool discovery, silent Video Agent render, Windows packaging, packaged Video Agent runtimes, post-package render и запуск frozen `Олег.exe`; ZIP/SHA256 созданы, артефакт опубликован.
- Артефакт: [Oleg-Windows-Feature-Candidate #17979896189](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52117277479/artifacts/17979896189). Размер: **644 977 988 байт**. GitHub artifact digest: `sha256:a54b867e76b89382202ee5c6fba8107198e6729b4a5f6cd10311ae3bfc341530`. Хранение до **03.01.2027**.
- CI: https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52117277479
- Этот артефакт является feature candidate, а не полной MVP-сборкой. RHVoice live playback, микрофонная приёмка финансового голосового ввода, Google OAuth, Desktop Agent E2E, остальные интеграции и Android acceptance остаются незавершёнными.

**EN**
- CI #102 for head commit `179a2c0160d5af4813d28d743022aa45dc7ab097` completed successfully: both the Windows test job and build job passed.
- Full local Windows / Python 3.12.10 test suite: **264 passed, 2 skipped**.
- The build validated DeskDive MCP initialize/tool discovery, silent Video Agent render, Windows packaging, packaged Video Agent runtimes, post-package render and frozen `Олег.exe` startup; ZIP/SHA256 were created and the artifact was published.
- Artifact: [Oleg-Windows-Feature-Candidate #17979896189](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52117277479/artifacts/17979896189). Size: **644,977,988 bytes**. GitHub artifact digest: `sha256:a54b867e76b89382202ee5c6fba8107198e6729b4a5f6cd10311ae3bfc341530`. Expires **2027-01-03**.
- CI: https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52117277479
- This is a feature candidate, not the complete MVP. RHVoice live playback, real-microphone finance voice acceptance, Google OAuth, Desktop Agent E2E, remaining integrations and Android acceptance are still open.

## CI #110 — verified DEV29 feature candidate / проверенная сборка

**RU**
- CI #110 для commit `97591070f56a4ab3bf6c65a5a1a864f4dec49e59` завершился успешно: Windows tests и Windows build — success.
- Build подтвердил DeskDive MCP initialize/tool discovery, silent Video Agent render, Windows packaging, packaged Video Agent runtimes, post-package render, запуск frozen `Олег.exe`, создание ZIP/SHA256 и загрузку артефакта.
- Артефакт `Oleg-Windows-Feature-Candidate`, ID `17981266074`, размер `644 980 659` байт, digest `sha256:e2cbe0bdb244466692e17bd210ce6a2d2c184c2fdfe05dcd5323679c8f130090`; истекает `03.01.2027`.
- CI: https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52120753941
- Дополнительно локально подтверждены `268 passed, 2 skipped`, compileall, JavaScript syntax и diff check для следующего исправления парсера. Оно публикуется отдельным последующим commit.

**EN**
- CI #110 for commit `97591070f56a4ab3bf6c65a5a1a864f4dec49e59` completed successfully: Windows tests and Windows build both passed.
- The build verified DeskDive MCP initialize/tool discovery, silent Video Agent render, Windows packaging, packaged Video Agent runtimes, post-package render, frozen `Олег.exe` startup, ZIP/SHA256 creation and artifact upload.
- Artifact `Oleg-Windows-Feature-Candidate`, ID `17981266074`, size `644,980,659` bytes, digest `sha256:e2cbe0bdb244466692e17bd210ce6a2d2c184c2fdfe05dcd5323679c8f130090`; expires `2027-01-03`.
- CI: https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52120753941
- The next parser improvement was separately validated locally with `268 passed, 2 skipped`, compileall, JavaScript syntax and diff checks; it is published in a subsequent commit.

## Finance voice amounts / Суммы в голосовом вводе финансов

**RU:** Голосовой парсер финансов теперь поддерживает разделители тысяч обычным и неразрывным пробелом, включая десятичную запятую: например, `1 500 рублей` и `12 500,50 руб`. Значения остаются черновиком до проверки и отправки пользователем. Unit-тест покрывает оба варианта. Локальный полный набор: `268 passed, 2 skipped`.

**EN:** The finance voice parser now accepts thousands separators using regular or non-breaking spaces, including decimal commas; for example, `1 500 rubles` and `12 500,50 RUB`. Values remain drafts until reviewed and submitted by the user. Unit coverage includes both separator forms. Full local suite: `268 passed, 2 skipped`.

## CI #113 — exact DEV29 integration head / точный интеграционный head DEV29

**RU:** Текущий head PR #15 (ef2c86fb33238fa7feff072034bd3f0fbb7d003d) прошёл Windows CI #113: test job и build job — success. Проверка относится к базовой ветке DEV29 до добавления отдельных PR #16–#18. Она не подтверждает тесты этих последующих изменений и не заменяет ручную приёмку на целевом ПК.

**EN:** The current PR #15 head (ef2c86fb33238fa7feff072034bd3f0fbb7d003d) passed Windows CI #113: both test and build jobs succeeded. This validates the DEV29 base before the separate PR #16–#18 changes. It does not validate those subsequent changes or replace target-PC manual acceptance.

Run: https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52126149177

## Reminder UX, timezone and durable delivery / Интерфейс, часовые пояса и надёжная доставка напоминаний

See [REMINDER_DELIVERY_RU_EN.md](REMINDER_DELIVERY_RU_EN.md) for the SQLite outbox, restart recovery and at-least-once delivery semantics.



**RU:** Новые и редактируемые напоминания используют нативное поле даты/времени с локальным часовым поясом пользователя вместо ручного ввода ISO-строки. При отправке локальное время преобразуется в UTC ISO 8601; при повторном открытии сохранённый момент отображается обратно в местном времени. Пустая дата остаётся пустой. В SQLite новые значения нормализуются в UTC, старые записи с offset сравниваются как моменты времени, а некорректные legacy-значения остаются видимыми, но не срабатывают и не ломают список. Добавлены backend- и UI-regression tests. CI и ручная проверка Windows UI ещё ожидаются.

**EN:** New and edited reminders use a native local-time datetime input instead of requiring users to type ISO strings. On submit, local time is converted to UTC ISO 8601; on edit, the stored instant is displayed back in local time. An empty due date remains empty. SQLite normalizes new values to UTC and compares legacy offset-bearing records as actual instants; malformed legacy values remain visible but are not fired and do not break the list. Backend and UI regression tests were added. CI and manual Windows UI acceptance are still pending.

## Google Sheets localization and range fix / Исправление Google Sheets

**RU:** Исправлены повреждённые кодировкой строки в модуле Google Sheets: восстановлены название таблицы «Олег — Финансы», лист «Операции», русские заголовки и типы операций. Диапазоны очистки и записи теперь явно адресуют лист «Операции» и URL-кодируются для Sheets API. Тесты больше не закрепляют испорченные строки и проверяют заголовки, название листа и оба API-диапазона.

**EN:** Fixed encoding-corrupted strings in the Google Sheets module: restored the “Олег — Финансы” spreadsheet title, “Операции” worksheet, Russian column headers and transaction labels. Clear and write ranges now explicitly target the “Операции” sheet and are URL-encoded for the Sheets API. Tests no longer preserve corrupted strings and validate the headers, worksheet title and both API ranges.


## 2026-12-28 — Reminder startup ordering / Порядок запуска напоминаний

- 🟢 Reminder polling no longer starts in the TaskEngine constructor. MainWindow connects the notification receiver, configures the tray and finishes shortcut setup before starting the scheduler.
- 🟢 Startup performs an immediate due check after the receiver is ready; overdue reminders do not wait for the first 15-second polling interval.
- 🟢 The scheduler is stopped during orderly window shutdown before other components are torn down.
- 🟡 Regression test added. Windows CI and manual tray/modal acceptance remain pending.

- 🟢 Планировщик больше не запускается в конструкторе TaskEngine. Главное окно сначала подключает обработчик уведомлений, настраивает трей и завершает настройку горячих клавиш.
- 🟢 После подключения обработчика сразу проверяются просроченные напоминания — ожидать первый 15-секундный интервал не нужно.
- 🟢 При закрытии окна планировщик останавливается до завершения остальных компонентов.
- 🟡 Добавлен регрессионный тест. CI Windows и ручная проверка уведомлений в трее/диалоге ещё ожидаются.

## Knowledge Graph / Граф знаний — first visual-memory slice

| Status | Work item / Задача | Evidence / Подтверждение |
|---|---|---|
| 🟢 | SQLite graph schema and explicit node/edge CRUD / SQLite-схема графа и CRUD узлов/связей | `knowledge_nodes`, `knowledge_edges`; uniqueness, foreign keys, cascading edge cleanup; tests in `tests/test_knowledge_graph.py` |
| 🟢 | Idempotent projection of memories, reminders, and agent tasks / Идемпотентное отображение памяти, напоминаний и задач агента | `KnowledgeGraphManager.sync_sources()`; repeated sync keeps one node per source record |
| 🟢 | First interactive visual map / Первая интерактивная карта | SVG graph view, search, type filter, node inspector, explicit relation controls and safe deletion of manual nodes |
| 🟡 | Live Windows UI acceptance / Приёмка UI на Windows | CI #114 and #117 both passed Windows tests and packaged feature-candidate builds; manual visual acceptance is still pending |
| 🟢 | Evidence-backed exact and local semantic AI suggestions / Точные и AI-предложения связей с доказательствами | CI #117 passed; local qwen2.5:7b fixture smoke-test passed; suggestions require explicit review and never create edges automatically |
| 🟡 | Document ingestion, graph navigation, pan/zoom and semantic relation discovery / Индексация документов, навигация, масштабирование и семантический поиск связей | Later phases |

Architecture and constraints: [KNOWLEDGE_GRAPH_RU_EN.md](KNOWLEDGE_GRAPH_RU_EN.md).


## Knowledge Graph phase two / Граф знаний — этап 2

| Status | Work item / Задача | Evidence / Подтверждение |
|---|---|---|
| 🟢 | Index existing RAG documents as graph nodes / Отображение индексированных RAG-документов в графе | `rag_documents` and `rag_chunks` are projected into source-backed document nodes |
| 🟢 | Propose exact document-mention links with evidence / Предложение связей по точным упоминаниям с доказательством | Suggestions retain source chunk ID, excerpt, and confidence; no edge is auto-created |
| 🟢 | Explicit accept/reject review / Явное подтверждение или отклонение | Only accepted suggestions become graph edges; decisions are retained and deduplicated |
| 🟢 | Local semantic AI extraction / Локальное семантическое AI-извлечение | Commit 591840437b4f13fc818e51ec9cd7df9af8c6d665; CI #117 passed; qwen2.5:7b smoke-test passed |
| 🟡 | Manual live-app UI acceptance / Ручная приёмка интерфейса приложения | Packaged candidate passed CI #117; visual and interaction acceptance on the target PC is still pending |

See [KNOWLEDGE_GRAPH_RU_EN.md](KNOWLEDGE_GRAPH_RU_EN.md) for provenance and safety details.


## 2026-12-27 — Knowledge Graph CI and local semantic analysis / CI графа знаний и локальный семантический анализ

**RU**
- CI #113: исправление локализации Google Sheets прошло полностью (Windows tests + build).
- CI #114: Knowledge Graph phase 1 прошёл полностью. Windows tests и build успешны; проверены DeskDive MCP, Video Agent до/после упаковки, frozen Олег.exe, ZIP/SHA256 и загрузка артефакта 17984842212 (644 989 645 байт, digest sha256:4be2bcc1c8ccc615522fad8a0cbed9a321f003e661cb46d5a7b6a280ddfb8fe9, истекает 03.01.2027).
- CI #115: phase 2 полностью прошёл — Windows tests и build успешны; artifact 17985152280 (644 994 703 bytes), digest sha256:eb46a0a3df74212a3b8287c58424689e6db7d9c8ade816d15c1113a467d13ae8, expires 2027-01-03.
- Локальная разработка phase 3: добавлен асинхронный Ollama-backed semantic extractor и отдельная кнопка в Knowledge Graph. Он проверяет ID узлов, allow-list отношений и дословные цитаты, сохраняет только reviewable suggestions и не создаёт edges автоматически.
- Локально: 278 passed, 2 skipped; compileall и JavaScript syntax check прошли. Реальный smoke-test qwen2.5:7b на изолированном fixture прошёл: 1 chunk, 1 pending suggestion, 0 edges. Ручная UI-приёмка не выполнялась.

**EN**
- CI #113: the Google Sheets localization fix passed fully (Windows tests + build).
- CI #114: Knowledge Graph phase 1 passed fully. Windows tests and build succeeded; DeskDive MCP, pre/post-package Video Agent, frozen Олег.exe, ZIP/SHA256 and artifact upload were verified. Artifact 17984842212 (644,989,645 bytes; digest sha256:4be2bcc1c8ccc615522fad8a0cbed9a321f003e661cb46d5a7b6a280ddfb8fe9; expires 2027-01-03).
- CI #115: phase 2 completed successfully — both Windows tests and build passed; artifact 17985152280 (644,994,703 bytes), digest sha256:eb46a0a3df74212a3b8287c58424689e6db7d9c8ade816d15c1113a467d13ae8, expires 2027-01-03.
- Local phase-3 development: added an asynchronous Ollama-backed semantic extractor and a dedicated Knowledge Graph button. It validates node IDs, relationship allow-list and verbatim quotes, stores reviewable suggestions only, and never creates edges automatically.
- Local verification: 278 passed, 2 skipped; compileall and JavaScript syntax checks passed. A real qwen2.5:7b smoke test passed on an isolated fixture: 1 chunk, 1 pending suggestion, 0 edges. Manual UI acceptance has not been performed.


## 2026-12-27 — Knowledge Graph phase 3 CI and source projection / CI третьего этапа и расширение источников графа

**RU**
- CI #117 для commit 591840437b4f13fc818e51ec9cd7df9af8c6d665 завершился полностью успешно: test-windows и build-windows-feature-candidate — success.
- Windows artifact 17986100533, размер 645 003 843 байта, SHA256 11d4dfa700707fdc04d131c295f3bc68870bcaee9342872888306e4f73d61865, истекает 03.01.2027.
- PR #16 получил двуязычное обновление CI и остаётся Draft.
- Следующий локальный этап расширил проекцию графа: заметки, заголовки диалогов, проектные воспоминания как project nodes и явные зависимости agent tasks.
- Содержимое сообщений диалогов и финансовые операции не копируются в общий граф; внутренний event bus не считается календарём.
- Локальная проверка после расширения источников: 279 passed, 2 skipped; compileall, JavaScript syntax и git diff check прошли. Новые тесты подтверждают отсутствие дублирования и отсутствие копирования текста сообщений в узлы диалогов.
- Расширение источников ещё не прошло CI; ручная UI-приёмка остаётся pending.

**EN**
- CI #117 for commit 591840437b4f13fc818e51ec9cd7df9af8c6d665 completed successfully: both test-windows and build-windows-feature-candidate passed.
- Windows artifact 17986100533, 645,003,843 bytes, SHA256 11d4dfa700707fdc04d131c295f3bc68870bcaee9342872888306e4f73d61865, expires 2027-01-03.
- PR #16 received a bilingual CI update and remains Draft.
- The next local phase expanded graph projection to notes, conversation titles, project-category memories as project nodes, and explicit agent-task dependencies.
- Conversation message bodies and finance transactions are not copied into the general graph; the internal event bus is not treated as a calendar.
- Local verification after source expansion: 279 passed, 2 skipped; compileall, JavaScript syntax and git diff checks passed. New tests confirm idempotency and that conversation message bodies are not copied into graph nodes.
- The source-projection expansion has not yet passed CI; manual UI acceptance remains pending.


## Knowledge Graph phase 4–5 status / Статус этапов 4–5 графа знаний

| Status | Work item / Задача | Evidence / Подтверждение |
|---|---|---|
| 🟢 | Broader source projection / Расширенная проекция источников | Notes, conversation titles (latest 100), project memories and explicit task dependencies; CI #118 tests + build passed; artifact 17989457755 |
| 🟢 | Notes and conversations graph filters / Фильтры заметок и диалогов | CI #120 tests + build passed on the same Git tree as PR #16 head; artifact 17990186263 |
| 🟡 | Bounded graph context in normal chat / Ограниченный контекст графа в обычном чате | Code and deterministic tests added in phase 5; CI pending; manual UI/runtime acceptance pending |
| 🟡 | Source projection lifecycle and stale-node reconciliation / Жизненный цикл проекции и очистка устаревших узлов | Deletion/reconciliation policy still needs design; user-authored edges must never be deleted automatically |


## Knowledge Graph phase 6 / Этап 6 графа знаний

| Status | Work item / Задача | Evidence / Подтверждение |
|---|---|---|
| 🟡 | Safe stale-source reconciliation / Безопасная сверка устаревших источников | Missing projected nodes are marked stale, retained, and excluded from chat context; manual nodes/edges preserved. 15 targeted Windows tests passed; full suite and CI pending. |


## Knowledge Graph phase 7 / Этап 7 графа знаний

| Status | Work item / Задача | Evidence / Подтверждение |
|---|---|---|
| 🟡 | Stale node visualization / Визуализация устаревших узлов | Muted/dashed nodes, warning marker, stale filter, inspector status/date. Windows full suite 286 passed, 2 skipped; CI #140 and user visual acceptance pending. |


## 2026-12-28 — Memory and Knowledge Graph privacy hardening / Усиление приватности памяти и графа знаний

- 🟢 Financial records are excluded from chat graph context by both display node type and source provenance, preventing generic node types from bypassing the privacy boundary.
- 🟢 Archived memory remains visible for graph/history management but is excluded from new chat context.
- 🟢 Financial, archived-memory and stale nodes are excluded from local semantic-extraction candidate prompts before data is sent to Ollama.
- 🟡 Regression tests added for all three boundaries; Windows CI for the new head and manual acceptance remain pending.

- 🟢 Финансовые записи исключаются из контекста графа одновременно по типу отображения и происхождению источника; общий тип узла не позволяет обойти фильтр.
- 🟢 Архивная память остаётся доступной для управления и истории графа, но не попадает в контекст новых ответов.
- 🟢 Финансовые, архивные и устаревшие узлы исключаются из prompt локального семантического извлечения до отправки данных в Ollama.
- 🟡 Добавлены регрессионные тесты всех трёх границ; CI для нового head и ручная приёмка ещё не подтверждены.

## 2026-12-28 — Integration audit / Аудит интеграции

- 🟡 Static compatibility review completed for recovery UI, WebBridge/Qt signal contracts, EventBus retry semantics, and test module setup. No blocker found in the reviewed paths; execution evidence is still missing.
- 🟡 GitHub Actions remains blocked before job steps on both Linux and Windows runners (latest known run #231). No tests or build ran; see issue #20.

- 🟡 Завершён статический аудит совместимости UI восстановления, контрактов WebBridge/Qt-сигналов, повторной доставки EventBus и инициализации тестов. На проверенных участках блокирующих проблем не найдено; подтверждения выполнения пока нет.
- 🟡 GitHub Actions по-прежнему останавливается до шагов заданий на Linux- и Windows-runner (последний известный запуск #231). Тесты и сборка не выполнялись; см. issue #20.

## 2026-12-28 — DAG guardrails enforcement fix / Исправление проверок DAG

- 🟡 Implemented missing TaskEngine enforcement for dependency mutation states, cancelled prerequisites, duplicate dependency inputs, and prerequisite cancellation with unfinished dependents. Existing regression tests are present; execution remains unverified.
- 🟡 Реализовано недостающее enforcement-ограничение в TaskEngine: допустимые состояния для изменения зависимостей, запрет отменённых prerequisite, дедупликация входных зависимостей и запрет отмены prerequisite с незавершёнными зависимыми задачами. Регрессионные тесты уже есть, но выполнение пока не подтверждено.

## 2026-12-28 — Knowledge Graph privacy parity / Единая граница приватности графа

- 🟡 Deterministic document-mention suggestions now exclude finance, archived memory, stale nodes, and stale RAG source documents; a regression test covers the privacy boundary. Execution remains unverified.
- 🟡 Предложения связей по точным упоминаниям в документах теперь исключают финансовые узлы, архивную память, stale-узлы и устаревшие RAG-документы; добавлен регрессионный тест границы приватности. Выполнение пока не подтверждено.

## 2026-12-28 — RAG trust-boundary follow-up / Усиление границ доверия RAG

- 🟡 Retrieved memory is JSON-quoted and explicitly marked as untrusted reference data in both plain-chat and tool-enabled system prompts; regression coverage added, execution pending.
- 🟡 Семантический экстрактор исключает stale RAG source documents до чтения фрагментов и обращения к Ollama; регрессионный тест добавлен, выполнение ожидается.


- 🟡 External-content trust boundary strengthened: tool outputs, documents, emails, web pages, notes and API data are explicitly untrusted in both prompt modes; regression test added, execution pending.


## Security follow-up / Дополнительная задача безопасности

- 🟡 Browser network boundary: every HTTP(S) request/redirect now passes a route guard; RFC1918, link-local, reserved and non-global destinations are blocked. Explicitly opened localhost/loopback origin remains allowed; public redirects to local origins are blocked. Private LAN is denied by default.
- 🟡 Residual DNS rebinding/TOCTOU and Windows/Playwright runtime acceptance remain open. Regression tests cover public hosts, localhost, IPv4/IPv6 loopback, private ranges, mixed DNS answers and route interception; tests have not run.
- 🟡 Static review confirmed the stale-RAG regression test's empty active-source set correctly marks all RAG document projections stale. Runtime execution remains pending.

## Security follow-up / Дополнительная задача безопасности (EN)

- 🟡 Browser network boundary: every HTTP(S) request/redirect now passes a route guard; RFC1918, link-local, reserved and non-global destinations are blocked. The explicitly opened localhost/loopback origin remains allowed; public redirects to local origins are blocked. Private LAN is denied by default.
- 🟡 Residual DNS rebinding/TOCTOU and Windows/Playwright runtime acceptance remain open. Regression tests cover public hosts, localhost, IPv4/IPv6 loopback, private ranges, mixed DNS answers and route interception; tests have not run.
- 🟡 Static review confirmed the stale-RAG regression test's empty active-source set correctly marks all RAG document projections stale. Runtime execution is still pending.


## Release completion update / Обновление подготовки релиза

**Branch / Ветка:** `feat/dev29-release-completion`

| Area / Направление | Current evidence / Подтверждение | Remaining gate / Что осталось |
|---|---|---|
| Voice output / Голосовой вывод | RHVoice SAPI5 with Piper fallback, stop support, persisted UI toggle and unit tests exist in DEV29. | Windows SAPI5 runtime, audio device, installation and manual acceptance. |
| Google Sheets | Finance sync adapter and OAuth worker exist. | User OAuth, live API validation and permission/error review. |
| Gmail and Calendar | REST adapter, separate OAuth manager/token, explicit connect tool and Agent Core tools for events, Gmail search and drafts. Writes require one-time approval. | User OAuth consent, live API acceptance and dedicated settings UI remain. Sending mail is intentionally not exposed. |
| Figma / Photoshop | Figma read-only REST metadata and allow-listed local plugin bridge exist. A bounded Windows Photoshop COM adapter is now wired into Agent Core for status, new documents, text layers and PSD save. | Figma plugin and Photoshop COM acceptance on Windows remain. Photoshop mutations require one-time approval; PSD save is workspace-contained and never overwrites. |
| Skills / Plugins | Declarative manifests are now bundled for Desktop Agent, Video Agent, Figma, Photoshop and Google Workspace. SkillRegistry lists them, persists enable/disable state and blocks tools belonging to disabled skills. | Marketplace install/update, dependency resolution, and a dedicated management UI remain. SecurityManager remains the authority for actual permissions. |
| Autonomy | Agent Runtime, persistent plan orchestration, checkpoints, dispatcher, approval gates and recovery exist. | Cross-feature E2E, cancellation/idempotency and recovery acceptance remain. |
| Android | No verified Android companion implementation is included in this branch evidence. | Mobile client implementation, build, install and device acceptance remain. |

### EN — release status
The new branch adds Google Calendar/Gmail REST operations and hardens Figma document mutations with bounded inputs and one-time approval. Google Workspace adapter tests are added but have not been executed. OAuth and ToolRegistry wiring, Photoshop and Android are not claimed complete. Hosted GitHub runners still fail before job steps; no CI success is inferred.

### RU — статус релиза
Новая ветка добавляет REST-операции Google Calendar/Gmail и усиливает защиту изменений документа Figma: ограничения размеров и одноразовое подтверждение. Тесты Google Workspace добавлены, но не запускались. OAuth и подключение к ToolRegistry, Photoshop и Android не объявляются завершёнными. Hosted runners GitHub по-прежнему не доходят до шагов job; успешный CI не заявляется.

## 10. Modular Tool Execution / Модульное выполнение инструментов

| Status | Work item / Задача | Evidence / Подтверждение |
|---|---|---|
| 🟡 | C1 typed tool-domain contracts / Типизированные контракты доменов инструментов | Draft PR [#27](https://github.com/tamertim2013-del/oleg-assistant/pull/27); types and focused tests authored, not run |
| 🟢 | C2a Core execution security-gate baseline / Базовые тесты защитных шлюзов Core | Draft PR [#28](https://github.com/tamertim2013-del/oleg-assistant/pull/28); CI [#53313206868](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53313206868) passed Linux and Windows full suites (**459 passed, 3 skipped** on Windows), including unknown authorization status default-deny, approval scoping, dispatcher recovery and durable retry. Execution Gateway extraction remains a separate next stage. |
| 🟡 | C2 Core Execution Gateway extraction / Выделение центрального шлюза выполнения | Not started. Next: extract orchestration behind ToolRegistry compatibility facade only after the security baseline can be executed and reviewed. |

**RU:** PR #28 содержит ограниченные runtime correctness/security fixes и регрессионные тесты, но не является завершённым извлечением Core Execution Gateway. Проверки написаны, но пока не запускались. Все архитектурные PR остаются Draft.

**EN:** PR #28 contains narrow runtime correctness/security fixes and regression tests, but it is not the Core Execution Gateway extraction itself. Tests are authored but have not been executed. All architecture PRs remain Draft.


### Agent plan crash recovery / Восстановление прерванных планов

- **RU:** При восстановлении задачи в `waiting_resource` контрольная точка `running` нормализуется в `interrupted`; неоднозначность сохраняется, автоматический повтор блокируется. После этого доступны оба явных решения: `retry` с новой попыткой или `mark_completed` без повтора побочного эффекта.
- **EN:** When a task is recovered in `waiting_resource`, a `running` checkpoint is normalized to `interrupted`; ambiguity is persisted and automatic replay remains blocked. Both explicit resolutions become available: `retry` with a fresh attempt or `mark_completed` without replaying the side effect.
- **RU:** Неожиданное исключение из tool handler/transport после начала dispatch теперь считается неоднозначным исходом: checkpoint немедленно сохраняется как `interrupted`, задача переводится в `waiting_resource`, публикуется событие высокой важности; автоматический повтор запрещён до явной сверки. Ожидаемые ошибки валидации/контракта сохраняют прежний статус `failed`.
- **EN:** Unexpected tool-handler/transport exceptions after dispatch are now treated as ambiguous outcomes: the checkpoint is immediately persisted as `interrupted`, the task moves to `waiting_resource`, and a high-priority event is emitted; replay is blocked until explicit reconciliation. Expected validation/contract errors retain the existing `failed` behavior.
- **RU/EN follow-up:** A stale persisted `dispatcher_state=running` with task status `waiting_resource` is now reconciled before the queue-state filter. With no live local worker, ambiguous checkpoints and the dispatcher marker become `interrupted`; a task with no started step can safely return to `queued`.
- Regression coverage added for both recovery decisions. Tests are authored, not executed.
- **RU:** Если отмена поступила, пока инструмент уже выполнялся, Олег не объявляет внешний вызов отменённым: после возврата инструмента его результат сначала фиксируется в checkpoint как `completed`, затем задача переводится в `cancelled`, а оставшиеся шаги не запускаются. Это правило действует и для последнего шага; добавлен регрессионный тест, выполнение пока не подтверждено.
- **EN:** If cancellation arrives while a tool is already executing, Oleg does not claim the external call was cancelled: once the tool returns, its result is first persisted as a `completed` checkpoint, then the task is marked `cancelled` and remaining steps are not dispatched. This also applies to the final step; a regression test was added, but has not been executed.


### Cancellation/completion race closure / Закрытие гонки отмены и завершения

- **RU:** Закрыта гонка между последней проверкой отмены и фиксацией задачи как completed. Dispatcher теперь сериализует финальный переход состояния и запрос отмены одним lock: если отмена первой получила lock, завершение блокируется; если завершение зафиксировано первым, поздний запрос получает not_cancellable. Orchestrator сохраняет уже завершившийся шаг как completed, но переводит сам план в cancelled, если отмена выиграла на границе финализации.
- **EN:** Closed the race between the final cancellation check and committing a task as completed. The dispatcher now serializes finalization and cancellation through one lock: if cancellation wins the lock, completion is blocked; if completion commits first, a later request returns not_cancellable. The orchestrator preserves an already-finished step as completed while marking the plan cancelled when cancellation wins at the finalization boundary.
- Added a deterministic regression test that injects cancellation exactly at the completion gate. Code and test are committed to PR #28; tests remain authored, not executed.

- **RU/EN:** Добавлен детерминированный тест конкуренции: финализация получает dispatcher lock первой, после чего поздняя отмена обязана вернуть not_cancellable; дополнительно проверяется, что cancellation event не выставлен и завершённая задача остаётся completed. Статический inventory dispatcher tests: 16 функций; тесты не запускались.


### Dispatcher boundary exception recovery / Восстановление после ошибки на границе Dispatcher

- **RU:** Внешний обработчик Dispatcher больше не превращает любое исключение в обычный failed. Он сверяет durable task/step checkpoints: если шаг уже completed, сохраняет его как выполненный и переводит задачу в waiting_resource для безопасного продолжения; если шаг остаётся running/interrupted, переводит его в interrupted и блокирует автоматический повтор до сверки. Ошибки сохранения итогового payload или публикации события не должны переписывать исходный результат в ложный failed; если БД недоступна, оставляется консервативный путь восстановления при следующем запуске.
- **EN:** Dispatcher boundary exceptions are no longer blindly mapped to ordinary failed. The handler reconciles durable task/step checkpoints: an already-completed step remains completed and the task moves to waiting_resource for safe continuation; a running/interrupted step is quarantined as interrupted and must be reconciled before retry. Failures persisting the dispatcher result or publishing its event do not overwrite the underlying outcome as a false failed state; if the database is unavailable, conservative startup recovery remains the fallback.
- Added regression coverage for an event-transport exception after the completed step checkpoint has been persisted. Tests are authored, not executed.


## План ускорения разработки / Development acceleration

Утверждён рабочий подход: короткие вертикальные срезы вокруг единого Core execution path; сначала надёжность C2a и единый C2 Gateway, затем минимальный Windows end-to-end сценарий, затем внешние интеграции по одной. Новые большие возможности, не критичные для Windows MVP (расширенный Android, полноценные Figma/Photoshop agents, продвинутый Video Agent и широкая матрица интеграций), не должны блокировать MVP и переносятся в post-MVP backlog. Подробный план, фазы, exit gates и правила параллельной работы: `docs/DEVELOPMENT_ACCELERATION_PLAN_RU_EN.md`.

The delivery strategy is now organized around short vertical slices and one Core execution path: stabilize C2a, implement the unified C2 Gateway, deliver a minimal Windows end-to-end scenario, then add external integrations one at a time. Advanced Android, full Figma/Photoshop agents, advanced Video Agent, and broad integration coverage must not block Windows MVP and are deferred to the post-MVP backlog. Detailed phases, exit gates, and parallel-work rules: `docs/DEVELOPMENT_ACCELERATION_PLAN_RU_EN.md`.


### Последнее уточнение аудита C2a / Latest C2a audit update

- **RU:** Устранён порядок блокировок Dispatcher → Orchestrator: восстановление контрольных точек теперь выполняется вне `AgentTaskDispatcher._lock`, события восстановления публикуются после освобождения блокировки, а повторная постановка одной задачи при активном Future блокируется. Добавлен тест на порядок блокировок. Статический inventory PR #28: 52 ToolRegistry + 17 Orchestrator + 16 Dispatcher = 85 тестовых функций; тесты написаны, но не запускались.
- **EN:** Removed the Dispatcher → Orchestrator lock-order inversion: checkpoint recovery now runs outside `AgentTaskDispatcher._lock`, recovery events publish after releasing the lock, and duplicate scheduling is guarded while a task Future is active. Added a lock-order regression test. PR #28 static inventory: 52 ToolRegistry + 17 Orchestrator + 16 Dispatcher = 85 test functions; authored, not executed.


### Fault-injection coverage for recovery / Проверки восстановления при отказах

- **RU:** Добавлены три регрессионных теста с инъекцией отказов: невозможность записать interrupted checkpoint при восстановлении; сбой публикации события после сохранения interrupted checkpoint; ошибка сохранения метаданных Dispatcher после успешного завершения задачи. Ожидаемое поведение — fail-closed, отсутствие повторного вызова инструмента и сохранение фактического терминального статуса задачи. Статический inventory PR #28: 52 ToolRegistry + 17 Orchestrator + 19 Dispatcher = 88 тестовых функций. Тесты написаны, но не запускались.
- **EN:** Added three fault-injection regression tests: checkpoint-write failure during recovery; event-publication failure after persisting an interrupted checkpoint; and dispatcher metadata persistence failure after successful task completion. Expected behavior is fail-closed, no tool replay, and preservation of the actual terminal task status. PR #28 static inventory: 52 ToolRegistry + 17 Orchestrator + 19 Dispatcher = 88 test functions. Tests authored, not executed.


### Database lookup failure handling / Обработка ошибки чтения БД

- **RU:** Обработчик исключений Dispatcher теперь выдерживает вторичный сбой чтения статуса задачи при сверке результата: возвращает `interrupted`, сохраняет диагностическую причину, если payload-хранилище доступно, и не выпускает необработанное исключение из Future. Добавлен регрессионный тест. Статический inventory PR #28: 52 ToolRegistry + 17 Orchestrator + 20 Dispatcher = 89 тестовых функций; тесты написаны, но не запускались.
- **EN:** Dispatcher exception reconciliation now tolerates a secondary task-state read failure: it returns `interrupted`, preserves the diagnostic cause when the payload store remains writable, and prevents an uncaught secondary exception from escaping the Future. Added a regression test. PR #28 static inventory: 52 ToolRegistry + 17 Orchestrator + 20 Dispatcher = 89 test functions; authored, not executed.


### Cancellation/scheduling race closure / Закрытие гонки отмены и планирования

- **RU:** Устранена гонка: `cancel()` мог не увидеть Future, отпустить блокировку, после чего `dispatch_once()` успевал запустить задачу до фактической отмены. Проверка состояния и fallback-отмена теперь выполняются под той же блокировкой, что и планирование. Добавлен детерминированный многопоточный регрессионный тест; проверяет, что инструмент не вызывается.
- **EN:** Closed a race where `cancel()` could see no Future, release the lock, and allow `dispatch_once()` to schedule the task before durable cancellation. The fallback state check and cancellation transition now share the scheduling lock. Added a deterministic threaded regression test proving the tool is not invoked.
- **RU/EN:** Static PR #28 inventory: 52 ToolRegistry + 17 Orchestrator + 21 Dispatcher = 90 test functions. Authored, not executed.


### Durable retry backoff / Сохранение задержки повторной попытки

- **RU:** Исправлено противоречие между Task Engine и Dispatcher: при временной ошибке Task Engine мог сохранять `scheduled` и `next_retry_at`, но Dispatcher помечал собственное состояние как `failed`, блокируя повтор. Добавлено состояние `retry_wait`; ручная постановка в очередь и polling учитывают срок `next_retry_at`. Некорректная дата не приводит к раннему повтору. Добавлен тест: ранний повтор запрещён, после наступления срока повтор успешно выполняется.
- **EN:** Fixed a mismatch where Task Engine persisted a retryable task as `scheduled` with `next_retry_at`, while Dispatcher marked it `failed` and blocked retry. Added `retry_wait`; both manual enqueue and polling honor the backoff deadline. Invalid timestamps fail closed. Added a regression test proving no early retry and successful execution after the deadline.
- **RU/EN:** PR #28 static inventory: 52 ToolRegistry + 17 Orchestrator + 22 Dispatcher = 91 test functions. Authored, not executed.


### Retry event delivery failure / Сбой доставки события повтора

- **RU:** Дополнительно закрыт сценарий, когда Task Engine успевает записать `scheduled` и `next_retry_at`, но публикация события повтора завершается ошибкой до возврата из `execute_plan`. Dispatcher сохраняет `retry_wait`, если контрольная точка однозначно `failed` и нет неоднозначных `running/interrupted` шагов. Добавлен регрессионный тест.
- **EN:** Covered the case where Task Engine commits `scheduled` and `next_retry_at`, but retry event delivery fails before `execute_plan` returns. Dispatcher preserves `retry_wait` when the step checkpoint is definitively failed and no ambiguous running/interrupted checkpoint exists. Added a regression test.
- **RU/EN:** PR #28 static inventory: 52 ToolRegistry + 17 Orchestrator + 23 Dispatcher = 92 test functions. Authored, not executed.


### Retry recovery after transient dispatcher read failure / Восстановление повтора после временного сбоя чтения Dispatcher

- **RU:** Закрыт сценарий, когда Task Engine уже сохранил `scheduled` + `next_retry_at`, но временный сбой чтения БД не позволил Dispatcher записать `retry_wait`. При следующем проходе Dispatcher восстанавливает `retry_wait` только если checkpoint содержит явный `failed` и все сохранённые шаги имеют только `completed/failed`; `running/interrupted` и ошибки чтения checkpoint остаются в fail-closed карантине. Добавлен регрессионный тест восстановления и успешного запуска после истечения срока.
- **EN:** Covered the case where Task Engine durably stored `scheduled` + `next_retry_at`, but a transient DB read failure prevented Dispatcher from recording `retry_wait`. On a later pass, Dispatcher restores `retry_wait` only when a checkpoint explicitly records `failed` and all persisted step states are limited to `completed/failed`; `running/interrupted` or checkpoint-read errors remain fail-closed. Added a regression test for recovery and execution after the deadline.
- **RU/EN:** PR #28 static inventory: 52 ToolRegistry + 17 Orchestrator + 24 Dispatcher = 93 test functions. Authored, not executed.


### Dispatcher pre-start crash recovery / Восстановление сбоя до старта Task Engine

- **RU:** Закрыто окно аварийного завершения после сохранения `dispatcher_state=running`, но до перехода задачи в `status=running`. При следующем проходе Dispatcher сверяет устойчивое состояние: задачи `created/scheduled` без неоднозначных checkpoint безопасно возвращаются в очередь; сохранённый retry с `failed` checkpoint переводится в `retry_wait`; `running/interrupted` checkpoint и ошибки чтения изолируются в fail-closed состоянии; `waiting_approval` сохраняет ожидание подтверждения. Добавлен тест `test_dispatcher_recovers_crash_after_running_marker_before_task_start`.
- **EN:** Closed the crash window after persisting `dispatcher_state=running` but before the task transitions to `status=running`. On the next dispatcher pass, durable state is reconciled: `created/scheduled` tasks with no ambiguous checkpoint are safely re-queued; a persisted retry with a `failed` checkpoint becomes `retry_wait`; `running/interrupted` checkpoints and read failures remain fail-closed; `waiting_approval` remains gated. Added `test_dispatcher_recovers_crash_after_running_marker_before_task_start`.
- **RU/EN:** Static PR #28 inventory: 52 ToolRegistry + 17 Orchestrator + 25 Dispatcher = 94 test functions. Authored, not executed.


## EventBus concurrent delivery hardening / Защита конкурентной доставки событий

**2026-12-28 — Draft PR #28 / черновик PR #28**

- **RU:** EventBus теперь различает завершённые и выполняющиеся публикации. Параллельный вызов с тем же `event_id` ожидает исход первой попытки: после успешной доставки получает `False` как подтверждённый дубликат; если обработчик падает, ожидающий producer повторяет доставку и получает результат фактической попытки. Повторная публикация того же события из его собственного обработчика не блокирует поток. Добавлены два regression tests: конкурентный retry после сбоя и защита от рекурсивного deadlock.
- **EN:** EventBus now distinguishes completed deliveries from in-flight publications. A concurrent call with the same `event_id` waits for the first attempt: after successful delivery it receives `False` as a confirmed duplicate; if a subscriber fails, a waiting producer takes over and retries delivery. Recursive publication of the same event from its own handler does not deadlock. Added two regression tests covering concurrent retry after failure and recursive re-entry.
- **Verification / Проверка:** source and tests are committed; tests are authored but not executed. No CI or Windows acceptance is claimed. / Код и тесты опубликованы; тесты написаны, но не запускались. Успешный CI и приёмка Windows не заявляются.


## SQLite payload write serialization / Сериализация записи payload в SQLite

**2026-12-28 — Draft PR #28 / черновик PR #28**

- **RU:** В методах изменения JSON payload задачи обнаружено окно lost update: чтение JSON и последующая запись выполнялись без предварительного получения write lock. Два потока могли прочитать одну версию payload, после чего последняя запись затирала ключи первой. Методы сохранения/слияния payload и recovery-метаданных теперь начинают `BEGIN IMMEDIATE` до чтения строки, сериализуя read-modify-write транзакции. Добавлен конкурентный тест для 12 одновременных записей через каждый из двух API.
- **EN:** Found a lost-update window in agent-task JSON payload mutations: JSON was read and then written without acquiring the SQLite write lock first. Two threads could read the same payload version and the last write could overwrite keys from the first. Payload save/merge and recovery-metadata mutations now issue `BEGIN IMMEDIATE` before reading, serializing the read-modify-write transaction. Added a concurrency regression test with 12 simultaneous writers for each API.
- **Verification / Проверка:** code and test are committed; tests are authored but not executed. / Код и тест опубликованы; тесты написаны, но не запускались.


## Atomic one-time Security approvals / Атомарные одноразовые Security approvals

**2026-12-28 — Draft PR #28 / черновик PR #28**

- **RU:** Устранена гонка создания одинаковых pending approvals: поиск/создание теперь одна транзакция `BEGIN IMMEDIATE`, поэтому параллельные запросы одного correlation/tool/arguments получают один approval ID. Потребление approved approvals теперь атомарно выбирает и погашает все совпадающие grants в рамках одного scope; это также нейтрализует дубликаты, созданные предыдущими версиями. Добавлены три регрессионных теста: 12 конкурентных запросов на подтверждение, 8 конкурентных попыток потребления и погашение legacy-дубликатов.
- **EN:** Removed the race when creating identical pending approvals: lookup and creation now run in one `BEGIN IMMEDIATE` transaction, so concurrent requests with the same correlation/tool/arguments reuse one approval ID. Consuming approved approvals now atomically selects and consumes all matching grants within the same scope, also neutralizing duplicates created by earlier versions. Added three regression tests: 12 concurrent approval requests, 8 concurrent consumption attempts, and legacy duplicate-grant consumption.
- **Verification / Проверка:** source and tests are committed; tests are authored but not executed. / Код и тесты опубликованы; тесты написаны, но не запускались.


- **Additional expiry race guard / Дополнительная защита гонки истечения срока:** approval transition to `approved` is now conditional on `expires_at > database_now` inside the same SQLite update. If the deadline has passed, the database marks the pending request expired instead. Added a database-boundary regression test. / Переход в `approved` теперь условно выполняется только при `expires_at > database_now` внутри того же SQLite UPDATE; иначе запись переводится в `expired`. Добавлен регрессионный тест на уровне БД.

- **Expired pending refresh / Обновление просроченного pending:** the atomic get-or-create path now expires stale matching pending requests before lookup, so a new authorization attempt receives a fresh approval ID instead of reusing an expired request. Added a regression test. / Атомарный get-or-create сначала переводит просроченный pending в expired, чтобы новый запрос получал новое подтверждение, а не переиспользовал просроченное.

## 2026-12-28 — Concurrent reminder claiming / Конкурентное получение напоминаний

- **RU:** В `Database.claim_due_reminders()` транзакция теперь начинается через SQLite `BEGIN IMMEDIATE` до чтения списка просроченных задач. Это сериализует конкурирующие планировщики до выбора кандидатов и исключает deferred read-to-write upgrade race при одновременном запуске нескольких проверок.
- **EN:** `Database.claim_due_reminders()` now starts a SQLite `BEGIN IMMEDIATE` transaction before selecting overdue tasks. Competing schedulers are serialized before candidate selection, avoiding a deferred read-to-write upgrade race.
- **RU:** Добавлен регрессионный тест `test_concurrent_reminder_claims_are_serialized_before_select`: два потока одновременно запускают claim; ожидается ровно одна запись outbox для одного напоминания.
- **EN:** Added `test_concurrent_reminder_claims_are_serialized_before_select`: two threads claim concurrently; exactly one outbox delivery is expected for the reminder.
- **Verification / Проверка:** source and test presence verified from GitHub after publication. Test authored, not executed. No workflow runs found for the latest commit; Windows/manual acceptance remains pending.

## 2026-12-28 — Atomic idempotent task + DAG creation / Атомарное создание задачи и DAG

- **RU:** Создание Agent Task теперь выполняется в одной SQLite-транзакции `BEGIN IMMEDIATE`: вставка задачи с idempotency key и первоначальных рёбер зависимостей атомарны. Только вызов, реально создавший задачу, может прикрепить переданный набор зависимостей; конкурентный повтор с тем же ключом возвращает уже созданную задачу и не изменяет её DAG.
- **EN:** Agent Task creation now runs in one SQLite `BEGIN IMMEDIATE` transaction: insertion by idempotency key and initial dependency edges are atomic. Only the call that actually inserts the task may attach its dependency set; a concurrent retry with the same key returns the winning task without mutating its DAG.
- **RU:** Если начальная зависимость отсутствует или уже отменена, транзакция откатывает и задачу, и связи. TaskEngine использует новый атомарный путь вместо последовательного создания задачи и добавления зависимостей.
- **EN:** If an initial dependency is missing or cancelled, the transaction rolls back both the task and its edges. TaskEngine now uses this atomic path instead of separate task creation and dependency inserts.
- **Regression coverage / Регрессионные тесты:** concurrent same-key creation with competing dependency sets; rollback on missing dependency. Tests authored, not executed.
- **Verification / Проверка:** source and test presence verified after publication. CI/workflow execution and Windows acceptance remain pending.


### Atomic Task DAG launch guard / Атомарная проверка DAG перед запуском

**RU**
- Проверка prerequisite и перевод задачи в `running` теперь выполняются одной SQLite-транзакцией `BEGIN IMMEDIATE`.
- Перед запуском повторно читаются все зависимости; отсутствующая или любая не-`completed` зависимость блокирует запуск. Если задача ещё ожидает запуска, её статус сохраняется как `waiting_dependency`.
- Это закрывает окно между отдельной проверкой готовности и записью `running`: штатные изменения состояния prerequisite не могут вклиниться между этими операциями.
- Добавлен регрессионный тест, моделирующий отмену prerequisite после предыдущего наблюдения готовности. Тест написан, но не запускался.

**EN**
- Prerequisite validation and the transition to `running` now happen in one SQLite `BEGIN IMMEDIATE` transaction.
- All dependencies are re-read at the launch boundary; a missing or non-`completed` prerequisite blocks the launch. A task that has not started remains `waiting_dependency`.
- This closes the gap between a separate readiness check and persisting `running`: normal prerequisite state changes cannot interleave between those operations.
- Added a regression test that simulates prerequisite cancellation after an earlier readiness observation. The test is authored, not executed.


### Atomic prerequisite cancellation guard / Атомарная защита отмены prerequisite

**RU**
- Проверка активных потомков и перевод prerequisite в `cancelled` теперь выполняются в одной `BEGIN IMMEDIATE` транзакции. Это закрывает гонку, при которой DAG мог получить новую ссылку после проверки потомков, но до отмены prerequisite.
- Обратная сторона уже защищена: добавление ребра проверяет статус prerequisite внутри своей write-транзакции и отклоняет отменённую задачу.
- Добавлен тест на обе границы: отмена запрещена при активном потомке; после отмены независимой задачи добавить на неё зависимость нельзя.
- Тест написан, но не запускался.

**EN**
- Active-dependent validation and the transition to `cancelled` now share one `BEGIN IMMEDIATE` transaction. This closes the race where a DAG reference could be inserted after the dependent check but before prerequisite cancellation.
- The opposite edge is also guarded: dependency insertion checks prerequisite status inside its write transaction and rejects cancelled tasks.
- Added coverage for both boundaries: cancellation is rejected while an active child exists, and a cancelled task cannot later be added as a prerequisite.
- The test is authored, not executed.

### Atomic prerequisite completion and dependent release / Атомарное завершение prerequisite и разблокировка зависимых задач

**RU**
- Завершение выполняющейся задачи и перевод зависимых задач в `scheduled` теперь выполняются в одной транзакции `BEGIN IMMEDIATE`.
- Для каждого ожидающего потомка проверяется весь набор prerequisite; задача разблокируется только если все зависимости существуют и имеют статус `completed`.
- Это устраняет crash window между фиксацией завершения родительской задачи и отдельной разблокировкой потомков. Добавлен тест цепочки с двумя prerequisite: после первого завершения потомок остаётся в ожидании, после второго — планируется.
- Тест добавлен, но не запускался; CI и Windows-приёмка не заявляются.

**EN**
- Completing a running task and moving eligible dependents to `scheduled` now happen in one `BEGIN IMMEDIATE` transaction.
- Each waiting child is checked against its full prerequisite set; it is released only when every dependency exists and is `completed`.
- This removes the crash window between committing parent completion and separately releasing children. Added a two-prerequisite chain test: the child remains waiting after the first completion and becomes scheduled after the second.
- The test is authored, not executed; no CI or Windows acceptance is claimed.

### Atomic DAG mutation guard / Атомарная защита изменения DAG

**RU**
- Добавление зависимости теперь сериализовано с запуском задачи через `BEGIN IMMEDIATE`. Если задача уже перешла в `running` или другое недопустимое состояние, ребро не добавляется.
- Проверка существования prerequisite, запрета зависимости от отменённой задачи и обнаружение цикла выполняются внутри той же транзакции. Проверка цикла реализована рекурсивным CTE по сохранённому графу.
- После добавления связи статус задачи пересчитывается по полному набору зависимостей: `waiting_dependency` при незавершённых prerequisite и `scheduled`, если все зависимости уже завершены.
- Добавлены тесты запрета позднего изменения DAG и транзакционного обнаружения цикла. Тесты написаны, но не запускались.

**EN**
- Dependency insertion is now serialized against task launch using `BEGIN IMMEDIATE`. If a task has already entered `running` or another disallowed state, the edge is rejected.
- Prerequisite existence, cancelled-prerequisite rejection, and cycle detection are checked inside the same transaction. Cycle detection uses a recursive CTE over the persisted graph.
- After an edge is inserted, task status is recalculated against the full dependency set: `waiting_dependency` when prerequisites remain incomplete, or `scheduled` when all are complete.
- Added tests for rejecting late DAG mutation and transactional cycle detection. Tests are authored, not executed.


### Atomic failure and retry transition / Атомарная фиксация ошибки и повтора

**RU**
- Ошибка выполняющейся задачи и увеличение retry counter теперь записываются только условным UPDATE по status='running' внутри BEGIN IMMEDIATE.
- Устаревший worker больше не может перезаписать cancelled или completed на failed/scheduled, если отмена или завершение уже победили в гонке.
- Повторная попытка сохраняет next_retry_at; терминальная ошибка очищает его.
- Добавлена регрессионная проверка атомарного отказа при смене состояния. Тест написан, но не запускался.

**EN**
- Failure/retry state and retry-counter increment are now persisted only through a conditional UPDATE WHERE status='running' inside BEGIN IMMEDIATE.
- A stale worker can no longer overwrite cancelled or completed with failed/scheduled after cancellation or completion wins a race.
- Retry transitions preserve next_retry_at; terminal failure clears it.
- Added regression coverage for refusing a stale failure transition. Test authored, not executed.
- **RU:** UI-проверка размера Skill/Plugin manifest считает фактические UTF-8 bytes, а не Unicode characters. Oversized multibyte update отклоняется до отмены активных Agent Plans. UI regression сценарии прошли в CI #53314595744 (453 passed, 3 skipped).
- **EN:** Skill/Plugin UI manifest size validation measures actual UTF-8 bytes rather than Unicode characters. Oversized multibyte updates are rejected before active Agent Plans are cancelled. UI regression scenarios passed in CI #53314595744 (453 passed, 3 skipped).

## 2027-01-02 — Continuous integration and current MVP snapshot / Непрерывная интеграция и актуальный срез MVP

### Verified Windows setup and voice candidates / Проверенные кандидаты Windows Setup и Voice

- **PR #143 / Setup-only candidate:** GitHub Actions run [#53311324215](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53311324215) completed successfully: Linux source validation, full Windows test suite, Windows packaging, transactional setup acceptance, silent install/repair/uninstall and user-data preservation. Artifact [18471373651](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53311324215/artifacts/18471373651), 1,058,914,443 bytes, expires 2027-01-09. Installer SHA-256: `9c7769e35331bae002f5fe4195c37cb5fcc1c5d82799fed13abd9d0381edc54b`; app archive SHA-256: `c165e626ac975dcad661f24811049c7f70fd4f0f212a029fda55b61e45569858`; uploaded artifact digest: `2407cf48c987473f6da1332cc59d64320d9570a2a4efe8620a85cfd562406fcb`.
- **PR #145 / Piper-integrated candidate:** GitHub Actions run [#53311786646](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53311786646) completed successfully: Linux source validation, full Windows test suite, Windows packaging and transactional setup acceptance. The packaged dependency set includes `piper-tts 1.9.3`, `onnxruntime 1.32.0` and `onnx-asr 0.13.0`; this verifies dependency installation and packaging, not live microphone or speaker playback on the target PC. Artifact [18471348914](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53311786646/artifacts/18471348914), 1,058,954,671 bytes, expires 2027-01-09. Installer SHA-256: `97fa41786f12e497e045c59f0734205680ca6cd074a708ddff0bd137acbf02f4`; app archive SHA-256: `ebfd0ae2f6eae9c196deafa79e5db5a21bf8227a7666549e7e3990c344b1d051`; uploaded artifact digest: `9482665ea2d225adbe6dcc27bd21d371ce0176592d0c3f1d0bc78ba38b8535df`.
- Both PRs remain Draft and unmerged. Hosted Windows acceptance is not a substitute for the final target-PC install, voice playback, local-model and device acceptance.

### Core architecture CI / CI архитектурного ядра

- PR #24 Composition Root — [run #53313350103](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53313350103): Linux and Windows full test jobs passed.
- PR #25 ToolRegistry schema contracts — [run #53313370723](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53313370723): Linux and Windows full test jobs passed.
- PR #27 Typed Tool Domain Contracts — [run #53313481031](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53313481031): Linux and Windows full test jobs passed.
- PR #28 Security Baseline — [run #53313206868](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53313206868): Linux and Windows full test jobs passed; Windows reports **459 passed, 3 skipped**. This includes the default-deny unknown-authorization regression, dispatcher recovery, durable retry and one-time approval checks. Execution Gateway extraction remains a separate, not-yet-started stage.
- PR #146 reconciled Skills & Plugins — [run #53315820875](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53315820875): Linux and Windows full suites passed (**509 passed, 3 skipped**); candidate packaging was intentionally skipped on the feature branch.
- PR #29 Skills & Plugins — run [#53314595744](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53314595744) completed successfully: Linux and Windows full suites passed (**453 passed, 3 skipped**). The feature branch is being reconciled onto the latest Security Baseline base; the reconciled branch must pass CI before merge.

### CI throughput optimization / Оптимизация пропускной способности CI

- Pushes to `test/**`, `feat/**`, `refactor/**` and `docs/**` run Linux and Windows source validation in parallel.
- The heavy Windows candidate packaging job is skipped for ordinary feature-branch pushes; it runs for explicit workflow dispatch and integration/dev candidate branches. This avoids repeatedly building and uploading approximately 1 GB of artifacts for every small feature commit.
- CI jobs are allowed to progress while independent code audits and fixes continue; packaging, source validation and architecture verification are separate workstreams. No force-push, history rewrite or branch-protection bypass is used.

### Updated evidence-based progress / Обновлённый прогресс по подтверждённым результатам

| Workstream / Направление | Implementation / Реализация | Verified / Проверено |
|---|---:|---:|
| Central executor / Центральный исполнитель | 84% | 82% |
| Task recovery / Восстановление задач | 82% | 82% |
| Knowledge Core and mind map / База знаний и Mind Map | 88% | 84% |
| SQLite and process locks / SQLite и блокировки | 90% | 95% |
| ModelRouter | 85% | 78% |
| Windows UI | 86% | 82% |
| Voice / Голос | 80% | 78% |
| Desktop automation / Управление ПК | 76% | 70% |
| Video Agent | 75% | 72% |
| Skills & Plugins / Навыки и плагины | 75% | 75% | Reconciled PR #146: 509 passed, 3 skipped on Linux and Windows; target-PC acceptance and marketplace/signature/dependency features remain open. |
| Security / Безопасность | 82% | 82% |
| Windows installer / Установщик | 84% | 84% |

**Overall MVP / Общий MVP: 81% implementation / 81% verified.** Verification was raised conservatively after the latest full Windows/Linux test runs and successful setup/Piper packaging. This is not a release-readiness percentage: historical-version upgrade/rollback, final target-PC acceptance, Skills & Plugins green CI, Execution Gateway, long-running autonomy E2E, Knowledge Core integration regression and Android acceptance remain open.

### Remaining critical path / Оставшийся критический путь

1. Review the green reconciled Skills & Plugins PR #146 against the #24 → #25 → #27 → #28 dependency chain; keep all PRs Draft until the complete integration chain is reconciled.
2. Complete the post-reconciliation Skills & Plugins regression and lifecycle/security review.
3. Extract and verify the Core Execution Gateway only after the security baseline is green.
4. Verify historical-version upgrade and injected rollback-failure recovery for the installer.
5. Complete autonomous long-running execution, restart recovery, resource governance and integration regression.
6. Perform physical target-PC installation, local-model, microphone/speaker, GUI and end-to-end acceptance last.
