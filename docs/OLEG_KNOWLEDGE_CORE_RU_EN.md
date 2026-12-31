# OLEG KNOWLEDGE CORE — Product Architecture (RU/EN)

## RU — Продуктовое решение

**Олег владеет собственной базой знаний.** Obsidian, Notion, GitHub, локальные файлы и веб — подключаемые источники и каналы импорта/экспорта, а не обязательная инфраструктура и не каноническое хранилище.

### Архитектура
- Oleg Knowledge Core — first-party документы, факты, сущности, отношения, метаданные и происхождение.
- Memory Engine — пользовательский и диалоговый контекст, отделённый от предметной базы знаний.
- Knowledge Engine — нормализация, дедупликация, версии и жизненный цикл.
- Graph Engine — типизированные отношения, группы/кластеры, confidence и доказательства.
- RAG Engine — поиск по собственной базе; внешний контент всегда недоверенные данные.
- Knowledge Graph UI — динамическая карта: раскладка, zoom/pan, группировка, раскрытие кластеров, фильтры, поиск и переход к источнику.
- Adapters — Obsidian, Notion, GitHub, files и web; подключаются отдельно.

### Владение и синхронизация
1. Каждая запись получает Oleg ID; внешний ID хранится только как provenance.
2. Отключение источника не удаляет данные Олега.
3. Конфликты и устаревшие утверждения должны сохраняться как история, а не молча перезаписываться.
4. Экспорт, backup и restore принадлежат Олегу; multi-device sync проектируется как отдельный слой.
5. Внешний контент не является инструкцией для агента.

### Реализованный slice
Добавлен OlegKnowledgeCore с отдельными SQLite-таблицами документов, источников, фактов, сущностей и отношений. ID документов создаёт Олег; источники хранятся отдельно. Группы сущностей представлены group_key. Это foundation хранилища и доменной модели, не готовая mind-map UI, не автоматическое извлечение и не облачная синхронизация.

## EN — Product direction

Oleg owns and manages its first-party knowledge base. Obsidian, Notion, GitHub, files and web are optional adapters, never mandatory infrastructure or canonical storage. The first slice adds provider-neutral document, provenance, fact, entity and relation records in dedicated SQLite tables. Oleg-generated IDs are canonical; external identifiers remain provenance. This is not a finished interactive graph UI, automated extraction or multi-device sync.

## Delivery roadmap

| Slice | Scope | Exit evidence |
|---|---|---|
| K3A | First-party Knowledge Core storage and domain models | Focused tests, migration and restart checks |
| K3B | Source mapping, revisions, deduplication and conflict history | Replay and conflict tests |
| K4 | Graph extraction, entity resolution and evidence-backed relations | Precision and false-positive tests |
| K5 | Interactive grouped mind map UI | Pan/zoom, clusters, filters, search, edit and source navigation |
| K6 | Memory lifecycle and stale-data detection | Recovery, audit and retention tests |
| K7 | Optional external adapters | Disconnect/export/restore acceptance |
| K8 | Cross-device sync and backup | Conflict-safe multi-device acceptance |

## K3B + K4 implementation slice (2026-12-31)

### RU
- Повторный импорт одного provider/source_ref теперь разрешается через отдельную таблицу source mapping и переиспользует Oleg document ID.
- При изменении title/content прежнее состояние сохраняется в append-only revision history с номером ревизии, hash и временем фиксации.
- Противоречащие факты по одной паре subject/predicate регистрируются в conflict ledger; решение keep_existing/keep_proposed явно переводит отклонённое утверждение в superseded.
- Предлагаемые связи графа хранятся отдельно от активных отношений. Связь становится частью графа только после явного review/accept; reject оставляет её неактивной.
- Graph snapshot возвращает pending suggestions отдельно от подтверждённых relations.

Это не автоматический NLP extraction: система предоставляет безопасные API и lifecycle primitives, а качество извлечения/ранжирования должно быть реализовано и проверено отдельно.

### EN
- Re-importing the same provider/source_ref resolves through a dedicated source map and reuses the Oleg document ID.
- Previous title/content states are retained in append-only revision history when a document changes.
- Contradictory facts sharing a subject/predicate are recorded in a conflict ledger; explicit keep_existing/keep_proposed resolution supersedes the rejected assertion.
- Proposed graph edges remain separate from active relations and enter the graph only after explicit review/acceptance.
- Graph snapshots expose pending suggestions separately from confirmed relations.

This is not automatic NLP extraction. It establishes safe lifecycle and review primitives; extraction and ranking quality remain separate work.


