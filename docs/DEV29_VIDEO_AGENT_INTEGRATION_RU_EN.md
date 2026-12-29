# DEV29 — Video Agent integration / Интеграция Video Agent

## Русский

### Что добавлено
- Полный локальный API Video Agent: проверка runtime, создание проекта, запись файлов проекта по allowlist, просмотр проектов и рендер.
- Проектные файлы ограничены `idea.md`, `sources.md`, `score.json`, `film.mjs` и `sound.mjs`; размер одной записи ограничен 250 КБ. Запись по symlink и выход за пределы проекта запрещены.
- Рендер объявлен `dangerous` и требует отдельного подтверждения через Security. Создание проекта и запись разрешённых файлов журналируются как `sensitive`.
- Код сцены выполняется через `blen-labs/explainer-video` в Node.js 26 permission worker; агенту запрещено запускать Node напрямую.
- Озвучка изолирована в отдельном Python 3.12 venv. PyAV зафиксирован на 18.0.0: установленный в основном Python PyAV 19.1.0 несовместим с используемым вызовом `metadata_errors`.
- Беззвучный проект может рендериться без Piper/Whisper; для озвученного проекта обязательны отдельный venv, Piper Dmitri и Whisper Small.
- Стартовая сцена получила заметный hook в первые 0,45 секунды и контрастную типографику.
- `oleg.spec` включает исходники renderer, лицензию, руководство, voice pipeline и setup script; Node 26, FFmpeg и Canvas включаются в сборку только если runtime-ресурсы заранее подготовлены.

### Проверка на Windows
- Локальный полный набор после интеграции и UTF-8 subprocess fix: **242 passed, 2 skipped**; `compileall` и `git diff --check` также прошли.
- Реальный беззвучный рендер: MP4 1920×1080, 3,0 с, без аудиодорожки, `quality_check_passed=true`.
- Реальный рендер с русской озвучкой: MP4 1920×1080, 3,05 с, аудио присутствует, SRT и poster созданы, `quality_check_passed=true`.
- В обоих случаях использовались локальные Node.js 26.15.1, FFmpeg 9.1, Canvas, Piper Dmitri и Whisper Small.
- Frozen one-folder EXE собран и запущен на Windows; процесс оставался активным после 15 секунд, создано Qt-окно приложения и дочерний `QtWebEngineProcess`. Это подтверждает запуск процесса/окна, но не полную готовность UI.
- Runtime preflight из упакованной папки `_internal` обнаружил renderer, Node 26, FFmpeg, FFprobe, Canvas, voice script, Python 3.12 venv, Piper Dmitri и Whisper Small: все 9 проверок `true`.
- Smoke test из упакованного runtime: беззвучный MP4 1920×1080, 3,0 с, audio=false, QA `clean: 90 frames, 0 cues, 0 words`.
- Smoke test из упакованного runtime с фразой «Привет мир»: MP4 1920×1080, 2,048 с, audio=true, SRT и poster созданы, QA `clean: 61 frames, 0 cues, 2 words`.
- Более длинная тестовая фраза была отклонена строгой проверкой совпадения Whisper и исходного текста. Это корректное fail-closed поведение, но надёжность выравнивания для длинных фраз требует дополнительного тестирования.
- Render approval через реальный UI и полный workflow через AgentRuntime остаются непроверенными.

### Runtime и ограничения
- Ветка содержит upstream explainer-video как pinned submodule: `56058a4269a597c82ff85068898982161429ed1c`.
- Опциональные локальные runtime-ресурсы: `tools/node26`, `tools/ffmpeg/bin`, `tools/video-node-cache/canvas`. Они игнорируются Git и не коммитятся как бинарные файлы.
- `scripts/setup_video_runtime.ps1` создаёт изолированное окружение `%LOCALAPPDATA%/OlegAssistant/tools/video-python` из Python 3.12 по `requirements-video.txt`.
- CI пока не скачивает Node 26, FFmpeg и Canvas для артефакта. Поэтому обычный CI build candidate без дополнительного provisioning не является полностью готовым Video Agent runtime.
- Не объявлять MVP готовым до проверки сборки EXE с этими runtime-ресурсами, подтверждения render approval в UI и end-to-end теста через AgentRuntime.

## English

### Delivered
- Full local Video Agent API: runtime preflight, project creation, allowlisted project-file writes, project inspection/listing, and rendering.
- Project writes are restricted to `idea.md`, `sources.md`, `score.json`, `film.mjs`, and `sound.mjs`; each write is capped at 250 KB. Symlink writes and paths outside the project are rejected.
- Rendering is classified as `dangerous` and requires a separate Security approval. Project creation and allowlisted file writes are audited as `sensitive` actions.
- Scene code runs through `blen-labs/explainer-video` in a Node.js 26 permission worker; the agent is instructed never to invoke Node directly.
- Voice generation is isolated in a dedicated Python 3.12 virtual environment. PyAV is pinned to 18.0.0 because the main Python's PyAV 19.1.0 is incompatible with the decoder's `metadata_errors` call.
- Silent projects can render without Piper/Whisper. Narrated projects require the isolated venv, Piper Dmitri, and Whisper Small.
- The starter scene now has a visible hook in its first 0.45 seconds and higher-contrast typography.
- `oleg.spec` includes renderer source, license, guide, voice pipeline, and setup script. Node 26, FFmpeg, and Canvas are included only when runtime assets are provisioned before building.

