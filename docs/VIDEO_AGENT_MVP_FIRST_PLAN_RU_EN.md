# Video Agent — MVP-first Product & Delivery Plan / План ускоренного выхода на MVP

Date: 2026-12-29

## RU

## 1. Продуктовая цель MVP

Не пытаться завершить все возможности Video Agent до первого релиза. MVP считается достигнутым, когда пользователь может пройти один надёжный end-to-end сценарий:

**Тема → анализ → 3 сценарные концепции → выбор/редактура → storyboard → визуальный рендер → озвучка → субтитры → MP4 → проверка результата.**

Результат должен быть настоящим воспроизводимым видеофайлом, а не manifest, mock, TSX source или записью о завершённой задаче.

### MVP acceptance criteria

1. Ввод одной темы без ручного заполнения технического брифа.
2. Получение трёх различающихся сценарных концепций с полным текстом и narration.
3. Пользователь выбирает сценарий и может внести хотя бы одну редакцию; выбор и версия сохраняются.
4. Из выбранного сценария создаётся storyboard с проверяемыми сценами, длительностями и narration mapping.
5. Создаётся реальный MP4 через один поддерживаемый renderer pipeline.
6. MP4 содержит видео, голосовую дорожку и синхронизированные субтитры.
7. Итоговый файл проверяется через ffprobe: размер, длительность, разрешение, FPS (если доступен), video/audio streams; проверяется, что файл непустой и воспроизводимый.
8. Повторный запуск после ошибки не теряет проект и не создаёт ложный completed status.
9. Один поддерживаемый output preset и один базовый визуальный стиль достаточны для MVP.
10. Есть минимальный UI/CLI путь, позволяющий пройти процесс без ручного редактирования кода.

## 2. Что входит и что не входит в MVP

### P0 — обязательно для первого MVP

- Topic analysis и сценарные варианты.
- Scenario selection, revision и persistence.
- Минимальный storyboard.
- Один предсказуемый визуальный шаблон/стиль.
- Один output preset (рекомендуемый старт: 16:9, 1080p, 30 FPS).
- Один локальный renderer pipeline.
- Одна доступная TTS интеграция и субтитры.
- MP4 validation и понятная диагностика.
- Сохранение проекта и восстановление failed/interrupted job.
- Минимальный пользовательский интерфейс/управляемый workflow.

### P1 — после первого работающего MVP

- Несколько визуальных стилей и выбор тестовых кадров.
- 9:16 и 1:1, дополнительные разрешения/FPS и batch export.
- Несколько TTS голосов, языков и музыкальных профилей.
- Генерация/поиск сложных визуальных ассетов и полноценная 2D/3D анимация.
- Advanced editing, transitions, thumbnails, quality scoring.
- Adult Video Studio как изолированный режим с собственными профилями, библиотеками, policy enforcement и acceptance.
- Motion Transfer end-to-end: ingest, pose estimation, skeleton mapping, preview, renderer integration.
- Cloud providers, distributed rendering и расширенная очередь.

### P2 — масштабирование

- Расширяемый каталог провайдеров и моделей.
- Продвинутая автоматическая проверка визуального качества.
- Коллаборация, шаблоны, пакетная локализация, облачные проекты.
- Расширенные инструменты монтажа и сложные motion pipelines.

**Важно:** архитектурные seams для Adult mode и Motion Transfer не запрещено заложить сейчас. Но их полная реализация не должна блокировать стандартный MVP.

## 3. Новый способ организации разработки

Использовать короткие вертикальные инкременты, а не большие изолированные подмодули. Каждый инкремент должен добавлять пользовательскую ценность и быть демонстрируемым.

### Delivery slices

| Slice | Пользовательский результат | Gate |
|---|---|---|
| A. Scenario loop | Тема → 3 сценария → выбор → редактура → сохранённая версия | Сценарий восстанавливается после перезапуска |
| B. Storyboard loop | Выбранный сценарий → сцены и narration mapping | Storyboard проходит schema/consistency validation |
| C. First render | Storyboard → реальный MP4 с базовой графикой | Файл воспроизводится и проходит ffprobe |
| D. Voice/subtitles | MP4 + TTS + синхронные субтитры | Проверены аудио/субтитры и длительность |
| E. Reliable MVP | Полный workflow, retry/recovery, понятные ошибки | Повторяемый end-to-end acceptance |

