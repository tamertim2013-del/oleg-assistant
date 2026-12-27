# План dev25 — архитектурное укрепление / dev25 Architecture Hardening Plan

Дата / Date: 27.12.2026

> **Назначение / Purpose:** dev25 — не новая россыпь функций. Цель — сделать интеграцию DeskDive + Video Agent надёжной, переносимой, наблюдаемой и безопасной. / dev25 is not a feature grab-bag. Its goal is to make DeskDive + Video Agent integration reliable, portable, observable and safe.

## Базовое условие / Entry condition

До реализации dev25 необходимо перенести фактические изменения локальной ветки `dev/4.2.0-dev24-video-desktop-agents` в доступную GitHub-ветку. Сейчас эта ветка не опубликована; подготовительная ветка dev25 создана от опубликованной dev23. Поэтому сначала нужен импорт/merge dev24 с проверкой конфликтов и повторным полным тестированием. Не заменять локальные dev24-файлы старой копией из GitHub. / First import/merge the actual local dev24 changes. The current dev25 preparation branch starts from published dev23; it is not yet a code-complete dev25 branch. Never overwrite local dev24 files with the older GitHub snapshot.

## Цели / Goals

1. Единый runtime manifest для optional engines и всех внешних ресурсов.
2. Предсказуемые lifecycle, health checks, timeout, cancellation и degraded mode.
3. Переносимая Windows-поставка без абсолютных путей к Python/Node/FFmpeg.
4. Безопасный DeskDive control loop с наблюдением до и после действия.
5. Изолированный Video Agent pipeline с воспроизводимым рендером и проверкой артефактов.
6. UI показывает фактические статусы движков, причины недоступности и ход выполнения; не скрывает ошибки.
7. Полный regression + packaged smoke test; русская и английская документация синхронны.

## P0 — восстановить единый исходный baseline / Restore one source baseline

- Опубликовать dev24 локальные исходники и документы; сохранить branch history.
- Сверить diff dev23 → dev24 и зафиксировать все изменения.
- Повторить полный pytest, compileall, node --check, git diff --check.
- Зафиксировать точный commit, зависимости, версии внешних runtime и hashes.
- Убедиться, что нет пользовательских моделей, профилей браузера, токенов, баз данных и временных build artifacts в Git.
- Создать чистую dev25 ветку от проверенного dev24 commit.

**Готово, когда / Done when:** один однозначный commit содержит проверенные dev24 исходники; CI и локальный тестовый отчёт совпадают.

## P1 — Engine Runtime Manifest / Манифест runtime

Ввести версионированный manifest для каждого движка:
- engine_id, engine_version, api_version;
- runtime kind + минимальная версия;
- entrypoint и относительные resource paths;
- capabilities и required assets;
- optional/required flag;
- health status, startup timeout, operation timeout;
- permission profile, supported platforms;
- deterministic diagnostics and remediation message.

Runtime path resolution должен работать в development и PyInstaller one-folder режимах через app root/resource root; запрещены жёсткие абсолютные пути пользователя. Отсутствие optional runtime переводит только соответствующий engine в degraded/disabled; чат, память и базовые функции продолжают работать.

**Готово, когда / Done when:** unit tests проверяют dev path, packaged path, missing assets, invalid manifest, incompatible API version и graceful degradation.

## P2 — DeskDive Desktop Agent hardening

- Проверять наличие binary, версию протокола и capabilities до запуска.
- Lifecycle: start → health → observe → action proposal → local approval where required → act → observe → verify → stop.
- Сохранять user-intervention priority: физический ввод мыши/клавиатуры немедленно приостанавливает автоматизацию.
- Каждое действие имеет timeout, cancellation, target-window identity и postcondition.
- Ограничивать размер semantic tree, глубину, количество узлов и длину текстовых значений.
- Скриншоты не передавать в LLM автоматически; только по явно заданной задаче и с учётом приватности.
- Запрещать координатные клики по устаревшему кадру без повторного observe.
- Опасные/внешние действия требуют подтверждения, которое нельзя обойти через MCP.
- Добавить mock tests, protocol tests и Windows GUI smoke tests.

**Готово, когда / Done when:** наблюдение не меняет состояние; действие адресуется проверенному окну/элементу; ручное вмешательство останавливает цикл; timeout/ошибка не оставляет агент в ложном running.

## P3 — Video Agent runtime & reproducible build

