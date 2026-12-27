# Oleg Knowledge Graph / Граф знаний Олега

## RU — Назначение

Knowledge Graph — отдельный структурированный слой визуальной памяти. Он не заменяет SQLite memories, Vector Memory или RAG: векторы отвечают за семантический поиск, а граф хранит явные сущности и отношения между ними.

### Первый этап

- Локальная SQLite-модель: `knowledge_nodes` и `knowledge_edges`.
- Автоматическое отображение существующих записей памяти, напоминаний и задач агента как узлов.
- Ручное создание узлов типов: проект, решение, идея, документ, этап, интеграция, навык, заметка.
- Явное создание и удаление направленных связей.
- Интерактивная SVG-карта: поиск, фильтр по типу, выбор узла, просмотр описания и связей.
- Удаление автоматически созданного узла из карты не удаляет исходную запись. Исходные узлы синхронизируются из локальных таблиц.

### Модель данных

- `knowledge_nodes`: тип, заголовок, описание, источник, идентификатор источника, JSON-метаданные и временные метки.
- `knowledge_edges`: исходный узел, целевой узел, тип связи, описание и дата создания.
- Уникальность исходного узла обеспечивается парой `source_type + source_id`; повторная синхронизация обновляет запись, а не создаёт дубликат.
- Удаление узла удаляет только его связи (foreign key cascade). Исходная задача или память не удаляется.
- Автоматическая синхронизация не выводит связи по совпадению слов и не делает недоказанных предположений.

### Безопасность и ограничения

- Данные остаются в локальной SQLite-базе Олега.
- Новые ручные узлы имеют ограниченный набор допустимых типов.
- Связи создаются пользователем явно; будущая AI-экстракция должна показывать источник и уверенность и требовать подтверждения для неоднозначных связей.
- В текущем этапе нет автоматического чтения всех документов, построения семантических связей, перезаписи памяти или облачной синхронизации.
- Текущая раскладка карты детерминированная SVG-сетка; панорамирование, масштабирование и force-directed layout относятся к следующему UX-этапу.

## EN — Purpose

Knowledge Graph is a separate structured visual-memory layer. It does not replace SQLite memories, Vector Memory, or RAG: vector retrieval handles semantic similarity, while the graph stores explicit entities and relationships.

### Phase one

- Local SQLite model: `knowledge_nodes` and `knowledge_edges`.
- Existing memories, reminders, and agent tasks are projected into graph nodes.
- Manual node creation for projects, decisions, ideas, documents, milestones, integrations, skills, and notes.
- Explicit creation and deletion of directed relationships.
- Interactive SVG map with search, type filtering, node selection, descriptions, and relationship inspection.
- Removing an automatically sourced graph node never deletes its source record. Source nodes are synchronized from local tables.

### Data model

- `knowledge_nodes`: type, title, description, source, source identifier, JSON metadata, and timestamps.
- `knowledge_edges`: source node, target node, relationship type, description, and creation time.
- Source identity is unique by `source_type + source_id`; repeated sync updates the existing node instead of duplicating it.
- Deleting a graph node cascades only to its graph edges; the original task or memory remains intact.
- Automatic synchronization does not infer relationships from word overlap or make unsupported assumptions.

### Safety and current limitations

- Data remains in Oleg's local SQLite database.
- Manual nodes use an allow-list of supported types.
- Relationships are user-authored. Future AI extraction must expose provenance and confidence and require confirmation for ambiguous relationships.
- This phase does not automatically ingest every document, infer semantic links, rewrite memory, or sync to a cloud service.
- The current layout is a deterministic SVG grid; pan/zoom and force-directed layout are later UX work.

## Delivery status / Статус поставки

- Structured storage, source synchronization, bridge methods, and the first visual UI are implemented in the feature branch.
- Local verification: full pytest suite, Python compileall, JavaScript syntax check, and git diff whitespace check.
- Manual live-app visual acceptance and Windows packaged-build verification remain open.
