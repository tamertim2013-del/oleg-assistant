# Oleg Windows MVP — Phase 2 Evidence Audit / Аудит подтверждений, этап 2

**Audit date / Дата аудита:** 2027-01-03  
**Candidate / Кандидат:** PR #150, `1c3e1c4c5f6cf4695402cfabbf92a4981d4f8d3d`  
**Scope / Объём:** frozen Windows MVP requirements R1–R11 (100 weighted points).  
**Purpose / Цель:** convert the phase-1 source inventory into a candidate-specific evidence map, expose integration boundaries, and define the remaining acceptance sequence. This is an evidence audit, **not** a weighted completion score.

## Executive result / Итог

The exact PR #150 candidate has passed its Linux source suite (848 passed, 10 skipped, 2 warnings), its Windows full source suite, and the isolated Windows transactional rollback/recovery acceptance. The Windows packaging job has also passed DeskDive runtime verification, Video Agent runtime provisioning and packaged render smoke tests, frozen application startup, Inno Setup compiler setup, and compilation of `setup.exe` plus SHA-256.

At the time of this audit, the cross-version upgrade acceptance is still running. Setup install/uninstall, final executable/archive/hash verification, and artifact upload have not yet been observed as completed. Therefore R9 is **partially verified and remains the immediate release gate**.

The remote target PC has not been used for this candidate. Target-PC acceptance is **not demonstrated**.

## Evidence rules / Правила доказательств

1. A source file or authored test proves that a capability is represented in the candidate; it does not prove runtime acceptance.
2. A passing test suite proves only the assertions actually executed by that run.
3. CI packaging on a hosted Windows runner does not substitute for installation and live operation on the user's Windows PC.
4. Evidence from a separate Draft PR is recorded as a dependency, not silently attributed to PR #150.
5. No weighted R1–R11 percentage is assigned until every exit criterion is mapped to a unique canonical implementation and evidence item. Avoid double-counting shared modules and tests.

## Requirement-by-requirement audit / Аудит по требованиям

| ID / Weight | Candidate source and test inventory | Exact candidate evidence | Remaining exit criteria |
|---|---|---|---|
| **R1 — Windows app/UI/startup (8)** | `app/` desktop composition and UI; `tests/test_ui_layout.py`, `tests/test_web_ui.py`, `tests/test_webui_hologram.py`, `tests/test_main_window_model_filter.py`, `tests/test_first_run_setup_ui_contract.py`. | PR #150 run [#53352615713](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53352615713): Windows full source suite passed; frozen Windows application startup smoke passed in the packaging job. | Interactive usability, clean-profile first run, graceful shutdown/relaunch and display/audio behavior on target PC. |
| **R2 — Local model routing/chat (8)** | `app/core/ollama_client.py`, `ollama_provisioner.py`, `ollama_windows_installer.py`; `tests/test_ollama_client.py`, `test_ollama_provisioner.py`, `test_ollama_windows_installer.py`. | Source tests passed on the exact PR #150 head as part of run #53352615713. | Discover and run the actual local Qwen model on target PC; verify inference, routing, timeout, model-unavailable recovery and real chat UI. |
| **R3 — Autonomous execution and recovery (12)** | `app/core/agent_runtime.py`, `agent_dispatcher.py`, `agent_orchestrator.py`, `task_engine.py`, `task_spec.py`; `tests/test_agent_runtime.py`, `test_agent_dispatcher.py`, `test_agent_orchestrator.py`, `test_continuous_execution.py`, `test_task_engine.py`, `test_task_dependency_guardrails.py`, `test_tool_execution_recovery.py`. | Exact-head Windows and Linux source validation passed in #53352615713. | One integrated multi-step task with real model/tool calls, pause/resume/cancel, app restart, checkpoint recovery, idempotency and resource limits. |
| **R4 — Security, approvals and tool gateway (10)** | Candidate security foundation: `app/core/security.py`; related tests `tests/test_security.py`, tool execution and extension registry tests. Separate follow-up branches: PR #147 Execution Gateway and PR #156 Skills & Plugins migration hardening. | PR #150 source suite passed. Separately, PR #147 exact-head CI #53345894282 passed 525 tests on each OS; PR #156 CI #53345567899 passed 511 tests on each OS. These are **separate Draft PRs**, not proof that their changes are integrated into PR #150. | Reconcile the gateway and extension-security PRs into one canonical candidate; run full end-to-end authorization, approval UX, audit and default-deny tests on that same integrated SHA; target-PC UX acceptance. |
| **R5 — Knowledge Core/RAG/mind map (10)** | `app/core/knowledge_core.py`, `knowledge_graph.py`, `knowledge_backup.py`, `knowledge_extraction.py`; `tests/test_knowledge_core.py`, `test_knowledge_graph.py`, `test_knowledge_backup.py`, `test_knowledge_extraction.py`, `test_semantic_knowledge_extractor.py`. | Exact-head source suite passed in #53352615713. | Validate interactive graph navigation/editing, source provenance and privacy, useful RAG retrieval, conflict review, backup/restore and restart behavior in the integrated UI on target PC. |
| **R6 — Voice input/output (8)** | `app/core/voice.py`, `speech_output.py`; `tests/test_voice.py` and voice/output-related tests. | Voice-related source tests are included in the exact-head Windows/Linux suites. PR #150 packaging installs the application dependency set. | Confirm packaged GigaAM v4 primary + Whisper fallback, microphone capture, optional Piper playback, device selection, interruption and real audio quality on target PC. |
| **R7 — Desktop/browser automation (10)** | `app/core/desktop_automation.py`, `windows_control.py`; `tests/test_desktop_automation.py`, `test_windows_control.py`, `test_uiax_engine.py`. | In #53352615713, DeskDive runtime verification and MCP initialize/tool discovery passed in the Windows packaging job. | Execute a real desktop/browser workflow with visible progress, authorization, interruption, recovery and independent outcome verification on target PC. |
| **R8 — Video Agent (8)** | Video Agent runtime and render workers; `tests/test_video_agent.py`, `test_video_agent_foundation.py`, `test_video_process_worker.py`, `test_video_render_worker.py`, `test_video_rendering.py`, workflow and scenario tests. | #53352615713 passed pinned runtime provisioning, encoder patch verification, pre-package render smoke, packaged runtime verification and packaged render smoke. | Validate request-to-render workflow, output QA/correction, approval and resource governance in the full Oleg runtime; target-PC playback/export acceptance. |
| **R9 — Setup/update/rollback/uninstall (15)** | `Oleg_Setup.iss`, `scripts/windows/Transactional-Install.ps1`, `Setup-HealthCheck.ps1`, `tests/test_transactional_installer_windows.py`, `tests/test_windows_installer_contract.py`, `tests/windows/Test-TransactionalInstall.ps1`. | #53352615713: isolated transactional rollback/recovery passed; `setup.exe` + SHA-256 compilation passed. Cross-version upgrade was **in progress** at audit time. | Pass cross-version upgrade; silent install and uninstall; preserve user data; verify `Олег.exe`, installer and archive hashes; upload and inspect artifact; then target-PC install/upgrade/rollback. |
| **R10 — Local data integrity/diagnostics/resources (6)** | `app/core/database.py`, `knowledge_backup.py`, resource/process coordination; `tests/test_database_migrations.py`, `test_knowledge_backup.py`, `test_knowledge_backup_scheduler.py`, `test_tool_execution_recovery.py`. | Exact-head source suite passed; transactional installer rollback/recovery acceptance passed in #53352615713. | Full integrated migration/backup/restore, concurrent process lock contention, resource ceilings, crash/restart and user-data preservation under realistic Windows load. |
| **R11 — MVP integrations (5)** | `app/core/knowledge_integrations.py` and provider adapters; `tests/test_google_workspace.py`, `test_google_sheets.py`, `test_knowledge_integrations.py`. | Adapter contract tests are included in the exact-head source suite. | Live OAuth consent, real provider smoke tests for integrations retained in Windows MVP, least-privilege scope verification, revocation and failure handling. |