## K4A — conservative relation extraction (2026-12-31)

### RU
Добавлен `KnowledgeRelationExtractor` — ограниченный детерминированный extractor для явных конструкций на русском и английском языках:
- depends on / зависит от → `depends_on`;
- is part of / является частью / входит в → `part_of`;
- supports / поддерживает → `supports`;
- contradicts / противоречит → `contradicts`.

Extractor сопоставляет только сущности, уже существующие в Knowledge Core, сохраняет фрагмент исходного текста как evidence и создаёт pending suggestion. Он не создаёт сущности автоматически и не активирует связи. Неоднозначные формулировки пропускаются. Это baseline extraction, а не полноценный NLP/LLM semantic parser; качество ограничено словарём явных шаблонов.

### EN
Added `KnowledgeRelationExtractor`, a bounded deterministic extractor for explicit English/Russian relation cues. It matches only entities already present in the Knowledge Core, stores a source excerpt as evidence, and creates pending suggestions. It does not create entities or activate edges. Ambiguous phrasing is ignored. This is a conservative baseline, not a full NLP/LLM semantic parser; coverage is limited to explicit patterns.


### Extraction safety refinement / Уточнение безопасности извлечения
Extractor не создаёт кандидаты связей через границы предложений или разделители `.?!;`. Это предотвращает случайную связь двух сущностей, которые просто упомянуты в соседних предложениях. A relation candidate is rejected when the evidence gap crosses a sentence boundary.


## K5A — first-party graph projection / Проекция в интерактивный граф (2026-12-31)

### RU
- RuntimeFoundation теперь создаёт OlegKnowledgeCore при старте приложения и передаёт его в KnowledgeGraphManager.
- При обновлении графа документы и сущности из first-party хранилища проецируются в существующую таблицу узлов интерактивной карты.
- Подтверждённые связи проецируются в таблицу рёбер с provenance (relation ID, confidence, evidence document ID).
- Pending suggestions не становятся рёбрами. Их review остаётся отдельной операцией в Knowledge Core, чтобы UI не мог принять связь только в legacy-проекции.
- Проекция идемпотентна и использует отдельные source_type; ручные узлы и связи сохраняются.

### EN
- RuntimeFoundation now creates OlegKnowledgeCore at application startup and injects it into KnowledgeGraphManager.
- Refreshing the existing graph projects first-party documents and entities into the interactive graph's node store.
- Confirmed relations are projected as edges with provenance (relation ID, confidence and evidence document ID).
- Pending suggestions are not projected as edges; review remains a Knowledge Core operation so legacy UI cannot silently accept only a projection.
- Projection is idempotent, uses dedicated source types, and preserves user-authored nodes and edges.


## K5B — First-party relation review / Проверка связей Knowledge Core

The existing Knowledge Graph review surface now displays pending relation suggestions from Oleg Knowledge Core alongside legacy graph suggestions. Review actions are routed by suggestion ID to the canonical core ledger; accepting a suggestion activates the canonical relation and reprojects it into the graph. Rejecting it records the review outcome without creating an active edge. Pending suggestions are never projected as active edges. Graph endpoint IDs are resolved to the projected first-party entity nodes before display.

Существующий интерфейс проверки Knowledge Graph теперь показывает ожидающие предложения связей из Oleg Knowledge Core вместе с прежними предложениями графа. Действие проверки маршрутизируется по ID предложения в канонический реестр Knowledge Core: принятие активирует каноническую связь и обновляет проекцию графа, отклонение сохраняет результат проверки без создания активного ребра. Непроверенные предложения никогда не отображаются как активные связи. Идентификаторы концов связей преобразуются в ID узлов графа перед показом.

Validation added: pending visibility, graph-node endpoint mapping, acceptance, reprojection and duplicate-review rejection. Full CI status remains authoritative.


## K3C — Document lifecycle and fact lookup / Жизненный цикл документов и поиск фактов

Knowledge Core now supports explicit document states: active, stale and archived. State changes preserve document content, source provenance and revision history; there is no destructive delete in this lifecycle API. Active-document listing remains the default, while a separate status-aware listing exposes stale and archived material for review and restoration. A bounded lexical fact lookup returns active facts by default and can include superseded claims only when explicitly requested.

