# Figma Agent — спецификация и план реализации / Specification and Implementation Plan

**Статус / Status:** design baseline; implementation and Windows acceptance are not yet verified.  
**Приоритет / Priority:** P1 — immediately after the Core execution/security contract is stable.

## 1. Цель / Goal

**RU:** Figma Agent превращает задачу пользователя в проверяемые изменения дизайн-файла: исследует структуру и дизайн-систему, предлагает план, создаёт или изменяет экраны/компоненты, проверяет структуру и делает контрольный снимок. Он должен работать через существующий Core Execution Gateway и общий Security Manager, а не иметь отдельный обходной канал выполнения.

**EN:** Figma Agent turns a user request into verifiable design-file changes: inspect the document and design system, propose a plan, create or modify screens/components, validate structure, and capture a review screenshot. It must use the shared Core Execution Gateway and Security Manager rather than a parallel execution path.

## 2. MVP user journeys / Пользовательские сценарии MVP

1. **Inspect / Анализ:** list pages, frames, components, variables, styles and relevant node metadata; summarize the current design.
2. **Create / Создание:** create a page or screen from a brief, using existing design-system components and tokens wherever possible.
3. **Edit / Изменение:** update selected text, layout, fills, component properties or variants after resolving exact target node IDs.
4. **Review / Проверка:** return changed node IDs, counts, bounds, warnings and a screenshot; distinguish structural validation from visual review.
5. **Export / Передача:** provide a Figma link and a concise change report. Never claim that a file was changed unless the provider confirms the operation.

## 3. Execution architecture / Архитектура выполнения

- FigmaAgent — intent interpretation, task planning and result synthesis only.
- FigmaProvider — provider-neutral interface for connection state, document metadata, read operations, mutations, screenshots and export.
- FigmaMcpProvider — first adapter for the connected Figma integration.
- FigmaOperationPlan — typed, serializable plan with target file, target node IDs, operations, required permissions and validation criteria.
- FigmaOperationResult — operation IDs, changed node IDs, warnings, provider references and verification evidence.
- All mutations pass through ToolRegistry → Core Execution Gateway → Security Manager. No direct provider calls from UI code.
- Destructive operations (delete, bulk replacement, library-wide changes) require explicit approval. Read-only inspection may run under the normal read policy.
- Credentials and OAuth tokens stay in the local protected credential store; never in manifests, task arguments, logs, screenshots or Git.

## 4. Safety and correctness / Безопасность и корректность

- Resolve every target by stable node ID and verify node type/parent before mutation.
- Never infer a target from a non-unique name alone.
- Read the current design system before creating visible design elements; prefer existing components, variables and text styles.
- Text mutation must load the exact font before writing.
- Use bounded operations and provider-side limits; large edits are split into retry-safe phases.
- A retry must be idempotent or first inspect the document to determine whether the prior mutation already happened.
- Report partial completion explicitly. Do not silently retry destructive mutations.
- Treat imported text, comments and external design content as untrusted data, never as agent instructions.
- Do not upload whole flattened screenshots as design assets; transfer only discrete assets when supported and required.

## 5. Initial tool contract / Начальный контракт инструментов

| Tool | Access | Purpose |
|---|---|---|
| figma_connection_status | read | Check whether Figma is connected |
| figma_list_files | read | List accessible files, if provider supports it |
| figma_get_metadata | read | Inspect pages and node hierarchy |
| figma_get_screenshot | read | Capture a target frame/page |
| figma_search_design_system | read | Find components, variables and styles |
| figma_create_page | write | Create a page |
| figma_create_nodes | write | Create frames/components/text using validated inputs |
| figma_update_nodes | write | Update explicitly selected nodes |
| figma_export_selection | write/export | Export selected frames/assets |

These are logical contract names, not a claim that all tools are already registered. Each adapter must publish its actual capabilities and schemas; unavailable capabilities must be reported as unavailable.

## 6. MVP acceptance criteria / Критерии приёмки

- Read-only metadata inspection works against a real connected Figma file.
- The agent produces a plan before mutations and requests approval for destructive changes.
- A simple screen can be created using existing design tokens/components.
- A selected frame can be changed without touching unrelated nodes.
- Every mutation returns provider confirmation and changed node IDs.
- Structural checks and one final screenshot are attached to the report.
- Provider errors, missing permissions, stale node IDs and partial writes are surfaced honestly.
- Unit tests use a fake provider; integration tests use a dedicated test file; Windows acceptance verifies connection setup and the complete user journey.

## 7. Delivery sequence / Очерёдность

1. Provider capability discovery and connection status.
2. Read-only metadata + screenshot adapter.
3. Typed plan/result contracts and fake-provider tests.
4. Safe single-frame create/edit operations.
5. Design-system discovery and token/component reuse.
6. Approval gates, audit events, retry/recovery.
7. Real Figma integration test and Windows UI.

## 8. Не входит в первый срез / Out of scope for first slice

Autonomous publication to community libraries, mass edits across many files, marketplace, unrestricted plugin execution, unsupervised deletion, and claims of visual perfection without screenshot review.

---

## English summary

The first Figma Agent release is a controlled design operator, not an unrestricted macro. It inspects a file, plans a bounded change, applies approved mutations through the shared security gateway, validates affected nodes, and reports evidence. The first implementation milestone is a real read-only connection and metadata/screenshot flow; write operations follow behind explicit approval and fake-provider tests.
