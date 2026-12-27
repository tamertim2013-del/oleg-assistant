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

## Phase two — evidence-backed relationship review / Второй этап — проверка связей по источникам

### RU

- Индексированные RAG-документы синхронизируются в граф как узлы типа `document`; метаданные включают путь, SHA-256, число фрагментов и время индексации.
- Команда «Найти упоминания в документах» ищет точные совпадения названий узлов в сохранённых фрагментах документов.
- Результат — не готовая связь, а предложение со ссылкой на идентификатор исходного фрагмента, текстовым доказательством и оценкой уверенности.
- Пользователь отдельно подтверждает или отклоняет каждое предложение. Только подтверждение создаёт ребро графа; отклонение сохраняется как решение.
- Повторный запуск не создаёт дубликаты предложений. Удаление узлов очищает связанные предложения через каскадные внешние ключи.
- Дополнительно доступен асинхронный AI-анализ индексированных фрагментов через выбранную локальную модель Ollama. Модель может предлагать только связи между существующим документом и существующим узлом; тип связи проверяется по allow-list, а цитата должна дословно присутствовать в исходном фрагменте. Невалидные ID, типы и цитаты отбрасываются. Результат маркируется как AI-предложение и требует отдельного решения пользователя. Автоматические рёбра не создаются. Поле confidence в SQLite пока служит нейтральным приоритетом очереди (0.5) для AI-предложений, а не вероятностью; UI не показывает его как процент.

### EN

- Indexed RAG documents are projected into the graph as `document` nodes; metadata includes path, SHA-256, chunk count, and indexing time.
- “Find document mentions” searches indexed chunks for exact node-title matches.
- A match creates a reviewable suggestion, not an accepted edge. Each suggestion stores the source chunk ID, evidence excerpt, and confidence score.
- The user explicitly accepts or rejects each suggestion. Only acceptance creates a graph edge; rejection is retained as a review decision.
- Repeated runs do not duplicate suggestions. Deleting a node cascades to its dependent suggestions.
- An additional asynchronous AI analysis uses the selected local Ollama model on indexed chunks. The model may only propose links from an existing document to an existing graph node; relation types are allow-listed and the evidence quote must be a verbatim substring of the source chunk. Unknown IDs, relation types, and non-verbatim quotes are rejected. Results are marked as AI suggestions and require explicit user review; no edges are created automatically. The legacy SQLite confidence field is currently a neutral queue-ordering score (0.5) for AI suggestions, not a probability; the UI does not display it as a percentage.


## Phase three — local semantic suggestions / Третий этап — локальные семантические предложения

### RU
- Кнопка «AI-анализ связей» запускает анализ в отдельном QThread и не блокирует интерфейс.
- Используется выбранная в Олеге локальная модель Ollama; облачные API и внешние сервисы не вызываются.
- Анализ ограничен 24 индексированными фрагментами за один запуск и 40 кандидатами-узлами, чтобы ограничивать нагрузку и размер контекста.
- Модель возвращает только JSON-кандидаты. Код проверяет существование ID узлов, allow-list типов отношений и дословное присутствие цитаты в исходном фрагменте.
- Источник помечается rag_chunk_ai, чтобы отличать AI-предложения от точных совпадений.
- Любой результат остаётся pending suggestion. Принятие/отклонение выполняется пользователем; автоматическое создание рёбер запрещено.
- Ошибка или недоступность Ollama не создаёт связи и учитывается в счётчике ошибок. При этом точный поиск упоминаний остаётся доступен независимо от AI.
- Автотесты используют fake Ollama provider; реальная генерация выбранной моделью и ручная проверка UI остаются отдельными приёмочными шагами.

### EN
- “AI relationship analysis” runs in a dedicated QThread and does not block the UI.
- It uses Oleg's selected local Ollama model; no cloud API or external service is called.
- Each run is bounded to 24 indexed chunks and 40 candidate nodes to limit load and context size.
- The model returns JSON candidates only. Code validates graph node IDs, the relationship allow-list, and verbatim evidence quotes against the source chunk.
- AI provenance is marked as rag_chunk_ai, distinct from exact-mention matches.
- Every result remains a pending suggestion. The user must accept or reject it; automatic edge creation is prohibited.
- Ollama failures create no relationships and are counted. Exact-mention search remains available independently of AI.
- Automated tests use a fake Ollama provider; real generation with the selected model and manual UI acceptance remain separate validation steps.


### Real local-model smoke test / Проверка реальной локальной модели

- RU: На изолированной временной SQLite-базе выполнен smoke-test установленной модели qwen2.5:7b. Один fixture-фрагмент обработан без ошибок; модель вернула предложение связи «Fixture → SQLite» типа uses с дословной цитатой из фрагмента. Создано одно pending suggestion; число созданных рёбер осталось равным нулю. Пользовательские документы и рабочая база не затрагивались.
- EN: A smoke test used the installed qwen2.5:7b model against an isolated temporary SQLite database. One fixture chunk was processed without model errors; the model returned a “Fixture → SQLite” uses suggestion with a verbatim source quote. One pending suggestion was created and the edge count remained zero. User documents and the production database were not touched.
