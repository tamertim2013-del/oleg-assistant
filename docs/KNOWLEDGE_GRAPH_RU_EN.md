# Oleg DEV29 user handoff / Передача DEV29 пользователю

## RU — Получение и запуск

**Это Windows feature candidate, а не финальный релиз MVP.**

- GitHub PR: https://github.com/tamertim2013-del/oleg-assistant/pull/15
- Windows CI #91 artifact: https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52095342442/artifacts/17970078694
- Inner ZIP SHA-256: 4154F01D5F308CECFAA180F0B8E35E921630C1DDC627C9FB280B73E743F6195F
- Artifact size: 639,072,842 bytes; outer digest: 2f14fc57b97041d7cdc7c224d4b21ac810b3455f7206e75f156f61cc6c7aed7f; expires 2027-01-03.
- Windows runtime bundle: Node.js 26.15.1, FFmpeg 9.1 shared LGPL, @napi-rs/canvas 1.2.1.
- Runtime hashes and licenses: docs/VIDEO_RUNTIME_LICENSES_RU_EN.md.
- Concept comparison / Сравнение концепции: docs/DEV29_CONCEPT_COMPARISON_RU_EN.md.

1. Скачайте [Windows CI #91 artifact](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52095342442/artifacts/17970078694). Его внутренний ZIP имеет SHA-256 4154F01D5F308CECFAA180F0B8E35E921630C1DDC627C9FB280B73E743F6195F. Не используйте старый CI #85 artifact для Video Agent.
2. Распакуйте архив полностью в отдельную папку.
3. Запускайте Олег.exe из распакованной папки. Не переносите EXE отдельно от остальных файлов.
4. Ollama остаётся отдельной службой Windows; локальные LLM-модели не входят в ZIP.
5. Node.js, FFmpeg LGPL и Canvas включаются в feature candidate. Provisioning script scripts/provision_video_bundle.ps1 может восстановить эти runtime в %LOCALAPPDATA%\OlegAssistant\tools без прав администратора.
6. Для озвученных видео нужен отдельный Python voice runtime. Скрипт scripts/setup_video_runtime.ps1 готовит его; локальные Piper/Whisper модели остаются пользовательскими данными и не входят в ZIP.
7. Переключатель озвучивания ответов сохранён. Активный порядок синтеза: RHVoice SAPI5 → Piper Dmitri. На проверенном ПК RHVoice не установлен (запрос UAC был отменён), поэтому используется Piper.
8. Piper voice model на текущем ПК расположена в %LOCALAPPDATA%\OlegAssistant\models\piper\ru_RU-dmitri-medium.onnx. На другом ПК модель нужно подготовить отдельно.

## EN — Download and launch

**This is a Windows feature candidate, not the final MVP release.**

- GitHub PR: https://github.com/tamertim2013-del/oleg-assistant/pull/15
- Windows CI #91 artifact: https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52095342442/artifacts/17970078694
- Inner ZIP SHA-256: 4154F01D5F308CECFAA180F0B8E35E921630C1DDC627C9FB280B73E743F6195F
- Artifact size: 639,072,842 bytes; outer digest: 2f14fc57b97041d7cdc7c224d4b21ac810b3455f7206e75f156f61cc6c7aed7f; expires 2027-01-03.
- Windows runtime bundle: Node.js 26.15.1, FFmpeg 9.1 shared LGPL, @napi-rs/canvas 1.2.1.
- Runtime hashes and licenses: docs/VIDEO_RUNTIME_LICENSES_RU_EN.md.
- Concept comparison / Сравнение концепции: docs/DEV29_CONCEPT_COMPARISON_RU_EN.md.

1. Download the [Windows CI #91 artifact](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52095342442/artifacts/17970078694). Its inner ZIP SHA-256 is 4154F01D5F308CECFAA180F0B8E35E921630C1DDC627C9FB280B73E743F6195F. Do not use the older CI #85 artifact for Video Agent.
2. Extract the complete archive into a dedicated folder.
3. Launch Олег.exe from the extracted folder. Do not separate the EXE from the rest of the files.
4. Ollama remains a separate Windows service; local LLM models are not included in the ZIP.
5. Node.js, LGPL FFmpeg and Canvas are included in the feature candidate. scripts/provision_video_bundle.ps1 can restore these runtimes under %LOCALAPPDATA%\OlegAssistant\tools without administrator rights.
6. Narrated videos require a separate Python voice runtime. scripts/setup_video_runtime.ps1 prepares it; local Piper/Whisper models remain user data and are not included in the ZIP.
7. The speech-output toggle is preserved. Active synthesis order: RHVoice SAPI5 → Piper Dmitri. RHVoice is not installed on the validated PC yet (the UAC request was cancelled), so Piper is used.
8. The Piper voice model exists on the current PC at %LOCALAPPDATA%\OlegAssistant\models\piper\ru_RU-dmitri-medium.onnx. Provision it separately on another PC.

## Validation / Проверки

- Local Windows test suite: **253 passed, 2 skipped**.
- Previous GitHub CI #85: **250 passed**, core-only artifact; it did not stage Video Agent runtime.
- GitHub CI #91: **255 passed**; runtime provisioning, DeskDive MCP, pre-package and post-package Video Agent renders, PyInstaller, packaged-runtime/document checks and 15-second frozen-EXE smoke all passed. The bilingual concept comparison is included. [Artifact #17970078694](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52095342442/artifacts/17970078694), inner ZIP SHA-256: 4154F01D5F308CECFAA180F0B8E35E921630C1DDC627C9FB280B73E743F6195F.
- Local Node 26.15.1 + FFmpeg LGPL shared + Canvas 1.2.1 provisioned and verified by SHA-256 and runtime checks.
- Silent Video Agent smoke render passed with H.264 via Windows Media Foundation h264_mf.
- Narrated local smoke render passed with Piper Dmitri + Whisper word alignment: H.264/AAC MP4, 1920×1080, 2.048 s, SRT and poster generated; Russian subtitle text verified as UTF-8.
- Packaged-runtime silent render passed using the frozen app's actual _internal folder.
- Packaged-runtime narrated render also passed on the target PC using _internal Node/FFmpeg/Canvas plus AppData Piper/Whisper runtime: H.264/AAC MP4 1920×1080, 2.005333 s, UTF-8 SRT; encoder h264_mf.
- The new local LGPL frozen EXE (67,197,232 bytes; SHA-256 DC6B0EC3ECF71604A9DD99AC33AB9B826ADABEE865652286DFA2F5B1E5FE0A1A) launched, showed a visible/responding window and remained alive for 15 seconds, then closed gracefully. CI #91 independently passed the frozen-EXE startup smoke.
- RHVoice installation and RHVoice-specific playback remain unverified.
- Full app E2E, clean-machine setup and Android companion acceptance are not complete.

## Remaining MVP gates / Что осталось до MVP

- Complete full Desktop Agent observe → act → verify and interruption/risk-confirmation E2E.
- Validate narrated voice-runtime provisioning on a clean Windows profile; compare RHVoice with the verified Piper fallback.
- Validate narrated-video setup on a clean Windows profile, including Python voice runtime and model provisioning.
- Install RHVoice only after explicit local UAC approval; validate voice selection, sound quality and cancellation.
- Complete Figma/Photoshop, finance/Sheets, mail/calendar, skills/plugins and Android acceptance.
- Run the full release acceptance matrix before removing Draft status or calling this an MVP.

## Desktop Agent smoke test / Smoke-тест Desktop Agent

**EN:** To run the prepared Notepad smoke test, open Oleg ? Security. Scroll to the bottom of the pending request card, choose Approve once, then confirm the native Python/Windows dialog. This authorizes only the exact one-time workflow; DeskDive still requires its own local Confirm/Stop safeguard. Temporary file: `%LOCALAPPDATA%\Temp\OlegDesktopSmoke\desktop-agent-smoke-20261227.txt`. Expired approvals cannot be reused.

**RU:** Чтобы выполнить подготовленный smoke-тест Блокнота, открой Олег → «Безопасность». Прокрути карточку запроса вниз, нажми «Одобрить на один вызов», затем подтверди действие в системном окне. Это разрешает только точный одноразовый сценарий; DeskDive всё равно потребует собственное локальное подтверждение Confirm/Stop. Временный файл: `%LOCALAPPDATA%\Temp\OlegDesktopSmoke\desktop-agent-smoke-20261227.txt`. Истёкшие запросы нельзя использовать повторно.

The Notepad action has not yet been executed. It remains behind the one-time Security approval and DeskDive's separate local confirmation. / Действие в Блокноте ещё не выполнялось: для него нужны одноразовое подтверждение в «Безопасности» и отдельное локальное подтверждение в DeskDive.

### Google Sheets integration / Интеграция Google Sheets

- RU: В разделе «Финансы» добавлена кнопка Google Sheets. При первом подключении выберите OAuth Client JSON типа Desktop app из Google Cloud Console; Олег откроет браузер для авторизации, создаст таблицу и сохранит OAuth-токен локально. Последующая синхронизация заменяет лист полным снимком локальных операций. Инструкция: `docs/GOOGLE_SHEETS_SETUP_RU_EN.md`. Облачный E2E пока не выполнялся: OAuth client JSON не выбран, пользовательская авторизация не предоставлена.
- EN: Finance now includes a Google Sheets button. On first use, select a Desktop-app OAuth Client JSON from Google Cloud Console; Oleg opens the browser for consent, creates a spreadsheet, and stores the OAuth token locally. Later syncs replace the worksheet with the full local transaction snapshot. Setup guide: `docs/GOOGLE_SHEETS_SETUP_RU_EN.md`. Cloud E2E has not been run because no OAuth client JSON has been selected and the user has not authorized the app.


## CI #100 and finance voice-entry / CI #100
EN: CI #100 passed end-to-end for commit 0a7d05bef48b6f2a0c07907d0a9e86f4326514d0. Artifact Oleg-Windows-Feature-Candidate (ID 17975306511), 644974520 bytes, SHA-256 digest 509901c3d61c7d121b7494982056a31cc85cfb3f1360fef04a4b1423b0f83695, expires 2027-01-03. Workflow: https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52105528023.
RU: CI #100 полностью прошёл для commit 0a7d05bef48b6f2a0c07907d0a9e86f4326514d0. Артефакт Oleg-Windows-Feature-Candidate (ID 17975306511), размер 644 974 520 байт, SHA-256 digest 509901c3d61c7d121b7494982056a31cc85cfb3f1360fef04a4b1423b0f83695, хранится до 03.01.2027.
EN: Finance voice entry now parses conservative Russian utterances and fills a reviewable draft. Ambiguous phrases are rejected; nothing is saved until the user submits the form. Local suite: 264 passed, 2 skipped. Live microphone/UI acceptance remains open.
RU: Голосовой ввод финансов разбирает консервативные русские фразы и заполняет проверяемый черновик. Неоднозначные фразы отклоняются; запись появляется только после отправки формы пользователем. Локальный набор: 264 теста прошли, 2 пропущены. Проверка реального микрофона и интерфейса остаётся незавершённой.


## Latest verified Windows feature candidate — CI #102 / Последняя проверенная Windows-сборка

**RU**
CI #102 полностью завершился успешно для commit `179a2c0160d5af4813d28d743022aa45dc7ab097`. Локально на Windows / Python 3.12.10 подтверждено **264 passed, 2 skipped**. Build job проверил DeskDive MCP, Video Agent до и после упаковки, packaged runtimes и запуск frozen `Олег.exe`. ZIP/SHA256 созданы и артефакт загружен.

Скачать: [Oleg-Windows-Feature-Candidate #17979896189](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52117277479/artifacts/17979896189)

- Размер: 644 977 988 байт.
- GitHub artifact digest: `sha256:a54b867e76b89382202ee5c6fba8107198e6729b4a5f6cd10311ae3bfc341530`.
- Истекает: 03.01.2027.
- Это feature candidate, не полный MVP. Ручная приёмка микрофона, Google OAuth, RHVoice, Desktop Agent E2E и Android остаются открытыми.

**EN**
CI #102 completed successfully for commit `179a2c0160d5af4813d28d743022aa45dc7ab097`. The full local Windows / Python 3.12.10 suite reported **264 passed, 2 skipped**. The build validated DeskDive MCP, Video Agent before and after packaging, packaged runtimes and frozen `Олег.exe` startup. ZIP/SHA256 were created and the artifact uploaded.

Download: [Oleg-Windows-Feature-Candidate #17979896189](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52117277479/artifacts/17979896189)

- Size: 644,977,988 bytes.
- GitHub artifact digest: `sha256:a54b867e76b89382202ee5c6fba8107198e6729b4a5f6cd10311ae3bfc341530`.
- Expires: 2027-01-03.
- This is a feature candidate, not the complete MVP. Real microphone acceptance, Google OAuth, RHVoice, Desktop Agent E2E and Android remain open.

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

## Google Sheets localization and range fix / Исправление Google Sheets

**RU:** Исправлены повреждённые кодировкой строки в модуле Google Sheets: восстановлены название таблицы «Олег — Финансы», лист «Операции», русские заголовки и типы операций. Диапазоны очистки и записи теперь явно адресуют лист «Операции» и URL-кодируются для Sheets API. Тесты больше не закрепляют испорченные строки и проверяют заголовки, название листа и оба API-диапазона.

**EN:** Fixed encoding-corrupted strings in the Google Sheets module: restored the “Олег — Финансы” spreadsheet title, “Операции” worksheet, Russian column headers and transaction labels. Clear and write ranges now explicitly target the “Операции” sheet and are URL-encoded for the Sheets API. Tests no longer preserve corrupted strings and validate the headers, worksheet title and both API ranges.

## Knowledge Graph / Граф знаний

### RU
В отдельной feature-ветке добавлен первый срез визуальной памяти: локальные SQLite-узлы и связи, синхронизация существующих записей памяти/напоминаний/задач агента, SVG-карта с поиском, фильтрами и инспектором узла. Ручные связи создаются явно; удаление автоматически созданного узла не удаляет исходную запись. Для проверки в приложении откройте «Карта знаний». Автоматические тесты прошли, но ручная UI-приёмка и новая packaged-сборка ещё не выполнены.

### EN
The separate feature branch contains the first visual-memory slice: local SQLite nodes and edges, projection of existing memories/reminders/agent tasks, and an SVG map with search, filters, and a node inspector. Relationships are user-authored; deleting a source-backed graph node does not delete its original record. Open “Карта знаний” in the app to inspect it. Automated tests pass, but manual UI acceptance and a new packaged build are still pending.

Architecture: [KNOWLEDGE_GRAPH_RU_EN.md](KNOWLEDGE_GRAPH_RU_EN.md).


## Knowledge Graph — evidence-backed suggestions / Предложения связей с доказательствами

### RU
Добавлен второй этап графа: индексированные RAG-документы становятся узлами `document`; команда поиска находит точные упоминания названий других узлов в текстовых фрагментах. Олег показывает источник (ID фрагмента), выдержку и оценку уверенности. Связь не появляется автоматически: каждое предложение нужно подтвердить или отклонить. Повторный поиск не дублирует предложения. Это не генеративное семантическое извлечение; оно остаётся следующим этапом.

### EN
The second graph phase projects indexed RAG documents as `document` nodes and finds exact mentions of other node titles in indexed text chunks. Oleg displays the source chunk ID, evidence excerpt, and confidence score. No relationship is created automatically: each suggestion must be accepted or rejected. Repeated scans do not duplicate suggestions. This is not generative semantic extraction; that remains a later phase.


## Knowledge Graph update — local semantic AI / Обновление графа — локальный AI

**RU:** В feature-ветке добавлена кнопка «AI-анализ связей». Она использует выбранную локальную Ollama-модель в фоновом потоке. Модель предлагает связи только между существующим документом и существующими узлами; код проверяет допустимый тип связи и дословную цитату из исходного фрагмента. Все результаты остаются предложениями на проверку. Облачные API не вызываются, рёбра автоматически не создаются. Проверено fake-provider тестами в составе локального набора: 278 passed, 2 skipped. Реальный smoke-test qwen2.5:7b на изолированном fixture прошёл (1 pending suggestion, 0 edges); ручная проверка окна пока не выполнена.

**EN:** The feature branch now includes an “AI relationship analysis” button. It uses the selected local Ollama model in a background thread. The model can suggest links only between an existing document and existing graph nodes; code validates the relationship type and verbatim quote from the source chunk. All results remain reviewable suggestions. No cloud API is called and no edges are created automatically. Fake-provider tests pass as part of the local suite: 278 passed, 2 skipped. A real qwen2.5:7b smoke test passed on an isolated fixture (1 pending suggestion, 0 edges); manual UI verification is still pending.

CI #114 phase-1 artifact: https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52130214735/artifacts/17984842212
CI #115 phase-2: https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52130989135


## Knowledge Graph CI #117 and broader source projection / CI #117 и расширение источников

**RU:** Актуальный semantic-AI commit 591840437b4f13fc818e51ec9cd7df9af8c6d665 прошёл оба Windows job CI #117. Артефакт 17986100533, 645 003 843 байта, SHA256 11d4dfa700707fdc04d131c295f3bc68870bcaee9342872888306e4f73d61865. После этого локально расширена синхронизация графа: заметки, заголовки диалогов, project-category memories и явные зависимости задач агента. Тексты сообщений и финансы не копируются в граф. Новый набор: 279 passed, 2 skipped. Расширение источников ожидает отдельный CI.

**EN:** The current semantic-AI commit 591840437b4f13fc818e51ec9cd7df9af8c6d665 passed both Windows jobs in CI #117. Artifact 17986100533, 645,003,843 bytes, SHA256 11d4dfa700707fdc04d131c295f3bc68870bcaee9342872888306e4f73d61865. Since then, graph synchronization was locally expanded to notes, conversation titles, project-category memories and explicit agent-task dependencies. Message bodies and finance records are excluded. New local suite: 279 passed, 2 skipped. The source expansion is awaiting its own CI run.

CI #117: https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52132162540
Artifact: https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52132162540/artifacts/17986100533


## Knowledge Graph phase 4 — source projection and UI filters / Проекция источников и фильтры

**RU**
- Проекция графа расширена на заметки, заголовки последних 100 диалогов, воспоминания категории `projects` и явные зависимости задач агента.
- Тексты сообщений диалогов не копируются; финансовые операции не включаются в общий граф.
- Добавлены фильтры типов узлов «Заметки» и «Диалоги».
- CI #118 для commit `e39559e92ec8f4f0197beadac72f1afe19a8ee20`: Windows tests и Windows build — success. Артефакт `17989457755`, 645 001 537 байт, digest `sha256:fa1cb1e01c5add76e5c334855d1b098f56435651c319a6640661b7405d789b49`.
- CI #120 проверил тот же Git tree, что и текущий PR head (tree `227aa767c899e971697fc1a019e8b534f774ce66`): оба job — success. Артефакт `17990186263`, 645 003 877 байт, digest `sha256:8489cfe17a44b78ab6a20fe933b0c308b26235f5ad174a2b9d3bb6226f6cd2a3`.
- Ручная проверка графа в упакованном приложении на целевом ПК остаётся открытой.

**EN**
- Graph projection now includes notes, titles of the latest 100 conversations, `projects` memories, and explicit agent-task dependencies.
- Conversation message bodies are not copied; finance transactions remain outside the general graph.
- Added graph type filters for Notes and Conversations.
- CI #118 for commit `e39559e92ec8f4f0197beadac72f1afe19a8ee20`: Windows tests and Windows build both succeeded. Artifact `17989457755`, 645,001,537 bytes, digest `sha256:fa1cb1e01c5add76e5c334855d1b098f56435651c319a6640661b7405d789b49`.
- CI #120 validated the same Git tree as the current PR head (tree `227aa767c899e971697fc1a019e8b534f774ce66`): both jobs succeeded. Artifact `17990186263`, 645,003,877 bytes, digest `sha256:8489cfe17a44b78ab6a20fe933b0c308b26235f5ad174a2b9d3bb6226f6cd2a3`.
- Manual graph acceptance in the packaged app on the target PC remains open.

CI #118: https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52143514257
CI #120: https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52144125584

## Knowledge Graph phase 5 — bounded chat context / Контекст графа в чате

**RU**
Добавлен код интеграции в `MemoryManager.context_for`: перед поиском обновляется проекция источников (поэтому графовый контекст доступен, даже если пользователь не открывал вкладку карты), затем по словам запроса выбираются до трёх релевантных узлов и до пяти соседей по одному ребру. В контекст попадают только записи из канонической таблицы рёбер — ручные/явные связи, подтверждённые предложения и детерминированные зависимости задач. Pending AI suggestions не читаются и не влияют на ответы. Для узлов и рёбер передаётся источник/ID и описание происхождения; графовый контекст явно помечен как справочные данные, а не инструкции; длина контекста ограничена. Финансовые типы узлов исключены. Обычная долговременная память остаётся отдельной секцией, граф не выдаётся за проверенную память. Добавлены тесты на pending-изоляцию, provenance, финансовое исключение, лимиты и отсутствие нерелевантных узлов. Проверка CI для нового commit ещё ожидается.

**EN**
Added chat-context integration in `MemoryManager.context_for`: source projection is refreshed before retrieval, so graph context is available even if the user has not opened the graph page; query terms then select up to three relevant anchor nodes and up to five one-hop neighbors. Only canonical graph edges are read: manual/explicit links, accepted suggestions, and deterministic task dependencies. Pending AI suggestions are not read and cannot influence answers. Node/edge source IDs and relationship provenance are included; graph context is explicitly marked as reference data rather than instructions; context length is bounded. Finance node types are excluded. Explicit long-term memory remains a separate section and graph context is not presented as verified memory. Tests cover pending-suggestion isolation, provenance, finance exclusion, size limits, and irrelevant-node exclusion. CI validation for the new commit is pending.


## Knowledge Graph phase 6 — stale source reconciliation / Этап 6 — сверка устаревших источников

**RU**
- Проекция синхронизируется с текущими источниками: memory, reminders/tasks, notes, conversations, RAG documents и agent tasks.
- Если исходная запись удалена, соответствующий управляемый узел не удаляется физически: он получает `metadata.projection_status=stale` и `stale_since`.
- Устаревшие узлы исключаются из графового контекста обычного чата.
- Пользовательские узлы и рёбра не удаляются и не переписываются механизмом сверки. Связи с устаревшими узлами сохраняются для ручного восстановления/проверки.
- Список диалогов в боковой панели ограничен 100 элементами, но сверка использует полный набор ID диалогов, чтобы не помечать старые диалоги за пределами панели как удалённые.
- Тесты проверяют сохранение пользовательского ребра, stale-маркировку удалённой заметки, исключение stale-узла из chat context и отсутствие ложной stale-маркировки старых диалогов.
- Локально на Windows: 15 целевых тестов Knowledge Graph/Memory прошли. Полный suite и CI для этого изменения выполняются.

**EN**
- The projection reconciles against current memory, reminders/tasks, notes, conversations, RAG documents, and agent-task sources.
- When a source record is deleted, its managed graph node is retained and marked with `metadata.projection_status=stale` and `stale_since`; it is not physically deleted.
- Stale nodes are excluded from normal chat graph context.
- User-authored nodes and edges are not deleted or rewritten by reconciliation. Edges connected to stale nodes remain available for manual recovery/review.
- The sidebar lists at most 100 conversations, but reconciliation uses the complete conversation ID set so older conversations outside the sidebar are not falsely marked deleted.
- Tests cover preservation of a user-authored edge, stale marking after note deletion, exclusion from chat context, and correct handling of older conversations.
- Windows local validation: 15 targeted Knowledge Graph/Memory tests passed. Full suite and CI for this change are in progress.


## Knowledge Graph phase 7 — stale-node visualization / Этап 7 — визуализация устаревших узлов

**RU**
- Узлы с `metadata.projection_status=stale` отображаются с приглушённой заливкой, пунктирной рамкой и предупреждающим знаком.
- В подписи узла указано «устарел», а подсказка объясняет, что исходная запись больше не найдена, но сам узел сохранён для истории.
- В фильтре карты появился пункт «Устаревшие»; поиск также находит такие узлы по словам «устарел» и `stale`.
- Счётчик показывает число устаревших узлов среди текущей выборки. Инспектор показывает статус и дату обнаружения.
- Локально на Windows: полный набор тестов — 286 passed, 2 skipped; целевые Knowledge Graph/Memory — 15 passed; `node --check app/webui/app.js` и `git diff --check` прошли.
- Приложение запущено из рабочей копии на ПК; ручная визуальная проверка пользователем и CI #140 ещё открыты.

**EN**
- Nodes with `metadata.projection_status=stale` use a muted fill, dashed outline, and warning marker.
- The node subtitle says “устарел” (stale); its tooltip explains that the source record is missing while the graph node is retained for history.
- The graph filter includes “Устаревшие” (Stale); search also matches “устарел” and `stale`.
- The counter reports stale nodes in the current selection. The inspector displays status and detection date.
- Windows local validation: full suite — 286 passed, 2 skipped; focused Knowledge Graph/Memory — 15 passed; `node --check app/webui/app.js` and `git diff --check` passed.
- The app was launched from the working copy on the PC; user visual acceptance and CI #140 remain open.


## Восстановление источников / Source recovery

Устаревшие проекции не удаляются: при возвращении исходной записи повторная синхронизация обновляет существующий узел и снимает `projection_status=stale` вместе с `stale_since`. Это позволяет восстановить актуальность без потери пользовательских связей.

Stale projections are retained rather than deleted. When the source record returns, re-sync updates the existing node and clears `projection_status=stale` and `stale_since`, restoring its current status without losing user-authored edges.


## Context privacy boundary / Граница приватности контекста

**RU:** При сборке контекста диалога финансовые записи исключаются по двум независимым признакам: `node_type` и `source_type`. Это важно для ручных или импортированных узлов, у которых тип отображения может быть общим (например, `project`), но источник остаётся финансовым. Исключение действует до выбора якорей и соседей, поэтому финансовая запись не попадёт в контекст и через связь с обычным узлом. Добавлен регрессионный тест на такой случай.

**EN:** Financial records are excluded from chat graph context using both `node_type` and `source_type`. This protects manually created or imported nodes whose display type may be generic (for example, `project`) while their provenance remains financial. Filtering happens before anchor and neighbor selection, so a financial record cannot enter context through an edge from an ordinary node. A regression test covers this case.


## Archived memory and chat context / Архивная память и контекст диалога

**RU:** Архивированные записи памяти остаются доступными в разделе управления и в графе для истории, но исключаются из контекста новых ответов. Фильтр применяется по метаданным проекции памяти до выбора узлов и соседей. Финансовые источники также исключаются независимо от отображаемого типа узла.

**EN:** Archived memory records remain available in management views and graph history, but are excluded from new chat context. The filter uses memory projection metadata before selecting anchors and neighbors. Financial sources are also excluded independently of their display node type.


## Semantic extraction privacy boundary / Граница приватности семантического извлечения

**RU:** При подготовке запроса к локальной языковой модели из каталога кандидатов исключаются финансовые узлы по `node_type` и `source_type`, архивированные записи памяти и устаревшие проекции. Фильтрация выполняется до формирования prompt: эти записи не отправляются модели даже для предложения связи. Это дополняет фильтр контекста обычного диалога.

**EN:** Before constructing a local-model prompt, candidate nodes are filtered to exclude financial nodes by both `node_type` and `source_type`, archived memory records, and stale projections. These records are not sent to the model even for link-suggestion purposes. This complements the normal chat-context privacy filter.


## Document mention privacy parity / Единая граница приватности упоминаний

**RU:** Детерминированный поиск упоминаний применяет те же фильтры, что и локальный семантический экстрактор: финансовые типы исключаются по source_type и node_type, архивная память и stale-проекции не становятся целями предложений; устаревшие RAG-документы не используются как источники. Предложения остаются review-only и требуют точного фрагмента текста. Добавлен тест на одновременное упоминание обычного проекта, финансового узла, архивной памяти и удалённой заметки.

**EN:** Deterministic mention matching now applies the same filters as the local semantic extractor: financial types are excluded by source_type and node_type, archived memory and stale projections cannot become suggestion targets, and stale RAG documents are not used as sources. Suggestions remain review-only and require exact text evidence. A test covers a document mentioning a normal project, a finance node, archived memory, and a deleted note.