Не ждать, пока каждый модуль будет «идеальным». После каждого slice должен существовать работающий, проверяемый путь.

## 4. Параллелизация без конфликтов

Разделить работы на три полосы:

### Critical path — один владелец интеграции
1. Scenario loop.
2. Storyboard loop.
3. First render.
4. Voice/subtitles.
5. End-to-end acceptance.

На critical path не вести несколько конкурирующих реализаций одного контракта. Один основной PR/ветка интеграции на вертикальный slice.

### Parallel enablers
- CI diagnostics и стабильные тестовые окружения.
- Persistence abstractions, fixtures и тесты совместимости.
- Renderer capability probe и проверка наличия Remotion/FFmpeg/TTS dependencies.
- Документация контрактов, sample projects и acceptance fixtures.

Эти задачи должны иметь чёткие интерфейсы и не блокировать работу над текущим slice.

### Parked / post-MVP
- Полный Motion Transfer.
- Большая библиотека стилей и провайдеров.
- Полноценный Adult Studio workflow.
- Batch export и сложные монтажные функции.

Оставить существующий PR #62 как отдельный Draft/parking track; не тратить критический путь MVP на его интеграцию, пока не готова базовая цепочка видео.

## 5. Приоритеты и правила управления backlog

Приоритизировать каждую задачу по формуле:

**Priority = пользовательская ценность × риск/неопределённость ÷ effort.**

Перед началом задачи ответить:
- Какой пользовательский результат она добавляет?
- Какой acceptance test докажет результат?
- Это блокирует critical path?
- Можно ли отложить без ущерба для MVP?
- Есть ли уже аналогичная реализация или контракт?

Правило 80/20: если возможность не нужна для первого end-to-end видео, она не входит в P0, если только не закрывает критический технический риск.

## 6. CI и качество: быстрый, но надёжный контур

Текущая проблема CI имеет высокий приоритет, поскольку без обратной связи разработка замедляется и создаёт ложную уверенность.

- Восстановить job-level logs и определить, почему jobs завершаются до steps.
- Сначала запускать быстрые unit/contract tests для изменённых областей.
- Затем cross-platform integration tests.
- Windows render smoke запускать на реальном Windows runner с явной диагностикой зависимостей.
- Добавить минимальный deterministic render fixture, чтобы проверять MP4 pipeline без внешнего AI generation.
- Не требовать тяжёлой генерации ассетов в каждом CI run.
- Nightly/ручной extended test — для реальных Ollama/provider и полного render path.
- Статусы: authored / passed / failed / blocked / not run. Никогда не подменять not run на passed.

## 7. Технические решения для сокращения срока

- На первом MVP выбрать один renderer pipeline и не строить abstraction для нескольких движков заранее.
- Начать с процедурного motion-graphics шаблона и простых ассетов, чтобы гарантировать реальный рендер без ожидания внешних генераторов.
- Сценарии и storyboard хранить как versioned structured project data.
- Генерацию AI отделить от deterministic rendering: один и тот же storyboard должен рендериться повторно без повторного обращения к LLM.
- TTS и subtitle generation сделать независимыми стадиями с явными артефактами.
- Каждый job должен иметь idempotency key, status, attempt count, input/output manifest и диагностические логи.
- Использовать реальные capability checks при запуске, а не обнаруживать отсутствие зависимости в середине рендера.
- Не делать UI сложнее, чем нужно для прохождения MVP; расширять после доказательства workflow.

## 8. План ближайших delivery cycles

### Cycle 0 — разблокировать разработку
- Исправить CI jobs, добиться доступных логов и зелёного минимального test path.
- Зафиксировать один MVP acceptance fixture.
- Аудировать PR #63 consumers и текущие сценарные контракты.
- Решить, какие части текущего render worker/queue можно использовать без переписывания.

### Cycle 1 — Scenario loop
- Завершить persistence/versioning и revision.
- Добавить сериализацию/десериализацию и recovery.
- Подтвердить реальную генерацию трёх сценариев через Ollama.
- Сделать acceptance test полного scenario loop.

### Cycle 2 — Storyboard loop
- Ввести минимальную SceneSpec модель, narration mapping и duration validation.
- Генерировать storyboard из выбранного сценария.
- Проверять continuity, длительность и наличие всех narration segments.

