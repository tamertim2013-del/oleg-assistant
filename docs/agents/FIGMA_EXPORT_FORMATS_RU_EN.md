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
