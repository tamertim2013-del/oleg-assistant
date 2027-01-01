# Video Agent — спецификация / Specification

**Приоритет:** обязательный пользовательский минимум Олега.  
**Статус:** требования зафиксированы; реализация и Windows acceptance не подтверждены.

## RU — Пользовательский сценарий

### Диапазон длительности
- Поддерживаемая продолжительность одного проекта: **от 5 секунд до 60 минут**.
- Это продуктовый диапазон, а не обещание одинаковой скорости рендера: время сборки зависит от разрешения, FPS, сложности сцен, количества ассетов и производительности ПК.
- Видео длиннее 5 минут автоматически разбивается на независимые render-сегменты; стандартный размер сегмента — 5 минут. Сегменты затем объединяются в единый MP4 с непрерывным таймлайном.
- Границы 5 секунд и 60 минут валидируются в моделях проекта и сценария. Значения за пределами диапазона требуют создания нескольких связанных эпизодов/проектов, а не молчаливого обрезания.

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
9. Длительность одного проекта валидируется в диапазоне 5 секунд — 60 минут; длинные ролики рендерятся частями и собираются в единый файл.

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

The user provides only a **video topic**. Oleg researches/analyzes it, creates at least three meaningfully different concepts, and presents each with a complete scene-by-scene storyboard and full narration/script. The user selects or requests revisions. Only after selection, Oleg writes an executable animation project (Remotion/React or Python/MoviePy as appropriate), generates voice-over, creates synchronized SRT/VTT captions, renders and validates an MP4, and delivers the video plus source project. Prompts alone are not a finished deliverable.

**Supported duration:** one project is validated from 5 seconds to 60 minutes. Videos longer than five minutes are rendered as independent five-minute chunks and assembled into one continuous MP4. This is a product limit, not a render-time guarantee; performance depends on resolution, frame rate, scene complexity, assets and hardware. Projects outside this range must be split into linked episodes rather than silently truncated.

### Acceptance
- Topic-only intake produces three complete alternatives.
- Each storyboard specifies timing, composition, action, camera, transitions, on-screen text, narration and sound.
- User selection gates final production.
- Selected storyboard compiles to reproducible executable animation code.
- Windows render produces MP4, voice-over and synchronized captions.
- Automated checks validate media metadata, duration, audio/subtitle presence and basic frame integrity.
- Project and render recovery survive app restart.
- Tests and real Windows acceptance are reported separately.
- A single project supports 5 seconds through 60 minutes, with chunked rendering for long-form output.

## Implementation log — 2026-12-28 (duration policy increment)

**RU — Добавлено в исходный код (не запускалось):**
- Зафиксирован проверяемый диапазон длительности одного видео: 5 секунд — 60 минут.
- Добавлена валидация суммарного хронометража раскадровки, выбранного сценария и проекта.
- Добавлено разбиение длинного проекта на render-сегменты по умолчанию по 5 минут; границы сегментов непрерывны, без потери длительности.
- Добавлены unit-тесты на минимальную/максимальную длительность, отказ за пределами диапазона и точность сегментации.
- Диапазон и ограничения описаны на русском и английском языках.

**EN — Added in source (not executed):**
- Added an explicit per-project duration range of 5 seconds to 60 minutes.
- Added duration validation for storyboard variants, scenario options and final projects.
- Added deterministic five-minute render chunk planning for long videos, preserving continuous timeline coverage.
- Added unit tests for minimum/maximum duration, out-of-range rejection and exact chunk boundaries.
- Documented the product limits and performance caveats in both languages.

**Not yet implemented/verified:** actual segmented Remotion rendering, FFmpeg concatenation, resumable render jobs, media metadata checks and Windows execution. The segmentation helper currently plans chunks; it does not render or join MP4 files. Tests are authored, not executed.

## Этап 3. Выбор визуального стиля и формата (обязательный этап)

После выбора сценария, но до финального производства, Олег показывает несколько визуальных направлений. Для каждого стиля он генерирует набор из 2–3 тестовых кадров по одним и тем же репрезентативным сценам выбранной раскадровки (обычно начало, середина, финал). Сюжет, персонажи, костюмы, локация, действие и композиция фиксируются; меняется только визуальный язык. Это позволяет сравнивать стили честно. Пользователь выбирает стиль, просит другой набор или корректирует его. Тестовые изображения не считаются готовыми ассетами финального ролика без отдельной проверки качества и согласования.

Базовая библиотека стилей: кинематографичный 3D, стилизованный 3D-мультфильм, рисованная 2D-анимация, фотореализм, изометрическая 3D-графика, Motion Design и динамичная 2D-инфографика (Animated Explainer). Последний стиль использует геометрического маскота, крупную типографику, карточки интерфейсов, схемы, соединительные линии, выноски и контрастную палитру оранжевый/кремовый/тёмно-синий/бирюзовый. Олег может предлагать дополнительные стили по теме.

