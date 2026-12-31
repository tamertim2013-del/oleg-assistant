# Video Agent — Creative Controls & Motion Reference Roadmap / Управление видео и перенос движений

**Status / Статус:** partially implemented / частично реализовано. The output-profile model, primary renderer dimensions/FPS wiring, codec-specific quality-preset mapping and batch-export planning slice are implemented on the PR branch. UI wiring, codec capability negotiation and real Windows export acceptance remain open. This document distinguishes code that exists from planned work.

## Product sequence / Очерёдность

1. **Reliable local render / Надёжный локальный рендер.** First prove the existing integrated VideoEngine can produce a real MP4 on supported Windows systems. Keep the renderer, visual QA, poster and metadata checks as the first delivery gate.
2. **Project controls / Параметры проекта.** Implemented backend slice: validated aspect-ratio/resolution/FPS/container/quality settings, custom dimensions, batch-export project variants, primary VideoEngine dimensions/FPS wiring, and encoder-specific quality-preset mapping. MP4 is the only accepted container. Remaining: complete style UI, codec negotiation and Windows render acceptance.
3. **Style library / Библиотека стилей.** Initial backend registry is implemented: built-in presets plus versioned declarative JSON packs, previews and compatibility metadata. UI browsing/selection and provider capability negotiation remain open.
4. **Reference analysis / Анализ референсов.** Extract motion and camera information from user-supplied videos.
5. **Motion transfer / Перенос движений.** Retarget approved motion data to a selected character/scene, preview it, then render.

Do not delay the first real MP4 milestone to implement later-stage features.

## 1. Output formats and aspect ratios / Форматы и соотношения сторон

- Container/format selection: MP4 (H.264/H.265 where available), WebM (VP9/AV1 where available), and MOV when the selected codec/container combination is supported.
- Aspect ratios in the current settings model: 16:9, 9:16, 1:1, 4:5, 2:3, 3:2, 4:3, 3:4, plus custom width/height.
- Presets must describe container, video codec, audio codec, dimensions, pixel format and compatibility. Never show an unsupported combination as available.
- Preserve the original project timeline and regenerate output variants from the same project rather than duplicating scene logic.

## 2. Quality and frame rate / Качество и частота кадров

- Resolution presets in the current settings model: 480p, 720p, 1080p, 1440p, 2160p (4K), plus custom dimensions within validated bounds.
- Frame-rate presets: 24, 25, 30, 50 and 60 FPS; allow other values only when the renderer supports them.
- Quality presets (Draft / Standard / High / Maximum) are validated, persisted in the project profile and passed to the renderer at render time. The pinned Windows-compatible FFmpeg patch maps them to encoder-specific rate/quality controls (Media Foundation quality, x264 CRF, NVENC CQ or MPEG-4 qscale). The effective preset is reported in the render result; actual visual/size trade-offs still require Windows render acceptance.
- Before rendering, estimate disk space, duration and hardware suitability. Explain when a requested setting falls back; never silently claim a higher resolution/FPS than the output metadata confirms.
- Final delivery gate: ffprobe metadata, non-empty file, poster, visual QA, and audio-stream validation where audio is requested.

### Current implementation boundary / Граница текущей реализации

- `VideoOutputSettings` validates aspect ratio, resolution, FPS, output container, quality label and custom dimensions.
- `build_batch_export_plan` carries dimensions, FPS, container and quality into independent project variants without mutating the source project.
- `VideoEngine.configure_output_settings` now writes the selected pixel dimensions and FPS into the primary explainer-video `score.json`; the pinned upstream renderer explicitly accepts `[width, height]` even-pixel dimensions and FPS. The primary renderer currently accepts MP4 only; WebM/MOV requests fail closed.
- The selected quality preset is persisted and passed to the pinned renderer, which maps it to encoder-specific rate/quality controls. The renderer returns the selected preset alongside ffprobe-observed dimensions, FPS and codec. Windows acceptance and empirical calibration remain open.

## 3. Duration and timeline / Длительность и таймлайн

- The primary project scaffold accepts integer durations from 5 seconds through 60 minutes and writes a versioned `render_plan.json` with deterministic five-minute chunks. Per-quality execution state is persisted atomically in that plan, including each segment's running/completed/reused state, artifact size and SHA-256, plus final assembly status. Before rendering, the planned segment list is reconciled to the actual voice-derived timeline so narration longer or shorter than the initial estimate cannot leave stale segment boundaries. The separate `render_state.json` remains the stage-level execution journal. `inspect_project()` now exposes both structures to the app layer so a progress panel can show segment-level and pipeline-stage status without parsing project files itself. Segment execution, per-segment validation, cache reuse after interruption and full-picture assembly are wired in code; actual Windows execution and acceptance remain unverified. Actual render duration remains constrained by storage, compute, renderer and provider limits.
- Timeline is scene-based: scene duration, transitions, narration, subtitles, sound cues and animation timing are explicit.
- For long projects, render in recoverable segments, checkpoint completed scenes, resume after interruption and assemble only after segment validation.
- Estimate render time before final rendering and allow cancellation without corrupting the project.

## 4. Extensible style library / Расширяемая библиотека стилей

Initial style families:
- Cinematic photorealism / Кинематографичный фотореализм
- Stylized and cinematic 3D / Стилизованный и кинематографичный 3D
- Hand-drawn 2D and illustration / Рисованная 2D-анимация и иллюстрация
- Anime-inspired original designs / Оригинальная аниме-эстетика
- Motion design and typography / Моушн-дизайн и типографика
- Isometric and miniature worlds / Изометрия и миниатюрные миры
- Documentary and educational explainer / Документальный и образовательный ролик
- Stop-motion, paper craft and clay / Покадровая анимация, бумага и пластилин
- Original anime-inspired designs / Оригинальная аниме-эстетика
- Documentary realism / Документальный реализм
- Whiteboard explainers and miniature worlds / Whiteboard-объяснения и миниатюрные миры

