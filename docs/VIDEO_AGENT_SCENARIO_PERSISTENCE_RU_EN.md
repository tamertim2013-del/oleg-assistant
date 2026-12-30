# Video Agent Scenario Persistence / Сохранение сценариев Video Agent

## RU

### Назначение

`ScenarioPlanStore` сохраняет результат этапа анализа темы и генерации трёх сценарных концепций как неизменяемые ревизии проекта. Это позволяет продолжить работу после перезапуска приложения и вернуться к ранее сохранённому варианту.

### Формат хранения

Для каждого `project_id` создаётся каталог:

```text
<root>/<project_id>/
  head.json
  revisions/
    000001.json
    000002.json
```

- `head.json` указывает на последнюю записанную ревизию.
- Каждый revision JSON содержит `schema_version`, `project_id`, номер ревизии и сериализованный `TopicScenarioPlan`.
- Сохранённые ревизии не перезаписываются.
- Запись каждого JSON выполняется во временный файл с `fsync` и затем заменяется через `os.replace`.
- `expected_revision` обеспечивает optimistic concurrency внутри одного экземпляра store: устаревшая запись отклоняется, а не перетирает более новую.

### Использование

```python
from pathlib import Path
from app.agents.video import ScenarioPlanStore

store = ScenarioPlanStore(Path("project-data/scenarios"))
revision = store.save("project-123", plan)
restored = store.load("project-123")
previous = store.load("project-123", revision=revision - 1)
```

### Границы текущей реализации

- Это локальное файловое хранилище, не облачная синхронизация.
- Блокировка записи действует в пределах одного экземпляра `ScenarioPlanStore`; межпроцессная блокировка и конкурентная запись из нескольких процессов пока не реализованы.
- Хранилище не шифрует данные.
- Сохранение/восстановление покрыто тестами, но тесты должны быть запущены в CI и на Windows до объявления slice проверенным.
- Существующий render queue/worker не заменяется этим хранилищем: persistence сценария и persistence render jobs остаются разными ответственностями.



### Сервис сценарной сессии

`ScenarioPlanSession` связывает операции планирования с сохранением: `create` создаёт и сохраняет план, `select` и `revise` создают новые ревизии, `load` восстанавливает последнюю подтверждённую ревизию из `head.json`. Это исключает случайное восстановление orphan-файла, если процесс прервался после записи ревизии, но до обновления head.

```python
from pathlib import Path
from app.agents.video import ScenarioPlanSession, ScenarioPlanStore

session = ScenarioPlanSession(ScenarioPlanStore(Path("project-data/scenarios")))
plan, revision = session.create("project-123", topic, planner)
plan, revision = session.select("project-123", option_index=1)
plan, revision = session.load("project-123")
```

## EN

### Purpose

`ScenarioPlanStore` stores topic analysis and the three generated scenario concepts as immutable project revisions. It supports restart recovery and loading a previously saved version.

### Storage layout

Each `project_id` gets a directory containing `head.json` and numbered JSON files under `revisions/`. The head points to the latest revision. Revision files are append-only. Each JSON write uses a temporary file, `fsync`, and `os.replace`.

`expected_revision` provides optimistic concurrency within a single store instance and rejects stale writes.

### Current limitations

- Local filesystem only; no cloud synchronization.
- Locking is per store instance, not cross-process.
- Data is not encrypted.
- Tests are authored but must pass in CI and on Windows before this slice is marked verified.
- Scenario persistence is separate from the existing render-job queue and worker.


## Storyboard stage / Этап раскадровки

### RU

После выбора концепции вызывается отдельный `OllamaStoryboardPlanner.generate_storyboard(selected_option)`. Он создаёт типизированные `SceneSpec` и возвращает новую immutable-версию выбранного `ScenarioOption`. `generate_selected_storyboard(plan, planner)` прикрепляет результат только к выбранному варианту, сохраняет остальные концепции неизменными и возвращает новый `TopicScenarioPlan`.

Проверяются структура и ограничения каждого кадра, количество сцен (3–120 на уровне payload validator), длительность отдельных сцен и общая длительность (допуск не более 10% или 2 секунд), а также минимальное покрытие дикторского текста. Компиляция в `VideoProject` остаётся заблокированной, пока у выбранной концепции нет типизированных сцен. LLM не возвращает исполняемый код.

### EN

