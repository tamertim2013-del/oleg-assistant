# Oleg MVP scope and release gates / Объём MVP и критерии релиза

**Target release / Целевой релиз:** Oleg 4.3.0 MVP  
**Current branch / Текущая ветка:** `dev/4.3.0-mvp-integration`  
**Status / Статус:** scope baseline and release gates; not a claim that all capabilities are implemented or packaged.

**Live roadmap / Актуальная дорожная карта:** [ROADMAP_MVP_RU_EN.md](ROADMAP_MVP_RU_EN.md) — 🟢 completed items and 🟡 remaining work, with evidence links. Statuses are updated only after verification.

This document consolidates the user's previously approved product scope. It intentionally distinguishes an agreed capability from code that is already present, locally developed but unpublished, or still missing.

Этот документ объединяет ранее согласованный пользователем объём продукта. В нём намеренно разделены согласованные возможности и код, который уже опубликован, разработан локально, но не опубликован, либо ещё отсутствует.

## 1. Product definition / Определение продукта

Oleg is a local-first autonomous execution agent for Windows desktop, with an Android companion target. The user gives an outcome, not a rigid sequence of clicks. Oleg clarifies missing requirements, plans, chains skills/tools/apps, executes through approved interfaces, verifies the result, records evidence and safely pauses or recovers after interruption.

Олег — локальный автономный исполнительный агент для Windows Desktop с целевой Android-компаньон-платформой. Пользователь задаёт результат, а не жёсткую последовательность кликов. Олег уточняет недостающие требования, планирует, связывает навыки/инструменты/приложения в цепочки, действует через разрешённые интерфейсы, проверяет результат, сохраняет подтверждения и безопасно приостанавливается или восстанавливается после прерывания.

**MVP principle / Принцип MVP:** one orchestrator, one persistent plan dispatcher, one permission system, explicit adapters for external engines. Do not create a second scheduler for plugins or engines.

**Принцип MVP:** один orchestrator, один постоянный диспетчер планов, одна система разрешений, явные адаптеры внешних движков. Не создавать второй планировщик для плагинов или движков.

## 2. Consolidated capability inventory / Сводный перечень возможностей

| Capability / Возможность | Agreed MVP behavior / Согласованное поведение | Current evidence / Текущие подтверждения |
|---|---|---|
| Natural-language agent / Диалоговый агент | Understand requests, ask focused clarifying questions, produce plans and summaries | Core chat/orchestrator present in published baseline |
| Universal task execution / Универсальное исполнение | Chain tools across apps; Notepad is only a smoke-test example | Persistent dispatcher present; cross-app E2E incomplete |
| Durable execution / Устойчивое исполнение | SQLite queue, checkpoints, pause/cancel, restart recovery, ambiguous-side-effect guard | dev23 baseline + isolated dev25 lifecycle work; regression needs Windows validation |
| Windows desktop / Рабочий стол Windows | Observe screen/UI tree, open/focus apps, interact with controls, verify state | DEV29 packages DeskDive and CI verifies MCP initialize/tool discovery; read-only desktop_observe screenshot passed on target PC, but active-browser semantic tree is truncated and no desktop_act was performed; full observe → act → verify E2E and user-interruption acceptance remain pending |
| Browser / Браузер | Navigate, inspect pages/elements, fill forms, click controls, verify outcomes | Controlled-browser tools present; broad website workflows need E2E |
| Files and terminal / Файлы и терминал | Read/write/create/move within approved workspace; run allow-listed commands and tests | Existing tools; destructive/external commands require approval |
| Research / Исследования | Search sources, compare evidence, synthesize reports and create files | Research skill chain and source verification need E2E acceptance |
| Tasks and reminders / Задачи и напоминания | CRUD, Kanban, priorities, due dates, notifications, timezone correctness | Existing task/reminder modules; UI CRUD and timezone regression must be verified |
| Oleg Memory / Память Олега | Searchable local notes/context, explicit user control and audit | SQLite notes/search present; full memory UX needs acceptance |
| Voice / Голос | GigaAM v4 primary STT, Whisper Small fallback, particle-cloud listening visualization, optional TTS toggle; RHVoice SAPI5 primary candidate with Piper fallback | 251 local tests pass; real Piper synthesis/playback and narrated Video Agent output with Whisper alignment + UTF-8 SRT verified; RHVoice worker falls back correctly when absent; RHVoice install and RHVoice-specific frozen-EXE path pending |
| Figma Agent / Figma | Inspect project, create/edit design elements through plugin/API; GUI fallback where supported | Existing Figma integration and tests; full workflow test outstanding |
| Photoshop Agent / Photoshop | Inspect source/reference, plan edits, use official APIs/plugins/scripts where possible and GUI automation otherwise | Architecture agreed; implementation/acceptance outstanding |
| Video Agent / Видеоагент | Script → scenes/motion → local voice → timed subtitles → MP4/SRT/poster/source → QA | DEV29 includes pinned upstream, Node 26, FFmpeg shared LGPL, Canvas and encoder patch; local silent + narrated H.264/AAC MP4/SRT/poster smokes passed, including a narrated render through the frozen app's _internal runtime; CI #91 runtime staging, silent render, packaged-runtime/document verification, post-package render smoke against _internal, frozen-EXE smoke and concept-comparison packaging all passed; clean-machine narrated E2E remains open |
| DeskDive Agent / Desktop Agent | Screen observation, semantic tree, mouse/keyboard, immediate pause on physical user input, local confirmation for risky actions | DEV29 packages DeskDive v0.5.2; CI verifies MCP initialize/tool discovery; read-only desktop_observe screenshot passed on target PC, but active-browser semantic tree is truncated and no desktop_act was performed. Full physical desktop interaction, user-interruption and risk-confirmation E2E remain pending |
| Skills / Навыки | Modular skills that can be chained and extended; each skill declares inputs, outputs, permissions and tests | Catalog foundation exists; complete skill coverage needs inventory and tests |
| Tools and plugins / Инструменты и плагины | CRUD/enable/disable/configure, least privilege, status and health | UI and registry foundations exist; unified lifecycle UI outstanding |
| Figma/Photoshop/Office / Дизайн и офис | Operate through supported APIs/plugins first, GUI automation as controlled fallback | Figma partly present; Photoshop/Office workflows not complete |
| Finance and spreadsheets / Финансы и таблицы | Dictated income/expense rows, Excel first, Google Sheets integration, filters and summaries | User requirement recorded; complete end-to-end workflow outstanding |
| Mail/messages/calendar / Почта, сообщения, календарь | Search/read/draft/send only through connected providers and explicit action permissions; calendar/task sync | Target domains agreed; provider integrations must be verified individually |
| GitHub/Cloudflare / Разработка и деплой | Inspect repos, edit code, run tests, manage approved GitHub/Cloudflare workflows and verify deployments | Developer tools foundation exists; deploy integration and safeguards need E2E |
| Self-improvement research / Саморазвитие | Periodically research tools/repos and propose evidence-based improvements; never self-modify without approval | Policy agreed; scheduled research and proposal UI outstanding |
| Android companion / Android | Secure pairing, voice/text requests, task status, confirmations and notifications against Windows agent | Initial Kotlin/Compose chat client, TLS-pinned LAN gateway, one-time pairing and device revocation in Draft PR #22; Gradle build, backend tests and real-device acceptance remain unverified. Voice, push and sync remain. |

