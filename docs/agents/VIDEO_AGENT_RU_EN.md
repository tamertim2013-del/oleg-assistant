# Video Agent — спецификация / Specification

**Приоритет:** обязательный пользовательский минимум Олега.  
**Статус:** требования зафиксированы; реализация и Windows acceptance не подтверждены.

## RU — Пользовательский сценарий

### Вход
Пользователь сообщает только **тему ролика**. Олег не должен требовать от пользователя готовый сценарий, раскадровку, промпты, монтажный план или технические параметры. Он самостоятельно анализирует тему и при необходимости делает разумные предположения. Уточняющий вопрос задаётся только тогда, когда без ответа невозможно подготовить корректный результат.

### Этап 1. Анализ темы
Олег определяет цель, целевую аудиторию, ключевую мысль, фактические тезисы, эмоциональную подачу, подходящий формат, предполагаемую длительность и визуальный стиль. Для фактических/актуальных тем предусматривается исследовательский этап с источниками; неподтверждённые утверждения не выдаются за факты.

### Этап 2. Несколько сценариев на выбор
Олег готовит не менее **трёх существенно различающихся концепций** (если тема допускает): например, документальная, кинематографическая и динамичная объясняющая. Для каждой показывает:
- название, идею, целевую аудиторию и предполагаемую длительность;
- полный текст сценария и дикторский текст;
- полный storyboard по сценам и кадрам;
- для каждого кадра: таймкод/длительность, композицию, объекты и персонажей, действие, план/ракурс, движение камеры, свет, палитру, переход, экранный текст;
- реплики, звуковые эффекты, музыку/атмосферу и точки синхронизации;
- перечень необходимых визуальных ассетов и способ их получения;
- технический план анимации и сборки.

Пользователь выбирает вариант, просит объединить элементы или отправляет на доработку. **До выбора финальной концепции платная генерация и финальный рендер не запускаются.**

### Этап 3. Код анимированного видео
После выбора Олег создаёт воспроизводимый проект и исполняемый исходный код анимации. Код является основным способом сборки, а не только набором промптов. Предпочтительный стек выбирается по типу ролика:
- Remotion/React — композиции, текст, графика, сцены и программная анимация;
- Python/MoviePy — процедурная графика и сборка;
- FFmpeg — финальное сведение, кодирование, микширование и mux;
- генераторы изображений/видео — только для ассетов или сцен, где процедурной анимации недостаточно.

Проект должен содержать scene-компоненты, timeline, параметры, ассеты, шрифты/стили, аудио и скрипты воспроизводимой сборки. Не подменять код набором промптов.

### Этап 4. Озвучка и субтитры
Олег генерирует или подготавливает озвучку через подключённый TTS/voice provider, синхронизирует её с таймлайном, формирует субтитры (SRT и/или WebVTT) и при необходимости встраивает их в изображение. Текст субтитров сверяется с фактической озвучкой. Голос, язык, музыка и платные операции должны быть доступны через capability discovery и согласованные настройки.

### Этап 5. Рендер, контроль и выдача
Итоговый пакет по умолчанию:
- MP4 (H.264/AAC; целевой профиль 1080p, частота кадров выбирается проектом);
- отдельный файл субтитров SRT и/или VTT;
- исходный код проекта и manifest;
- озвучка отдельным аудиофайлом, если возможно;
- превью/постер и отчёт проверки.

По умолчанию формат 16:9; вертикальный 9:16 и квадратный 1:1 поддерживаются как варианты. Перед выдачей Олег проверяет: открываемость файла, длительность, разрешение, наличие сцен, синхронизацию речи и субтитров, уровни звука, отсутствие пустых/чёрных кадров и обрезанного текста. Ошибки исправляются и рендер повторяется в пределах доступных ресурсов.