Each style pack must include: stable ID and version, description, preview, supported aspect ratios/resolutions/FPS, required assets/models, resource estimate, license/provenance, safety notes, and compatibility tests. User-installed styles must be isolated and removable. A style name is not a promise that a specific external model/provider is available.

### Implemented registry slice / Реализованный слой реестра

- Module: `app/agents/video/style_registry.py`; tests: `tests/test_video_style_registry.py`.
- `StylePackRegistry` exposes list/filter, exact-version lookup, style lookup, installation, reload and removal. Built-in styles are registered as immutable built-in entries. The VideoAgentEngine adapter exposes `list_styles`, `get_style`, `install_style_pack` and `remove_style_pack`; project creation accepts `style_id` + optional `style_version` and records the selected pack and prompt direction in `PROJECT.md`.
- Pack format is a versioned `manifest.json` (schema version 1, semantic style version). It contains stable ID, bilingual names/descriptions, prompt direction, category/tags, preview asset, supported ratios/resolutions/FPS, required assets/models, resource estimate, license/provenance and safety notes.
- Installation validates the manifest and preview path, rejects duplicate IDs, symlinks, path traversal and oversized assets, then stages and atomically places the pack in the managed directory. Invalid optional packs are skipped during reload so one damaged pack does not break the library.
- Packs are declarative data only. The registry does not import, evaluate or execute Python, JavaScript or other code from a style pack. Provider/model availability is still checked separately at render time.
- Built-in catalogue expanded with original anime-inspired, documentary, paper-cutout, clay stop-motion, miniature-world and whiteboard families, in addition to the existing 3D, 2D, photoreal, isometric, motion-design and explainer presets.
- The focused registry and runtime-adapter tests are included in the cross-platform Video Agent contract workflow. They are authored; execution remains unverified until a runner actually starts.

## 5. Local narration and word timing / Локальная озвучка и синхронизация слов

- The primary local voice pipeline uses Piper TTS (piper-tts, Russian Dmitri voice) to synthesize narration and faster-whisper Small on CPU (int8) to align recognized words to the generated speech.
- The pipeline writes audio/voice.wav and audio/words.json; each word retains its original script spelling and receives start/end timestamps. If narration is removed from a project, the no-narration path now removes stale generated voice.wav/words.json so an earlier take cannot leak into a later silent render; symlinked artifacts fail closed. The final mix consumes the generated audio and word timing for captions.
- say pronunciation substitutions are intentionally restricted to one-to-one word-count replacements. If Whisper does not reproduce the spoken token sequence exactly, the pipeline fails closed instead of silently publishing misaligned captions.
- A mocked contract suite (tests/test_video_voice_pipeline.py) now covers successful alignment, mismatch rejection, invalid substitutions, invalid rule shapes and the no-narration fast path. It uses no downloaded voice models.
- CI mocks do not prove acoustic quality, real Piper/Whisper compatibility, pronunciation accuracy or end-to-end audio/video synchronization. Those still require a Windows acceptance run with the pinned local models and a rendered narrated MP4.
- An opt-in Windows acceptance harness is available at `scripts/video_agent_narrated_smoke.py`. Run `python scripts/video_agent_narrated_smoke.py` after provisioning the local video runtime and installing Piper Dmitri + Whisper Small under `%LOCALAPPDATA%\\OlegAssistant\\models`. It requires a final MP4 with an ffprobe-detected audio stream, a poster, SRT subtitles, non-empty word-alignment metadata and a passing visual QA gate. It is intentionally not part of model-free CI.

## 6. Video reference and motion transfer / Видео-референс и перенос движений

### Analysis / Анализ
- Accept a user-provided reference video and inspect its duration, frame rate, resolution and audio presence.
- Extract time-aligned body pose/keypoints, skeletal motion, gesture phases, trajectory, rhythm, camera movement and optional facial-expression signals where technically supported.
- Keep source timestamps and confidence values. Flag occlusion, multiple subjects, low confidence and camera cuts.
- Separate motion analysis from appearance: transfer movement, not the reference person's identity or likeness.

### Retargeting / Ретаргетинг
- Map the extracted motion to a selected compatible rig/character or scene.
- Offer controls for motion intensity, speed, smoothing, range, mirroring, root movement and camera-motion influence.
- Preserve scene constraints and avoid impossible joint positions; expose warnings when retargeting quality is poor.
- Provide a low-cost preview and allow correction before final render.

### Consent, rights and privacy / Согласие, права и приватность
- Require users to have rights and appropriate consent for reference footage and any identifiable person's likeness/voice.
- Do not provide non-consensual deceptive impersonation. Do not infer consent from mere upload.
- Process locally where feasible; disclose any external processing before sending reference frames or derived data to a provider.
- Store derived motion data as a separate project asset with deletion controls and source provenance.

## 7. Proposed project manifest / Предлагаемый манифест проекта

Persist settings as a versioned manifest rather than relying on UI state:
- `schema_version`
- `output.container`, `output.video_codec`, `output.audio_codec`
- `output.width`, `output.height`, `output.fps`, `output.quality_preset`
- `timeline.duration_seconds`, scene and transition definitions
- `style.id`, `style.version`, `style.parameters`
- `reference.source_asset_id`, analysis version and consent/provenance metadata
- `motion.retarget_profile`, intensity, speed and smoothing
- render profile, resource estimate, checkpoints and verified output metadata

The manifest must be validated, migrated between schema versions, and remain readable without the style pack or reference asset being installed.

## Integrated roadmap with dependencies and notes / Сводная дорожная карта, зависимости и примечания

**Status legend / Легенда:** 🟢 implemented and verified / реализовано и подтверждено; 🟡 code or tests are present, but acceptance is incomplete / код или тесты есть, приёмка не завершена; 🔴 not implemented / не реализовано. A 🟡 status is not a claim that tests passed.

