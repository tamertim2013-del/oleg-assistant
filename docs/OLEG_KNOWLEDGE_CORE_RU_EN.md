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


## K9A — Integrity-checked local backup and restore / Резервное копирование и восстановление

### RU
Добавлен отдельный сервис резервного копирования SQLite:
- создаёт согласованный snapshot через SQLite Online Backup API, включая WAL-содержимое;
- упаковывает базу в ZIP с manifest (формат/версия, время, размер, SHA-256, версия SQLite schema и число таблиц);
- перед восстановлением проверяет точную структуру архива, лимит размера, SHA-256, метаданные и `PRAGMA integrity_check`;
- восстанавливает снимок через SQLite Backup API, не распаковывая произвольные пути из архива;
- запись backup сначала идёт во временный файл и затем атомарно заменяет целевой архив.

Это локальный backup всего файла БД Олега, а не только Knowledge Core. Шифрование архива, автоматическое расписание, retention, UI и проверка восстановления на Windows остаются отдельными задачами. Восстановление заменяет содержимое целевой БД данными снимка; перед использованием в пользовательском интерфейсе необходимы явное подтверждение и автоматический pre-restore backup.

### EN
Added a dedicated SQLite backup service. It creates a consistent snapshot through SQLite's Online Backup API, packages it with a manifest containing format/version, timestamp, size, SHA-256, SQLite schema version and table count, then verifies archive layout, size limits, digest, metadata and SQLite integrity before restore. Restore uses SQLite's backup API and never extracts untrusted archive paths. The backup file is written to a temporary path before atomic replacement.

This backs up the entire Oleg SQLite database, not only Knowledge Core. Archive encryption, scheduling, retention, UI, and Windows restore acceptance remain separate. Restore replaces the target database contents with the snapshot; user-facing restore must require explicit confirmation and an automatic pre-restore backup.


## K9B — Backup lifecycle, retention and guarded restore / Жизненный цикл резервных копий

### RU
Сервис резервирования усилен:
- потоковая проверка ZIP payload с SHA-256 без загрузки всего файла БД в RAM;
- ограничение размера manifest и БД, точный список допустимых файлов в архиве;
- URI-safe открытие SQLite read-only и временные файлы в каталоге назначения с атомарной заменой;
- `KnowledgeBackupManager`: каталог резервных копий, список с необязательной полной проверкой, retention и очистка только проверенных старых копий;
- восстановление менеджером требует `approved=True`, автоматически создаёт pre-restore backup и пытается откатить восстановление из него при ошибке.

Это API уровня ядра; автоматический планировщик, шифрование backup-файлов, UI, межпроцессная блокировка и приёмочные испытания Windows ещё не реализованы. Прямой вызов низкоуровневого `restore_database_backup` предназначен для внутренних/тестовых сценариев; пользовательский сценарий должен проходить через менеджер и политику подтверждения.

### EN
The backup service now verifies archive payloads as a stream, avoiding loading the entire database into memory. It enforces manifest/database size limits, an exact archive member allowlist, URI-safe read-only SQLite connections, and atomic destination replacement. `KnowledgeBackupManager` provides a backup catalog, optional full verification, retention, and pruning of verified old copies only. Manager-level restore requires `approved=True`, creates an automatic pre-restore backup, and attempts rollback from that copy if restoration fails.

This is a core API. Scheduling, backup encryption, UI, cross-process quiescence/locking, and Windows acceptance testing remain outstanding. The low-level restore function is intended for internal/test use; user-facing restore must go through the manager and approval policy.


## K9C — Shared resource lease heartbeat stability / Стабильность heartbeat общих ресурсов

### RU
В основной ветке Knowledge Core перенесена защита общих межпроцессных lease от коротких TTL и задержек event loop: минимальный TTL — 1 секунда, heartbeat обновляет lease через четверть TTL. Добавлена регрессионная проверка минимального TTL. Это устраняет зависимость PR #81 от более позднего PR #83 в этой части CI.

### EN
The Knowledge Core base branch now includes shared cross-process lease scheduling protection: a one-second minimum TTL and heartbeat renewal at one quarter of the effective TTL. A regression assertion covers the minimum TTL, removing the dependency on the later PR #83 for this CI fix.


## K9D — Backup manager in the runtime service graph / Подключение Backup Manager к runtime

### RU
`KnowledgeBackupManager` создаётся в `create_runtime_foundation` и доступен через общий объект RuntimeFoundation/RuntimeServices. Каталог резервных копий закреплён за `<data_dir>/backups`; создание копий не запускается автоматически при импорте или инициализации сервиса. Это позволяет UI и будущему scheduler вызывать один общий менеджер, не создавая параллельные каталоги и экземпляры.