### Windows verification
- Local full suite after integration and the UTF-8 subprocess fix: **242 passed, 2 skipped**; `compileall` and `git diff --check` also passed.
- Real silent render: 1920×1080 MP4, 3.0 seconds, no audio stream, `quality_check_passed=true`.
- Real Russian narrated render: 1920×1080 MP4, 3.05 seconds, audio present, SRT and poster generated, `quality_check_passed=true`.
- Both runs used local Node.js 26.15.1, FFmpeg 9.1, Canvas, Piper Dmitri, and Whisper Small.
- A frozen one-folder EXE was built and launched on Windows; the process remained active after 15 seconds, and a Qt application window plus child `QtWebEngineProcess` were observed. This confirms process/window startup, not full UI readiness.
- Runtime preflight against the packaged `_internal` folder found the renderer, Node 26, FFmpeg, FFprobe, Canvas, voice script, Python 3.12 venv, Piper Dmitri, and Whisper Small: all 9 checks were `true`.
- Packaged-runtime silent smoke test: 1920×1080 MP4, 3.0 seconds, audio=false, QA `clean: 90 frames, 0 cues, 0 words`.
- Packaged-runtime narrated smoke test using “Привет мир”: 1920×1080 MP4, 2.048 seconds, audio=true, SRT and poster created, QA `clean: 61 frames, 0 cues, 2 words`.
- A longer test phrase was rejected by strict Whisper/source-text alignment. This is the intended fail-closed behavior, but alignment reliability for longer narration needs further testing.
- Render approval through the actual UI and a complete AgentRuntime workflow remain unverified.

### Runtime and limitations
- The upstream explainer-video source is pinned as a submodule at `56058a4269a597c82ff85068898982161429ed1c`.
- Optional local runtime assets are `tools/node26`, `tools/ffmpeg/bin`, and `tools/video-node-cache/canvas`. They are Git-ignored and are not committed as binaries.
- `scripts/setup_video_runtime.ps1` provisions `%LOCALAPPDATA%/OlegAssistant/tools/video-python` from Python 3.12 using `requirements-video.txt`.
- CI does not yet provision Node 26, FFmpeg, and Canvas into the build artifact. A standard CI build candidate without that provisioning is therefore not a fully ready Video Agent runtime.
- Do not mark the MVP complete until an EXE build with these runtime assets, UI render approval, and an AgentRuntime end-to-end test have passed.


## 29 Dec 2026 — Scenario workflow and storyboard validation / Сценарный процесс и проверка раскадровки

### RU

Добавлено в чистый интеграционный Draft PR #54 (старый расходящийся PR #48 оставлен без изменений):
- Пакет сценариев версии 1.0: от 2 до 5 альтернатив, каждая с 2–12 сценами и обязательными полями режиссуры.
- Сохранение сценариев, явный выбор пользователя и материализация выбранного варианта в selected_scenario.json, storyboard.json, storyboard.md, animation_plan.json (детерминированная временная шкала сцен) и score.json.
- Read-only валидатор проверяет ID выбранного сценария, целостность JSON/Markdown-раскадровки, соответствие озвучки и длительности.
- Запись film.mjs/sound.mjs и рендер блокируются, если сохранённый выбор, раскадровка или score.json расходятся.
- Оба файла film.mjs и sound.mjs должны содержать точный маркер ID выбранного сценария; стартовые заглушки и код от другого варианта не пройдут gate.
- Замена набора вариантов аннулирует прежний выбор, раскадровку и ранее созданные файлы анимации.

Core-адаптация в Draft PR #47 добавляет инструменты save/inspect/select/validate через WorkerGateway и отдельные SecurityManager policies. Оба PR остаются Draft, не объединены.

Фокусные тесты написаны, но в этом обновлении не запускались: GitHub Actions runner allocation ранее блокировался лимитом использования, Windows desktop сейчас offline. Реальная приёмка Core → process worker → renderer и packaged Windows остаётся открытой.

### EN

Added in clean integration Draft PR #54 (the older diverged PR #48 is left unchanged):
- Version 1.0 scenario package with 2–5 alternatives; each option contains 2–12 scenes and required directing fields.
- Scenario persistence, explicit user selection, and materialization into selected_scenario.json, storyboard.json, storyboard.md, animation_plan.json (deterministic scene start/end timeline), and score.json.
- A read-only validator checks the selected scenario ID, JSON/Markdown storyboard integrity, narration hand-off, and duration.
- Writing film.mjs/sound.mjs and rendering are blocked when the persisted selection, storyboard, or score.json disagree.
- Both film.mjs and sound.mjs must contain the exact selected scenario ID marker; starter placeholders and code from another option cannot pass the gate.
- Replacing the option set invalidates the previous selection, storyboard, and previously generated animation files.

The Core adaptation in Draft PR #47 adds save/inspect/select/validate tools through WorkerGateway with explicit SecurityManager policies. Both PRs remain Draft and unmerged.

Focused tests are authored but were not run in this update: GitHub Actions runner allocation was previously blocked by the usage limit, and the Windows desktop is currently offline. Real Core → process worker → renderer and packaged-Windows acceptance remain open.

### Progress / Прогресс

| Scope / Область | Implementation / Реализация | Verified / Проверено |
|---|---:|---:|
| Video Agent MVP overall / Video Agent MVP в целом | 42% | 18% |
| Scenario workflow + validation / Сценарии и валидация | 100% | 0% |
| Core adaptation / Адаптация Core | 90% | 0% |
| Animation code generation / Генерация кода анимации | 25% | 0% |
| Windows packaged release / Упакованный Windows-релиз | 25% | 0% |