**Percentage method / Методика процентов:** Implementation % is a static estimate of the scope already represented in code and documentation; Acceptance % measures completed execution evidence (automated tests that actually ran, real render and required Windows checks). These are engineering estimates, not test results or a promise of remaining calendar time. Recalculate after each material code or verification milestone. / Процент реализации — статическая оценка объёма уже написанного кода; процент приёмки — доля подтверждённых проверками этапов (фактически запущенные тесты, реальный рендер и необходимые проверки Windows). Это инженерные оценки, а не результаты тестов и не прогноз сроков. Пересчитывать после каждого существенного этапа.

| Workstream / Направление | Status | Implementation / Реализация | Acceptance / Приёмка | Dependencies / Зависимости | Notes / Примечания |
|---|---:|---:|---:|---|---|
| Core Windows MP4 render / Базовый MP4-рендер Windows | 🟡 | 82% | 0% | pinned renderer → Node 26 → Canvas → LGPL FFmpeg encoder patch → executable readiness probes | Main delivery gate. Runtime readiness now launches bounded Node/FFmpeg/ffprobe probes and an actual Canvas module-load smoke check; real MP4 + poster + visual QA on Windows are not confirmed. / Главный блокер выпуска. Readiness запускает ограниченные проверки Node/FFmpeg/ffprobe и фактическую загрузку Canvas; реальный MP4, постер и visual QA на Windows не подтверждены. |
| Voice generation and word alignment / Озвучка и синхронизация слов | 🟡 | 80% | 0% | local Piper → faster-whisper → voice.wav + words.json | Pipeline validates PCM WAV structure, audio duration and ordered in-bounds word timestamps; acoustic quality still needs local-model execution with narrated MP4. / Pipeline проверяет PCM WAV, длительность и границы временных меток; качество речи ещё нужно проверить локальными моделями на озвученном MP4. |
| Audio mix and subtitle contract / Микширование и субтитры | 🟡 | 76% | 0% | voice artifacts + renderer mix script → final MP4 audio stream + SRT | Caption opt-out, stale-SRT invalidation, SRT-to-word alignment, and ffprobe validation of final audio codec, sample rate, channels and duration are implemented; end-to-end audio/SRT behavior is not executed. / Реализованы отключение субтитров, очистка прежнего SRT, сверка SRT со словами и проверка кодека/частоты/каналов/длительности итоговой аудиодорожки через ffprobe; сквозное поведение аудио/SRT не запускалось. |
| Segment rendering and cache / Сегменты и кэш | 🟡 | 90% | 0% | stable project digest + renderer/runtime fingerprints → per-segment MP4 + SHA-256 → concat | Fingerprints, integrity checks, reuse and recovery paths are implemented with authored regressions; real interruption/restart and assembly remain unverified. / Fingerprint, контроль целостности, повторное использование и восстановление реализованы; реальный restart и сборка не проверены. |
| Checkpoint and failure recovery / Журнал этапов и восстановление | 🟡 | 85% | 0% | render pipeline stages + atomic render_state.json | Atomic state and failure handling exist; tests are authored but not executed, and crash/restart acceptance remains open. / Атомарное состояние и обработка ошибок есть; тесты написаны, но не запускались, crash/restart не принят. |
| Output profiles and quality / Профили экспорта и качество | 🟡 | 85% | 0% | settings model → score.json → encoder mapping → ffprobe | Dimensions/FPS/custom sizes and quality mapping are wired; MP4 only. Empirical quality and codec negotiation need Windows measurements. / Размеры, FPS, custom-размеры и quality mapping подключены; пока только MP4. Нужны измерения на Windows. |
| Style registry / Реестр визуальных стилей | 🟡 | 80% | 0% | versioned declarative packs → compatibility checks → renderer adapter | Backend registry and safe declarative packs exist; UI selection, previews and provider/runtime capability checks remain. / Backend-реестр и безопасные пакеты есть; UI выбора, предпросмотр и capability checks ещё нужны. |
| Scenario planning and storyboard / Сценарии и раскадровка | 🟡 | 65% | 0% | scene asset generation → storyboard timing/audio sync → review and edit → acceptance | The local Ollama planner now returns three typed, distinct options; selected storyboards are validated, persisted and compiled into a deterministic procedural animatic. Image/video asset generation, richer editing and timing alignment against actual voice duration remain. / Локальная Ollama создаёт три типизированных разных варианта; выбранная раскадровка проверяется, сохраняется и компилируется в процедурный аниматик. Генерация image/video assets, расширенное редактирование и точная синхронизация с фактической длительностью озвучки ещё впереди. |
| Video Agent UI / Интерфейс Video Agent | 🟡 | 63% | 0% | style preview → cancel/recovery → Windows UI acceptance | Topic-to-scenario flow, three expandable storyboard alternatives, selection, project creation, MP4 settings, readiness checks, background project inspection/rendering, and saved-project listing/reopen are wired. Style previews, cancellation and Windows UI acceptance remain. / Подключены тема → три раскрываемые раскадровки → выбор → создание проекта, MP4-параметры, readiness, фоновые инспекция/рендер и список с повторным открытием проектов. Предпросмотр стилей, отмена и Windows-приёмка остаются. | The dedicated page now sends topic-only requests to the local Ollama scenario planner, displays three alternatives with expandable shot lists, and lets the user select one. The selected validated storyboard is persisted as storyboard.json and converted to a deterministic procedural Canvas animatic in film.mjs; MP4 profile settings are applied before rendering. This is a storyboard animatic, not AI-generated footage or final scene assets. / Страница принимает только тему, получает от локальной Ollama три альтернативы с раскрываемыми раскадровками и позволяет выбрать одну. Выбранная проверенная раскадровка сохраняется в storyboard.json и преобразуется в процедурный Canvas-аниматик в film.mjs; настройки MP4 применяются до рендера. Это аниматик раскадровки, а не сгенерированные ИИ видеокадры или финальные материалы сцен. |
| Reference-video analysis / Анализ видео-референса | 🔴 | 0% | 0% | media inspection → timestamped pose/camera data + confidence | Not implemented; preserve source timestamps and confidence, separate motion from identity. / Не реализовано; нужны временные метки, confidence и отделение движения от идентичности. |
| Motion transfer / Перенос движений | 🔴 | 0% | 0% | reference analysis → rig mapping → preview/adjustments → render | Not implemented; depends on reference analysis. / Не реализовано; зависит от анализа видео-референса. |
| Automated and Windows acceptance / Автоматические тесты и Windows-приёмка | 🟡 | 45% | 0% | contract tests → hosted runner → silent + narrated Windows smoke | Added executable runtime probes and regressions for FFmpeg failure, Canvas module-load failure and probe recovery. Workflow and tests are authored, but inspected jobs stopped before their first step; no pytest result or Windows acceptance is confirmed. / Добавлены исполняемые readiness-проверки и регрессии на отказ FFmpeg, загрузку Canvas и восстановление probe. Workflow и тесты подготовлены, но jobs не дошли до первого шага; результат pytest и Windows-приёмка не подтверждены. |

