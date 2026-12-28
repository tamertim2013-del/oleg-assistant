# Figma + Video Agents — приоритетный план / Priority Plan

**Дата:** 2026-12-28  
**Приоритет:** два обязательных пользовательских результата, а не просто интеграции.

## 1. Зафиксированные минимальные сценарии / Minimum user journeys

| Agent | User input | Oleg must deliver |
|---|---|---|
| Video Agent | Только тема ролика | Анализ темы, минимум 3 разных сценария с полной раскадровкой на выбор; после выбора — исполняемый код анимации, озвучка, синхронные субтитры, MP4 и исходный проект |
| Figma Agent | Фотография товара | Анализ товара и фото, самостоятельно спроектированная карточка в стиле marketplace infographic, PNG/JPG и редактируемый Figma frame/layers при доступном подключении |

**RU:** Пользователь не обязан быть сценаристом, режиссёром или дизайнером. Олег берёт на себя весь производственный цикл. Вопросы задаются только при нехватке действительно необходимых данных.  
**EN:** The user is not expected to act as a screenwriter, director or designer. Oleg owns the full production workflow and asks questions only when essential information is missing.

## 2. Приоритет реализации / Implementation priority

### Stream A — Video Agent
1. Typed data models: TopicAnalysis, ScenarioOption, StoryboardFrame, Timeline, AnimationCodeProject.
2. Scenario generation: at least three differentiated concepts, full scripts and frame-level storyboards.
3. User choice/revision UI and durable project state.
4. Storyboard-to-code compiler (Remotion/React first for timeline-based motion graphics; Python/MoviePy for procedural compositions).
5. Local deterministic render pipeline using FFmpeg; test video without paid external provider.
6. TTS adapter, voice-over generation, SRT/VTT captions and timing alignment.
7. Media quality gate, MP4 export, source package and restart recovery.
8. Optional visual-generation provider adapters for scenes that need photorealistic or complex footage.

### Stream B — Figma/Product Card Agent
1. Product photo intake, validation and local asset storage.
2. Product visual analysis with evidence/uncertainty; no invented attributes.
3. Autonomous card concept and composition engine.
4. Local layered renderer and PNG/JPG export — this is the first deliverable and does not wait for Figma OAuth.
5. Figma adapter to create an editable file/frame/layers and export a screenshot.
6. Quality gate for dimensions, safe areas, legibility, contrast, clipping and unsupported claims.
7. Marketplace-specific dimensions/templates based on verified current platform requirements.

### Shared foundation
- Use the existing Core Execution Gateway, ToolRegistry, Security Manager, Task Engine, Dispatcher and recovery. No duplicate execution system.
- Persist project state, steps, artifacts, provenance and revisions.
- Use fake providers for deterministic tests before live integrations.
- Paid generation/TTS and external sharing require explicit approval.
- Keep API credentials in protected local storage; never commit them.
- Clearly separate specified, implemented, unit-tested, provider-integrated and Windows-accepted statuses.

## 3. Milestones and acceptance

| Milestone | Definition of done |
|---|---|
| V1 — storyboard | Topic-only request produces 3 complete scenarios with frame-by-frame storyboard; user can select/revise |
| V2 — code render | Selected scenario produces executable animation source and a locally rendered MP4 |
| V3 — voice/captions | Voice-over and synchronized SRT/VTT are included and checked |
| F1 — product card | One photo produces a polished PNG/JPG card without a user-written prompt |
| F2 — editable Figma | Connected Figma receives a layered editable frame and export screenshot |
| Windows acceptance | Both end-to-end flows work in packaged Windows build and recover after restart |

## 4. Dependencies and execution order

1. Reuse shared task/agent contracts and durable task recovery.
2. Implement Figma local renderer and Video local render path early; both can progress without external provider credentials.
3. Add provider adapters only behind explicit capability discovery.
4. Connect Figma and real TTS/visual providers after deterministic local paths work.
5. Build the Windows UI around two simple inputs: topic and product photo.
6. Test from input to deliverable, including interrupted tasks and recovery.

## 5. Scope controls

