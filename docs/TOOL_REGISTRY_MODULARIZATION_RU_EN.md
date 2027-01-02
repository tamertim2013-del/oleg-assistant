# Tool Registry Modularization Plan / План модульной декомпозиции Tool Registry

**Date / Дата:** 2026-12-28  
**Audited branch / Ветка аудита:** `refactor/application-composition-root`  
**Source / Источник:** `app/core/tool_registry.py` at the audited branch head  
**Status / Статус:** Static inventory and staged migration. C1 contract types now exist in `app/core/tool_domains/contracts.py`; ToolRegistry runtime code remains unchanged.

> **Execution contract / Контракт выполнения:** The detailed bilingual proposal for `ToolCall`, `ToolContext`, `ToolHandler`, domain ports, gateway ownership, error semantics and security-preserving migration is in [TOOL_EXECUTION_CONTRACTS_RU_EN.md](TOOL_EXECUTION_CONTRACTS_RU_EN.md). Это проект контракта, а не реализованный runtime API.

## 1. Findings / Выводы аудита

**RU.** `ToolRegistry` — это не просто каталог инструментов. Сейчас в одном классе объединены создание провайдеров, 72 JSON-схемы, skill gating, авторизация, подтверждение пользователя, идемпотентность, выполнение 72 инструментов, аудит и остановка ресурсов. Файл содержит примерно 1,230 строк и 76 KB. Это реальная точка связности, но её нельзя дробить так, чтобы потерять единую точку контроля безопасности.

**EN.** `ToolRegistry` is more than a tool catalog. One class currently combines provider construction, 72 JSON schemas, skill gating, authorization, user approval, idempotency, execution of 72 tools, audit, and resource shutdown. The file is about 1,230 lines and 76 KB. It is a genuine coupling point, but it must not be split in a way that loses the single security enforcement boundary.

## 2. Inventory of 72 schemas / Инвентаризация 72 схем

The following grouping accounts for every schema name found in the audited source exactly once.

| Domain module | Count | Tool names |
|---|---:|---|
| `system` | 2 | `get_current_datetime`, `calculate` |
| `notes` | 2 | `create_note`, `search_notes` |
| `tasks` | 3 | `create_agent_task`, `list_agent_tasks`, `create_reminder` |
| `windows` | 18 | `open_application`, `open_known_folder`, `open_path`, `create_directory`, `write_file`, `list_windows`, `focus_window`, `minimize_window`, `maximize_window`, `restore_window`, `inspect_window_controls`, `set_desktop_text`, `activate_desktop_control`, `click_desktop_control`, `press_desktop_key`, `desktop_agent_status`, `desktop_observe`, `desktop_act` |
| `browser` | 8 | `open_url`, `open_controlled_browser`, `navigate_controlled_browser`, `inspect_controlled_browser_page`, `list_controlled_browser_elements`, `fill_controlled_browser_field`, `click_controlled_browser_link`, `click_controlled_browser_button` |
| `agent` | 5 | `create_agent_plan`, `inspect_agent_plan`, `resolve_agent_plan_step`, `execute_agent_plan`, `cancel_agent_plan` |
| `developer` | 9 | `list_workspace_files`, `read_workspace_file`, `search_workspace_text`, `check_python_syntax`, `workspace_git_status`, `workspace_git_diff`, `run_workspace_tests`, `get_workspace_directory`, `set_workspace_directory` |
| `video` | 7 | `video_engine_status`, `get_explainer_video_guide`, `create_explainer_video_project`, `write_explainer_video_project_file`, `render_explainer_video`, `inspect_explainer_video_project`, `list_explainer_video_projects` |
| `figma` | 6 | `figma_engine_status`, `figma_rest_get_file`, `figma_get_document_summary`, `figma_create_frame`, `figma_create_text`, `figma_create_rectangle` |
| `google` | 6 | `google_workspace_status`, `google_workspace_connect`, `google_calendar_list_events`, `google_calendar_create_event`, `gmail_search_messages`, `gmail_create_draft` |
| `photoshop` | 4 | `photoshop_engine_status`, `photoshop_create_document`, `photoshop_add_text_layer`, `photoshop_save_document` |
| `skills` | 2 | `list_skills`, `set_skill_enabled` |
| **Total** | **72** | **12 domain groups; no missing or duplicate names in the inventory** |

## 3. Preserve the central security pipeline / Сохранить единый security pipeline

The following sequence must remain centralized in the Core-owned facade (or in a single extracted execution gateway):

1. Validate argument container and reject unknown tool names (default-deny allow-list).
2. Resolve skill ownership and reject disabled skills.
3. Call the one authoritative `SecurityManager.authorize_tool()` at execution time.
4. Return approval-required without executing the domain action; preserve the one-time approval flow.
5. Calculate the canonical call fingerprint and deduplicate completed side effects.
6. Dispatch to exactly one domain handler.
7. Record the final audit result exactly once and cache the completed result.
8. Keep shutdown ownership explicit for browser/Figma/other managed resources.

