# Knowledge Ingestion Engine — K3 (RU/EN)

## Назначение / Purpose

K3 adds a bounded, read-only ingestion layer over the existing Obsidian and Notion adapters. It persists source-attributed documents and deterministic text chunks in Oleg's existing SQLite RAG tables. This first slice uses lexical retrieval; embedding generation and model-context wiring remain separate acceptance gates.

## Безопасность / Security

- Only explicit `KnowledgeDocument` values from the `obsidian` and `notion` providers are accepted.
- Document size, chunk count, query result count and context size are bounded.
- Stable document IDs are derived from provider + provider document ID; content hashes support change detection.
- Every search hit carries provider, source document ID, title, source URI and an untrusted-reference classification.
- Retrieved content is serialized as JSON data under an explicit untrusted-reference policy. It is never evaluated or dispatched as a tool call.
- Ingestion is read-only with respect to source providers. It does not modify Obsidian or Notion.
- Vector columns remain empty and are tagged `lexical-v1`; this change does not claim semantic embedding support.

## Verification / Проверка

Tests cover stable identity, replacement of changed source content, provenance, lexical search, untrusted context rendering, provider allowlisting and size/NUL rejection. Test execution and CI must be observed before marking K3 verified.

## Remaining integration gates

1. Connect the service to the selected provider adapters and protected settings.
2. Add explicit user-triggered index/refresh operations with cancellation and progress.
3. Wire retrieved context into AgentRuntime using a dedicated untrusted-data field, not string concatenation into system instructions.
4. Add Windows DPAPI and packaged-app acceptance.
5. Add embedding provider selection only after local Ollama model availability and resource budgets are verified.

---

## English summary

K3 introduces deterministic, bounded, source-attributed read-only ingestion into existing SQLite RAG tables. Retrieval results are explicitly marked as untrusted references and retain provider/source provenance. This slice does not yet connect to AgentRuntime, modify external sources, or claim vector/semantic search.
