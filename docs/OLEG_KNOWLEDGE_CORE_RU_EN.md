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