After concept selection, `OllamaStoryboardPlanner.generate_storyboard(selected_option)` creates typed `SceneSpec` entries and returns a new immutable `ScenarioOption`. `generate_selected_storyboard(plan, planner)` attaches the storyboard only to the selected option, leaves other concepts unchanged, and returns a new `TopicScenarioPlan`.

Validation covers scene structure and bounds, scene count (3–120 at the payload-validator level), per-scene and total duration (maximum tolerance: 10% or 2 seconds), and minimum narration coverage. Compilation into `VideoProject` remains blocked until the selected concept contains typed scenes. The LLM does not supply executable code.

**Verification status / Статус проверки:** contract tests are authored and included in the CI workflow; execution remains unverified because recent GitHub Actions jobs expose no step details or downloadable logs. / Контрактные тесты написаны и добавлены в CI, но их выполнение не подтверждено: последние задания GitHub Actions не предоставляют шаги и скачиваемые журналы.


## First Render queue integration / Интеграция очереди первого рендера

### RU

`prepare_and_enqueue_selected_video(plan, output_dir, store, job_id=...)` — orchestration boundary between a selected storyboard-complete scenario and the existing durable render worker. It compiles the selected option into a `VideoProject`, writes Remotion project artifacts, enqueues the project through `enqueue_video_project_render`, and returns the project, artifact paths and queued `RenderJob`. It does not claim that an MP4 exists. Execution, ffprobe validation and terminal job status remain the responsibility of `run_next_render_job`.

The adapter preserves FPS, dimensions and exact frame count. `RenderJobStore` constrains output paths to remain inside the project directory. `prepare_selected_video` and `prepare_and_enqueue_selected_video` now accept an injected `VoiceoverProvider`; when supplied, the workflow synthesizes one narration asset per scene, copies those assets into Remotion public audio, and embeds them in the generated composition. The render worker now requires at least one ffprobe-detected audio stream before marking a narrated render completed; intentionally silent renders must opt out explicitly. Worker and voiceover contract tests are included in cross-platform CI. Tests are authored but their execution is not yet confirmed.

### EN

`prepare_and_enqueue_selected_video(plan, output_dir, store, job_id=...)` is the orchestration boundary from a selected storyboard to the existing durable render worker. It compiles the selected scenario, writes project artifacts, enqueues a `RenderJob`, and returns the queued job without claiming that a video has rendered. The existing worker remains responsible for execution, ffprobe validation and completion status.

FPS, dimensions and frame count are preserved. `RenderJobStore` constrains output paths to the project directory. Both preparation entry points accept an injected `VoiceoverProvider`; supplied providers generate per-scene narration assets that are copied into Remotion public audio and embedded in the composition. The render worker requires an ffprobe-detected audio stream by default before completing a narrated render; silent output requires explicit opt-out. Worker and voiceover tests are included in cross-platform CI. Test execution is not yet confirmed.

**Verification status / Статус проверки:** implementation and tests are committed to PR #67. The worker audio gate and voiceover integration are covered by authored contract tests, now added to the cross-platform CI command. GitHub Actions has recently created jobs with empty step arrays and no runner identity, so no Python test execution or real MP4 render is confirmed.

### Voiceover duration probe / Измерение длительности озвучки

#### RU
В app.agents.video.voiceover.probe_audio_duration() добавлен конкретный ffprobe-backed helper. Он проверяет наличие непустого файла, запускает ffprobe без shell, выбирает первый audio stream, разбирает JSON и fail-closed отклоняет ненулевой exit code, timeout, отсутствующие/некорректные метаданные и неположительную/неfinite длительность. Runner можно внедрить в тестах без установленного ffprobe. Workflow по-прежнему принимает voiceover_duration_probe явно: реальная интеграция ядра должна передать probe_audio_duration, чтобы манифест фиксировал измерение. Это измерение длительности, а не time-stretch или автоматическая синхронизация.

#### EN
Added a concrete ffprobe-backed helper, app.agents.video.voiceover.probe_audio_duration(). It validates a non-empty file, invokes ffprobe without a shell, selects the first audio stream, parses JSON, and fails closed on non-zero exit, timeout, missing/invalid metadata, or non-positive/non-finite duration. Its runner is injectable so tests do not require an installed ffprobe binary. The workflow still accepts voiceover_duration_probe explicitly; the Oleg core integration must pass probe_audio_duration to record measured durations. This measures duration only; it does not time-stretch audio or claim automatic synchronization.