## Архитектура
- `VideoProject`: тема, анализ, выбранная концепция, версия сценария, параметры вывода, статус и артефакты.
- `ScenarioOption`: самостоятельная концепция со сценарием и полной раскадровкой.
- `SceneSpec`: длительность, таймкод, кадрирование, камера, действие, ассеты, титры, голос, звук, переходы.
- `Timeline`: точные позиции видео-, аудио-, графических и субтитровых дорожек.
- `AnimationCodeProject`: исходники, зависимости, lockfile, ресурсы, build command и render manifest.
- `VoiceProvider`, `VisualAssetProvider`, `VideoProvider`: адаптеры с явным перечнем возможностей.
- `RenderWorker`: изолированный процесс рендера с ограничениями времени, памяти и файловой системы.
- `QualityGate`: автоматические технические проверки и отчёт; визуальные/смысловые проверки не имитируются, если нет соответствующего анализатора.

## Безопасность и расходы
- Платная генерация, платный TTS и внешняя публикация требуют явного согласия пользователя.
- Перед повтором неоднозначно завершившейся платной операции проверять статус провайдера, чтобы не создавать двойное списание.
- API-ключи хранятся только в локальном защищённом хранилище.
- Не использовать чужую музыку, голоса или внешность без прав/разрешения; не выдавать вымышленные отзывы и факты за настоящие.
- Исходный код и ассеты сохраняются локально; архивы распаковываются безопасно, пути проверяются.
- Не исполнять произвольный код из скачанных ассетов или пользовательских manifest.

## Логические инструменты
`video_analyze_topic`, `video_generate_scenarios`, `video_get_storyboard`, `video_select_scenario`, `video_revise_scenario`, `video_generate_animation_code`, `video_generate_voiceover`, `video_generate_captions`, `video_render_project`, `video_validate_output`, `video_export_package`. Это целевые контракты, а не утверждение, что инструменты уже зарегистрированы.

## Критерии приёмки
1. Только по теме Олег выдаёт минимум три различающихся сценария с полной покадровой раскадровкой.
2. До выбора пользователя не выполняет финальную платную генерацию.
3. Выбранный вариант преобразуется в проект с исполняемым исходным кодом анимации.
4. Код воспроизводимо собирает видео на Windows.
5. Формируются озвучка и синхронизированные субтитры.
6. Выдаётся MP4 и исходный проект; результат проходит автоматические проверки.
7. Проект, состояние рендера и артефакты переживают перезапуск приложения.
8. Ошибки провайдера/рендера отображаются честно; промпт или storyboard не выдаются за видео.

## План реализации
1. Типизированные модели TopicAnalysis, ScenarioOption, StoryboardFrame, Timeline и AnimationCodeProject.
2. Сохранение проекта/сценариев и UI выбора.
3. Генератор сценариев и storyboard с проверкой полноты.
4. Компилятор storyboard → Remotion/Python animation project.
5. Локальный тестовый render pipeline и FFmpeg validation.
6. TTS + SRT/VTT synchronization.
7. Подключение визуальных провайдеров для ассетов.
8. Windows UI, recovery, пакет экспорта и end-to-end acceptance.

## EN — Product requirement

The user provides only a **video topic**. Oleg researches/analyzes it, creates at least three meaningfully different concepts, and presents each with a complete scene-by-scene storyboard and full narration/script. The user selects or requests revisions. Only after selection, Oleg writes an executable animation project (Remotion/React or Python/MoviePy as appropriate), generates voice-over, creates synchronized SRT/VTT captions, renders and validates an MP4, and delivers the video plus source project. Prompts alone are not a finished deliverable. Paid generation, TTS and publication require explicit approval.

### Acceptance
- Topic-only intake produces three complete alternatives.
- Each storyboard specifies timing, composition, action, camera, transitions, on-screen text, narration and sound.
- User selection gates final production.
- Selected storyboard compiles to reproducible executable animation code.
- Windows render produces MP4, voice-over and synchronized captions.
- Automated checks validate media metadata, duration, audio/subtitle presence and basic frame integrity.
- Project and render recovery survive app restart.
- Tests and real Windows acceptance are reported separately.


## Implementation log — 2026-12-28