**Never** let a domain module authorize itself, accept an approval claim from a model/client, write a second audit trail that conflicts with the central one, or bypass the central idempotency check.

## 4. Target package / Целевая структура пакетов

Proposed target (names are a proposal, not yet created):

```text
app/core/tool_registry.py             # compatibility facade + security gateway
app/core/tool_domains/
  contracts.py                        # ToolDefinition, ToolContext, handler protocol
  schemas/
    system.py
    notes.py
    tasks.py
    windows.py
    browser.py
    agent.py
    developer.py
    video.py
    figma.py
    google.py
    photoshop.py
    skills.py
  handlers/
    system.py
    notes.py
    tasks.py
    windows.py
    browser.py
    agent.py
    developer.py
    video.py
    figma.py
    google.py
    photoshop.py
    skills.py
```

A domain handler receives only the dependencies it needs. Do not pass the entire ToolRegistry or unrestricted application service graph to every handler. For example, a notes handler needs the note repository/database port; a Google handler needs the Google adapter; a Windows handler needs the bounded Windows automation adapter.

## 5. Migration sequence / Порядок миграции

| Stage | Change | Required evidence |
|---|---|---|
| T0. Baseline | Capture the exact ordered schema-name list and existing dispatch coverage. | Snapshot test for all 72 names, uniqueness, order and one-to-one handler coverage. |
| T1. Schema extraction | Move schema literals into domain schema modules; concatenate them in the exact existing order. No handler or authorization changes. | Exact schema parity test comparing the old ordered definitions to the new provider output; JSON-schema validation. |
| T2. Execution contracts | Add narrow `ToolContext` and handler protocol; retain the central authorization/idempotency/audit facade. | Contract tests for missing handler, unknown tool, denied tool, approval-required and successful call. |
| T3. Low-risk handlers | Extract system, notes, tasks and read-only skills/developer handlers first. | Existing behavior and result-shape parity tests. |
| T4. Platform handlers | Extract Windows, browser, Google, Figma and Photoshop handlers. | Permission, path, SSRF/network, OAuth and external-side-effect regression tests. |
| T5. Managed workers | Extract Video/DeskDive lifecycle calls behind existing EngineManager contracts. | Worker readiness, cancellation, timeout, failure isolation and shutdown tests. |
| T6. Thin facade | Reduce ToolRegistry to definitions aggregation, central security pipeline, dispatch, audit and lifecycle coordination. | Full regression suite + Windows end-to-end acceptance. |

## 6. Non-negotiable compatibility gates / Обязательные условия совместимости

- Keep the exact existing 72 tool names and their public JSON argument schemas unless a separately reviewed API migration is approved.
- Preserve schema order because the LLM receives the ordered definitions list.
- Preserve one SecurityManager authority and current default-deny behavior.
- Preserve approval semantics, audit event names, correlation IDs and idempotency fingerprint inputs.
- Preserve result payload shapes and user-visible Russian messages unless covered by a deliberate product change.
- Preserve skill enable/disable enforcement before domain execution.
- Preserve current `ToolRegistry.definitions()`, `execute()` and `shutdown()` compatibility for AgentRuntime and ToolRegistry consumers.
- Do not split all 12 domains in one PR. Each extraction is independently reviewable and testable.

## 7. Verification status / Статус проверки

- Static inventory: **72 unique schema names mapped to 12 domains**.
- Runtime changes: **none**; the new contract types are not wired into ToolRegistry.
- Canonical schema baseline: `tests/fixtures/tool_registry_schemas.json` captures all 72 complete function definitions in their current order, including descriptions, parameters, required fields, enums and additional-properties rules.
- Regression test: `test_tool_registry_definitions_match_canonical_schema_baseline` compares `ToolRegistry.definitions()` with that exact baseline and checks the 72-name uniqueness/order invariants.
- Dispatch coverage test: `test_every_registered_tool_has_an_explicit_dispatch_branch` parses the `ToolRegistry.execute()` AST and verifies that every schema name has an explicit equality or grouped-membership dispatch branch, with no orphan handlers.
- Tests: **authored but not run**; runtime parity, handler parity and security regression suites remain required before extraction.
- Security: the central execution pipeline was inspected; this document does not claim a complete security audit of every tool handler.

## 8. Source / Источник

- `app/core/tool_registry.py` — constructor/schema definitions, `definitions()`, central `execute()` authorization/idempotency/audit flow, and `shutdown()`.
- `app/core/security.py` — authoritative tool authorization and approval policy.
- `app/core/skill_registry.py` — skill ownership and enabled-state checks.


## 9. C1 contract types / Типы контракта C1

Implemented in `app/core/tool_domains/contracts.py`: frozen `ToolCall` and `ToolContext`, structural `ToolHandler` and `ToolDomain` protocols, plus narrow cancellation and domain-event publisher ports. Focused tests are in `tests/test_tool_domain_contracts.py`. These tests have been authored but not run. Handler-specific dependencies are injected into handler instances through narrow domain interfaces rather than placed in a generic service-locator context.