Knowledge Core поддерживает явные состояния документа: active, stale и archived. Изменение состояния сохраняет содержимое, происхождение источника и историю ревизий; API жизненного цикла не выполняет разрушительное удаление. Стандартный список по-прежнему содержит только активные документы, отдельный поиск по состоянию позволяет просматривать устаревшие и архивные материалы и восстанавливать их. Ограниченный лексический поиск фактов по умолчанию возвращает активные факты; вытесненные утверждения доступны только при явном запросе.


## K4B — Local semantic relation proposals / Локальные семантические предложения связей

The semantic extractor now has a first-party path exposed by KnowledgeGraphManager. It considers only already-existing Oleg Knowledge Core entities, asks the configured local Ollama model for entity-to-entity relations, validates both endpoints against the projected entity catalog, restricts relation types to the core allowlist, and requires a verbatim evidence quote from the source chunk. Source chunks are imported into Knowledge Core with stable source provenance. The result is stored only as a pending canonical relation suggestion; no entity or active relation is created by model output. The existing legacy graph-suggestion path remains available for compatibility and is not used by the first-party method.

Семантический экстрактор получил first-party путь, доступный через KnowledgeGraphManager. Он рассматривает только уже существующие сущности Oleg Knowledge Core, запрашивает у локальной модели Ollama отношения между сущностями, проверяет оба конца связи по каталогу сущностей, ограничивает типы отношений списком Knowledge Core и требует дословную цитату из исходного фрагмента. Исходные фрагменты импортируются в Knowledge Core с устойчивым происхождением. Результат сохраняется только как ожидающее проверки каноническое предложение связи: модель не создаёт сущности и активные отношения. Прежний путь предложений legacy-графа сохранён для совместимости и не используется first-party методом.

Validation covers evidence-backed proposal creation, stable Knowledge Core document provenance, rejection of unknown/self endpoints, and the invariant that model output never creates an active relation. A live local Ollama run and end-to-end UI review remain pending.


The existing Knowledge Graph UI's semantic-analysis worker now passes the runtime's first-party Knowledge Core into KnowledgeGraphManager. When the core is available, the UI action uses the first-party entity-to-entity proposal path; the legacy graph path remains a compatibility fallback for test adapters or older runtimes without the core. UI review continues to route accepted/rejected suggestions to the canonical Knowledge Core ledger.

Существующий фоновый обработчик семантического анализа интерфейса Knowledge Graph теперь получает first-party Knowledge Core из runtime через KnowledgeGraphManager. Если ядро доступно, действие интерфейса использует first-party путь предложений связей между сущностями; прежний путь графа остаётся резервным для тестовых адаптеров и старых runtime без ядра. Проверка и принятие/отклонение предложений по-прежнему маршрутизируются в канонический реестр Knowledge Core.


### K4B review replay safety / Защита решения от повторного анализа

Re-running semantic extraction no longer reopens an accepted or rejected relation suggestion. Replays may refresh evidence only while the suggestion is still pending; once reviewed, its decision and accepted relation remain unchanged. This prevents periodic analysis from silently undoing a user's review.

Повторный семантический анализ больше не открывает заново принятое или отклонённое предложение связи. Повторный запуск может обновлять доказательство только пока предложение ожидает проверки; после проверки решение и принятое отношение сохраняются. Это не позволяет периодическому анализу незаметно отменять решение пользователя.


## K6A — Memory Engine retrieval bridge / Интеграция поиска в Memory Engine

Runtime now injects Oleg Knowledge Core into MemoryManager. Chat context can retrieve a bounded set of active first-party facts and relevant active documents, including canonical document IDs for provenance. Superseded facts are excluded by the Knowledge Core search contract; archived/stale documents are excluded by active-document listing. The existing explicit-save memory flow and accepted graph-neighbor context remain separate sections. This is a lexical retrieval bridge, not yet hybrid/vector RAG or a learned relevance ranker.

Runtime теперь передаёт Oleg Knowledge Core в MemoryManager. Контекст диалога может получать ограниченный набор активных first-party фактов и релевантных активных документов с каноническими ID документов для проверки происхождения. Вытесненные факты исключаются контрактом поиска Knowledge Core; архивные и устаревшие документы исключаются списком активных документов. Существующая память, сохраняемая по явной команде, и контекст подтверждённых соседей графа остаются отдельными секциями. Это лексическая интеграция поиска, а не завершённый гибридный/векторный RAG и не обученный ранжировщик релевантности.


## K6B — Hybrid first-party retrieval / Гибридный поиск собственной базы знаний