**Implemented in source (not yet executed):**
- Added typed SceneSpec, StoryboardVariant and VideoProject models with input bounds.
- Added a ScenarioPlanner provider contract, topic-only entry point and validation that requires at least three options with distinct creative directions.
- Added scene-timed SRT generation, narration script export and deterministic Remotion TSX generation.
- Added Remotion Root.tsx, index.ts and package.json scaffold output for the generated project.

**Not implemented/verified yet:** the live LLM topic analyzer/scenario provider, persistent UI selection flow, real TTS synthesis, audio/subtitle alignment against generated speech, asset generation, MP4 render execution and media quality gate. The TSX generator currently produces a first text-led motion-graphics scaffold; it is not a finished production renderer. Tests are authored but not executed; no Windows acceptance or CI success is claimed.


## Implementation log — 2026-12-28 (workflow increment)

**Added in source (not executed yet):**
- Added a workflow entry point that accepts a topic and delegates analysis/three-option generation to the planner contract.
- Added explicit scenario selection by option index. Only the selected storyboard is compiled into a Remotion project.
- Added an artifact manifest with SHA-256 hashes, project metadata and honest lifecycle states: source prepared, voice-over not generated, render not rendered.
- Added tests for selection bounds, artifact creation, manifest hashes and project-directory containment.

**Still pending:** a real planner provider, persisted selection UI, TTS, generated assets, audio integration, actual MP4 render, automated media quality checks and Windows execution. The workflow currently prepares source files; it does not render a finished video.

## Implementation log — 2026-12-28 (workflow increment)

**Added in source (not executed yet):**
- Added a workflow entry point that accepts a topic and delegates analysis/three-option generation to the planner contract.
- Added explicit scenario selection by option index. Only the selected storyboard is compiled into a Remotion project.
- Added an artifact manifest with SHA-256 hashes, project metadata and honest lifecycle states: source prepared, voice-over not generated, render not rendered.
- Added tests for selection bounds, artifact creation, manifest hashes and project-directory containment.

**Still pending:** a real planner provider, persisted selection UI, TTS, generated assets, audio integration, actual MP4 render, automated media quality checks and Windows execution. The workflow currently prepares source files; it does not render a finished video.


## Implementation log — 2026-12-28 (storyboard detail increment)

**Added in source (not executed yet):** each scene now has structured fields for composition, action, camera movement, shot type, lighting, color palette, sound effects, music cue and asset-generation prompt. Palette and sound-effect lists have explicit size/content validation. These fields are retained in the serialized project so later animation, sound and asset providers can consume them.

**Still pending:** map these fields into rich visual animation components and actual generated assets; integrate sound/TTS and validate timing in rendered media.


## Implementation log — 2026-12-28 (storyboard rendering increment)

**Added in source (not executed yet):** the Remotion scene renderer now consumes the structured storyboard fields: palette, camera movement, shot type, action, composition and transition. It applies deterministic zoom/pan movement, fade-in, scene-specific accent colors, on-screen scene direction and a per-scene progress indicator. Sound and asset prompts remain serialized metadata; no sound is played and no image assets are generated yet. Added a focused source-generation test.

**Still pending:** actual image/video asset generation, sound/TTS providers, audio synchronization, MP4 render and rendered-frame quality checks.

## Implementation log — 2026-12-28 (storyboard rendering increment)

**Added in source (not executed yet):** the Remotion scene renderer now consumes the structured storyboard fields: palette, camera movement, shot type, action, composition and transition. It applies deterministic zoom/pan movement, fade-in, scene-specific accent colors, on-screen scene direction and a per-scene progress indicator. Sound and asset prompts remain serialized metadata; no sound is played and no image assets are generated yet. Added a focused source-generation test.

**Still pending:** actual image/video asset generation, sound/TTS providers, audio synchronization, MP4 render and rendered-frame quality checks.

## Implementation log — 2026-12-28 (voiceover integration increment)