### EN
`KnowledgeBackupManager` is now constructed by `create_runtime_foundation` and exposed through the shared RuntimeFoundation/RuntimeServices graph. Its catalog is rooted at `<data_dir>/backups`. Backup creation is not triggered implicitly during service initialization; the UI and a future scheduler can call the same manager without creating competing catalogs.


## K9E — Scheduled backup operations and UI / Автоматическое резервирование и интерфейс

### RU
- Добавлен локальный фоновый планировщик: первый запуск проверяется сразу после старта приложения, далее — по сохранённому интервалу. Значения по умолчанию: включено, 24 часа, хранить 20 копий.
- Настройки, время последней попытки/успешной копии и последняя ошибка сохраняются в SQLite settings.
- Планировщик корректно останавливается при закрытии приложения; если резервная операция ещё идёт, закрытие откладывается, чтобы не прерывать запись.
- Создание, проверка и восстановление из UI выполняются в отдельном QThread. Восстановление дополнительно подтверждается нативным диалогом и создаёт pre-restore backup.
- Добавлен раздел «Резервные копии»: ручное создание, список файлов, проверка, восстановление, интервал и политика хранения.
- Операции сериализованы одним lock внутри менеджера, чтобы планировщик и UI не выполняли запись/восстановление одновременно.

Планировщик работает только пока запущен Олег; системный запуск до входа пользователя и резервирование при выключенном ПК не входят в этот slice. Архивы пока не зашифрованы. Список показывает метаданные; целостность проверяется отдельной командой «Проверить». SHA-256 защищает от случайного повреждения, но не является криптографической подписью от злоумышленника.

### EN
A local background scheduler checks the persisted schedule immediately after app startup and then at the configured interval. Defaults are enabled, every 24 hours, retaining 20 copies. Settings, last attempt/success timestamps, and the latest error are persisted in SQLite. The scheduler stops during application shutdown; if a backup operation is still running, shutdown is deferred rather than interrupting the database write.

Manual creation, verification, and restore from the UI run in a dedicated QThread. Restore additionally requires a native confirmation dialog and creates a pre-restore backup. The new Backups page exposes manual backup, listing, verification, restore, interval, and retention controls. A shared manager lock serializes scheduler and UI operations.

The scheduler runs only while Oleg is running; pre-login Windows service scheduling and backups while the PC is off are outside this slice. Archives are not encrypted yet. The list shows metadata and integrity is checked explicitly via Verify. SHA-256 detects accidental corruption but is not an adversarial cryptographic signature.


## K9F — Model activity lease heartbeat stability / Стабильность heartbeat аренды модели

### RU
Устранён выявленный Linux CI race в межпроцессной аренде активной Ollama-модели. Короткие TTL (например, 300 мс) теперь нормализуются до 1 секунды, а heartbeat продлевает аренду через четверть эффективного TTL. Это даёт запас на event-loop scheduling и задержки SQLite worker thread. Добавлена проверка минимального TTL в регрессионном тесте.

### EN
Fixed the Linux CI race in cross-process Ollama model activity leases. Very short TTL values (for example, 300 ms) are normalized to a one-second minimum, and heartbeat renewal runs at one quarter of the effective TTL. This adds scheduling margin for event-loop jitter and SQLite worker-thread latency. The regression test now asserts the minimum effective TTL.


## K10 — Fact conflict review in the Knowledge Map / Разбор противоречий фактов на карте знаний

### RU
- list_fact_conflicts теперь возвращает оба утверждения с их значениями, уверенностью и ссылками на исходные документы, если они есть.
- В интерфейсе карты знаний появился отдельный список открытых противоречий.
- Для каждого конфликта доступны действия «Оставить текущее» и «Принять новое».
- Разрешение выполняется только по явному выбору пользователя. Второй факт не удаляется: он получает статус superseded и остаётся доступен для аудита/поиска с включённым архивным режимом.
- После решения интерфейс обновляет данные и показывает уведомление.

### EN
- list_fact_conflicts now returns both conflicting fact values, confidence scores and source-document IDs when available.
- The Knowledge Map exposes a dedicated list of open fact conflicts.
- Each conflict offers explicit “Keep current” and “Accept new” actions.
- No fact is silently overwritten or deleted: the non-selected fact is retained with superseded status for audit and optional historical search.
- The UI refreshes after the user's decision and reports the outcome.
