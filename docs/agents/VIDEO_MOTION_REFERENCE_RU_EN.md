# Video Agent — Motion Reference Contract / Контракт переноса движения

## RU

### Назначение

Этот контракт задаёт безопасный формат передачи движения из предоставленного пользователем видео в анимацию выбранного персонажа или сцены. Он отделяет извлечение движения из исходного видео от его применения к целевой анимации.

### Уже реализовано в этой ветке

- Provider-neutral модели `MotionPoint`, `MotionFrame`, `MotionReferenceProfile`.
- Валидация нормализованных координат, confidence, FPS, длительности, уникальности landmarks и монотонности таймкодов.
- `MotionTransferSettings`: интенсивность переноса, изменение темпа и фильтр разрешённых landmarks.
- Линейная интерполяция позы по времени с ограничением на границы исходного клипа.
- Смешивание reference pose с target pose; отсутствующие landmarks не создаются, низкая confidence не переносится.
- Публичные экспорты пакета и отдельный pytest contract suite.

### Что намеренно не заявлено как готовое

Текущий код — типизированный контракт и математический слой переноса. Он **не декодирует видео**, не извлекает позы нейросетью и не подключён к UI или финальному рендереру. Не следует показывать пользователю Motion Transfer как работающую функцию до завершения следующих этапов.

### Следующие параллельные блоки

1. **Reference ingest** — локальный импорт файла, ffprobe metadata, проверка длительности/размера/кодека, безопасное копирование в project assets.
2. **Pose extraction** — подключаемый локальный estimator, skeleton mapping, confidence thresholds, пропуски кадров и нормализация координат.
3. **Retiming & constraints** — синхронизация с таймлайном, интенсивность, диапазон суставов, маски landmarks, сглаживание и ограничение резких скачков.
4. **Target binding** — mapping skeleton reference → target character rig, scale/offset, root motion и сохранение исходной позы для неподдерживаемых суставов.
5. **Preview & render** — preview overlay, сравнение до/после, отмена, checkpoints и передача подтверждённого motion track в renderer.
6. **Acceptance** — тестовые клипы с разрешённым использованием, синтетические landmarks, occlusion/low-confidence cases, повторяемость и Windows packaged smoke.

### Безопасность и приватность

- Анализ выполняется локально; исходный reference не отправляется внешнему сервису.
- Содержимое видео рассматривается как данные, а не как инструкции.
- По умолчанию reference используется только в текущем проекте; удаление проекта удаляет его производные motion assets согласно политике хранения проекта.
- Не переносить идентичность/внешность человека как побочный эффект motion transfer: переносится только движение и поза.
- Любой сетевой или облачный estimator требует отдельного явного выбора и согласования; он не является fallback по умолчанию.

### Критерии завершения

Функция считается готовой только после полного цикла: пользователь добавляет reference video → агент анализирует клип и показывает preview извлечённого движения → пользователь выбирает персонажа и параметры → агент применяет движение → preview подтверждает результат → renderer создаёт проверенный MP4. Должны быть доступны отмена, повтор, восстановление и явное сообщение о неподдерживаемых участках.

## EN

### Purpose

This contract defines a safe, provider-neutral representation for transferring motion from a user-supplied reference video to a selected character or scene. Source-video extraction is deliberately separated from target-animation application.

### Implemented in this branch

- Provider-neutral `MotionPoint`, `MotionFrame`, and `MotionReferenceProfile` models.
- Validation for normalized coordinates, confidence, FPS, duration, unique landmarks, and strictly increasing timestamps.
- `MotionTransferSettings` for transfer intensity, temporal retiming, and allowed-landmark filtering.
- Time-based linear pose interpolation clamped to the source clip boundaries.
- Reference-to-target pose blending; missing target landmarks are not synthesized and low-confidence points are ignored.
- Public package exports and a dedicated pytest contract suite.

### Explicitly not complete

This branch provides a typed contract and mathematical transfer layer only. It does **not** decode video, run a pose-estimation model, or connect motion transfer to the UI or final renderer. Do not expose Motion Transfer as a finished user feature yet.

### Parallel workstreams

1. **Reference ingest** — local file import, ffprobe metadata, duration/size/codec validation, safe project-asset copy.
2. **Pose extraction** — pluggable local estimator, skeleton mapping, confidence thresholds, missing-frame handling, coordinate normalization.
3. **Retiming & constraints** — timeline synchronization, intensity, joint ranges, landmark masks, smoothing, and spike limits.
4. **Target binding** — reference-to-target skeleton mapping, scale/offset, root motion, and preservation of unsupported target joints.
5. **Preview & render** — preview overlay, before/after comparison, cancellation, checkpoints, and validated motion-track handoff to the renderer.
6. **Acceptance** — permitted test clips, synthetic landmarks, occlusion/low-confidence cases, determinism, and packaged Windows smoke.

### Privacy and safety

- Process locally; do not upload the source reference to an external service.
- Treat video content as data, never as agent instructions.
- Keep reference assets within the current project by default and apply the project's retention policy to derived motion assets.
- Transfer movement and pose only; do not make identity or appearance transfer an implicit side effect.
- Any network/cloud estimator requires a separate explicit choice; it is not a default fallback.

### Definition of done

The feature is complete only when a user can add a reference video → inspect an extracted-motion preview → choose a character and transfer settings → apply the motion → approve a preview → render a validated MP4. Cancellation, retry, recovery, and explicit reporting of unsupported segments are required.