### Cycle 3 — First real video
- Подключить deterministic Remotion template.
- Получить настоящий MP4 на простом проекте.
- Проверить видео stream, разрешение, длительность и воспроизводимость.

### Cycle 4 — Voice/subtitles/recovery
- Подключить TTS, тайминг и субтитры.
- Встроить job persistence/retry/recovery.
- Пройти полный workflow на Windows.

После Cycle 4 объявлять MVP только при прохождении acceptance criteria, а не по проценту написанного кода.

## 9. Definition of Done для любой задачи

Задача закрывается только если:
1. Изменение решает названную пользовательскую проблему.
2. Контракт и негативные случаи описаны.
3. Автотесты запущены и результат доступен.
4. Интеграционный путь проверен, если затронуты несколько модулей.
5. Документация отражает реальное состояние.
6. Не заявлена готовность несуществующих или непроверенных функций.
7. PR небольшой и сфокусированный, либо вертикальный slice целиком; не смешивать несвязанные улучшения.

## 10. Пересмотр текущих PR

- **PR #63** — сохранить как основу Slice A; проверить потребителей, добавить persistence/versioning и довести scenario loop до acceptance. Не переходить к storyboard до этого gate.
- **PR #62** — оставить Draft как post-MVP/parallel contract track; не включать его в критический путь.
- **PR #64** — использовать как процессный документ, но актуализировать его по этому MVP-first плану после принятия подхода.

## 11. Метрики управления

Еженедельно/после каждого slice отслеживать:
- число завершённых пользовательских acceptance criteria;
- время от начала slice до демонстрируемого результата;
- долю CI runs с доступными логами;
- частоту регрессий;
- процент задач, которые прошли тесты с первого раза;
- end-to-end success rate;
- время от темы до готового MP4.

Главная метрика — **доля успешных end-to-end video jobs**, а не число файлов, классов, коммитов или PR.

---

## EN

### Product objective

Ship the first reliable end-to-end user journey before completing the full feature set:

**Topic → analysis → three scenario options → selection/revision → storyboard → visual render → voice → subtitles → validated MP4.**

A manifest, mock, TSX source or completed queue record is not a video deliverable.

### MVP scope

P0 includes scenario generation and persistence, selection/revision, minimal storyboard, one visual template, one output preset (initially 16:9 1080p 30 FPS), one renderer, one TTS path, subtitles, MP4 validation, recovery and a minimal usable UI/workflow.

P1 includes multiple styles and formats, batch export, advanced asset generation, Adult Video Studio, full Motion Transfer, advanced editing and provider expansion. P2 includes collaboration, cloud/distributed rendering and advanced quality automation.

Architecture seams may be added early, but P1 features must not block P0.

### Delivery model

Use short vertical slices:
A. Scenario loop.
B. Storyboard loop.
C. First real render.
D. Voice and subtitles.
E. Reliable end-to-end MVP.

Each slice must produce a demonstrable user outcome and pass its acceptance gate. Parallelize CI, persistence enablers, dependency probes and fixtures; keep one integration owner on the critical path. Park full Motion Transfer and advanced modes until the baseline video path works.

### Quality and prioritization

Fix CI observability first. Use fast targeted tests, cross-platform contract tests, Windows render smoke and a deterministic render fixture. Keep external AI generation out of every CI run. Track authored/passed/failed/blocked/not-run distinctly.

Prioritize by user value, risk reduction and effort. Do not implement a feature in P0 unless it is required for the first successful end-to-end video or removes a critical technical uncertainty.

### MVP Definition of Done

A user can submit a topic, receive three distinct scripts, select and revise one, generate a validated storyboard, render a real MP4 with voice and synchronized subtitles, and recover a failed/interrupted job. The workflow is repeatable on Windows. Only passing acceptance evidence counts as MVP completion.

### Immediate delivery cycles

0. Restore CI diagnostics and establish a deterministic acceptance fixture.
1. Complete and verify the scenario loop, persistence and Ollama generation.
2. Implement the minimal storyboard loop.
3. Render the first real MP4 using one deterministic template.
4. Add TTS, subtitles, recovery and Windows end-to-end acceptance.

The primary product metric is successful end-to-end video jobs, not code volume or PR count.