**Added in source (not executed yet):**
- Added a `VoiceoverProvider` protocol and a per-scene synthesis workflow. The adapter receives the narration text, target path, voice name and language.
- The workflow validates non-empty audio files, supported audio extensions and that provider output stays inside the selected project directory; it records per-scene hashes and storyboard offsets in a manifest.
- The Remotion project writer can now copy approved per-scene audio into `public/audio` and attach each file to its matching scene sequence with Remotion `Audio` / `staticFile`.
- Added tests for manifest generation, invalid provider paths/formats and audio attachment to the render source.

**Still pending:** an actual local/cloud TTS provider, audio-duration measurement and timing correction, music/SFX mixing, subtitle burn-in/export policy, MP4 render and rendered-media quality gates. The provider is an integration contract; no real speech was synthesized in this change.



## Implementation log — 2026-12-28 (audio synchronization QA increment)

**RU — Добавлено в исходный код (не запускалось):**
- Добавлен интерфейс измерителя длительности аудио и реализация на PyAV; PyAV импортируется только при фактическом вызове, поэтому базовая установка не получает обязательную зависимость.
- Добавлена проверка длительности каждой дорожки озвучки относительно длительности сцены в раскадровке.
- В манифест записываются измеренная длительность, отклонение и статус `within_tolerance` или `review_required`; небезопасные пути и некорректные значения отклоняются.
- Проверка ничего не обрезает, не растягивает и не сдвигает автоматически: спорные сцены помечаются для проверки, чтобы не портить речь.
- Добавлены тесты на допустимое отклонение, предупреждение и защиту путей.

**EN — Added in source (not executed):**
- Added an audio-duration probe contract and a PyAV implementation; PyAV is imported lazily so it does not become a mandatory base dependency.
- Added per-scene comparison between measured narration duration and storyboard duration.
- The manifest records measured duration, delta and either `within_tolerance` or `review_required`; unsafe paths and invalid measurements are rejected.
- The check does not trim, stretch or shift audio automatically. Scenes outside tolerance are flagged for review to avoid damaging speech.
- Added tests for tolerance handling, review warnings and path containment.

**Ограничения / Limitations:** duration-only QA is not waveform/lip-sync validation; no automatic retiming, TTS provider, MP4 render or Windows acceptance is included. Tests are authored but have not been executed.


## Implementation log — 2026-12-28 (local Ollama planner adapter)

**RU — Добавлено в исходный код (не запускалось):**
- Подключён адаптер `OllamaScenarioPlanner` к уже существующему `app.core.ollama_client.OllamaClient`.
- Адаптер выполняет анализ темы и отдельный запрос на генерацию трёх сценариев с раскадровкой; сцены преобразуются в существующие типизированные модели `TopicAnalysis`, `ScenarioOption`, `SceneSpec`.
- Сохраняются локальная обработка через Ollama, запрет reasoning-режима по умолчанию и строгая проверка обязательных полей, длительностей, переходов и разнообразия вариантов.
- Добавлены unit-тесты с подменным клиентом: проверка полного цикла планирования, пустого ответа и некорректного перехода.
- Адаптер экспортирован из пакета Video Agent.

**EN — Added in source (not executed):**
- Added `OllamaScenarioPlanner`, backed by Oleg's existing `app.core.ollama_client.OllamaClient`.
- It performs topic analysis and a separate request for three storyboard alternatives, converting responses into the typed `TopicAnalysis`, `ScenarioOption` and `SceneSpec` models.
- Processing stays local through Ollama; reasoning is disabled by default, and required fields, scene durations, transitions and scenario diversity are validated.
- Added mock-client unit tests for the planning flow, empty responses and invalid transitions.
- Exported the adapter from the Video Agent package.


- Добавлена удобная точка входа `plan_video_with_local_ollama(theme, model)`, которая объединяет локальный анализ темы и генерацию вариантов.
- Added the convenience entry point `plan_video_with_local_ollama(theme, model)` to combine local topic analysis and scenario generation.

**Ограничения / Limitations:** this is a provider adapter, not proof that a suitable model is installed or that inference works on the user's PC. Prompt quality, JSON reliability and long-storyboard behavior still require execution against the actual local model. Tests are authored, not run.