## Dependency and integration boundary / Границы интеграции

The following work is valuable but must remain separately attributed until reconciled:

- **PR #147 — Execution Gateway:** independent Draft branch; exact-head Linux/Windows CI passed 525 tests each. Its live authorization-before-cache regression must be carried into the canonical integration candidate.
- **PR #156 — Skills & Plugins:** independent Draft branch; exact-head Linux/Windows CI passed 511 tests each. Its legacy enablement migration restriction must be carried into the canonical candidate.
- **PR #152 — Progress register and roadmap:** documentation branch; its weighted requirement model is the scoring contract. This audit is candidate-specific to PR #150 and does not rewrite or supersede that PR.

No branch should be merged wholesale solely because its isolated CI is green. Reconcile dependencies, inspect overlap, run the combined suite, and preserve Draft status until the integration chain is green.

## Next acceptance sequence / Следующая последовательность приёмки

1. Complete PR #150 cross-version upgrade acceptance. If it fails, preserve the diagnostic logs and fix the root cause before continuing.
2. Complete silent install/uninstall and explicitly verify user-data preservation.
3. Verify the frozen `Олег.exe`, installer and archive SHA-256 values; upload the candidate artifact and record its URL, size and hashes.
4. Reconcile PR #147 and PR #156 into the same integration candidate; run exact-head Linux and Windows CI again.
5. Re-run the R1–R11 mapping against that single canonical SHA, deduplicate shared criteria and calculate implementation and CI scores independently using the frozen weights.
6. When the remote Windows PC is online, run the target-PC acceptance matrix: install/upgrade, clean profile, local model, voice, mind map, desktop/browser workflow, long-running task recovery, diagnostics and uninstall/data retention.

## Current decision / Текущее решение

**Candidate status: Windows feature candidate under acceptance; not a release.**  
**R9 installer gate: partially verified; cross-version and install/uninstall gates remain open.**  
**Target-PC acceptance: not demonstrated.**  
**Weighted MVP score: intentionally not assigned in this phase.**

The next audit revision should update this file only from observed run results and the exact integrated candidate SHA.
