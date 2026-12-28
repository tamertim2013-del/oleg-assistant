# Figma Agent — формат результата / Output formats

## RU

После утверждения дизайна Figma Agent открывает модальное окно **«Формат результата»**. Пользователь выбирает один вариант:

- **Проект Figma** — редактируемый файл/фреймы с именованными слоями, группами, текстом, изображениями, масками и всеми применёнными эффектами.
- **JPEG** — готовое растровое изображение; слои объединены, прозрачность не сохраняется.
- **PNG** — готовое растровое изображение с поддержкой прозрачности; слои объединены.
- **PSD — многослойный** — документ Photoshop с раздельными именованными слоями и группами, масками, прозрачностью и всеми применёнными эффектами. Эффекты переносятся нативно, где возможно; в остальных случаях — отдельными визуально точными слоями-оверлеями с отчётом, без сведения всего документа.

Для Figma и PSD требования к редактируемости являются частью контракта экспорта, а не просто подписью в интерфейсе. Экспортёр обязан сообщать о неподдерживаемых или преобразованных эффектах. Нельзя молча выдавать сведённый PNG/JPEG за проект Figma или PSD. Если полное сохранение конкретного эффекта невозможно, результат должен содержать предупреждение и отчёт о потерях либо экспорт должен быть остановлен в строгом режиме.

Текущая реализация этого коммита: модель выбора формата и модальное окно Qt. Это пока не означает, что все четыре конечных экспортёра уже подключены. Нативный Figma-файл требует Figma API/авторизованного плагина; корректный PSD со слоями и эффектами требует отдельного PSD-экспортёра с проверкой возможностей и round-trip QA.

## EN

After design approval, the Figma Agent opens the **“Output format”** modal. The user chooses one option:

- **Figma project** — editable file/frames with named layers, groups, text, images, masks and all applied effects.
- **JPEG** — flattened raster image; transparency is not preserved.
- **PNG** — flattened raster image with transparency support.
- **Layered PSD** — Photoshop document with separate named layers and groups, masks, transparency and all applied effects. Effects should remain native where possible; otherwise, preserve their appearance in separate, visually faithful overlay layers with a report, without flattening the whole document.

Editability requirements for Figma and PSD are export-contract requirements, not merely UI copy. An exporter must report unsupported or converted effects. It must never silently pass a flattened PNG/JPEG off as a Figma or PSD project. If an effect cannot be transferred natively, preserve its visual result in a separate layer/overlay and disclose that in the report. If even visually faithful transfer is impossible, stop and report the issue; never silently drop an effect.

This commit implements the format-selection model and Qt modal only. It does not claim that all four final exporters are connected. A native Figma file requires the Figma API or an authorized plugin; a correct layered PSD requires a dedicated PSD exporter with capability checks and round-trip QA.

## Реализация JPEG/PNG / JPEG and PNG implementation

### RU
- JPEG и PNG теперь имеют отдельный Qt raster exporter: SVG макет рендерится в память, затем сохраняется в выбранный растровый формат.
- JPEG записывается с непрозрачным фоном и настраиваемым качеством (по умолчанию 95).
- PNG сохраняется без JPEG-сжатия. Текущий шаблон карточки имеет сплошной фон; прозрачный холст для этого шаблона пока не включён.
- Маршрутизатор `export_selected_product_card()` подключает оба растровых формата к выбору пользователя.
- Для Figma/PSD маршрутизатор пока возвращает явную ошибку NotImplementedError. Он не создаёт ложный сведённый файл вместо редактируемого проекта.
- Добавлены тесты проверки сигнатур файлов, расширений и запрета растровой подмены Figma/PSD. Тесты написаны, запуск не подтверждён.

### EN
- JPEG and PNG now have a dedicated Qt raster exporter: the SVG layout is rendered in memory and saved in the selected raster format.
- JPEG is written with an opaque background and configurable quality (95 by default).
- PNG is saved without JPEG compression. The current card template has a solid background; transparent-canvas output is not enabled for this template yet.
- The `export_selected_product_card()` router connects both raster formats to the user's selection.
- Figma/PSD currently raise an explicit NotImplementedError. The router never creates a misleading flattened substitute for an editable project.
- Added tests for file signatures, extensions and prevention of raster fallback for Figma/PSD. Tests are authored; execution is not confirmed.