### Формат вывода
До финального рендера Олег уточняет или предлагает выбрать:
- соотношение сторон: горизонтальное 16:9, вертикальное 9:16 или квадратное 1:1;
- качество/разрешение: HD 720p, Full HD 1080p, QHD 1440p или UHD 4K;
- частоту кадров: 24/25/30/50/60 FPS (разумное значение по умолчанию — 30 FPS).

Размер кадра вычисляется из выбранного разрешения и соотношения сторон. Например, Full HD: 1920×1080, 1080×1920 или 1080×1080. Олег предупреждает, что 4K и высокий FPS увеличивают время рендера и требования к памяти/диску. Если пользователь не хочет разбираться, Олег предлагает оптимальный пресет под назначение ролика, но не запускает финальный рендер до подтверждения параметров.

## Stage 3. Visual style and output format selection (required)

After the user selects a scenario and before final production, Oleg presents several visual directions. For each style it generates 2–3 test frames from the same representative storyboard scenes (typically opening, middle and ending). Story, characters, wardrobe, location, action and composition remain fixed; only the visual language changes. The user selects a style, requests another set or asks for refinements. Preview images are not treated as final production assets without a separate quality check and approval.

Default style library: cinematic 3D, stylized 3D animation, hand-drawn 2D, photorealistic, isometric 3D, motion design and animated 2D infographic explainer. The latter uses a geometric mascot, bold typography, interface cards, diagrams, connector lines, callouts and an orange/cream/navy/teal palette. Oleg may suggest additional styles based on the topic.

Before final rendering, Oleg asks for or proposes:
- aspect ratio: landscape 16:9, portrait 9:16 or square 1:1;
- resolution: HD 720p, Full HD 1080p, QHD 1440p or UHD 4K;
- frame rate: 24/25/30/50/60 FPS (30 FPS default).

Dimensions are derived from resolution and aspect ratio. Full HD examples: 1920×1080, 1080×1920 and 1080×1080. Oleg explains that 4K and higher frame rates increase render time and memory/storage requirements. A sensible preset may be suggested for users who do not want to choose technical details, but final rendering waits for confirmation.


## Пакетный экспорт нескольких форматов (планирование добавлено в исходники)

Один утверждённый сценарий и визуальный стиль могут быть использованы для нескольких независимых выходных версий. Пользователь выбирает готовые профили или собственные сочетания соотношения сторон, разрешения и FPS. Для каждого профиля создаётся отдельный производственный job с собственными параметрами кадра и каталогом результата. Сценарий, дикторский текст, язык и выбранный визуальный стиль сохраняются общими.

Начальные профили:
- YouTube: 16:9, 4K, 30 FPS;
- Shorts / Reels / TikTok: 9:16, 1080p, 30 FPS;
- VK / Telegram: 1:1, 1080p, 30 FPS;
- облегчённая версия: 16:9, 720p, 25 FPS.

Реализован только планировщик пакета: он создаёт независимые конфигурации проектов, не меняя исходный проект. Он не выполняет рендер, не генерирует дополнительные изображения и пока не перестраивает композицию сцен под вертикальный/квадратный кадр. Layout-aware reflow, отдельный рендер каждого job, очередь/возобновление, FFmpeg mux и итоговая проверка файлов остаются следующими этапами. Наличие планировщика не означает, что MP4-файлы уже создаются.

## Multi-format batch export (planning added to source)

One approved storyboard and visual style can drive several independent delivery variants. The user may select built-in presets or custom aspect-ratio, resolution and FPS combinations. Each profile receives its own production job, frame dimensions and output directory, while the approved storyboard, narration, language and visual style remain shared.

Initial presets:
- YouTube: 16:9, 4K, 30 FPS;
- Shorts / Reels / TikTok: 9:16, 1080p, 30 FPS;
- VK / Telegram: 1:1, 1080p, 30 FPS;
- lightweight: 16:9, 720p, 25 FPS.

Only batch planning is implemented: it creates independent project configurations without mutating the source project. It does not render media, generate additional images or reflow scene composition for portrait/square frames yet. Layout-aware reflow, per-job rendering, queue/recovery, FFmpeg muxing and final file validation remain future work. The planner does not mean MP4 outputs are already being produced.


## Компилятор визуального стиля и адаптивная композиция (исходники добавлены)

Добавлен модуль app/agents/video/visual_rendering.py: реестр шести визуальных направлений преобразует выбранный visual_style_id в параметры графического рендеринга — фон/текстуру, палитру, типографику, панели подписей, выравнивание и характер графических акцентов. Неизвестный стиль отклоняется до генерации исходника.

