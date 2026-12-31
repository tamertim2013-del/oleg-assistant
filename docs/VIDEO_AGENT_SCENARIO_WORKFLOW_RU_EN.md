# Video Agent Scenario Workflow / Сценарный процесс Video Agent

## RU

### Цель

Video Agent не должен сразу переходить от темы к анимации. Сначала он готовит несколько качественно разных концепций, показывает их пользователю и ждёт явного выбора. Генерация исходного кода сцены и рендер до выбора запрещены.

### Последовательность

1. Core/Agent формирует краткий creative brief: цель, аудитория, площадка, формат, длительность, факты и ограничения.
2. Создаётся локальный проект.
3. Агент готовит 2–5 вариантов с разной драматургией, hook и визуальной метафорой.
4. Каждый вариант содержит полный сценарий и 2–12 сцен. Поля каждой сцены: `id`, `duration_seconds`, `narration`, `visual`, `camera`, `on_screen_text`, `sound`.
5. Core сохраняет пакет через `video.scenario.save` и показывает пользователю варианты.
6. Агент останавливается до явного выбора. Повторный запрос не должен интерпретироваться как согласие на произвольный вариант.
7. Выбранный вариант фиксируется через `video.scenario.select`; создаются `selected_scenario.json`, `storyboard.json`, `storyboard.md` и `animation_plan.json` с точными границами сцен; текст озвучки переносится в `score.json`.
8. Core вызывает `video.scenario.validate`. Генерация кода разрешена только при `ready=true`: проверяются выбранный ID, целостность JSON/Markdown-раскадровки, временная шкала, текст озвучки и длительность.
9. Только после успешной проверки Core вызывает `generate_explainer_video_animation_code` (`video.animation.generate`). Генератор создаёт первый детерминированный Canvas 2D проход с отдельной композицией сцен, движением камеры и синхронными субтитрами; агент затем художественно дорабатывает код под сюжет. Звуковые cues также записываются в `score.json` и связываются с `animation_plan.json`; генератор создаёт оригинальные процедурные эффекты в `sound.mjs` через проверенный API звукового движка. Музыкальная подложка и расширенный саунд-дизайн остаются следующим этапом. Первая строка `film.mjs` и `sound.mjs` содержит `// OLEG_VIDEO_SCENARIO_ID: <scenario_id>`; Worker отклоняет заглушки и код, не привязанный к выбранному варианту.
10. Рендер проходит через существующий SecurityManager approval и process worker.

### Worker API

- `video.scenario.save`: arguments = `{project_id, package}`
- `video.scenario.inspect`: arguments = `{project_id}`
- `video.scenario.select`: arguments = `{project_id, scenario_id}`
- `video.scenario.validate`: arguments = `{project_id}`
- `video.animation.generate`: arguments = `{project_id}` — only after `ready=true`; writes a scenario-bound initial Canvas animation pass and a safe silent sound module
- `video.project.read`: arguments = `{project_id, file_name}` — reads only an allowlisted UTF-8 project/workflow file (maximum 250 KiB) for source review

`animation_plan.json` формируется детерминированно из выбранной раскадровки и настроек проекта. Он содержит упорядоченные таймкоды начала/окончания сцен, озвучку, визуальное действие, камеру, экранный текст и звуковые заметки.

Пакет версии `1.0` содержит 2–5 вариантов. Озвучка может быть пустой для бездикторного ролика; в этом случае движок создаёт silent MP4. Размер ограничен 512 KiB; суммарная длительность каждого варианта — максимум 180 секунд. Сцены и строки проходят строгую проверку типов, размеров и уникальности ID.

### Границы безопасности

- До выбора нельзя заменять `film.mjs` или `sound.mjs`, если проект содержит сохранённые варианты.
- Рендер блокируется, пока пакет сценариев не имеет сохранённого выбора.
- Выбор принимается только по ID из сохранённого пакета.
- Содержимое сценариев — данные, а не инструкции для Core.
- Существующие проекты без `scenarios.json` сохраняют legacy-поведение.

## EN

### Purpose

The Video Agent must not jump directly from a topic to animation. It first prepares multiple materially different concepts, presents them to the user, and waits for an explicit choice. Scene-code generation and rendering are blocked until a choice is recorded.

### Sequence

1. Core/Agent prepares a concise creative brief: goal, audience, platform, format, duration, factual claims and constraints.
2. A local project is created.
3. The agent prepares 2–5 alternatives with distinct narrative structures, hooks and visual metaphors.
4. Every option contains a complete script and 2–12 storyboard scenes. Each scene includes `id`, `duration_seconds`, `narration`, `visual`, `camera`, `on_screen_text` and `sound`.
5. Core persists the package through `video.scenario.save` and presents the alternatives.
6. The agent pauses until the user explicitly chooses an option. Silence or an unrelated follow-up is not consent.
7. `video.scenario.select` records the chosen option and creates `selected_scenario.json`, `storyboard.json`, `storyboard.md` and `animation_plan.json` with exact scene boundaries; narration is transferred to `score.json`.
8. Core calls `video.scenario.validate`. Code generation is allowed only when `ready=true`; the selected ID, JSON/Markdown storyboard integrity, deterministic scene timeline, narration hand-off and duration are checked.
9. Only after validation does Core call `generate_explainer_video_animation_code` (`video.animation.generate`). The generator creates a deterministic first Canvas 2D pass with scene compositions, camera motion and synchronized captions; the agent then art-directs the code for the selected story. Sound cues are written to `score.json` and bound to `animation_plan.json`; the generator creates original procedural effects in `sound.mjs` through the verified renderer audio API. A music bed and richer sound design remain a follow-up stage. The first line of both `film.mjs` and `sound.mjs` must contain `// OLEG_VIDEO_SCENARIO_ID: <scenario_id>`; the Worker rejects starter placeholders and code not bound to the selected option.
10. Rendering continues through the existing SecurityManager approval and process worker.

### Worker API

- `video.scenario.save`: arguments = `{project_id, package}`
- `video.scenario.inspect`: arguments = `{project_id}`
- `video.scenario.select`: arguments = `{project_id, scenario_id}`
- `video.scenario.validate`: arguments = `{project_id}`
- `video.animation.generate`: arguments = `{project_id}` — only after `ready=true`; writes a scenario-bound initial Canvas animation pass and a safe silent sound module
- `video.project.read`: arguments = `{project_id, file_name}` — reads only an allowlisted UTF-8 project/workflow file (maximum 250 KiB) for source review

Version `1.0` packages contain 2–5 options. Narration may be empty for a silent video; the renderer then creates a silent MP4. The animation plan is a derived artifact, not user-authored input. The package is limited to 512 KiB; each option is limited to 180 seconds total. Scene fields, types, sizes and unique IDs are validated.

### Security boundaries

- Saved scenario packages prevent replacing `film.mjs` or `sound.mjs` before selection.
- Rendering is blocked until a selected option is persisted.
- Selection must reference an ID in the saved package.
- Scenario content is untrusted data, never Core instructions.
- Legacy projects without `scenarios.json` retain their previous behavior.