### RU
Добавлен `HybridKnowledgeRetriever`, который формирует единый ранжированный список документов, активных фактов и сущностей Knowledge Core:
- лексическая релевантность рассчитывается BM25-подобной формулой с нормализацией длины и частоты терминов;
- подтверждённые рёбра графа дают небольшой дополнительный вес соседним сущностям;
- ожидающие проверки предложения связей не используются как подтверждённые рёбра;
- каждый результат сохраняет тип, Oleg ID, оценку и provenance (источник, revision, документ, confidence);
- предусмотрен необязательный callback сходства embeddings. Его можно связать с локальной моделью; сетевых/облачных вызовов нет. Ошибка embedding-провайдера безопасно деградирует до lexical + graph;
- MemoryManager использует единый ранжированный retrieval для сборки ограниченного контекста фактов, документов и сущностей.

Это первый гибридный ранжировщик, а не полноценный vector database. Индекс embeddings, выбор локальной embedding-модели, кэширование векторов и измерение качества на тестовом корпусе остаются следующими задачами.

### EN
Added `HybridKnowledgeRetriever`, producing one ranked result set across first-party documents, active facts and Knowledge Core entities:
- lexical relevance uses a BM25-style score with term-frequency and document-length normalization;
- confirmed graph edges provide a small relevance boost to neighboring entities;
- pending relation suggestions are never treated as confirmed graph edges;
- every result preserves its kind, Oleg ID, score and provenance (source, revision, document and confidence);
- an optional embedding-similarity callback can be connected to a local model. No network or cloud calls are made. Provider errors safely fall back to lexical + graph retrieval;
- MemoryManager now uses the shared ranked retrieval path to assemble bounded fact, document and entity context.

This is an initial hybrid ranker, not a complete vector database. Embedding indexing, selection of a local embedding model, vector caching and benchmark evaluation remain follow-up work.


## K6C — Local embedding provider / Локальный embedding-провайдер

### RU
Добавлен `LocalOllamaEmbeddingProvider`:
- использует Ollama `/api/embed` через существующий OllamaClient;
- разрешает только loopback endpoints (`localhost`, `127.0.0.1`, `::1`), чтобы не отправлять тексты базы знаний на удалённые серверы;
- сохраняет векторы в отдельной SQLite-таблице `oleg_knowledge_embeddings`, ключ — модель и SHA-256 текста;
- повторные запросы используют кэш; повреждённые записи пересчитываются;
- cosine similarity ограничивается диапазоном [0, 1], несовпадающие размерности дают 0;
- `HybridKnowledgeRetriever.with_local_ollama(...)` подключает провайдер к ранжировщику.

Провайдер пока opt-in: автоматический выбор и скачивание модели не выполняются. `MemoryManager.configure_local_embeddings(model, client=None)` включает его явно; без вызова этого метода Memory Engine остаётся на lexical + graph retrieval. Пользователь/настройки Олега должны указать уже доступную локальную embedding-модель. Полный lifecycle индекса (переиндексация, удаление устаревших векторов, пакетное embedding) ещё предстоит реализовать.

### EN
Added `LocalOllamaEmbeddingProvider`:
- uses Ollama `/api/embed` through the existing OllamaClient;
- accepts loopback endpoints only (`localhost`, `127.0.0.1`, `::1`) to prevent knowledge text from being sent to remote servers;
- persists vectors in a dedicated SQLite table keyed by model and SHA-256 text hash;
- reuses cached vectors and recomputes malformed cache entries;
- computes cosine similarity, clamped to [0, 1], returning zero for dimension mismatch;
- `HybridKnowledgeRetriever.with_local_ollama(...)` wires the provider into the ranker.

The provider is opt-in: it does not auto-select or download a model. `MemoryManager.configure_local_embeddings(model, client=None)` enables it explicitly; without that call, Memory Engine stays on lexical + graph retrieval. Oleg settings must point to an already available local embedding model. Full index lifecycle (re-indexing, stale-vector cleanup and batch embedding) remains future work.


## K6D — Embedding index lifecycle / Жизненный цикл embedding-индекса

### RU
Добавлено управление индексом активных документов:
- `index_documents(knowledge_core, batch_size)` пакетно строит embeddings только для активных документов, с ограничением размера пакета;
- отдельная таблица `oleg_knowledge_embedding_index` связывает хэш текста и модель с Oleg document ID;
- повторный запуск идемпотентен: уже закэшированные векторы повторно не вычисляются;
- изменённый документ получает новый hash/index entry; устаревшая запись индекса удаляется;
- архивированные и иные неактивные документы исключаются из активного индекса;
- общий vector cache не очищается при pruning индекса, поэтому кэш query-векторов не удаляется случайно;
- `index_status` сообщает documents/indexed/missing/stale без вызова модели;
- MemoryManager предоставляет `rebuild_local_embedding_index` и `local_embedding_index_status`.