- Создать единый runtime manifest для Node 26, FFmpeg/ffprobe, renderer sources, Canvas resources, Piper/Whisper.
- Не копировать workstation-specific venv как portable runtime. Выбрать и проверить один из путей: собрать зависимости в приложение; использовать переносимый Python runtime; либо объявить voice runtime отдельной локальной зависимостью с валидатором установки. Решение фиксируется после проверки фактического размера и лицензий.
- Запускать пользовательский/generated scene code только через фиксированный Node 26 sandbox entrypoint и ограниченные permissions.
- Ограничить файловый доступ корнем проекта, временной директорией и конкретными read-only assets.
- Запретить сеть и запуск внешних процессов из generated scene code.
- FFmpeg вызывать фиксированным аргументированным процессом без shell; валидировать пути и формат вывода.
- Проверять видео через ffprobe: codec, duration, resolution, audio stream, frame count; проверять SRT timestamps и отсутствие пустых субтитров.
- Создать deterministic fixture project, чтобы smoke test не требовал облачных сервисов.

**Готово, когда / Done when:** чистая Windows VM/учётная запись без dev checkout может собрать/запустить приложение и создать MP4+SRT с проверенными метаданными; отсутствующий voice runtime даёт понятный degraded status.

## P4 — Unified task orchestration & UI

- Сохранить единую очередь и TaskSpec; специализированные агенты не создают собственные конкурирующие диспетчеры.
- У каждого шага: input contract, output contract, permissions, timeout, retry policy, idempotency, postcondition.
- Явно различать queued/running/waiting_approval/paused/interrupted/verifying/completed/failed/cancelled.
- Не повторять неидемпотентные действия после аварии без сверки фактического состояния.
- Добавить UI pause/resume, engine health panel и понятную причину blocked/degraded.
- UI показывает события/наблюдаемые результаты, а не скрытые рассуждения модели.
- После завершения сворачивать ход выполнения; итоговый ответ и артефакты должны оставаться доступными.

**Готово, когда / Done when:** один диспетчер управляет общими задачами и навыками; pause/resume/cancel/recovery проверены на перезапуске приложения.

## P5 — End-to-end acceptance & release

Основной сквозной сценарий:
1. Пользователь поручает создать объясняющее видео по теме.
2. Олег уточняет недостающие параметры (если они реально влияют на результат).
3. Research собирает источники и сохраняет provenance.
4. Video Agent готовит script/storyboard.
5. Piper создаёт озвучку; Whisper выравнивает слова/субтитры.
6. Renderer строит сцены; FFmpeg собирает MP4.
7. QA проверяет MP4, audio, SRT и poster.
8. Олег показывает точные пути и предлагает открыть папку/результат; не открывает самовольно.

Дополнительный Desktop Agent сценарий: observe → user-approved action → verify, с тестом прерывания физическим вводом.

Release gates:
- full pytest; compileall; node syntax; diff check;
- security tests for path traversal, sandbox, permission gates, no-shell process launch;
- PyInstaller clean build;
- запуск из собранной папки без исходников;
- DeskDive status/observe/action/stop smoke test;
- Video Agent MP4+SRT fixture smoke test;
- hash manifest + bilingual release notes + concept comparison;
- архив проходит integrity test.

## Приоритеты / Priority order

| Приоритет | Работа | Почему |
|---|---|---|
| P0 | Импорт и фиксация dev24 | Нельзя строить поверх отсутствующего в GitHub кода |
| P1 | Runtime manifest/path resolver | Устраняет главный packaging blocker |
| P2 | DeskDive hardening | Безопасность физического управления ПК |
| P3 | Video runtime packaging/sandbox | Достоверная работа видеогенерации после сборки |
| P4 | Общий dispatcher/UI | Одна модель исполнения для всех навыков |
| P5 | Сквозные тесты и релиз | Доказывает реальную работоспособность |

## Что не входит в dev25 / Out of scope

- Android client implementation.
- Новые десятки навыков без устойчивого runtime.
- Автоматическое изменение собственной архитектуры или permissions.
- Обход локальных confirmation gates.
- Майнинг, криптодобыча или монетизация вычислений.
- Перенос больших пользовательских моделей/профилей/секретов в Git.


## Дополнение после аудита ядра / Core audit follow-up

До P4 необходимо закрыть dispatcher lifecycle, shutdown/resource ordering, single-active-plan concurrency contract и безопасную запись payload. Конкретные находки F-01—F-06, доказательная база и тесты: [DEV23 Core Audit](DEV23_CORE_AUDIT_RU_EN.md); tracking: [Issue #4](https://github.com/tamertim2013-del/oleg-assistant/issues/4). / Before P4, close dispatcher lifecycle, shutdown/resource ordering, the single-active-plan concurrency contract and payload write safety. Findings F-01—F-06, evidence and tests are in the [DEV23 Core Audit](DEV23_CORE_AUDIT_RU_EN.md); tracking: [Issue #4](https://github.com/tamertim2013-del/oleg-assistant/issues/4).