- Do not require Figma to be connected just to export a product card.
- Do not require a paid video-generation provider for the first code-driven animated video.
- Do not run paid generation/TTS until user approval.
- Do not invent product facts or video facts.
- Do not claim a finished video when only prompts/storyboards exist.
- Do not claim an editable Figma file when only a flattened PNG exists.
- Do not merge or rebase the Draft PR stack without explicit user approval.

## 6. Status / Статус

Requirements are now specified in detail in the Video Agent and Figma Agent documents. No production code, provider integration, executed tests or Windows acceptance is claimed by this requirements update.


## Implementation progress — 2026-12-28

The first source foundation is now present on the Draft branch:
- Video: typed project/storyboard contracts, three-option validation contract, SRT and narration-script output, generated Remotion source/scaffold.
- Product cards: editable SVG composition and a QtSvg PNG export path.

This is an initial implementation slice, not the end-to-end user journeys. No LLM planner, photo vision provider, live Figma adapter, TTS, final MP4 render, or Windows UI wiring is claimed. Regression tests have been added but not executed. Continue with provider adapters and durable project orchestration before declaring either agent usable.


## Multi-format editable product-card export / Экспорт редактируемых карточек в нескольких форматах

**RU — Код добавлен, выполнение не подтверждено:**
- SVG-композиция адаптируется к произвольному холсту через масштабирование и центрирование базовой сетки 1080×1350 без обрезания содержимого.
- Добавлен `export_product_card_variants()`: один утверждённый дизайн экспортируется в 4:5, 1:1, 9:16 и 16:9.
- Исходная фотография копируется рядом с SVG, поэтому относительные ссылки на изображение остаются переносимыми.
- Добавлена валидация slug, размеров, пустого набора и дублирующихся профилей.
- Добавлены тесты на все четыре формата и переносимость исходного фото.

**Граница:** результат — редактируемые SVG-файлы для импорта в Figma, а не автоматически созданный облачный Figma-файл. Figma API/plugin import, многослойная раскладка с перестройкой композиции под каждый формат, реальные изображения с прозрачным фоном и ручная/автоматическая проверка дизайна ещё впереди. Тесты написаны, но не запускались.

**EN — Source added; execution not verified:**
- SVG composition now scales and centers its 1080×1350 base layout on arbitrary canvases without clipping.
- Added `export_product_card_variants()` to export one approved design as 4:5, 1:1, 9:16 and 16:9 variants.
- The source photo is copied beside the SVG files so relative image links remain portable.
- Added validation for profile slugs, dimensions, empty sets and duplicate IDs.
- Added tests for all four formats and portable source-photo references.

**Boundary:** output is editable SVG for Figma import, not an automatically created cloud Figma document. Figma API/plugin import, per-format compositional reflow, transparent-background product imagery and design QA remain outstanding. Tests are authored, not executed.



## Output format selection modal / Модальное окно формата результата

**RU — код добавлен, выполнение не подтверждено:**
- После утверждения карточки Figma Agent может открыть модальное окно выбора: проект Figma, JPEG, PNG или многослойный PSD.
- Для Figma/PSD контракт выбора требует сохранения слоёв, групп, масок, прозрачности и поддерживаемых эффектов.
- Для JPEG/PNG явно обозначен растровый, сведённый результат; PNG сохраняет прозрачность.
- Отмена модального окна возвращает `None`, не запускает экспорт.
- Добавлены тесты контракта выбора формата.

**Важно:** это реализация окна и контракта выбора, а не готовые четыре экспортёра. Нативный Figma-файл и полноценный PSD требуют отдельных адаптеров. Экспортёр обязан проверять эффекты и формировать отчёт о потерях; нельзя выдавать сведённый файл за многослойный проект.

**EN — source added; execution not verified:**
- After card approval, Figma Agent can show a modal for Figma project, JPEG, PNG or layered PSD.
- Figma/PSD selections require layer, group, mask, transparency and supported-effect preservation.
- JPEG/PNG are explicitly described as flattened raster outputs; PNG preserves transparency.
- Cancelling the modal returns `None` and does not start export.
- Added tests for the format-selection contract.

**Important:** this implements the modal and selection contract, not all four exporters. Native Figma and full PSD output need dedicated adapters. Exporters must validate effect fidelity and produce a loss report; a flattened file must never be represented as an editable layered project.
