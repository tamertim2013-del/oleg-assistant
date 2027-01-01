# Editable design document model / Модель редактируемого документа

## RU

В Figma Agent добавляется промежуточная форматонезависимая модель документа. Она хранит:
- документ и размеры холста;
- слои с постоянными ID, именами, типами, порядком, родителем, видимостью, блокировкой, прозрачностью и режимом наложения;
- геометрию и трансформации;
- текстовое содержимое и ссылки на исходные ресурсы;
- маски, эффекты и произвольные JSON-метаданные.

Модель проверяет уникальность ID, целостность ссылок на ресурсы/маски/родителей, циклы группировки, геометрию, прозрачность и сериализуемость. JSON round-trip сохраняет структуру и параметры без преобразования в растр.

**Важное ограничение:** модель данных сама по себе не является экспортёром Figma или PSD. Перед экспортом целевой backend обязан сформировать отчёт возможностей. Неподдерживаемые функции нельзя молча удалять; экспорт должен остановиться либо использовать явно описанный визуально эквивалентный слой с записью о преобразовании. Этот PR не заявляет о создании нативных .fig/.psd файлов.

## EN

Figma Agent gains a format-neutral intermediate document model. It stores:
- document identity and canvas dimensions;
- layers with stable IDs, names, kinds, ordering, parent relationships, visibility, lock state, opacity and blend mode;
- geometry and transforms;
- text content and source-asset references;
- masks, effects and arbitrary JSON metadata.

Validation checks unique IDs, asset/mask/parent references, parent cycles, geometry, opacity and JSON serializability. JSON round-tripping preserves the graph and effect parameters without rasterizing it.

**Important limitation:** this data model is not itself a Figma or PSD exporter. A target backend must produce a capability report before export. Unsupported features must never be silently discarded; export must stop or use an explicitly documented visually equivalent overlay with a conversion record. This PR does not claim to generate native .fig/.psd files.