**Verification / Проверка:** three runner-injected ffprobe contract tests were added. Execution remains unconfirmed until a GitHub Actions run exposes completed job steps and results.

### MP4 subtitle mux / Встраивание субтитров в MP4

#### RU
Финальный FFmpeg mux теперь обнаруживает непустой subtitles.srt в каталоге проекта и добавляет его в MP4 как отдельную выбираемую subtitle-дорожку с кодеком mov_text (язык rus). Видео и аудио берутся из склеенного Remotion render; субтитры не вшиваются в изображение этим этапом. Если SRT отсутствует или пуст, прежний путь mux сохраняется. Добавлены два теста построения команды, а тестовый файл включён в cross-platform CI.

#### EN
The final FFmpeg mux now detects a non-empty project subtitles.srt and adds it to the MP4 as a selectable mov_text subtitle stream (language rus). Video and audio are mapped from the concatenated Remotion render; this stage does not burn subtitles into the picture. If the SRT is absent or empty, the existing mux path is preserved. Two command-construction tests were added and included in cross-platform CI.

**Verification / Проверка:** command-construction tests are authored; real FFmpeg mux and ffprobe subtitle-stream validation remain pending CI execution and Windows render.

### Subtitle validation gate / Проверка subtitle-дорожки

#### RU
probe_video_file() теперь возвращает число subtitle streams из ffprobe. Render worker проверяет наличие встроенной subtitle-дорожки, если в каталоге проекта есть непустой subtitles.srt; при её отсутствии job завершается failed, а не completed. Добавлены тесты на обнаружение mov_text и отрицательный/положительный worker gate. Это не заменяет реальную проверку воспроизведения MP4.

#### EN
probe_video_file() now reports the subtitle-stream count from ffprobe. The render worker requires an embedded subtitle stream whenever a non-empty project subtitles.srt exists; otherwise the job fails instead of being marked completed. Tests cover mov_text detection and both negative/positive worker-gate paths. This does not replace real MP4 playback validation.

**Verification / Проверка:** tests are authored and included in CI; execution and real Windows media validation remain pending.


### Local Piper TTS adapter / Подключение локального Piper TTS

#### RU
Добавлен `PiperVoiceoverProvider` в `app/agents/video/voiceover.py`. Он использует уже существующее изолированное окружение Video Agent (`piper-tts==1.9.2`) и тот же формат модели, что и проверенный legacy voice pipeline: файл ONNX и соседний `.onnx.json` (например, `models/piper/ru_RU-dmitri-medium.onnx`). Модель загружается лениво и переиспользуется экземпляром provider; WAV записывается во временный файл, проверяется как непустой WAV и атомарно перемещается в целевой путь. Для тестов loader внедряется, поэтому CI не требует скачивать голосовую модель.
Это реальный provider, а не заглушка. Но автоматический выбор пути модели и передача provider из Oleg core в workflow пока не подключены: вызывающая сторона должна создать `PiperVoiceoverProvider(model_path)` и передать его в `prepare_selected_video` / `prepare_and_enqueue_selected_video`. Для измерения длительности следует отдельно передать `probe_audio_duration`. Наличие Piper-модели на конкретной машине и end-to-end воспроизведение нового pipeline ещё не подтверждены этим PR.

#### EN
Added a concrete `PiperVoiceoverProvider` in `app/agents/video/voiceover.py`. It uses the existing isolated Video Agent runtime (`piper-tts==1.9.2`) and the model layout already used by the legacy voice pipeline: an ONNX model plus its adjacent `.onnx.json` (for example, `models/piper/ru_RU-dmitri-medium.onnx`). The model is loaded lazily and cached by the provider instance; WAV output is written to a temporary file, validated as a non-empty WAV, then atomically moved to the requested path. Tests inject the loader, so CI does not need to download a voice model.
This is a concrete provider, not a stub. However, automatic model-path resolution and construction/injection from Oleg core are not wired yet: the caller must create `PiperVoiceoverProvider(model_path)` and pass it to `prepare_selected_video` / `prepare_and_enqueue_selected_video`. Pass `probe_audio_duration` separately to record measured durations. Piper model presence on a specific machine and end-to-end playback through this new pipeline are not confirmed by this PR.


### Shared Oleg Piper model path / Единый путь к модели Piper Олега