### First integrated UI slice / Первый подключённый UI-этап

- RU: Отдельная страница «Видеостудия» подключена к локальному Ollama planner через QThread. Пользователь вводит тему, получает три разных сценария с раскрываемыми покадровыми раскадровками и выбирает вариант. Сценарий повторно валидируется типизированными моделями; произвольный JavaScript от модели не исполняется. Выбранный вариант сохраняется в `storyboard.json`, текст сцен передаётся в voice pipeline, а `film.mjs` строится детерминированным генератором процедурного Canvas-аниматика (типографика, геометрические композиции, движение и тайминг сцен). Это реальный визуальный MP4-аниматик по выбранной раскадровке, но не генерация фотореалистичных кадров или полноценной персонажной анимации. Внешние image/video assets и style-pack preview остаются следующим этапом.
- EN: The dedicated Video Studio page now calls the local Ollama planner in a QThread. The user enters a topic, receives three distinct scenarios with expandable shot-by-shot storyboards, and selects one. Scenario data is revalidated through typed models; model-supplied JavaScript is never executed. The selected option is persisted in `storyboard.json`, scene narration feeds the voice pipeline, and `film.mjs` is built by a deterministic procedural Canvas animatic generator (kinetic typography, geometric compositions, motion and scene timing). This produces a real visual MP4 animatic from the selected storyboard, but not photorealistic footage or full character animation. External image/video assets and style-pack previews remain future work.

### Parallel execution order / Порядок параллельной работы

1. **Render contract + CI diagnostics / Контракт рендера и диагностика CI:** keep hardening final artifact checks while diagnosing runner startup separately. Do not treat a runner-start failure as a test failure.
2. **Voice/audio + subtitle contract / Голос, звук и субтитры:** audit cue schema, SRT generation and audio-stream requirements together; validate silent and narrated paths independently.
3. **Segment cache + checkpoint recovery / Кэш сегментов и восстановление:** test stale fingerprints, corrupted artifacts, atomic metadata and interruption recovery; preserve valid completed segments.
4. **UI + styles + output controls / UI, стили и параметры:** wire only capabilities already represented by backend contracts; expose unsupported formats as unavailable.
5. **Reference analysis → motion transfer / Анализ референса → перенос движений:** keep these as a separate later stream so they do not block the first usable local MP4 milestone.

**Release rule / Правило выпуска:** do not mark a workstream 🟢 until its automated checks have actually run successfully and the required Windows acceptance evidence exists. Keep PR #43 Draft and unmerged until explicit approval. / Не переводить блок в 🟢 без фактического успешного запуска проверок и необходимой Windows-приёмки. PR #43 остаётся Draft и не объединяется без отдельного разрешения.

## Acceptance criteria / Критерии приёмки

- The same project can export multiple supported formats/resolutions without changing its authored scene timeline.
- UI options are derived from runtime capabilities; unsupported combinations are disabled with an explanation.
- Actual output metadata matches the selected settings, or a clearly reported fallback is recorded.
- Style packs are versioned, previewable, testable and independently removable.
- Motion reference analysis produces timestamped, confidence-scored data; the user can preview and adjust retargeting before final render.
- Long renders can resume from validated checkpoints.
- All claims are backed by automated tests and real Windows acceptance evidence; planned features are never reported as complete.


## Final-render QA contract / Контракт финального рендера

- A request for `quality="final"` is fail-closed at the VideoAgentEngine boundary: if the renderer downgrades the result to draft or visual QA is not explicitly true, the call raises `VideoEngineError` instead of returning a successful-looking draft.
- Draft rendering remains available when visual QA is not passed, with the QA report preserved for iteration.
- Regression coverage: `tests/test_video_agent_final_render_contract.py` checks final rejection, draft allowance and successful final acceptance. The tests are authored; execution is not yet verified.
- Запрос `quality="final"` теперь завершается ошибкой, если движок понизил качество до draft или визуальный QA не вернул явный успех. Черновой рендер при провале QA по-прежнему разрешён, но не маскируется под финальный.


## Render execution journal / Журнал этапов рендеринга