render_remotion_source() теперь внедряет эти параметры в Remotion TSX. Для холста 16:9, 9:16 и 1:1 рассчитываются безопасные поля, размеры заголовков и субтитров, ориентация и правила размещения. Вертикальная версия использует центрированную вертикальную композицию; горизонтальная сохраняет более широкий текстовый блок; квадратная получает собственные размеры и безопасные поля. Для Motion Design и Isometric добавлены отдельные процедурные графические слои.

**Граница реализации:** это первый слой style-aware motion-graphics шаблонов. Он меняет типографику, фон, графические элементы и композицию, но не превращает сам по себе текстовую сцену в фотореалистичную съёмку или полноценную 3D-сцену. Для этого нужны реальные визуальные ассеты, генератор изображений/видео, композитинг и отдельные анимированные сценовые компоненты. Проверка сгенерированного TSX реальным Remotion build и визуальная проверка MP4 ещё не выполнены.

Добавлены тесты на различия шести стилевых конфигураций, вычисление безопасных полей для разных ориентаций, наличие адаптивных параметров в TSX и отказ от неизвестного style ID. Тесты написаны, но не запускались.

## Visual style compiler and adaptive composition (source added)

Added app/agents/video/visual_rendering.py. A six-style registry converts the selected visual_style_id into rendering tokens for background/texture, palette, typography, caption panels, alignment and graphic accents. Unknown styles are rejected before source generation.

render_remotion_source() now injects those tokens into the Remotion TSX. For 16:9, 9:16 and 1:1 canvases it calculates safe margins, title/caption sizes, orientation and placement rules. Portrait output uses a centered vertical composition; landscape keeps a wider text block; square output gets its own sizing and safe areas. Motion Design and Isometric receive additional procedural graphic layers.

**Implementation boundary:** this is the first style-aware motion-graphics template layer. It changes typography, backgrounds, graphic elements and composition, but does not by itself turn a text scene into photorealistic footage or a fully modeled 3D scene. Those require real visual assets, image/video generation, compositing and dedicated animated scene components. A real Remotion build and visual MP4 inspection have not yet been run.

Tests were added for six distinct style configurations, orientation-aware safe areas, adaptive TSX output and rejection of unknown style IDs. Tests are authored, not executed.


## Дополнительный стиль: динамичная 2D-инфографика / Animated Explainer

**RU — Добавлено в исходный код (тесты написаны, но не запускались):**
- В библиотеку DEFAULT_VISUAL_STYLES добавлен animated_explainer / «Динамичная 2D-инфографика».
- Промпт стиля фиксирует плоскую 2D и лёгкую 2.5D-векторную графику, дружелюбного геометрического маскота, крупную редакционную типографику, карточки интерфейсов, схемы, соединительные линии и палитру оранжевый/кремовый/тёмно-синий/бирюзовый.
- Для Remotion добавлена отдельная цветовая/типографическая конфигурация и процедурные инфографические элементы: геометрический маскот, схематичный интерфейс устройства и связанные смысловые карточки.
- Стиль включён в тесты каталога и компилятора визуальных токенов.

**Граница реализации:** процедурные элементы — это стартовый шаблон, а не точная копия ролика и не полноценная библиотека анимированных персонажей. Движение отдельных узлов схемы, полноценные экранные макеты, смена светлой/тёмной сцены по storyboard, синхронизация выносок с диктором и реальный рендер MP4 ещё требуют реализации и проверки. Визуальный референс используется как ориентир, а не копируется покадрово.

**EN — Added to source (tests authored, not executed):**
- Added animated_explainer to DEFAULT_VISUAL_STYLES.
- Its prompt defines flat 2D and subtle 2.5D vector graphics, a friendly geometric mascot, bold editorial typography, interface cards, diagrams, connector lines and an orange/cream/navy/teal palette.
- Added a dedicated Remotion color/typography configuration and procedural infographic elements: a geometric mascot, a simplified device UI and connected information cards.
- Added catalogue and renderer-token tests.

**Implementation boundary:** these procedural elements are a starter template, not a frame-by-frame copy of the reference and not a complete animated-character library. Independently animated diagram nodes, full interface mockups, storyboard-driven light/dark scene changes, narration-synchronized callouts and a real MP4 render still require implementation and verification. The supplied video is treated as a visual direction, not copied shot-for-shot.


## Локальный Remotion render worker / Local Remotion render worker

**RU — Исходный код добавлен, выполнение не подтверждено:**
- Добавлен `app/agents/video/rendering.py`: локальный worker запускает Remotion CLI без shell-интерпретации, ограничивает время каждой команды и проверяет наличие непустых MP4-сегментов.
- Длинный проект разбивается на пяти минутные части по точным диапазонам кадров; затем FFmpeg объединяет сегменты с повторным кодированием H.264/AAC и fast-start metadata.
- Добавлена проверка, что итоговый файл и промежуточные артефакты остаются внутри каталога проекта.
- Добавлен ffprobe metadata reader для длительности, размеров, кодека и наличия аудиодорожек.
- Добавлены unit-тесты с подменённым process runner: успешный сегментный pipeline, отсутствие проекта, path traversal, ошибка команды и чтение метаданных.

