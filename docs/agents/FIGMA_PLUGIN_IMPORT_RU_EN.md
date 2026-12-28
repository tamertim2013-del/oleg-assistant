# Figma Plugin document import / Импорт документа через Figma Plugin

## RU

Добавлена первая операция импорта промежуточной модели EditableDocument в открытый документ Figma: import_document_graph.

Поддерживаемые в этом срезе элементы:
- frame и вложенные frame;
- group (создаётся как нативная Figma group);
- text (пока шрифт Inter Regular; размер берётся из metadata.font_size);
- shape: rectangle/ellipse;
- image при передаче base64-данных в metadata.image_bytes_base64;
- opacity, visibility, lock state, позиция, размер и rotation;
- drop shadow с ограниченным набором параметров.

Строгий режим включён по умолчанию. Если обнаружены маски, неподдерживаемые эффекты, blend modes или неизвестные типы слоёв, плагин останавливается до создания узлов и возвращает capability issues. Нестрогий режим позволяет выполнить частичный импорт, но явно возвращает список пропущенных слоёв/возможностей. При ошибке во время создания узлов выполняется best-effort rollback созданных узлов.

Ограничения: это первый импортный срез, а не полное сохранение каждого свойства Figma/PSD. Маски, векторные контуры, сложные эффекты, реальные шрифтовые стили и blend modes пока не импортируются. Нужны тесты на реальном Figma editor и сравнение дерева/рендера.

## EN

Adds the first operation for importing the intermediate EditableDocument graph into the currently open Figma document: import_document_graph.

Supported in this slice:
- frames and nested frames;
- groups as native Figma groups;
- text (Inter Regular for now; font size from metadata.font_size);
- rectangle/ellipse shapes;
- images when base64 bytes are provided in metadata.image_bytes_base64;
- opacity, visibility, lock state, position, dimensions and rotation;
- drop shadow with a limited parameter subset.

Strict mode is on by default. If masks, unsupported effects, blend modes or unknown layer types are found, the plugin stops before creating nodes and returns capability issues. Non-strict mode permits partial import but explicitly reports skipped layers/features. If node creation fails, the importer attempts a best-effort rollback.

Limitations: this is an initial import slice, not full preservation of every Figma/PSD property. Masks, vector paths, complex effects, real font styles and blend modes are not imported yet. Real Figma-editor tests and tree/render comparisons are required.