#### RU
Добавлен `PiperVoiceoverProvider.from_data_dir(data_dir)`: он разрешает ту же модель, которую использует существующий `VideoEngine`, — `data_dir/models/piper/ru_RU-dmitri-medium.onnx` (обычно `%LOCALAPPDATA%/OlegAssistant/models/piper/ru_RU-dmitri-medium.onnx`). Это исключает дублирование голосовых моделей и отдельную настройку пути. В `prepare_selected_video` Piper provider автоматически получает ffprobe-backed `probe_audio_duration`, если вызывающая сторона не передала другой probe. Для ядра остаётся создать provider из своего `data_dir` и передать его в workflow. Добавлен тест разрешения общего пути; реальная генерация и рендер ещё ожидают CI/Windows smoke.

#### EN
Added `PiperVoiceoverProvider.from_data_dir(data_dir)`, resolving the same model path used by the existing `VideoEngine`: `data_dir/models/piper/ru_RU-dmitri-medium.onnx` (normally `%LOCALAPPDATA%/OlegAssistant/models/piper/ru_RU-dmitri-medium.onnx`). This avoids duplicate voice models and a separately configured model path. In `prepare_selected_video`, a Piper provider automatically uses the ffprobe-backed `probe_audio_duration` unless the caller supplies another probe. The Oleg core only needs to construct the provider from its existing `data_dir` and inject it into the workflow. Added a shared-path resolution test; real synthesis and render still await CI/Windows smoke verification.


**Additional contract test / Дополнительный контрактный тест:** the workflow test verifies that a `PiperVoiceoverProvider` automatically receives `probe_audio_duration` when no custom probe is supplied. This confirms the default integration seam at unit-test level; execution remains pending a working CI runner.


The preparation workflow now also accepts `voiceover_data_dir` directly. When supplied, it constructs the shared local Piper provider internally; passing both `voiceover_provider` and `voiceover_data_dir` is rejected as ambiguous. The enqueue workflow forwards this setting. This reduces the core integration call to supplying its existing Oleg data directory.


### First Render application + desktop integration / Прикладной сервис и desktop-интеграция First Render

#### RU
- Добавлен `FirstRenderApplication`: он сохраняет план сценариев в `ScenarioPlanStore`, фиксирует выбор и storyboard отдельной ревизией, компилирует проект и ставит задачу в существующий `RenderJobStore`. Повторная постановка сохранённого storyboard не требует нового LLM-вызова.
- `VideoAgentEngine` предоставляет API создания плана, выбора сценария с генерацией storyboard, повторной постановки сохранённой раскадровки, статуса и запуска очереди.
- Desktop UI переведён на новый маршрут: генерация трёх вариантов сохраняет `plan_id`; кнопка подготовки после выбора генерирует storyboard и ставит озвученный проект в очередь; отдельная кнопка запускает рендер.
- Worker использует Node.js/npm из runtime Олега, устанавливает зависимости Remotion в проекте при первом запуске и вызывает bundled FFmpeg/FFprobe по абсолютным путям. Итоговый MP4 проходит обязательные аудио- и subtitle-stream gates.
- Добавлены контрактные тесты application facade и поддержка явного Node+npx CLI command prefix.
- Важно: очередь создаётся после выбора, но MP4 появляется только после отдельного нажатия «Запустить First Render». Реальная Windows-приёмка и выполнение CI ещё ожидаются.

#### EN
- Added `FirstRenderApplication`: it persists scenario plans in `ScenarioPlanStore`, stores the user selection and generated storyboard as a new revision, compiles the project, and enqueues it in the existing `RenderJobStore`. Re-enqueueing a saved storyboard does not require another LLM call.
- `VideoAgentEngine` now exposes plan creation, scenario selection/storyboard generation, saved-storyboard enqueue, job status and queue execution APIs.
- Desktop UI now follows the new path: generating three concepts persists a `plan_id`; the preparation button generates the selected storyboard and queues a narrated project; a separate button starts rendering.
- The worker uses Node.js/npm from Oleg's bundled runtime, installs Remotion project dependencies on first render, and invokes bundled FFmpeg/FFprobe by absolute paths. Final MP4 acceptance requires audio and subtitle stream gates.
- Added application-facade contract tests and support for an explicit Node+npx CLI command prefix.
- Important: selection creates the queued render job, but the MP4 is produced only after the separate “Run First Render” action. Windows acceptance and CI execution are still pending.