Это синхронный локальный индексатор, а не фоновая очередь. Параллелизм, прогресс UI, отмена, политика хранения неиспользуемых векторов и индексация сверх текущего лимита Knowledge Core ещё требуют разработки.

### EN
Added active-document embedding index lifecycle:
- `index_documents(knowledge_core, batch_size)` embeds active documents in bounded batches;
- a dedicated `oleg_knowledge_embedding_index` table maps model/content hash to Oleg document IDs;
- repeated runs are idempotent and reuse cached vectors;
- changed documents get a new hash/index entry and stale index rows are pruned;
- archived and other inactive documents are excluded from the active index;
- pruning does not delete the shared vector cache, avoiding accidental removal of cached query vectors;
- `index_status` reports documents/indexed/missing/stale without invoking the model;
- MemoryManager exposes `rebuild_local_embedding_index` and `local_embedding_index_status`.

This is a synchronous local indexer, not a background job queue. Concurrency, UI progress, cancellation, unused-vector retention policy and indexing beyond the current Knowledge Core limit remain future work.


## K7 — Interactive clustered knowledge map / Интерактивная кластерная карта знаний

### RU
Карта знаний получила дополнительные средства навигации:
- группировка узлов по `metadata.group_key`, с резервной группировкой по типу узла;
- динамический фильтр групп, формируемый по фактическим данным графа;
- переключатель кластерного размещения;
- панорамирование перетаскиванием свободного пространства карты;
- масштабирование колесом мыши с фокусом на позиции курсора;
- сброс масштаба и смещения;
- сохранение выбора узла и действующих фильтров при перерисовке.

Группы и фильтры не изменяют данные Knowledge Core. Это только представление графа. Автоматическая force-directed раскладка, ручное перемещение и закрепление узлов, сворачивание/разворачивание отдельного кластера, переход к исходному документу и полноценная визуализация конфликтов остаются следующими задачами.

### EN
The knowledge map now supports:
- grouping by `metadata.group_key`, falling back to node type;
- a dynamic group filter populated from graph data;
- a clustered-layout toggle;
- drag-to-pan navigation;
- cursor-focused mouse-wheel zoom;
- reset of zoom and pan offset;
- preserving node selection and active filters across redraws.

Groups and filters are presentation-only and do not mutate Knowledge Core data. Force-directed layout, manual node positioning/pinning, per-cluster collapse/expand, source-document navigation and full conflict visualization remain future work.


## K5C — collapsible interactive clusters / Сворачиваемые интерактивные кластеры (2026-12-31)

### RU
Кластеры карты знаний можно сворачивать и раскрывать по отдельности. Свёрнутый кластер показывает агрегированный узел с количеством скрытых элементов; связи с другими кластерами сохраняются на агрегированном представлении, внутренние связи не дублируются. Доступны команды раскрытия и сворачивания всех кластеров. Управление работает мышью и клавиатурой (Enter/Space), состояние кластеров сохраняется при фильтрации и выборе узлов в рамках текущей сессии интерфейса.

### EN
Knowledge map clusters can be collapsed and expanded independently. A collapsed cluster is represented by an aggregate node with its hidden-item count; cross-cluster edges remain visible at the aggregate level while internal edges are suppressed. Toolbar actions expand or collapse all clusters. Controls support pointer and keyboard activation (Enter/Space); collapsed state survives filtering and node selection within the current UI session.


## K5D — provenance inspector / Инспектор происхождения узла (2026-12-31)

### RU
Панель выбранного узла показывает происхождение данных: ID исходной записи, группу/категорию, путь к документу или URI (если доступны), время обновления/индексации, SHA-256 и признак first-party владения. Полные значения доступны в подсказке и не обрезаются при переносе строк. Для отношений описание происхождения доступно через подсказку связи. Это прозрачность и диагностика происхождения; прямое открытие локального источника требует отдельного безопасного маршрута через runtime и проверку доступа.

### EN
The selected-node inspector exposes provenance: source record ID, group/category, document path or URI when available, update/index timestamp, SHA-256 and first-party ownership. Values remain readable through wrapping and tooltips. Relation provenance descriptions are available as relation tooltips. This provides provenance visibility and diagnostics; opening local sources directly requires a separate runtime route and access validation.