- The integrated renderer now writes an atomic `render_state.json` inside each project. It records attempt number, requested quality, timestamps and stage status for local voice, timeline, draft render, visual QA, final picture, audio mix and ffprobe output validation.
- Checkpoint writes use a unique temporary file, flush/fsync and atomic replacement. Corrupt or unsupported checkpoint data is not silently overwritten.
- Voice WAV and word-alignment JSON are now written through fsynced temporary files and atomic replacement, preventing interrupted writes from leaving partially published outputs. The journal is an execution audit trail, not the cache itself. The segment cache independently reuses only completed MP4 artifacts whose project inputs, exact renderer-source and font bundle, native Canvas package/binary bundle, Node/FFmpeg runtime identity, and each completed segment's SHA-256, time range and output settings still match. A restart still repeats voice preparation, timeline inspection, visual QA and audio mix; it can skip re-rendering valid segments. End-to-end restart behavior remains unverified.
- Model-free regression coverage: `tests/test_video_render_checkpoint.py` checks atomic persistence, attempts, stage transitions, failure recording and corrupt-state rejection. Tests are authored, not executed.
- WAV озвучки и JSON выравнивания слов теперь сохраняются через временные файлы с fsync и атомарную замену, чтобы сбой не оставлял частично записанные итоговые файлы. Видеодвижок сохраняет атомарный `render_state.json` с номером попытки, качеством и состояниями этапов. Сам журнал не является кэшем: отдельный сегментный кэш повторно использует только MP4 с совпадающими входами проекта, точными исходниками renderer и шрифтами, нативным пакетом/бинарниками Canvas, версиями Node/FFmpeg и SHA-256 каждого готового сегмента, диапазоном времени и настройками. После перезапуска повторяются подготовка голоса, таймлайн, QA и микширование, но валидные сегменты можно не перерендеривать. Сквозная проверка восстановления ещё не выполнена.


## Segment-rendering groundwork / Основа сегментного рендеринга

- Source inspection at the pinned upstream revision confirms that the renderer's `Crew.run()` accepts an ordered list of arbitrary frame timestamps. The scene contract states that every frame depends on its supplied time `t`; therefore independently rendering a range with its **absolute project timestamps** can preserve scene animation timing without replaying the beginning of the film.
- The upstream `film.mjs video` command originally generated only a full timeline. `scripts/provision_video_bundle.ps1 -Target Repo` now applies a source-checked, idempotent patch for frame-aligned `--from`, `--to` and `--segment` flags. Each segment is rendered to its own MP4 using absolute project frame timestamps. `-Target AppData` verifies these markers and never mutates the installed source.
- Added `app/skills/video_agent/render_segments.py`: deterministic project-input hashing, recursive renderer/font and native Canvas bundle hashing, segment fingerprints bound to runtime identities and output settings, strict ffprobe validation (duration, dimensions, FPS, codec and audio presence), SHA-256 integrity checks for cached MP4 artifacts, atomic segment metadata and an atomically written ffmpeg concat manifest with FFmpeg-compatible quote escaping and real line terminators. Generated render outputs are excluded from the project-input digest so completed segment artifacts do not invalidate their own cache key.
- Added `tests/test_video_render_segments.py` for digest stability, symlink rejection, fingerprint invalidation, ffprobe contract checks and metadata binding. Added `tests/test_video_segment_orchestration.py` with a mocked two-segment 305-second pipeline: first render, restart/cache reuse, tampered-artifact repair, truncated-metadata recovery and renderer-font cache invalidation. Both suites are wired into the cross-platform workflow; they are authored but **not yet executed**.
- The integrated `VideoEngine` renders draft and final segments independently, binds each reusable artifact to project-input digest + exact renderer-source digest + Node/FFmpeg identity + timeline range + dimensions/FPS/quality/encoder, re-probes cached media before reuse, concatenates validated silent segments, then probes the complete assembled picture before visual QA. The existing full-timeline audio mix runs once after picture assembly, and final MP4 duration is checked against the project timeline. This code is committed but remains unexecuted; Windows CLI patching, real segment boundaries, concat behavior, crash/restart resume and narrated A/V sync still require actual acceptance evidence.
- Проверка закреплённого upstream-кода подтвердила, что `Crew.run()` принимает произвольные временные метки кадров, а сценарий получает абсолютное время `t`. Это позволяет рендерить независимые временные диапазоны с глобальным временем проекта.
- Команда upstream `film.mjs video` изначально не поддерживала диапазоны. `provision_video_bundle.ps1 -Target Repo` теперь source-check применяет идемпотентный патч `--from`, `--to`, `--segment` с абсолютными timestamp кадров и отдельным MP4 каждого сегмента; `-Target AppData` только проверяет маркеры и не меняет установленный исходник.
- Добавлен `render_segments.py`: хеш входов проекта, рекурсивный хеш исходников renderer/шрифтов и нативного Canvas, fingerprint сегмента с привязкой к runtime и настройкам, строгая проверка ffprobe, SHA-256 контроль целостности MP4 при повторном использовании, атомарные метаданные и безопасный concat-manifest с корректным экранированием кавычек и переводами строк. Итоговая собранная видеодорожка также проходит ffprobe до QA.
- Добавлены `tests/test_video_render_segments.py` и `tests/test_video_segment_orchestration.py`. Оркестрационный тест моделирует два сегмента, повторный запуск с переиспользованием, повреждение MP4 и повторный рендер после изменения шрифта. Оба набора включены в cross-platform workflow, но пока не запускались.
- `VideoEngine` выполняет draft/final рендер сегментов, повторно использует проверенные MP4 только при совпадении хеша проекта, точных исходников renderer, Node/FFmpeg, диапазона и настроек; собирает сегменты через атомарный concat-manifest и проверяет полную видеодорожку ffprobe до QA. Затем выполняется единое микширование аудио и контроль длительности итогового MP4. Код ещё не запускался: нужны Windows-приёмка, проверка границ, реальный crash/restart и синхронизация озвучки.


### Дополнительная проверка длительности сегментов / Segment timeline validation
- Сегментный движок теперь отклоняет NaN и бесконечную длительность до обращения к Node.js/FFmpeg; переполнение при расчёте frame-aligned timeline также преобразуется в контролируемую ошибку VideoEngineError.
- Добавлены параметризованные регрессионные тесты для NaN и positive infinity. Тесты написаны, но не запускались.

- The segment engine now rejects NaN and infinite timeline durations before invoking Node.js/FFmpeg; overflow during frame-aligned timeline calculation is converted into a controlled VideoEngineError.
- Added parameterized regression cases for NaN and positive infinity. Tests are authored but not executed.