**Граница:** это первый исполняемый orchestration слой, но он не подтверждает, что конкретный сгенерированный TSX успешно компилируется в установленной версии Remotion. Необходимо установить зависимости проекта, выполнить настоящий рендер на Windows и проверить, как Remotion обрабатывает audio при разбиении на frame ranges. UI, render queue/resume, thumbnail generation, subtitle burn-in и автоматическая коррекция аудио ещё не готовы. Тесты написаны, но не запускались.

**EN — Source added; execution not verified:**
- Added `app/agents/video/rendering.py`: a local worker invokes Remotion CLI without a shell, applies per-command timeouts and verifies non-empty MP4 segment artifacts.
- Long projects are split into five-minute frame ranges; FFmpeg then joins segments with H.264/AAC re-encoding and fast-start metadata.
- Output and intermediate artifacts are constrained to the project directory.
- Added an ffprobe metadata reader for duration, dimensions, codec and audio-stream count.
- Added mocked-runner unit tests for successful segmented orchestration, missing project files, path traversal, command failure and metadata parsing.

**Boundary:** this is the first executable orchestration layer, not proof that generated TSX compiles against the installed Remotion version. A real Windows dependency install/render is still required, including validation of audio behavior across frame-range segments. UI, resumable render queue, thumbnails, subtitle burn-in and automatic audio correction remain outstanding. Tests are authored, not executed.


## Durable local render queue / Персистентная локальная очередь рендера

**RU — Код добавлен, выполнение не подтверждено:**
- Добавлен `RenderJobStore`: локальная JSON-очередь с атомарной записью состояния и восстановлением после перезапуска приложения.
- Состояния: queued → running → completed/failed; повторный запуск доступен только для failed.
- `claim_next()` забирает старейшую ожидающую задачу; число попыток сохраняется.
- `recover_interrupted()` возвращает зависшие running-задачи в очередь после аварийного завершения/выключения ПК.
- Валидация ID, параметров и запрет вывода за пределами каталога проекта.
- Добавлены тесты на сохранение, порядок очереди, повтор после ошибки, восстановление и path traversal.

**Граница:** очередь пока single-process; блокировка защищает потоки внутри одного процесса. Вызов рендера должен быть подключён отдельным worker-циклом; автозапуск, UI, прогресс сегментов и Windows acceptance ещё впереди. Тесты написаны, но не запускались.

**EN — Source added; execution not verified:**
- Added `RenderJobStore`: a local JSON queue with atomic state persistence and restart recovery.
- States: queued → running → completed/failed; only failed jobs can be retried.
- `claim_next()` claims the oldest pending job and persists attempt counts.
- `recover_interrupted()` requeues jobs left running after an application crash or PC shutdown.
- Validates IDs and render settings and prevents output paths outside the project directory.
- Added tests for persistence, ordering, retry, interrupted-job recovery and path traversal.

**Boundary:** this is a single-process queue; locking is process-local. A worker loop still needs to connect the queue to the renderer. Startup integration, UI, per-segment progress and Windows acceptance remain outstanding. Tests are authored, not executed.


## Queue-to-render worker / Связка очереди с видеорендером

**RU — Код добавлен, выполнение не подтверждено:**
- Добавлен `run_next_render_job()`: worker забирает одну задачу из очереди, запускает Remotion/FFmpeg pipeline, затем проверяет MP4 через ffprobe.
- Задача получает статус completed только после проверки размеров кадра и длительности с допустимым отклонением.
- Любая ошибка сохраняется в failed с диагностическим сообщением; повторный запуск выполняется явно через retry.
- Пустая очередь не запускает процессы и возвращает отсутствие задачи.
- Добавлены тесты успешного завершения, несовпадения разрешения, ошибки рендера и пустой очереди.

**Граница:** worker вызывается явно и обрабатывает одну задачу за вызов; фоновый цикл, планировщик запуска при старте Windows, прогресс в UI и проверка визуального качества ещё не реализованы. Тесты написаны, но не запускались.

**EN — Source added; execution not verified:**
- Added `run_next_render_job()`: claims one queued job, runs the Remotion/FFmpeg pipeline and probes the MP4 with ffprobe.
- A job becomes completed only after frame dimensions and duration pass validation within a configurable tolerance.
- Failures are persisted as failed with diagnostics; retry remains an explicit operation.
- An empty queue does not launch processes.
- Added tests for successful completion, wrong dimensions, render exceptions and empty queues.

**Boundary:** the worker is explicitly invoked and handles one job per call; background polling, Windows startup scheduling, UI progress and visual-quality inspection remain unimplemented. Tests are authored, not executed.
