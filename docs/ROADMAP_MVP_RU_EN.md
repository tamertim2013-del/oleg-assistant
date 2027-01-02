# Oleg 4.3.0 MVP Roadmap / Дорожная карта MVP Олега 4.3.0

**Master architecture / Главная архитектура:** [MASTER_SYSTEM_ARCHITECTURE_RU_EN.md](MASTER_SYSTEM_ARCHITECTURE_RU_EN.md) · [Machine-readable module catalog](architecture/oleg-module-catalog.yaml)
**Last updated / Обновлено:** 2027-01-02
**Active integration candidate / Активный интеграционный кандидат:** `integration/setup-sqlite-candidate-20270102` — [Draft PR #143](https://github.com/tamertim2013-del/oleg-assistant/pull/143), based on PR #139. Run [#53308430537](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53308430537) passed Linux source tests, the full Windows suite and Windows candidate packaging. The candidate compiled `Олег.exe` and `setup.exe`, passed frozen-app startup, Inno fail-closed exit-code, silent per-user install, same-version transactional repair with previous-install backup, uninstall with user-data preservation, and installer/archive SHA-256 checks. Artifact [18470911417](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53308430537/artifacts/18470911417): 1,058,947,067 bytes; archive digest `c0f14b166bb2be5ecd7d2c479d5058865e26c4a8c37664e45631a69817902e5f`; installer SHA-256 `fe8c923c4441587fc1824c39441378e1622ba923323dc4814ad664e43430f7c4`; app archive SHA-256 `1c6715b73573886929c866ba4e9c1946459f536a25aec50c6ffd5e381492e611`. PR remains Draft and unmerged; cross-version upgrade from a historical release, injected rollback-failure recovery, target-PC installation and live local-model/voice acceptance remain open.
**Prior integration checkpoint / Предыдущая интеграционная точка:** `integration/oleg-single-branch-20261229` — [Draft PR #58](https://github.com/tamertim2013-del/oleg-assistant/pull/58); PR #57 was merged into this integration branch, not into `main`.
**Main branch status / Состояние main:** current `main` is a small divergent documentation/UI shell (19 tree entries at audited HEAD), not a full application build base. Do not merge the integration branch into main blindly.
**Build priority / Приоритет сборки:** the Windows feature candidate has passed hosted CI run [#53308430537](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53308430537). The workflow compiled the frozen app and `setup.exe`; the app remained alive during the 15-second startup smoke test; the Inno custom-exit-code fixture passed; silent per-user install, same-version transactional repair and uninstall/data-preservation acceptance passed; installer and archive SHA-256 sidecars were verified. This is a strong Windows CI candidate, not target-PC acceptance or a public release. The one-entry-point `Build-Oleg.ps1`, cross-version upgrade from a historical release, real rollback-failure injection, and Android Gradle/device acceptance remain open gates.
**Runner status / Статус runner:** hosted GitHub Actions runners are active. PR #143 remains Draft. Latest head CI [#53308430537](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53308430537) passed all three jobs: Linux source validation, Windows full tests and Windows feature-candidate build. A short-lived candidate artifact is available (ID `18470911417`, expires 2027-01-09). The CI acceptance used disposable runner profiles and does not establish compatibility on the user's target PC. Do not distribute or call this a release until target-PC preflight, backup and controlled installation/runtime acceptance are completed.
**Android Companion draft / Черновик Android Companion:** [PR #22](https://github.com/tamertim2013-del/oleg-assistant/pull/22) — TLS gateway, one-time pairing and Kotlin mobile chat client; changes are present in the integration candidate but need reconciliation and Android acceptance.
**Phase 6H / Этап 6H:** [PR #59 — Desktop Core Composition](https://github.com/tamertim2013-del/oleg-assistant/pull/59) — shared SQLite resource/model leases, hardware monitor, model lifecycle and router wired into RuntimeFoundation; desktop chat migration and telemetry worker startup remain open.
**Migration rule / Правило миграции:** do not delete branches or merge feature PRs wholesale until all component streams are classified, selectively ported, and verified. Existing PRs remain Draft unless explicitly approved.

## Latest CI delta / Последнее обновление CI — 2027-01-02 18:59 UTC

- PR #134 run #53340735656: `setup.exe` and its SHA-256 were generated, but silent install/uninstall acceptance failed; later archive and upload steps were skipped. Root cause remains unconfirmed because the job log could not be retrieved.
- PR #150 run #53340882608: Linux/Windows source validation and isolated transactional rollback/recovery acceptance passed; `setup.exe` and its SHA-256 were generated. Cross-version upgrade acceptance was still running at the latest poll; subsequent install/repair/uninstall and artifact checks are not yet evidenced.
- PR #151 run #53341785107: Windows full suite 884 passed / 10 skipped and 99 Core regressions passed; Linux passed; packaging was skipped.
- PR #152 run #53342469261: Windows and Linux source validation passed; packaging was skipped because this is a documentation-only change.
- PR #29 Skills & Plugins: run [#53314595744](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53314595744) passed Windows and Linux source/test jobs; candidate packaging was skipped. The branch was subsequently updated with nested-PR CI filters and a bilingual evidence note; its updated-head source run [#53343594660](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53343594660) is in progress.
- Static security review found that legacy `skill_enabled:<name>=1` could activate a manually discovered user Skill/Plugin when the new key was absent. Fix is isolated in Draft PR #154; exact same head commit is being source-tested on push run [#53343708019](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53343708019). No pass is claimed yet.
- PR #29's Security Baseline base branch has advanced since its last integration point; GitHub currently reports the PR as not mergeable. Reconcile PR #29 against the latest PR #28 head before considering merge. PR #154 is based on the latest PR #29 branch head; PR #153 was closed as an obsolete pre-rebase duplicate.
- These results supersede any older status text below that says PR #134 or PR #150 is merely at setup compilation. They do not establish target-PC acceptance or a releasable installer.

## 2027-01-02 execution snapshot / Срез выполнения на 02.01.2027

This snapshot supersedes older dated status notes below where they conflict. Historical notes are retained as history, not current status.

| Workstream / Направление | Implementation / Реализация | Verified / Проверка | Evidence and remaining boundary / Подтверждение и границы |
|---|---:|---:|---|
| Windows desktop application / Windows-приложение | 90% | 90% | Existing Windows feature candidate and source tests; target-PC Qwen, voice and full smoke acceptance remain. |
| Basic packaging / Базовая упаковка | 100% | 95% | Prior Windows candidate artifacts and checksum checks exist; current integrated candidate packaging is still running. |
| Full Setup, update and rollback / Полный установщик, обновление и откат | 82% | 78% | [Draft PR #143](https://github.com/tamertim2013-del/oleg-assistant/pull/143), run [#53308430537](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53308430537): frozen app and `setup.exe` compiled; startup smoke, Inno fail-closed fixture, silent install, same-version transactional repair/backup, uninstall/data preservation and SHA-256 checks passed on hosted Windows CI. Historical-release cross-version upgrade, deliberate rollback-failure injection, real target-PC install and runtime acceptance remain open. |
| SQLite migrations and process lock / Миграции SQLite и межпроцессная блокировка | 90% | 95% | [Draft PR #139](https://github.com/tamertim2013-del/oleg-assistant/pull/139): run #53285350936 passed Windows/Linux full tests and built the Windows candidate; migration backup, integrity/FK checks and cross-process lock regressions passed. Real user-database migration and target-PC frozen-runtime contention remain. |
| Resource coordination / Координация ресурсов | 100% | 90% | Cross-process coordination and Windows/Linux regression history exist; target-PC long-duration contention remains. |
| Local model routing / Локальная маршрутизация моделей | 80% | 75% | ModelRouter integration and provider regression checks exist; live Qwen integration on the target PC remains. |
| Voice / Голос | 65% | 50% | GigaAM/Whisper and Piper integration work exists; target-PC recording, fallback and playback acceptance remain. |
| Tools and integrations / Инструменты и интеграции | 68% | 60% | Core adapters and CI checks exist; live account authorization and end-to-end provider acceptance remain. |
| Autonomous execution / Автономное выполнение | 94% | 92% | Checkpoints, recovery and reconciliation tests are present; long-duration multi-tool E2E and real external side-effect recovery remain. |
| Knowledge Core / Ядро знаний | 75% | 70% | SQLite-backed knowledge, FTS5 and graph foundation exist; interactive mind-map completion and full user acceptance remain. |

**Overall MVP estimate / Общая оценка MVP:** **81% implementation / 79% verified**. These are engineering estimates, not release readiness. PR #143 has passed hosted Linux/Windows source tests and candidate packaging, including install/repair/uninstall acceptance and hash verification. The critical path is now (1) controlled target-PC preflight, backup and install/runtime smoke session after all remote integration work is complete, (2) reconcile and verify Piper Voice, (3) execute the Core architecture/security dependency chain, (4) complete autonomous execution, Knowledge mind-map and integrations acceptance, and (5) final cross-platform regression. Physical PC acceptance is deliberately deferred to the final stage. No PR is merged by this snapshot.


## Current execution snapshot / Текущий срез выполнения — 2027-01-02

**Authoritative measurement rules / Основные правила измерения:** see [MVP progress register RU/EN](MVP_PROGRESS_REGISTER_RU_EN.md). The old DEV29 narrative below is retained as historical evidence and must not override this dated execution snapshot.

### Executive progress / Прогресс MVP

- **Provisional overall baseline / Предварительная общая база:** 81% implementation / 81% CI-verified. These inherited engineering estimates are not yet recomputed from the frozen weighted requirement register; do not treat them as exact release readiness.
- **Target-PC acceptance / Приёмка на целевом ПК:** 0% for the current integrated candidate — no current-candidate acceptance record exists. Hosted CI and earlier local experiments do not satisfy this gate.
- **Windows target PC:** remote device is Offline. Physical install, live local-model, microphone/playback and GUI acceptance remain deferred until it reconnects.
- **Scope:** Windows-first MVP. Android is a separate milestone and is excluded from the Windows MVP denominator.

| Module / Модуль | Implementation / Реализация | CI verified / Проверено CI | Target-PC / ПК |
|---|---:|---:|---:|
| Central executor / Центральный исполнитель | 84% | 82% | 0% |
| Task recovery / Восстановление задач | 82% | 82% | 0% |
| Knowledge Core + Mind Map / Ядро знаний и mind map | 88% | 84% | 0% |
| SQLite and process locks / SQLite и блокировки | 90% | 95% | 0% |
| ModelRouter / Маршрутизация моделей | 85% | 78% | 0% |
| Windows UI / Интерфейс Windows | 86% | 82% | 0% |
| Voice / Piper / Голос | 80% | 78% | 0% |
| Desktop automation / Управление ПК | 76% | 70% | 0% |
| Video Agent / Видеоагент | 75% | 72% | 0% |
| Security / Безопасность | 82% | 82% | 0% |
| Installer / Установщик | 84% | 84% | 0% |
| Skills & Plugins / Навыки и плагины | 75% | 75% | 0% |
| Execution Gateway / Шлюз выполнения | 85% | 90% | 0% |

These module values are inherited provisional estimates, not fresh requirement-level calculations. Do not average them: modules overlap and have unequal importance. The next audit maps the frozen R1–R11 weighted requirements to one canonical implementation and evidence source, then recalculates the overall scores.

### Active CI and integration checklist / Активный CI и интеграционный чек-лист

| Work item / Работа | Status / Статус | Evidence / Подтверждение |
|---|---|---|
| PR #134 source checks | 🟢 Passed | Linux + Windows source jobs passed; Windows suite 850 passed, 10 skipped. |
| PR #134 Windows candidate | 🔵 In progress | DeskDive MCP, Video Agent pre/post-package render, packaged runtime and frozen app startup passed; setup.exe build currently running. Install/uninstall and archive/hash/upload remain. |
| PR #150 source + transactional tests | 🟢 Passed | Linux + Windows source and separate transactional installer job passed; Windows source suite 853 passed, 10 skipped. |
| PR #150 Windows candidate | 🔵 In progress | Frozen app and packaged Video Agent checks passed; setup.exe build currently running. Cross-version upgrade, install/uninstall and archive/hash/upload remain. |
| PR #151 source validation | 🟢 Passed | Commit 3f942b9; Linux validation passed; Windows full suite 884 passed, 10 skipped; Core regression suite 99 passed. Two datetime deprecation warnings remain. |
| PR #151 packaging / cross-version gate | 🟡 Not verified | Build job was skipped in this run. Cross-version upgrade must pass on the exact SQLite + Piper candidate; source tests alone are insufficient. |
| Integration PR dependency reconciliation | 🟡 Pending | Keep PRs Draft; no automatic merge. |
| Target-PC acceptance | 🔴 Blocked by device availability | Remote Windows PC Offline; resume after it reconnects. |

### Next actions / Следующие действия

1. Finish PR #134 and #150 setup.exe build, silent install/uninstall acceptance, archive/hash checks and artifact upload.
2. Run cross-version upgrade acceptance on the exact SQLite + Piper candidate; do not infer success from PR #151's source CI.
3. Audit all frozen requirements R1–R11, deduplicate PR overlap and replace inherited overall percentages with weighted implementation and CI scores.
4. Keep target-PC acceptance separate and pending until the current candidate is installed and exercised on the user's Windows PC.
5. Reconcile integration dependencies and publish a single bilingual release checklist before any merge decision.

---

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

**As of / По состоянию на:** 2027-01-02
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
| Core security-gate baseline — C2a | 🟡 Ожидает проверки | Draft PR [#28](https://github.com/tamertim2013-del/oleg-assistant/pull/28): девять целевых регрессионных сценариев — disabled Skill, default-deny, pending/one-time approval, authorization-before-cache, отсутствие cache entry после dispatch exception, а также live replacement SecurityManager, EventBus, schema allow-list и completed-call cache после создания ToolRegistry. Вместе с 72-schema snapshot и AST dispatch inventory это защищает совместимость до извлечения Core Gateway. Тесты не запускались; workflow runs для актуального head не обнаружены. |
| Core Execution Gateway extraction — C2 | ⚪ Не начато | Следующий runtime-этап. Заблокирован контрольным условием: сначала нужно реально выполнить и проверить C2a baseline; до этого ToolRegistry runtime не переписывать. |
| Центральная безопасность и E2E | 🟡 Ожидает проверки | Базовые политики, approvals и audit существуют. Нужны интеграционные сценарии, конкурентная нагрузка, shutdown, path containment, redaction и recovery. |
| Windows Desktop Agent | 🟡 Ожидает проверки | MCP transport, DeskDive adapter и authorization foundation реализованы. Остаются реальный GUI E2E, semantic UI-tree, физическое прерывание автоматизации и Engine UI. |
| Tasks, Reminders and recovery | 🟡 Ожидает проверки | CRUD и lifecycle foundation есть. Напоминания, timezone, durable outbox, restart recovery и acknowledgement требуют запуска интеграционных тестов и приёмки. |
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
| Skills and Plugins | 🟡 Ожидает проверки | Draft PR [#29](https://github.com/tamertim2013-del/oleg-assistant/pull/29): единый каталог built-in/user Skills и Plugins; install/update/uninstall через строгие JSON manifests, default-disabled (discovery принудительно игнорирует `enabled=true` в user manifest), Core allow-list/unique ownership, disable gate и UI. User Skills поддерживают последовательные цепочки до 20 Core tool steps через Agent Plan (checkpoints/recovery/security); disable/update/uninstall запрашивает отмену активных цепочек. Fail-closed hardening: повторяющиеся JSON-ключи отклоняются как при discovery с диска, так и во всех четырёх UI-путях install/update (общий parser; update parsing до cancellation); повторная установка не может унаследовать старое enabled-состояние; удаление сначала сохраняет disabled gate, атомарно переносит каталог за пределы discovery root и обновляет реестр до физической очистки; при ошибке очистки расширение остаётся отключённым и невидимым; при сбое отката manifest после неудачного update возвращается отдельная ошибка, а execution gate остаётся закрытым; если установка завершается ошибкой после записи manifest, частичный каталог сначала изолируется за пределами discovery root и только затем рекурсивно очищается, а при сбое очистки остаётся отключённым и невидимым. Дополнительный статический аудит выполнен: цепочка Web UI → WebBridge → MainWindow сверена для всех 9 действий расширений; некорректный JSON/не-объект manifest при update отклоняется до отмены активной цепочки; ToolRegistry сохраняет enablement gate, AgentOrchestrator повторно валидирует шаги и исполняет их через ToolRegistry; dispatcher cancellation path проверен — активный вызов может завершиться, но отмена проверяется до следующего шага. В SkillRegistry не обнаружен dynamic import пользовательского кода; oversized manifest отклоняется по размеру файла до чтения/JSON parsing; все четыре UI install/update пути также проверяют фактический UTF-8 byte length до JSON parsing и отмены активных планов, oversized multibyte update блокируется без side effects. Статическая проверка опубликованных артефактов выполнена: manifest schema JSON разбирается, `additionalProperties=false`, разрешены только kind skill/plugin, предел цепочки — 20 шагов; canonical ToolRegistry fixture содержит ровно 72 записи с 72 уникальными именами. Подготовлены 34 registry test functions и 8 UI integration test functions (включая параметризованные проверки duplicate-key parser и четырёх UI lifecycle путей); сами тесты не запускались. Требуются pytest, Windows build/UI acceptance. Marketplace/signatures, external worker code, dependency resolution и visual DAG/branching/output mapping вне safe MVP. |
| Autonomy and self-improvement | 🔵 В работе | Agent Runtime, plans, checkpoints, dispatcher, approval and recovery foundation есть. Нужны cross-feature E2E, cancellation/idempotency и контролируемый workflow предложений улучшений. |
| Android Companion core | 🟡 Ожидает проверки | Draft PR [#22](https://github.com/tamertim2013-del/oleg-assistant/pull/22): Kotlin client, HTTPS LAN gateway, pairing, token revocation, per-device request serialization, durable request identity and synchronized lifecycle gate. 18 backend regression test functions prepared, including deterministic revocation-before-admission, stale `processing` quarantine after Gateway reconstruction, interrupted-request HTTP 409 (no automatic replay), in-flight revocation semantics and legacy SQLite migration; tests not run. Android UI now distinguishes the server's interrupted-execution HTTP 409 detail from transient device/conversation conflicts and request-ID payload mismatches. Only the interrupted case clears the quarantined ID, preserves the text as an encrypted local draft and fresh-submission marker across app restarts, warns about possible prior side effects and offers an explicit new submission with a fresh ID; other 409 cases retain the pending identity. Draft/marker clear atomically when the new request identity is durably stored or on unlink. Keyboard edits and speech-recognized additions both update the encrypted interrupted draft while a fresh request ID is required; save failure is surfaced. While an uncertain request ID is pending, the Android message field is locked so edits cannot silently discard the original payload and create a new ID that might duplicate external side effects; editing is re-enabled only after completion or explicit interrupted-state quarantine. Kotlin source and docs published; Gradle/build/device verification pending. Revocation rejects requests that have not crossed the durable admission boundary; accepted in-flight AgentRuntime work is not forcibly cancelled. Backend tests, Gradle build, TLS/LAN и физическое сопряжение не подтверждены. |
| Android advanced capabilities | ⚪ Не начато | QR pairing, streamed audio, push notifications, offline queue/sync и file sync не реализованы в текущем scope. |
| Windows packaging, installer and recovery | 🟡 Ожидает проверки | PR #143 now requires a transaction commit marker and non-zero setup exit on failure. Latest integrated run #53292413475 is pending. PC test runbook, read-only preflight and SHA-256-verified user-data backup helpers are included; target-PC installation, real historical upgrade, DB migration on a data copy and rollback remain open. |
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
| 🟡 | Validated storyboard → deterministic Canvas animation code generation / Генерация Canvas-анимации из проверенной раскадровки | Dedicated Draft branch feat/video-agent-animation-codegen. VideoAnimationCodeGenerator reads only a validated selected scenario and canonical animation_plan.json, creates scenario-bound film.mjs / sound.mjs, and produces animated Canvas compositions for data, city, nature, people, space and abstract scenes with camera motion, scene timing and captions. Focused tests are authored but not executed; JS syntax, draft render, frame QA and visual review remain open. |
| 🟡 | Original sound design from storyboard cues / Оригинальный звуковой дизайн по cues раскадровки | Scene sound cues remain in animation_plan.json; first codegen pass deliberately writes a silent, scenario-bound sound module until the pinned renderer sound API is verified. Original effects, mix and audio QA remain open. |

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
| 🟡 | C2a Core execution security-gate baseline / Базовые тесты защитных шлюзов Core | Draft PR [#28](https://github.com/tamertim2013-del/oleg-assistant/pull/28), stacked on #27; tests cover disabled Skill, default-deny, pending/one-time approval, and no cache entry after dispatch exceptions. Tests not run; no workflow runs found for the PR head. |
| 🟡 | C2 Core Execution Gateway extraction / Выделение центрального шлюза выполнения | Not started. Next: extract orchestration behind ToolRegistry compatibility facade only after the security baseline can be executed and reviewed. |

**RU:** PR #28 не меняет runtime-код и не считается завершённым извлечением шлюза. Проверки написаны, но пока не запускались. Все архитектурные PR остаются Draft.

**EN:** PR #28 changes no runtime code and is not the gateway extraction itself. Tests are authored but have not been executed. All architecture PRs remain Draft.
- **RU:** UI-проверка размера Skill/Plugin manifest теперь считает фактические UTF-8 bytes, а не Unicode characters. Oversized multibyte update отклоняется до отмены активных Agent Plans. Добавлены два параметризованных UI regression сценария (Skill/Plugin); тесты не запускались.
- **EN:** Skill/Plugin UI manifest size validation now measures actual UTF-8 bytes rather than Unicode characters. Oversized multibyte updates are rejected before active Agent Plans are cancelled. Added two parameterized UI regression scenarios (Skill/Plugin); tests have not been executed.


## 29 Dec 2026 — Video Agent scenario workflow progress / Прогресс сценарного контура Video Agent

> Percentages below separate implementation from verification. Code completion is an engineering estimate; acceptance changes only after tests, integration and target-runtime evidence. / Проценты разделяют реализацию и проверку. Реализация — инженерная оценка; приёмка меняется только после тестов, интеграции и подтверждения на целевой среде.

| Workstream / Направление | Implementation / Реализация | Verified acceptance / Подтверждённая приёмка | Status / Статус |
|---|---:|---:|---|
| Video Agent process worker, lifecycle and job transport / Процесс Worker, жизненный цикл и транспорт задач | 75% | 18% | 🟡 |
| Scenario alternatives, explicit user selection and persisted storyboard / Альтернативы сценариев, выбор пользователя и сохранённая раскадровка | 100% | 0% | 🟡 |
| Storyboard integrity validator and fail-closed code/render gate / Проверка целостности раскадровки и блокировка кода/рендера при ошибках | 100% | 0% | 🟡 |
| Core ToolRegistry + SecurityManager + WorkerGateway adaptation / Адаптация Core: ToolRegistry, SecurityManager и WorkerGateway | 95% | 0% | 🟡 |
| Storyboard-to-animation code generation / Генерация анимационного кода по раскадровке | 55% | 0% | 🟡 |
| Local voice, rendering and QA pipeline / Локальная озвучка, рендер и QA | 70% | 18% | 🟡 |
| Packaged Windows runtime and release delivery / Упакованный Windows runtime и доставка релиза | 25% | 0% | 🟡 |
| **Video Agent MVP overall / Video Agent MVP в целом** | **46%** | **18%** | 🟡 |

### Delivered in this update / Реализовано в этом обновлении

- Draft PR [#48](https://github.com/tamertim2013-del/oleg-assistant/pull/48): scenario package validation, 2–5 alternatives, 2–12 complete storyboard scenes per option, explicit selection persistence, storyboard validation, stale-code invalidation, and scenario-ID binding for film.mjs before rendering.
- Draft PR [#47](https://github.com/tamertim2013-del/oleg-assistant/pull/47): Core tools for saving, inspecting, selecting and validating scenarios, routed through WorkerGateway with explicit SecurityManager policies.
- Draft PR [#55](https://github.com/tamertim2013-del/oleg-assistant/pull/55): cumulative Windows build/update orchestrator, with the module registry, Video Agent/DeskDive runtime provisioning and packaged-runtime smoke checks.
- Draft PR [#56](https://github.com/tamertim2013-del/oleg-assistant/pull/56): deterministic storyboard-to-Canvas code generator, scenario-bound film/sound source writing, runtime/Worker capability allowlists, and Core ToolRegistry/SecurityManager routing, plus an allowlisted read-only source inspection path for generated film.mjs and scenario artifacts. The first sound module remains intentionally silent; tests and render acceptance are pending.
- Focused tests cover selection, stale-selection invalidation, narration hand-off, storyboard integrity, worker capability parity and render/code gating. They are authored but **not executed** in this update.
- GitHub Actions remains blocked by the previously recorded monthly usage limit; the Windows desktop is offline. No CI, Windows build or end-to-end acceptance is claimed for this update.
- Both PRs remain Draft and unmerged. Backups: backup/pre-video-storyboard-validation-20261229 and backup/pre-core-storyboard-validation-20261229.

### Next exit gates / Следующие критерии выхода

1. Run focused scenario tests and the existing Video Agent regression suite on an available runner.
2. Verify Core → WorkerGateway → process worker → scenario store round-trip, including restart/recovery.
3. Implement and inspect animation code generation from the selected storyboard; run a draft render before requesting final render approval.
4. Verify local voice alignment for short and long narration, then verify MP4/SRT/poster output in the packaged Windows runtime.



---

## 2026-12-29 — Cumulative Windows build and update orchestrator / Единый накопительный сборщик и обновлятор Windows

**Active implementation branch / Активная ветка:** feat/oleg-cumulative-build-orchestrator
**Backup / Резервная точка:** backup/pre-oleg-build-orchestrator (snapshot of Video Agent PR #54 HEAD before this work).
**Pull requests preserved / Существующие PR сохранены:** #47 and #54 remain Draft and unmerged; no rebase, retarget or merge was performed.

### Architecture decision / Архитектурное решение

**RU:** Пользовательская точка входа должна оставаться одной на всём жизненном цикле Олега. Главный файл Build-Oleg.ps1 постепенно накапливает сборочные этапы ядра и всех подключаемых модулей. Внутренние setup/spec/build-файлы отдельных модулей допустимы, но пользователь не должен запускать их по отдельности. Каждый новый модуль добавляется в главный оркестратор и эту дорожную карту.

**EN:** Keep one user-facing entry point throughout Oleg's lifecycle. The root Build-Oleg.ps1 accumulates build stages for Core and every registered module. Internal setup/spec/build files are allowed, but users should not need to invoke them independently. Every new module must be registered in the orchestrator and this roadmap.

### Current implementation / Текущая реализация

| Status | Work item / Задача | Implementation / Реализация | Verified acceptance / Проверенная приёмка | Comment / Комментарий |
|---|---|---:|---:|---|
| 🟡 | Root PowerShell orchestrator / Главный PowerShell-скрипт | 85% | 0% | One user-facing Build-Oleg.ps1 now uses registry v2, a Windows dependency DAG, a reusable commit-keyed Git worktree, registry-dispatched Video/DeskDive/UIA-X provisioning, Core/Worker packaging, component-state manifest and SHA-256 verification. Static assertions are authored; PowerShell and Windows execution remain unverified. |
| 🟡 | Safe source update / Безопасное обновление исходников | 75% | 0% | Update still requires upstream tracking and a clean source checkout except the exact known two-file Video Agent encoder patch; it creates a local backup and uses fast-forward-only pull. All subsequent provisioning/build work happens in the commit-keyed worktree, not the user's checkout. Git behavior still needs a Windows run. |
| 🟡 | Core + Video Agent build integration / Сборка ядра и Video Agent | 80% | 0% | Registry dependency edges place Video Runtime before Worker and Worker before Core. Worker is staged into the isolated workspace; oleg.spec collects Worker and explicitly collects oleg_core modules/resources. Actual PyInstaller output/startup are still unverified. Segmented renderer migration remains open. |
| 🟡 | Runtime provisioning orchestration / Оркестрация подготовки runtime | 85% | 0% | Runtime bundles are declared in registry v2 and dispatched through one orchestrator: pinned Video runtime, DeskDive and UIA-X. UIA-X gets pre-package and packaged MCP smoke; packaged asset/hash checks remain. Windows execution remains pending. |
| 🟡 | Atomic install, upgrade and rollback / Атомарная установка, обновление и откат | 10% | 0% | Intentionally not enabled. Current script creates a build candidate only. Existing Inno Setup metadata still references an older dev version; do not silently install over the user's current application. |
| 🟡 | Future module registry / Реестр будущих модулей | 90% | 0% | build-modules.json v2 declares 15 components across five kinds, validates source paths/platforms/handlers/dependencies, rejects cycles and computes topological Windows build order. Android Gradle target is declared but disabled; tests are authored and not executed. |

### Script entry points / Команды

- .\Build-Oleg.ps1 -Action FullBuild — tests and builds the current checkout without pulling source.
- .\Build-Oleg.ps1 -Action Update — safely fast-forwards the current clean branch, then tests and builds.
- .\Build-Oleg.ps1 -Action Prepare — prepares the isolated build environment.
- .\Build-Oleg.ps1 -Action Verify — checks the latest candidate manifest and executable SHA-256 values.

### Explicit limitations / Явные ограничения

- **Not yet a one-command installed upgrade:** current scope ends with a timestamped build candidate. Activation, installer versioning, user-data migration checks and automatic rollback remain unfinished.
- **Runtime provisioning is now part of the same orchestrator in code:** Video, DeskDive and UIA-X handlers are registry-dispatched; Windows download/provision/build/packaged smoke acceptance is still unverified.
- **No Windows acceptance claimed:** the new PowerShell script has not been executed on the target PC; no build, tests, GUI launch or render is claimed from this commit.
- **No changes to existing installation:** the script does not stop Oleg, overwrite the installed application, or delete user data.

### Next gates / Следующие критерии выхода

1. Static PowerShell review and syntax validation using an available PowerShell parser.
2. Run the new registry tests and the full test suite on an available runner.
3. First Windows run of Prepare and FullBuild; fix dependency/spec issues.
4. Build and verify every enabled registry module; run Core and Worker smoke tests.
5. Consolidate runtime provisioning with pinned versions, checksums, license notices and rollback.
6. Align Inno Setup version metadata and design atomic activation/rollback before enabling in-place Update.
7. Connect every future module through build-modules.json and this same orchestrator; do not create a second user-facing build script.

**Progress discipline / Правило процентов:** percentages are engineering estimates and are separate from verified acceptance. No percentage is increased because documentation was written alone. Video Agent MVP is currently estimated at 46% implementation / 18% verified acceptance after the animation code-generation and Core tool-registration slice. Acceptance remains unchanged because the new tests and renderer flow have not run.


### 2026-12-29 incremental hardening / Дополнительная доработка

- Historical baseline: Draft PR #55 introduced the cumulative Windows build orchestrator and registry v1. The active migration branch upgrades this to registry v2 and routes runtime provisioning through the same entry point. The script no longer hardcodes only two PyInstaller invocations: it validates and iterates enabled registry entries, verifies expected executable outputs, and writes module IDs/names into the SHA-256 manifest.
- Added tests/test_build_module_registry.py to check declared Python extras against pyproject.toml, unique/safe module IDs and paths, existing spec files, PyInstaller executable names and current Core/Video Agent registrations. Tests are authored, not executed.
- Build is now the packaging-only action; FullBuild and Update run pytest by default (unless -SkipTests is explicitly supplied). This makes the action semantics explicit.
- Historical note: the original PR #55 registry was Windows PyInstaller-only. The active migration branch has superseded it with registry v2; Android Gradle execution remains disabled until its toolchain and acceptance gates are implemented.
- No PowerShell parser run, Windows execution, PyInstaller output, CI test result or GUI/Worker/render acceptance is claimed.


### 2026-12-29 — Worker/Core packaging dependency and runtime orchestration / Связка Worker/Core и оркестрация runtime

- Static integration review found that Core searches for the packaged Worker at _internal/tools/video-agent-worker/video-agent-worker.exe, while the initial orchestrator built Worker as a sibling folder after Core. This would have produced a candidate whose Core could not locate the Worker.
- Fixed the dependency order in build-modules.json: Video Agent Worker is built first, staged into tools/video-agent-worker with a timestamped previous-copy backup, then included by oleg.spec in the Core package. The manifest now checks the standalone and embedded Worker executables and SHA-256 values.
- The default Build/FullBuild/Update path now initializes the pinned explainer-video submodule, applies the checked-in encoder patch idempotently, validates/provisions pinned Node.js/FFmpeg/Canvas, installs the isolated Video Agent voice runtime and runs the silent MP4 smoke test before PyInstaller.
- Runtime provisioning skips downloads when all pinned assets pass preflight. The explicit -SkipVideoRuntimeProvisioning escape hatch records skipped-by-user in the manifest and must not be used to claim a complete Video Agent package.
- Runtime and staged Worker replacements retain timestamped backup folders; no current installed Oleg application is overwritten. Update explicitly permits only the known encoder patch inside the pinned submodule and synchronizes a changed submodule revision by reversing/reapplying that patch; unrelated local changes still block updates.
- Added registry tests for Worker-before-Core ordering and the Core spec's Worker collection path. Tests remain authored, not executed. No PowerShell parser, Windows build, GUI startup, packaged Worker handshake or real end-to-end acceptance is claimed.


### 2026-12-29 — DeskDive runtime joins the single build pipeline / DeskDive включён в единый конвейер сборки

- Added a pinned DeskDive v0.5.2 provisioning step to Build-Oleg.ps1 using the same release archive SHA-256 already defined in the Windows CI workflow.
- The installer stages the executable and a local manifest, retains a timestamped previous runtime on replacement, and avoids downloading again when version, archive hash and executable hash all match.
- Added scripts/smoke_deskdive_mcp.py: it launches DeskDive through the real DeskDiveEngine adapter, performs MCP initialize and tools/list, and requires desktop_observe, desktop_act and session_stop before the runtime is accepted.
- The Core PyInstaller spec already collects tools/deskdive when provisioned; added a registry/build test asserting this package hook remains present.
- Default Build/FullBuild/Update now run both the silent Video Agent MP4 smoke and the DeskDive MCP handshake before PyInstaller. The manifest records separate Video runtime and DeskDive runtime statuses.
- Tests and smoke scripts are authored but not executed. No DeskDive GUI observation/action, Windows packaging, app launch or user acceptance is claimed.


### 2026-12-29 — Packaged-runtime acceptance chain / Цепочка проверки упакованного runtime

- Added post-PyInstaller package checks for Node.js, LGPL FFmpeg/ffprobe/license, Canvas, DeskDive, the pinned explainer-video source, setup assets and runtime licensing/user-handoff documentation. Each critical asset is recorded in build-manifest.json with size and SHA-256; Verify checks these alongside standalone and embedded executables.
- Added scripts/smoke_video_worker_process.py. It starts the actual packaged Worker through VideoAgentProcessWorker, performs MCP initialize/tools/list/ping through the adapter, requests runtime health, and requires a live process in RUNNING state.
- The post-package pipeline now runs three separate checks against packaged assets: silent MP4 render using packaged Node/FFmpeg/Canvas, packaged Worker process health, and DeskDive MCP initialize/tools/list.
- Static review also found voice_pipeline.py was not explicitly collected by video_agent_worker.spec even though the Worker engine references it by runtime file path. Added it to Worker data collection and added a test plus packaged-file hash check.
- Added x64 Python validation to the main orchestrator. Windows PowerShell parsing and all newly authored tests/smoke checks remain unexecuted; no Windows package or acceptance is claimed.


### 2026-12-29 — Storyboard-to-animation code generation / Генерация анимации из раскадровки

- Created a dedicated branch feat/video-agent-animation-codegen from the current Video Agent Worker candidate and a pre-change backup branch backup/pre-animation-codegen-20261229. This keeps the code-generation stream separate from the cumulative Windows build orchestrator and avoids rewriting the existing PR branches.
- Added VideoAnimationCodeGenerator: it refuses to run until scenario selection and canonical storyboard validation both pass; it verifies the selected scenario ID, contiguous finite scene timings, duration, aspect ratio and FPS before producing code.
- The first deterministic Canvas 2D pass builds a complete film.mjs timeline with per-scene visual motif selection (data, city, nature, people, space or abstract), animated shapes, subtle camera pans/zoom, title cards, progress indicators and k.caption()-based synchronized captions.
- film.mjs and sound.mjs are written as a guarded pair with the selected scenario marker. Symlink targets are rejected and failed writes attempt to restore the previous pair. No network, external process or arbitrary file access is introduced by the generated source.
- Added video.animation.generate and video.project.read to the Video Agent runtime, Worker and MCP capability allowlists. Core now exposes generate_explainer_video_animation_code and read_explainer_video_project_file; the latter reads only an allowlisted UTF-8 project file (250 KiB cap) and is audited as sensitive.
- Added focused tests for successful generation, explicit-selection gating, tampered animation-plan rejection, symlink protection and capability parity. Tests are authored, not run; JavaScript syntax, renderer execution, visual quality and Windows acceptance are not claimed.
- The sound module is intentionally silent in this first pass. Storyboard sound cues are retained; actual original sound design waits for a verified renderer sound API rather than relying on guessed methods.
- Updated scripts/smoke_video_runtime.py to create two silent storyboard alternatives, select and validate one, invoke the packaged VideoAnimationCodeGenerator, and render the resulting film.mjs. In the packaged build path it launches the frozen Worker executable over MCP, performs scenario save/select/validate, invokes the packaged code generator, reads back film.mjs, renders a silent MP4 and requires frame QA to pass. The script is authored but has not been executed.


### Animation code generation — progress note / Комментарий к прогрессу генерации анимации

Implementation is estimated at 55%: the validated-plan gate, deterministic scene timeline, first Canvas composition pass, scenario markers, guarded file-pair write, Worker capability and Core tool/security route are now present in Draft PR #56. This is not a finished animation engine yet. The remaining 45% includes richer semantic visual generation and transitions, artist-directed refinement, sound API verification and original sound design, JavaScript syntax validation, draft rendering, frame QA, iterative correction and Windows packaged acceptance. Verified acceptance stays at 0% for this workstream until those checks actually run.

## Shared Oleg Core package / Общий пакет Oleg Core

### RU
- В интеграционную ветку перенесён отдельный пакет `oleg_core`: межпроцессная координация моделей, мониторинг оборудования, локальные и общие резервы RAM/VRAM/CPU, workflow/tool broker и тесты пакета.
- Ветка также включает Android Companion, Adult Creative Studio, Video Agent Worker и segmented render pipeline foundations.
- `Build-Oleg.ps1` расширен: устанавливает `oleg_core[dev]` и запускает вложенный набор тестов пакета после основного набора.
- Это пока перенос модулей и их тестов, а не доказанная runtime-интеграция: подключение общего SQLite-хранилища в desktop composition root, единый telemetry publisher, запуск pytest и Windows multi-process acceptance остаются незавершёнными.
- Все тесты остаются непроверенными до фактического запуска; GitHub Actions ранее завершались до создания job steps. Windows acceptance не заявляется.

### EN
- The integration branch now includes the separate `oleg_core` package: cross-process model coordination, hardware monitoring, local/shared RAM/VRAM/CPU reservations, workflow/tool broker, and package tests.
- The branch also includes Android Companion, Adult Creative Studio, Video Agent Worker, and segmented render-pipeline foundations.
- `Build-Oleg.ps1` now installs `oleg_core[dev]` and runs the package's nested test suite after the main repository tests.
- This is module consolidation, not verified runtime integration: wiring the shared SQLite stores into the desktop composition root, centralizing the telemetry publisher, executing pytest, and Windows multi-process acceptance remain pending.
- Tests are not reported as passing until actually executed; previous GitHub Actions attempts failed before job steps were created. No Windows acceptance is claimed.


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
- PR #29 Skills & Plugins — latest run [#53314595744](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53314595744) has Linux validation passed; Windows full tests are still in progress at this snapshot. Do not mark the module verified until both jobs finish successfully. Its branch also needs reconciliation with the latest Security Baseline base before merge.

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
| Security / Безопасность | 82% | 82% |
| Windows installer / Установщик | 84% | 84% |

**Overall MVP / Общий MVP: 81% implementation / 81% verified.** Verification was raised conservatively after the latest full Windows/Linux test runs and successful setup/Piper packaging. This is not a release-readiness percentage: historical-version upgrade/rollback, final target-PC acceptance, Skills & Plugins green CI, Execution Gateway, long-running autonomy E2E, Knowledge Core integration regression and Android acceptance remain open.

### Remaining critical path / Оставшийся критический путь

1. Complete PR #29 Windows CI, then reconcile its branch onto the latest PR #28 base without rewriting history.
2. Finish the Skills & Plugins regression suite and review its lifecycle/security boundaries.
3. Extract and verify the Core Execution Gateway only after the security baseline is green.
4. Verify historical-version upgrade and injected rollback-failure recovery for the installer.
5. Complete autonomous long-running execution, restart recovery, resource governance and integration regression.
6. Perform physical target-PC installation, local-model, microphone/speaker, GUI and end-to-end acceptance last.