### Общий fail-safe журнала / Pipeline-wide checkpoint fail-safe
- Любое необработанное исключение после старта новой попытки рендера теперь переводит общий checkpoint в терминальное состояние `failed`; этап, оставшийся в `running`, также получает ошибку и время завершения.
- Ошибка журнала не маскирует исходное исключение рендера. Ошибки предварительной проверки до старта новой попытки не должны портить статус предыдущего запуска.
- Добавлены регрессионные тесты на общий fail-safe и на исключение внутри pipeline. Они написаны, но не исполнялись.

- Any uncaught exception after a new render attempt starts now moves the overall checkpoint to terminal `failed`; a stage left in `running` also receives the error and completion timestamp.
- A checkpoint-write failure does not mask the original render exception. Preflight errors before a new attempt starts must not corrupt the previous attempt's status.
- Added regression tests for the pipeline-wide fail-safe and an uncaught in-pipeline exception. Tests are authored but not executed.


### Проверка финальных артефактов / Final artifact validation
- Этап `output_probe` теперь явно переводится в `running` перед извлечением постера и проверкой ffprobe.
- Рендер считается завершённым только если FFmpeg создал постер размером не менее 128 байт, а ffprobe вернул корректную структуру, видеопоток и конечную положительную длительность. Некорректные структуры и нечисловые/бесконечные длительности отклоняются.
- Добавлена регрессия для fail-safe этапа проверки итогового артефакта. Тесты написаны, но не исполнялись.

- The `output_probe` stage is now explicitly marked `running` before poster extraction and ffprobe validation.
- A render is considered complete only when FFmpeg creates a poster of at least 128 bytes and ffprobe returns a valid structure, a video stream, and a finite positive duration. Malformed structures and non-numeric/infinite durations are rejected.
- Added regression coverage for fail-safe handling of final-artifact validation. Tests are authored but not executed.


### Защита каталога checkpoint от symlink / Checkpoint project-directory symlink protection
- Проверка symlink теперь выполняется до разрешения пути через `resolve()`, чтобы исходная ссылка на каталог не скрывалась нормализацией пути.
- Добавлен тест, который ожидает отказ при передаче symlink на каталог проекта. На платформах без поддержки directory symlinks тест пропускается.
- Тест написан, но не исполнялся.

- Symlink detection now runs before path resolution so a project-directory link cannot be hidden by path normalization.
- Added a test that expects rejection of a symlink pointing to a project directory. The test skips on platforms without directory-symlink support.
- The test is authored but not executed.

### Контракт озвученного MP4 и терминальное состояние / Narrated MP4 contract and terminal checkpoint state
- Финальная проверка теперь отклоняет MP4, если ffprobe не подтверждает непустой кодек, положительные ширину/высоту, конечный положительный FPS или размер файла, совпадающий с фактическим размером артефакта.
- Если сценарий содержит дикторский текст, итоговый MP4 обязан иметь аудиопоток, а проект — непустые voice.wav, words.json и .srt; метаданные Whisper должны содержать слова и конечную положительную длительность. Запрошенные звуковые события также требуют аудиопоток.
- Завершение output_probe больше не стирает отказ более раннего этапа. Например, если финальный рендер остановлен после неуспешного visual QA, итоговый checkpoint остаётся failed, даже если черновой MP4 успешно собран и проверен.
- При статическом просмотре тестового файла checkpoint обнаружена буквальная последовательность \\n внутри import-строки; она исправлена на реальный перевод строки. Это исправление устраняет синтаксическую блокировку, но не является результатом запуска тестов.
- Все новые тесты написаны, но не исполнялись. CI и Windows-приёмка остаются неподтверждёнными.

- Final output validation now rejects an MP4 unless ffprobe confirms a non-empty codec, positive width/height, finite positive frame rate, and a reported file size matching the actual artifact size.
- When narration is present, the final MP4 must contain an audio stream and the project must contain non-empty voice.wav, words.json, and .srt; Whisper metadata must contain words and a finite positive duration. Requested sound cues also require an audio stream.
- Completing output_probe no longer clears a failure from an earlier stage. For example, when final rendering is stopped by failed visual QA, the overall checkpoint remains failed even if a draft MP4 is assembled and probed successfully.
- Static inspection found a literal \\n sequence embedded in the checkpoint test import line; it has been corrected to a real line break. This removes a syntax blocker but is not evidence that tests have run.
- All new tests are authored but not executed. CI and Windows acceptance remain unverified.

### Проверка symlink до разрешения пути / Symlink checks before path resolution
- `_project_path()` теперь проверяет каждый компонент пути внутри `workspace/videos` до вызова `resolve()`. Это закрывает обход, при котором нормализация скрывала прямую symlink проекта или symlink родительского каталога.
- Добавлены два регрессионных теста: прямая ссылка на проект и ссылка на родительский каталог. Тесты написаны, но не исполнялись.

- `_project_path()` now checks every path component below `workspace/videos` before calling `resolve()`. This closes the bypass where normalization hid a project symlink or a symlinked parent directory.
- Added regression tests for a direct project symlink and a symlinked parent directory. Tests are authored but not executed.

### Идемпотентность аварийного завершения / Idempotent failure finalization
- Повторный вызов `RenderCheckpointStore.fail()` больше не перезаписывает исходную причину сбоя и время завершения попытки. Незавершённые этапы по-прежнему переводятся в `failed`, а уже завершённые остаются `completed`.
- Добавлен тест на повторный вызов fail и сохранение первого исключения. Тест написан, но не исполнялся.

- Repeated calls to `RenderCheckpointStore.fail()` no longer overwrite the original failure reason or attempt finish time. Incomplete stages are still moved to `failed`, while completed stages remain `completed`.
- Added a regression test for repeated failure finalization and preservation of the first exception. The test is authored but not executed.

### Сверка FPS итогового файла / Final FPS conformance
- Проверка ffprobe теперь не только принимает конечную положительную частоту кадров, но и сверяет её с FPS, запрошенным в `score.json` (допуск 0,01 кадра/с). Это предотвращает ложное подтверждение корректного экспорта при неверной частоте кадров.
- Обновлённая тестовая имитация ffprobe возвращает кодек, разрешение и FPS; имитация постера создаёт файл требуемого минимального размера. Тесты остаются неисполненными.