## 3. Mandatory safety invariants / Обязательные инварианты безопасности

1. Dangerous, irreversible, external, financial, publication and deployment actions require explicit confirmation unless the user has configured a narrow, revocable policy.
2. Physical user input immediately interrupts desktop automation; local confirmation cannot be bypassed by an external MCP client.
3. No automatic replay of a step with an ambiguous side effect after crash. Inspect and resolve it explicitly.
4. No untrusted dynamic code loading from a skill/manifest. Only trusted, reviewed adapters are registered.
5. Every tool call is checked at execution time by ToolRegistry/SecurityManager; manifests never grant permissions.
6. Secrets stay in OS credential storage or provider-managed authorization, never source code/logs.
7. Optional engine failure degrades only that feature, not chat, tasks or local memory.
8. No cryptocurrency mining, idle-compute monetization or silent expansion of privileges.
9. User can pause/stop execution and see what Oleg did, what it is doing and what remains.

1. Опасные, необратимые, внешние, финансовые действия, публикации и деплой требуют явного подтверждения, если пользователь не настроил узкую и отзываемую политику.
2. Физический ввод пользователя немедленно прерывает desktop automation; внешние MCP-клиенты не могут обойти локальное подтверждение.
3. После сбоя нельзя автоматически повторять шаг с неоднозначным побочным эффектом. Сначала его нужно проверить и разрешить явно.
4. Запрещена динамическая загрузка недоверенного кода из skill/manifest. Регистрируются только доверенные проверенные адаптеры.
5. Каждый вызов инструмента проверяется ToolRegistry/SecurityManager в момент исполнения; manifest не выдаёт разрешения.
6. Секреты хранятся в системном хранилище учётных данных или у провайдера авторизации, но не в исходниках и логах.
7. Сбой optional-движка ухудшает только его функцию, а не чат, задачи и локальную память.
8. Не добавлять майнинг криптовалют, монетизацию вычислений в простое или незаметное расширение прав.
9. Пользователь может поставить выполнение на паузу/остановить и видеть, что Олег сделал, делает и что осталось.

## 4. Release gates / Блокирующие критерии релиза

A build is not an MVP release until all gates below pass on the target Windows machine:

- [ ] **Source reconciliation:** import the exact local dev24 changes into GitHub without overwriting local work; review the resulting diff.
- [ ] **Architecture:** one dispatcher; EngineManager lifecycle is wired; no resource teardown while workers/engines remain active.
- [ ] **Runtime packaging:** Node 26, FFmpeg, DeskDive, explainer-video assets, local voice runtime and model paths are resolved portably; missing optional components produce a clear degraded state.
- [ ] **Core E2E:** user request → clarification → research → file creation → file verification → open in Notepad, with visible execution log and persisted checkpoints.
- [ ] **Desktop E2E:** observe → confirm → act → verify; physical user input stops automation.
- [ ] **Video E2E:** Russian narration, word-aligned subtitles, MP4/SRT/poster/source, duration/frame/audio QA, packaged runtime.
- [ ] **Figma E2E:** inspect and create/edit a test design through supported integration.
- [ ] **Photoshop E2E:** import a test asset, perform a supported edit and verify output; otherwise clearly mark as not included in this MVP build.
- [ ] **Productivity E2E:** tasks/reminders CRUD, timezone correctness, notes/memory search, optional TTS.
- [ ] **Spreadsheet E2E:** dictated ledger entry, one row per transaction, summary and filters; verify Excel and Google Sheets separately.
- [ ] **Security E2E:** approval gates, audit log, secret redaction, path containment, ambiguous-step recovery and physical-intervention stop.
- [ ] **Regression:** full pytest, compileall, JS syntax, diff check, Windows GUI smoke, clean one-folder EXE launch, archive integrity and hashes.
- [ ] **Android:** build the Kotlin client, run backend tests, verify TLS-pinned pairing and text chat on a real device, then add voice/status/confirmation/notification acceptance before claiming Android MVP support.
- [ ] **Deliverables:** Oleg.exe, verified archive, Russian start guide, bilingual release notes, concept comparison (done/partial/not done), known limitations and SHA256 hashes.

Сборка не считается MVP-релизом, пока все применимые критерии не пройдены на целевой Windows-машине. Android нельзя объявлять поддерживаемым MVP, пока не проверены защищённое сопряжение и базовый цикл команд/статуса/подтверждений на реальном устройстве.

## 5. Current blockers / Текущие блокеры

- The local dev24 branch is not published. The current GitHub dev25 branch was created from dev23 and does not contain the exact local DeskDive/Video Agent source changes.
- The Windows Desktop Commander connection has been unstable; therefore no current local build, full test run or EXE verification can be claimed.
- The current published spec was previously found not to package all optional runtime assets. The exact local spec patch has not been confirmed.
- Figma has a foundation; Photoshop and external providers need verified implementations and acceptance tests. Android now has a first code foundation in Draft PR #22, but build and device acceptance remain open.
- This branch can improve source code and release discipline, but GitHub commits alone do not prove that the local app works.

- Локальная ветка dev24 не опубликована. Текущая GitHub-ветка dev25 создана от dev23 и не содержит точных локальных исходников DeskDive/Video Agent.
- Подключение Windows Desktop Commander нестабильно; поэтому нельзя утверждать, что выполнена текущая локальная сборка, полный тестовый прогон или проверка EXE.
- Ранее выяснилось, что опубликованный spec не упаковывает все optional runtime assets. Применение точного локального патча spec не подтверждено.
- Для Figma есть основа; Photoshop и внешние провайдеры требуют проверенной реализации и приёмочных тестов. Для Android добавлена первая кодовая основа в Draft PR #22, но сборка и проверка устройства остаются открытыми.
- Эта ветка может улучшать исходники и дисциплину релиза, но коммиты GitHub сами по себе не доказывают работоспособность локального приложения.

## 6. Delivery rule / Правило выдачи

Do not call the product “ready” based on a roadmap, code presence, a successful unit-test subset, or a GitHub commit. The final handoff must include a tested Windows build and a transparent feature comparison. If a capability is only partially implemented, label it **partial** and describe its exact boundary.

Нельзя объявлять продукт «готовым» на основании дорожной карты, наличия кода, успешного поднабора unit-тестов или коммита GitHub. Финальная передача должна включать протестированную Windows-сборку и честное сравнение функций. Если функция реализована частично, отметить **частично** и указать точные границы.

## Security approval UI / ????????? ?????????????

- ?? The HTML Security page now renders pending approval cards with one-time Approve/Reject controls. Both decisions pass through Qt WebChannel to a native Python confirmation dialog; approval is hash-bound, one-time, expires after five minutes, and never executes the action by itself. / HTML-???????? ?????????????? ?????????? ??????? ? ???????? ???????????? ????????? ? ??????????; ??????? ???????? ????? Qt WebChannel ? ????????? ???? ????????????? Python. ????????? ????????? ? ??????????, ????????? ???? ??? ? ??????? ???? ????? ? ???? ???????? ?? ?????????.
- ?? Full Desktop Agent E2E remains pending the user's explicit approval and DeskDive's local Confirm/Stop. / ?????? E2E-???? Desktop Agent ??????? ?????? ????????????? ???????????? ? ?????????? Confirm/Stop ? DeskDive.
