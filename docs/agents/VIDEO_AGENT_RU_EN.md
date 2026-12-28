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

Базовая библиотека стилей: кинематографичный 3D, стилизованный 3D-мультфильм, рисованная 2D-анимация, фотореализм, изометрическая 3D-графика, Motion Design. Олег может предлагать дополнительные стили по теме.

### Формат вывода
До финального рендера Олег уточняет или предлагает выбрать:
- соотношение сторон: горизонтальное 16:9, вертикальное 9:16 или квадратное 1:1;
- качество/разрешение: HD 720p, Full HD 1080p, QHD 1440p или UHD 4K;
- частоту кадров: 24/25/30/50/60 FPS (разумное значение по умолчанию — 30 FPS).

Размер кадра вычисляется из выбранного разрешения и соотношения сторон. Например, Full HD: 1920×1080, 1080×1920 или 1080×1080. Олег предупреждает, что 4K и высокий FPS увеличивают время рендера и требования к памяти/диску. Если пользователь не хочет разбираться, Олег предлагает оптимальный пресет под назначение ролика, но не запускает финальный рендер до подтверждения параметров.

## Stage 3. Visual style and output format selection (required)

After the user selects a scenario and before final production, Oleg presents several visual directions. For each style it generates 2–3 test frames from the same representative storyboard scenes (typically opening, middle and ending). Story, characters, wardrobe, location, action and composition remain fixed; only the visual language changes. The user selects a style, requests another set or asks for refinements. Preview images are not treated as final production assets without a separate quality check and approval.

Default style library: cinematic 3D, stylized 3D animation, hand-drawn 2D, photorealistic, isometric 3D and motion design. Oleg may suggest additional styles based on the topic.

Before final rendering, Oleg asks for or proposes:
- aspect ratio: landscape 16:9, portrait 9:16 or square 1:1;
- resolution: HD 720p, Full HD 1080p, QHD 1440p or UHD 4K;
- frame rate: 24/25/30/50/60 FPS (30 FPS default).

Dimensions are derived from resolution and aspect ratio. Full HD examples: 1920×1080, 1080×1920 and 1080×1080. Oleg explains that 4K and higher frame rates increase render time and memory/storage requirements. A sensible preset may be suggested for users who do not want to choose technical details, but final rendering waits for confirmation.


## Implementation log — visual style and output profile increment

**RU — Добавлено в исходный код (не запускалось):**
- Добавлена библиотека из шести стартовых визуальных направлений: кинематографичный 3D, стилизованный 3D, рисованная 2D-анимация, фотореализм, изометрическая 3D-графика и Motion Design.
- Для одного выбранного сценария создаются согласованные промпты 2–3 репрезентативных кадров (начало/середина/финал); сравнение между стилями сохраняет сцену, действие, композицию и контекст.
- Добавлен контракт StyleImageProvider и workflow генерации preview-файлов с проверкой, что provider создал непустой файл внутри каталога проекта.
- Добавлены настройки формата 16:9 / 9:16 / 1:1, разрешения 720p / 1080p / 1440p / 4K и FPS 24/25/30/50/60. Размеры используют стандартные чётные пиксельные значения.
- Выбранный style ID, разрешение, размеры и соотношение сторон сохраняются в проекте и artifact manifest.
- Добавлены unit-тесты для профилей, выборки кадров, одинаковых сцен между стилями и безопасного пути файлов.

**EN — Added in source (not executed):**
- Added six initial visual directions: cinematic 3D, stylized 3D, hand-drawn 2D, photorealistic, isometric 3D and motion design.
- Added comparable prompts for 2–3 representative frames from the selected storyboard, preserving scene identity and composition across styles.
- Added a StyleImageProvider contract and preview asset workflow with non-empty file and output-directory validation.
- Added 16:9 / 9:16 / 1:1 aspect ratios, 720p / 1080p / 1440p / 4K resolutions and 24/25/30/50/60 FPS settings.
- Selected style, resolution, dimensions and aspect ratio are persisted in the project and artifact manifest.
- Added unit tests for profiles, frame sampling, cross-style scene consistency and safe output paths.

**Limitations / Ограничения:** image provider is an interface only; no actual image model has been connected and preview images have not been generated. The Remotion scene renderer does not yet fully change its rendering implementation for each style ID. UI for presenting previews and collecting choices is pending. Tests are authored, not executed.