- Final ffprobe validation now compares the finite positive frame rate with the FPS requested in `score.json` (0.01 fps tolerance), preventing a wrong-frame-rate export from being accepted.
- The silent-render test fixture now reports codec, dimensions and FPS, and its poster fixture meets the minimum artifact size. Tests remain unexecuted.


### Строгая сверка разрешения и звуковых событий / Strict resolution and sound-event conformance
- Финальная проверка MP4 теперь сравнивает ширину и высоту ffprobe с точным профилем score.json, включая пользовательские размеры. Нечётные, нулевые, отрицательные, булевы и неоднозначные размеры отклоняются до сегментного рендера.
- Сегментный рендер использует тот же валидатор размеров, чтобы некорректный профиль не дошёл до FFmpeg.
- Определение запрошенного звука централизовано: учитываются только cue-объекты с непустым полем sound. Журнал audio_mix и fallback беззвучного MP4 используют одинаковое условие; декоративные/таймлайновые cues больше не помечают звук как обязательный.
- Добавлены unit/regression tests для стандартных и custom dimensions, некорректных профилей и sound cues. Тесты написаны, но не исполнялись.

- Final MP4 validation now compares ffprobe width/height against the exact score.json output profile, including custom dimensions. Odd, zero, negative, boolean and ambiguous dimensions are rejected before segment rendering.
- Segment rendering uses the same dimension validator so invalid profiles do not reach FFmpeg.
- Audio-request detection is centralized: only cue objects with a non-empty sound field request audio. The audio_mix journal and silent-MP4 fallback now share that rule; decorative/timeline-only cues no longer incorrectly require an audio stream.
- Added unit/regression tests for standard and custom dimensions, invalid profiles and sound-cue detection. Tests are authored but not executed.

### Явное отключение субтитров / Explicit subtitle opt-out
- Аудит закреплённого upstream `score.mjs` выявил нюанс: выражение `score.captions || {}` превращало `captions: false` в настройки по умолчанию и всё равно создавало фразы/SRT. Provisioning теперь применяет source-checked idempotent patch: `captions: false` даёт пустой список фраз; AppData-режим только проверяет маркер и не изменяет установленный bundle.
- Runtime readiness требует этот patch. Финальная проверка всегда требует voice.wav и words.json для озвученного проекта, но требует SRT только если субтитры не отключены. По умолчанию субтитры остаются включёнными.
- Добавлены тесты статуса caption patch и политики optional SRT. Тесты написаны, но не исполнялись.

- Inspection of the pinned upstream `score.mjs` found that `score.captions || {}` converted `captions: false` into default settings and still generated phrases/SRT. Provisioning now applies a source-checked idempotent patch: `captions: false` yields no phrases; AppData mode verifies the marker and never mutates the installed bundle.
- Runtime readiness requires this patch. Final validation always requires voice.wav and words.json for narrated projects, but requires SRT only when captions are enabled. Captions remain enabled by default.
- Added tests for caption-patch readiness and the optional-SRT policy. Tests are authored but not executed.


### Восстановление после частичного сегментного рендера / Recovery after partial segment rendering
- Добавлен сценарий регрессии: первый сегмент успешно записан и проверен, второй сегмент прерывается ошибкой кодировщика, повторная попытка должна переиспользовать первый сегмент по fingerprint/SHA-256 и перерендерить только второй.
- Это подтверждает ожидаемый контракт сохранения готовых сегментов на уровне тестового сценария; сам тест пока не запускался, поэтому фактическое восстановление не считается проверенным.

- Added a regression scenario: segment one is rendered and validated, segment two fails with an encoder error, and a retry must reuse segment one by fingerprint/SHA-256 while rendering only segment two.
- This encodes the intended completed-segment preservation contract; the test has not run, so actual recovery is not yet verified.


### Финальная проверка аудиометаданных / Final audio metadata probe
- Финальный `ffprobe` запрос теперь явно включает `duration`, `sample_rate` и `channels` аудиопотока; эти поля используются fail-closed валидатором итогового MP4, а не только тестовыми фикстурами.
- Регрессионный тест проверяет, что команда финального output probe действительно запрашивает все обязательные поля. Тест добавлен, но не исполнялся.

- The final `ffprobe` query explicitly requests audio-stream `duration`, `sample_rate` and `channels`; the fail-closed MP4 validator now receives the metadata it requires rather than relying on test-only fixtures.
- A regression assertion verifies that the final output probe requests these fields. The test is authored but has not been executed.


### Fail-closed provisioning / Установщик с fail-closed проверкой
- Repo provisioning теперь останавливается, если upstream `film.mjs` не совпадает ни с известным исходным шаблоном, ни с уже применённым сегментным patch. Ранее эта ветка могла молча продолжить установку с неподдерживаемым renderer.
- Добавлена статическая регрессия на обязательный отказ. PowerShell provisioning на Windows ещё не запускался.

- Repo provisioning now aborts if upstream `film.mjs` matches neither the known patch source nor the already-patched segment-renderer markers. Previously, this branch could silently continue with an unsupported renderer.
- Added a static regression assertion for the mandatory failure. The PowerShell provisioning script has not yet been executed on Windows.


### Транзакционная установка runtime / Transactional runtime installation
- Node, FFmpeg и Canvas теперь устанавливаются как единая транзакция: предыдущие каталоги сохраняются до проверки всех трёх компонентов и записи manifest; при ошибке новые каталоги удаляются, предыдущие восстанавливаются в обратном порядке.
- Установщик больше не удаляет автоматически найденный `.previous` recovery backup: он останавливается и требует проверить его, чтобы не уничтожить следы незавершённого восстановления.
- Добавлены статические проверки транзакционного rollback. Реальное выполнение PowerShell на Windows ещё не подтверждено.