**Runtime hardening / Дополнительная защита runtime:** narrated WAV duration measurement now receives the absolute bundled `ffprobe.exe` path from the existing VideoEngine runtime; it no longer relies on a global PATH lookup. Failed render jobs can be explicitly retried from the desktop render control; retry increments the attempt count and requeues only that failed job.


### Oleg ToolRegistry integration / Интеграция с ToolRegistry ядра

#### RU
Добавлены шесть инструментов First Render в общий ToolRegistry: `plan_first_render_video`, `select_first_render_video_scenario`, `enqueue_saved_first_render_video`, `first_render_video_job_status`, `retry_first_render_video_job`, `run_first_render_video_job`. Ядро использует текущую локальную Ollama-модель из настроек Олега. Планирование и постановка storyboard в очередь журналируются как sensitive-действия; запуск рендера имеет категорию dangerous и требует одноразового подтверждения SecurityManager. Таким образом, First Render доступен не только через desktop UI, но и через общий инструментальный контур агента. Добавлены проверки регистрации и политик; выполнение этих тестов ещё ожидает CI.

#### EN
Six First Render tools are now registered in Oleg's shared ToolRegistry: `plan_first_render_video`, `select_first_render_video_scenario`, `enqueue_saved_first_render_video`, `first_render_video_job_status`, `retry_first_render_video_job`, and `run_first_render_video_job`. The core uses Oleg's currently configured local Ollama model. Planning and storyboard enqueue are audited as sensitive actions; render execution is classified as dangerous and requires one-time SecurityManager approval. First Render is therefore accessible through both the desktop UI and the agent's shared tool plane. Registration and policy tests were added; execution still awaits CI.


**Idempotency / Идемпотентность:** queue job IDs are deterministic per `plan_id` + persisted storyboard revision. Repeated enqueue requests for the same revision return the existing job instead of creating duplicate render jobs or racing to overwrite the same MP4.


### Durable queue recovery and idempotency / Восстановление очереди и идемпотентность
- The application facade recovers interrupted jobs before claiming the next render.
- Queue IDs are deterministic per plan revision; repeat requests reuse the same job.
- Failed jobs can be retried explicitly, while a completed job is not re-rendered by clicking the same completed queue action.


### Video Agent skill ownership / Владение инструментами Video Agent skill
- Added all six First Render tool names to `app/skills/video_agent/manifest.json`, so SkillRegistry owns and gates the new tools consistently with the existing Video Agent skill.
- Updated `SKILL.md` to make First Render the primary MVP path and define the explicit plan → user selection → storyboard/Piper queue → approved render → ffprobe acceptance sequence. Legacy workflow remains documented for compatibility.
- Added a contract assertion that every First Render tool is owned by the enabled `video_agent` skill.


### Remotion Node permission sandbox / Песочница Node для Remotion
- Remotion CLI is invoked through bundled Node.js 26 with `--permission`, explicit filesystem read/write roots (project, Node runtime, FFmpeg runtime, npm cache and temp), child-process and worker permissions only. No network permission is granted to the Node process.
- The same `NODE_OPTIONS` restrictions are propagated to Node child processes spawned by npx.
- First-time npm dependency installation runs with lifecycle scripts disabled (`--ignore-scripts`), audit/funding prompts disabled, an isolated project-local cache and user/global npm config disabled. The render action remains SecurityManager-dangerous and requires explicit approval.
- Added a contract test for the sandbox filesystem scope. Actual Windows enforcement still requires a real runner/desktop smoke test.


**Additional isolation hardening / Дополнительная изоляция:** the Remotion process receives a minimal environment rather than the user's full environment; inherited npm auth variables are not propagated. npm cache, config, HOME/APPDATA and temp are project-local. The application rejects workspace escapes and symlinked project/output/npm/runtime artifact paths before installation or rendering.


**Path containment / Контроль путей:** First Render resolves project paths against the active workspace and rejects symlinked project roots, output targets, npm configuration/cache, node_modules and render work directories. The render subprocess receives a minimal environment with project-local HOME/APPDATA/TEMP and no inherited user/npm authentication variables.


### Independent First Render readiness / Независимая готовность First Render
- Added `FirstRenderApplication.runtime_status()` to check only the runtime components required by this path: bundled Node/npm/npx, FFmpeg/FFprobe and the configured Piper model/config.
- Desktop render readiness now uses these checks instead of the legacy explainer-video runtime gate (which also requires Canvas, Whisper and legacy source patches not used by Remotion).
- The runtime panel displays both legacy engine diagnostics and the independent First Render component checks.
