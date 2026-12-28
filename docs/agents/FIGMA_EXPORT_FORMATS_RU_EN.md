# Figma Agent — формат результата / Output formats

## RU

После утверждения дизайна Figma Agent открывает модальное окно **«Формат результата»**. Пользователь выбирает один вариант:

- **Проект Figma** — редактируемый файл/фреймы с именованными слоями, группами, текстом, изображениями, масками и всеми применёнными эффектами.
- **JPEG** — готовое растровое изображение; слои объединены, прозрачность не сохраняется.
- **PNG** — готовое растровое изображение с поддержкой прозрачности; слои объединены. В окне выбора формата можно отдельно включить прозрачный фон.
- **PSD — многослойный** — документ Photoshop с раздельными именованными слоями и группами, масками, прозрачностью и всеми применёнными эффектами. Эффекты переносятся нативно, где возможно; в остальных случаях — отдельными визуально точными слоями-оверлеями с отчётом, без сведения всего документа.

Для Figma и PSD требования к редактируемости являются частью контракта экспорта, а не просто подписью в интерфейсе. Экспортёр обязан сообщать о неподдерживаемых или преобразованных эффектах. Нельзя молча выдавать сведённый PNG/JPEG за проект Figma или PSD. Если полное сохранение конкретного эффекта невозможно, результат должен содержать предупреждение и отчёт о потерях либо экспорт должен быть остановлен в строгом режиме.

Текущая реализация: модель выбора формата и модальное окно Qt. JPEG/PNG подключены через отдельный Qt raster exporter. Прозрачный PNG формируется без фонового SVG-прямоугольника и с альфа-каналом; по умолчанию сохраняется обычный сплошной фон. Нативный Figma-файл требует Figma API/авторизованного плагина; корректный PSD со слоями и эффектами требует отдельного PSD-экспортёра с проверкой возможностей и round-trip QA.

## EN

After design approval, the Figma Agent opens the **“Output format”** modal. The user chooses one option:

- **Figma project** — editable file/frames with named layers, groups, text, images, masks and all applied effects.
- **JPEG** — flattened raster image; transparency is not preserved.
- **PNG** — flattened raster image with transparency support; the format dialog includes an explicit transparent-background option.
- **Layered PSD** — Photoshop document with separate named layers and groups, masks, transparency and all applied effects. Effects should remain native where possible; otherwise, preserve their appearance in separate, visually faithful overlay layers with a report, without flattening the whole document.

Editability requirements for Figma and PSD are export-contract requirements, not merely UI copy. An exporter must report unsupported or converted effects. It must never silently pass a flattened PNG/JPEG off as a Figma or PSD project. If an effect cannot be transferred natively, preserve its visual result in a separate layer/overlay and disclose that in the report. If even visually faithful transfer is impossible, stop and report the issue; never silently drop an effect.

Current implementation: format-selection model and Qt modal, plus dedicated Qt raster exporters for JPEG and PNG. Transparent PNG omits the SVG background rectangle and renders onto an alpha-zero canvas; the default remains opaque. A native Figma file requires the Figma API or an authorized plugin; a correct layered PSD requires a dedicated PSD exporter with capability checks and round-trip QA.

## Реализация JPEG/PNG / JPEG and PNG implementation

### RU
- JPEG и PNG рендерятся из SVG через Qt в отдельные растровые файлы.
- JPEG записывается с непрозрачным фоном и настраиваемым качеством (по умолчанию 95).
- PNG поддерживает прозрачный холст: в модальном окне доступен отдельный флажок; стандартный фон остаётся непрозрачным.
- Маршрутизатор `export_selected_product_card()` подключает оба растровых формата к выбору пользователя.
- Для Figma/PSD маршрутизатор пока возвращает явную ошибку NotImplementedError. Он не создаёт ложный сведённый файл вместо редактируемого проекта.
- Добавлены тесты сигнатур, расширений, альфа-канала и запрета растровой подмены Figma/PSD. Тесты написаны, запуск не подтверждён.

### EN
- JPEG and PNG are rendered from SVG through Qt into separate raster files.
- JPEG is written with an opaque background and configurable quality (95 by default).
- PNG supports a transparent canvas through an explicit checkbox in the format modal; the default remains opaque.
- The `export_selected_product_card()` router connects both raster formats to the user's selection.
- Figma/PSD currently raise an explicit NotImplementedError. The router never creates a misleading flattened substitute for an editable project.
- Added tests for file signatures, extensions, alpha-channel behavior and prevention of raster fallback for Figma/PSD. Tests are authored; execution is not confirmed.


## Интеграция в интерфейс / Desktop workflow integration

### RU
В боковой панели рабочего пространства добавлен раздел **«Дизайн карточек»**. Сценарий:
1. Пользователь выбирает фотографию товара (JPG/PNG/WEBP, до 20 МБ).
2. Указывает установленную локальную vision-модель Ollama.
3. Олег анализирует фото и строит первый вариант карточки без выдуманных характеристик и преимуществ.
4. Показывает SVG-предпросмотр; пользователь подтверждает продолжение или отменяет операцию.
5. Открывает модальное окно выбора формата.
6. Для JPEG/PNG предлагает путь сохранения и экспортирует файл. Для PNG можно включить прозрачный фон.
7. Для Figma/PSD честно сообщает, что нативные экспортёры ещё не подключены; файл не создаётся и растровая подмена не выполняется.

Анализ выполняется через локальный endpoint Ollama. UI не отправляет фотографию во внешний сервис. Если модель не поддерживает vision или недоступна, операция завершается сообщением об ошибке. Для этого потока добавлен отдельный GitHub Actions workflow, который запускает набор Figma-тестов на Python 3.12 с Qt offscreen.

### EN
A **“Product card design”** entry is now available in the workspace sidebar. Workflow:
1. The user selects a product photo (JPG/PNG/WEBP, up to 20 MB).
2. The user specifies an installed local Ollama vision model.
3. Oleg analyzes the photo and creates an initial card without inventing product claims or benefits.
4. An SVG preview is shown; the user explicitly continues or cancels.
5. The output-format modal opens.
6. For JPEG/PNG, the user chooses a save path and the file is exported. PNG supports a transparent background.
7. For Figma/PSD, the UI clearly reports that native exporters are not connected; no file is created and no flattened raster substitute is produced.

Analysis uses the local Ollama endpoint. The UI does not send the photo to an external service. If the selected model is unavailable or lacks vision support, the workflow stops with an error message. A dedicated GitHub Actions workflow runs the Figma test suite on Python 3.12 with Qt offscreen.
