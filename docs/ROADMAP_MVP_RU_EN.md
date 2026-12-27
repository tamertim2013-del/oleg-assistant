# Oleg 4.3.0 MVP Roadmap / Дорожная карта MVP Олега 4.3.0

**Last updated / Обновлено:** 2026-12-27  
**Active integration branch / Активная ветка интеграции:** `dev/4.3.0-dev28-video-desktop-agents`  
**Draft pull request / Черновой PR:** [#12 — DEV28 Video Agent + DeskDive](https://github.com/tamertim2013-del/oleg-assistant/pull/12)

## Status legend / Обозначения

- 🟢 **Done / Готово** — implemented and supported by a recorded test or repository/CI evidence. This does not automatically mean full product-level acceptance.
- 🟡 **Remaining / Осталось** — not implemented, not integrated, or not yet verified at the required level.
- A build artifact is a **candidate**, not a release, until the Windows runtime and acceptance gates pass.
- Статусы меняются на 🟢 только при наличии подтверждения. Успешный unit-тест не заменяет ручную проверку приложения на целевом ПК.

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
| 🟡 | Actual binary screenshot and semantic UI-tree observation / Скриншот и semantic UI tree реального бинарного файла | Not yet verified |
| 🟡 | Image-to-vision forwarding / Передача изображения в vision-модель | Intentionally not implemented |
| 🟡 | Confirm/act/verify workflow and physical-intervention stop / Цикл подтверждение-действие-проверка и остановка при вмешательстве пользователя | Real desktop E2E pending |
| 🟡 | Engine-management UI / UI управления движками | Not yet implemented |

## 4. Video Agent / Видеоагент

| Status | Work item / Задача | Evidence / Подтверждение |
|---|---|---|
| 🟢 | Portable runtime preflight for Node 26/24, FFmpeg, Python and explainer-video paths / Проверка переносимого runtime | `app/skills/video_agent/runtime.py` |
| 🟢 | Explicit degraded state when runtime is incomplete / Корректный degraded state при неполном runtime | Unit tests in DEV28 |
| 🟡 | Reconcile and import exact local dev24 renderer and voice pipeline / Сверить и перенести точные renderer и voice pipeline из локального dev24 | Local source is not yet merged into GitHub |
| 🟡 | Bundle portable Node, FFmpeg, Python environment, renderer and assets / Упаковать Node, FFmpeg, Python, renderer и ресурсы | Current candidate does not prove complete Video runtime packaging |
| 🟡 | Project creation and render tools wired into ToolRegistry / Инструменты создания проекта и рендера в ToolRegistry | Not yet exposed in DEV28 |
| 🟡 | Russian TTS, word-aligned subtitles, MP4/SRT/poster/source / Русская озвучка, синхронные субтитры и комплект файлов | Local dev24 smoke test was reported; exact source and runtime must be reconciled |
| 🟡 | Video QA: audio, duration, frames and output integrity / QA видео: звук, длительность, кадры и целостность | Full integrated acceptance pending |

## 5. Main application and user workflows / Приложение и пользовательские сценарии

| Status | Work item / Задача | Evidence / Подтверждение |
|---|---|---|
| 🟢 | Tasks/reminders CRUD foundation and tests / Основа CRUD задач и напоминаний | Included in MVP branch |
| 🟡 | Verify timezone correctness, notifications and Kanban UX on target PC / Проверить часовые пояса, уведомления и Kanban на целевом ПК | Manual Windows acceptance pending |
| 🟢 | Local notes/search foundation / Основа локальных заметок и поиска | Existing ToolRegistry and tests |
| 🟡 | Complete Oleg Memory user interface and acceptance / Завершить интерфейс памяти и приёмку | Full UX acceptance pending |
| 🟡 | Voice packaging: GigaAM v4 primary, Whisper Small fallback, optional TTS / Упаковка голоса: GigaAM v4, Whisper Small и переключатель TTS | DEV29 adds RHVoice SAPI5 primary candidate with Piper fallback and mocked tests; install, real Windows playback and frozen-EXE validation remain pending / DEV29 добавляет RHVoice SAPI5 как основной кандидат и Piper как резерв, тесты с заглушками; установка, реальное воспроизведение в Windows и проверка EXE остаются незавершёнными |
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
| 🟡 | User starts PC and authorizes remote access; reconcile local dev24 without overwriting it / Пользователь запускает ПК и разрешает доступ; сверить dev24 без потери локальных изменений | Waiting for user's explicit signal; no remote session started |
| 🟡 | Import and review exact local changes, including `oleg.spec` and runtime assets / Перенести и проверить локальные изменения, включая `oleg.spec` и runtime assets | Not yet reconciled |
| 🟡 | Full target-PC Windows GUI/E2E acceptance / Полная GUI/E2E приёмка на ПК пользователя | Pending |
| 🟡 | Verify clean EXE launch, graceful shutdown, logs and archive integrity / Проверить чистый запуск EXE, остановку, логи и архив | Candidate built; runtime acceptance pending |
| 🟡 | Final deliverables: EXE, verified archive, SHA256, Russian guide, bilingual release notes and done/partial/not-done comparison / Итоговая поставка и сравнение концепции | Pending final acceptance |
| 🟡 | Android companion pairing and real-device command/status/confirmation test / Сопряжение Android и проверка команд/статуса/подтверждений на устройстве | No verified Android implementation in current branch |
| 🟡 | MVP release gate review and final sign-off / Проверка всех критериев и финальный выпуск MVP | Blocked until all required gates pass |

## 7. Immediate next steps / Ближайшие шаги

1. 🟡 Trigger and pass a fresh DEV28 Windows CI run for the latest commits.
2. 🟡 Fix any real failures from MCP handshake or frozen EXE startup smoke test; do not weaken safety checks to make CI green.
3. 🟡 Add/verify focused tests for DeskDive process lifecycle and authorization edge cases.
4. 🟡 Reconcile the exact local dev24 renderer/voice sources after the user authorizes workstation access.
5. 🟡 Complete real Windows Desktop, Video, voice, Figma and core cross-app E2E.
6. 🟡 Close every mandatory release gate, prepare final package and publish a bilingual evidence-based release comparison.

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