- Node, FFmpeg and Canvas are now installed as one transaction: previous directories remain available until all three components and the manifest are verified; on failure, new directories are removed and previous directories are restored in reverse order.
- The installer no longer automatically deletes an existing `.previous` recovery backup; it stops and asks for inspection rather than destroying recovery data.
- Added static assertions for transaction rollback. Actual PowerShell execution on Windows remains unverified.


### Исполняемые readiness probes / Executable runtime readiness probes
- `status()` теперь запускает короткие ограниченные по времени проверки Node.js, FFmpeg и ffprobe, а также реальную загрузку `@napi-rs/canvas` через Node. Простое наличие EXE/DLL больше не считается достаточным для готовности.
- Выбор кодировщика теперь разбирает строки encoder table, а при ошибке запуска FFmpeg или отсутствии известного encoder возвращает `unavailable`, а не ложный `mpeg4` fallback. Readiness блокирует silent render, если исполняемый runtime или Canvas не прошли probe.
- Диагностика возвращает версии/ошибки по каждому компоненту. Добавлены тестовые сценарии успешных probe, отказа FFmpeg и ошибки загрузки Canvas; они написаны, но не исполнялись.

- `status()` now runs short, bounded probes for Node.js, FFmpeg and ffprobe, plus an actual `@napi-rs/canvas` load through Node. The presence of EXE/DLL files alone is no longer treated as proof of readiness.
- Encoder selection now parses encoder-table rows; if FFmpeg cannot run or no known encoder is present, it returns `unavailable` instead of a misleading `mpeg4` fallback. A failed probe is not cached, so readiness can recover after runtime repair without restarting Oleg. Readiness blocks silent rendering when the executable runtime or Canvas probe fails.
- Diagnostics expose per-component versions/errors. Tests cover successful probes, FFmpeg failure and Canvas load failure; they are authored but not executed.


## Procedural sound generation / Процедурный звуковой дизайн

### RU
- Выбранная раскадровка теперь превращает непустые звуковые заметки сцен в стабильные cue IDs oleg_scene_NNN в score.json; те же ID записываются в animation_plan.json.
- Перед генерацией кода валидатор сверяет cue IDs, таймкоды, визуальные описания и sound-тексты с выбранным сценарием. Изменённые или удалённые cues блокируют генерацию.
- sound.mjs генерирует оригинальные эффекты локально через API закреплённого upstream sound engine: импульсные удары, клики, whoosh, вода/дождь, шелест, звон, электронные сигналы и универсальные процедурные события. Применяются детерминированные seed, огибающие, фильтры, резонаторы и room/reverb; готовые аудиофайлы не скачиваются.
- Явные варианты silent/none/без звука/тишина не создают cues и не требуют аудиодорожку.
- Генерация музыкальной подложки, автоматический подбор музыкального темпа и более сложный ducking/сведение остаются отдельным следующим этапом. Реальный sound mix и прослушивание ещё требуют runtime acceptance.

### EN
- The selected storyboard now turns non-empty scene sound notes into stable oleg_scene_NNN cue IDs in score.json; the same IDs are recorded in animation_plan.json.
- Before code generation, validation checks cue IDs, timestamps, visual descriptions and sound text against the selected scenario. Modified or removed cues block generation.
- sound.mjs creates original local effects through the pinned upstream sound-engine API: impacts, clicks, whooshes, water/rain, rustles, chimes, electronic signals and generic procedural events. Deterministic seeds, envelopes, filters, resonators and room/reverb are used; no finished audio files are downloaded.
- Explicit silent/none/no sound requests do not create cues and do not require an audio stream.
- Music-bed generation is now implemented as an optional procedural mood layer; narration ducking uses a stronger 18% gain floor with a 280 ms look-ahead and 550 ms recovery. Actual sound mixing, loudness and listening still require runtime acceptance.


## Music moods and semantic visual generation / Музыкальные настроения и семантическая визуализация

### RU
- В сценарной альтернативе есть контролируемый music_mood: off, calm, bright, pulse, cinematic. При off подложка не генерируется.
- Остальные варианты используют процедурные аккорды/пэды, бас и мотив, синтезированные через закреплённый sound API. Музыка приглушается в интервалах дикторской речи по таймлайну сцен.
- Семантический визуальный генератор дополнен шестью доменами: technology, transport, industry, finance, biology, product. Сценарий по-прежнему проходит валидацию и явный выбор до генерации кода.
- Это расширение первой Canvas-композиции, не замена полноценному 3D/фотореалистичному генератору. Визуальный QA и прослушивание требуют реального рендера.

### EN
- A storyboard alternative now has a controlled music_mood: off, calm, bright, pulse or cinematic. The bed is not generated when set to off.
- Other moods use procedural chords/pads, bass and a motif synthesized through the pinned sound API. Music is ducked during narration windows from the scene timeline.
- The semantic visual generator adds six domains: technology, transport, industry, finance, biology and product objects. Scenario validation and explicit selection remain mandatory before code generation.
- This extends the first Canvas composition; it is not a full 3D/photorealistic generator. Visual QA and listening still require a real render.


## Cinematic camera directions / Режиссёрские команды камеры

### RU
- camera понимает русские и английские команды: наезд/push-in, отъезд/pull-out, панорама влево/вправо, наклон вверх/вниз, облёт/orbit, сопровождение/tracking, съёмка с рук/handheld и статичный кадр/static.
- Они управляют масштабом, сдвигом, вращением и детерминированной микротряской. Это повышает выразительность сцен без сетевых ресурсов и внешних ассетов.
- Canvas 2D остаётся первым этапом; полноценная 3D-камера и физически корректная оптика не заявляются.

### EN
- The camera field understands English and Russian commands: push-in, pull-out, pan left/right, tilt up/down, orbit, tracking, handheld and static.
- These commands control scale, translation, rotation and deterministic micro-shake, adding scene direction without network resources or external assets.
- Canvas 2D is the current stage; a full 3D camera rig and physically based optics are not claimed.
