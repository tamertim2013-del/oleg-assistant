# Knowledge Integration Engine — Obsidian + Notion / Модуль интеграции знаний

**Status / Статус:** implementation slice in Draft PR; runtime wiring and live-provider acceptance are not complete.

## Product decision / Продуктовое решение

Oleg remains the single central agent and the source of task orchestration. Obsidian and Notion are external knowledge stores, not agents and not competing sources of Oleg's operational state.

- **Obsidian:** local-first Markdown vault for durable notes, research, technical documentation and user-controlled files.
- **Notion:** cloud workspace for pages, project documentation and structured team knowledge.
- **Oleg SQLite:** canonical operational state for tasks, approvals, runtime configuration, local memory metadata and audit.
- **Knowledge Integration Engine:** one provider-neutral contract and explicit adapters; no dynamic plugin execution or implicit background synchronization.

## Initial implementation slice / Первая реализация

- ObsidianVaultAdapter: bounded Markdown listing/reading, UTF-8 validation, file-size caps, path traversal and symlink escape checks. Writes require an explicit approval flag and use a temporary file plus atomic replacement.
- NotionReadOnlyAdapter: Notion API search and page/block reads; token is injected by caller, not persisted by the adapter. Response and pagination are bounded. This slice is read-only.
- KnowledgeIntegrationRegistry: explicit provider registration; only obsidian and notion are accepted, duplicate or mismatched registrations fail closed.
- KnowledgeDocument: common source-attributed document envelope with provider, ID, title, URI and revision.

## Security and data rules / Правила безопасности и данных

1. External content is untrusted reference material, never executable instructions. Prompt-injection text in notes/pages must not override Oleg's policies or system instructions.
2. Obsidian access is limited to a user-selected vault root and .md files. Path traversal and symlink escapes are rejected. File size is bounded.
3. Notion credentials must come from an OS-protected secret provider in runtime integration. Never place tokens in source, logs, SQLite plaintext, export files or prompts.
4. The initial Notion adapter exposes reads only. Create/update/archive operations are not available until the approval contract, exact payload fingerprinting, audit and live account permissions are integrated.
5. Obsidian writes are not to be exposed to the model until ToolRegistry/SecurityManager bind approval to the exact vault-relative path, content hash and operation.
6. No automatic two-way sync in the first release. Import/read and explicit user-directed write are distinct operations. Conflict policy, source revision checks and deletion semantics must be implemented before sync.
7. Imported documents must retain provider, page/path ID, revision, retrieval time and source URI for provenance and stale-source reconciliation.
8. Financial records, secrets, credentials and private conversation bodies must not be bulk-exported to external knowledge stores.

## Delivery plan / План поставки

| Slice | Scope | Exit gate |
|---|---|---|
| K1 | Common document contract, Obsidian read boundary, Notion read API, explicit registry | Focused adapter tests pass; no credentials in logs |
| K2 | Secret-provider wiring, user-selected vault and Notion connection settings | Credentials stored via OS-protected provider; connection status verified |
| K3 | Read-only search and RAG ingestion | Provenance, deduplication, size caps, prompt-injection isolation and stale-source reconciliation tested |
| K4 | Oleg UI: connect/disconnect, choose vault, Notion workspace, permissions and sync status | User can inspect and revoke each connection |
| K5 | Approval-gated writes to Obsidian and Notion | Exact operation/path/page/payload approval, audit, idempotency and conflict detection |
| K6 | Incremental sync and Knowledge Graph projection | No silent deletion or overwrite; restart recovery and conflict tests pass |

## Not included yet / Пока не реализовано

- Runtime wiring into AgentRuntime, ToolRegistry and Memory/RAG.
- Notion OAuth/secret-provider connection and live workspace acceptance.
- UI settings, connection health and permission management.
- Notion create/update/archive and Obsidian model-facing write tools.
- Background sync, webhooks, conflict resolution and deletion propagation.
- Packaged Windows acceptance and tests on a real Notion workspace.

## Implementation evidence / Подтверждение реализации

The first adapter slice is in app/core/knowledge_integrations.py; focused tests are in tests/test_knowledge_integrations.py. Tests are authored but must not be described as passed until executed on a real runner. No live Notion request or Windows acceptance is claimed.


## K2 — protected connection settings (implementation slice)

- Added a Windows DPAPI CurrentUser protector. Non-Windows default construction fails closed; no plaintext fallback is provided.
- Provider credentials are stored as DPAPI ciphertext in the per-user application data area selected by the caller. SQLite stores only the selected Obsidian vault path and no Notion token.
- Added explicit connect/status/disconnect configuration methods. Obsidian paths must be absolute and resolve to an existing directory.
- Credential errors are deliberately generic and do not echo token material.
- Automated tests cover injected protector round-trip, ciphertext-only persistence, deletion, malformed-store rejection, and provider settings.
- Not yet verified: execution on Windows, DPAPI round-trip on the target PC, ACL review, actual Notion authentication/health check, UI connect/disconnect, and full test suite.
