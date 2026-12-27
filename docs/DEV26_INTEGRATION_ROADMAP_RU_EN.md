# DEV26 — Integration Roadmap / План интеграции

**Status / Статус:** planning baseline; no implementation claim.  
**Branch / Ветка:** `dev/4.3.0-dev26-integration-roadmap`  
**Release target / Цель релиза:** Oleg 4.3.x MVP candidate → verified MVP only after all release gates pass.

This document is an execution backlog, not a declaration that the listed capabilities are complete.  
Этот документ — рабочий план, а не заявление о готовности перечисленных возможностей.

## 1. Current verified baseline / Подтверждённая база

- The repository contains the dev23-derived dispatcher/UI baseline, dev25 architecture documents, EngineManager work, shutdown coordination, Windows CI and the 4.3.0 candidate workflow.
- The MVP integration branch is based on dev25/dev23 lineage. It does **not** contain the unpublished local dev24 implementation unless a later, explicit import commit proves otherwise.
- A successful CI test run proves only the checks executed by that workflow. A successful PyInstaller job proves packaging, not successful application startup or end-to-end operation.
- Video Agent and DeskDive work exists in a separate local dev24 working tree and must be reconciled, reviewed, ported and tested before it can be counted as repository functionality.
- Windows GUI/E2E validation requires the user's Windows workstation. Android support requires a real device validation pass.

## 2. Workstream A — Reconcile and import dev24 / Сверка и перенос dev24

**Priority:** P0 — release blocker.

1. Obtain the exact dev24 source snapshot and its commit/tree identity; do not reconstruct it from memory or documentation.
2. Compare dev24 against the current integration branch. Produce a file-level inventory: add, modify, conflict, obsolete, generated/runtime asset.
3. Import only reviewed source files. Preserve current dispatcher, authorization, EngineManager and shutdown invariants unless a documented change is approved.
4. Reconcile `app/core/tool_registry.py`, security policy registration, app startup wiring, settings and UI entry points.
5. Review every third-party dependency and license. Pin versions and document upstream commit/tag.
6. Add migration notes and a bilingual import report with conflict decisions.

**Acceptance:** reproducible import commit; no unexplained file loss; full tests pass; source and dependency/license inventory is published.

## 3. Workstream B — Portable runtime and packaging / Переносимые ресурсы и упаковка

**Priority:** P0 — release blocker.

- Replace absolute-path assumptions in the Video Agent virtual environment and runtime discovery with a deterministic app-relative resource layout.
- Define development vs frozen-app resource resolution. No dependency may silently fall back to a developer's local `D:\` path or Python installation.
- Package or provision the required Node runtime, FFmpeg, DeskDive executable, video Python environment, explainer-video source and required model assets under explicit licensing and size rules.
- Add startup preflight diagnostics: required/missing resource, resolved path, version, architecture and remediation.
- Add archive manifest and SHA256 generation; verify archive contents after creation.
- Test from a clean Windows account or clean VM, not only the build runner.

**Acceptance:** clean-machine preflight passes; no developer-specific absolute paths; EXE starts; packaged feature smoke tests pass; archive integrity and hashes verified.

## 4. Workstream C — Engine contract and lifecycle / Контракт движков и жизненный цикл

**Priority:** P0/P1.

- Keep one orchestrator and one persistent task dispatcher. Engines are capability providers, not independent schedulers.
- Validate engine manifests against the repository JSON Schema before registration.
- Register engines explicitly from trusted, packaged code. Do not execute arbitrary manifest paths or dynamically load untrusted code.
- Connect lifecycle to application startup/shutdown through queued UI-safe signals; never block the Qt UI thread on engine startup or shutdown.
- Define startup timeout, cancellation, health-check cadence, degraded optional-engine behavior and required-engine failure behavior.
- Add concurrency tests for start/stop races, duplicate calls, partial startup, timeout, app close and worker completion.
- Preserve authorization at execution time; a plan or queued task is not authorization.

**Acceptance:** lifecycle matrix tests cover all states; UI remains responsive; shutdown does not close dependencies while workers are alive; optional engine failure does not disable unrelated capabilities.

## 5. Workstream D — Desktop Agent / Агент управления Windows

**Priority:** P1.

- Integrate DeskDive behind a narrow adapter and explicit capability policy.
- Separate observation from action. Observation may return screenshots/UI tree; action calls must be permission-checked immediately before execution.
- Add target validation, foreground-window checks, action timeout, cancellation and post-action observation.
- Treat user mouse/keyboard intervention as an immediate automation stop signal.
- Require confirmation for destructive, external, financial, publication, deployment or otherwise irreversible actions.
- Add deterministic mock tests and a Windows-only smoke suite; do not use live user data in CI.

**Acceptance:** observe → plan → act → verify scenario passes on Windows; stop-on-user-intervention is tested; denied actions are proven not to execute.

## 6. Workstream E — Video Agent / Видеоагент

**Priority:** P1.

- Integrate the explainer-video engine as an optional capability with explicit health and dependency checks.
- Pipeline: brief → script → scene plan → motion project → local TTS → word alignment → captions → render → QA → export.
- Define stable project/output locations and a machine-readable render manifest.
- Verify audio/video duration, audio presence, frame extraction, subtitle timing, output codecs and non-empty deliverables.
- Add cancellation and resumable checkpoints only at safe, idempotent boundaries.
- Add a small deterministic fixture project for CI; keep expensive model/render tests in an opt-in Windows integration suite.

**Acceptance:** fixture render produces MP4, SRT, poster and source project; QA report is saved; missing optional dependencies produce actionable degraded status rather than application-wide failure.

## 7. Workstream F — User-facing integration / Интеграция в интерфейс

**Priority:** P1.

- Expose Desktop Agent and Video Agent status, capability availability and actionable diagnostics in the Tools/Skills UI.
- Provide task-level progress, current step, cancellation and safe resume semantics through the existing dispatcher.
- Keep CRUD controls consistent across Tasks, Reminders, Memory, Tools, Skills and Plugins.
- Do not display a capability as available merely because its tool name is registered; require successful preflight/health state.
- Keep speech output optional and preserve the user's voice interaction preferences.

**Acceptance:** UI state matches backend state; unavailable capabilities explain why; task controls operate on the persistent task record.

## 8. Workstream G — End-to-end acceptance / Сквозная приёмка

**Priority:** P0 before release.

Required scenarios:
1. Start app → preflight → chat response → close/reopen without orphaned workers.
2. Create/edit/delete task → queue → execute → cancel at safe boundary → inspect persisted result.
3. Create/edit/delete reminder → verify timezone round-trip and displayed local time.
4. Desktop observe → user-approved action → post-action verification → user-intervention stop.
5. Video fixture → render → audio/subtitle/frame QA → export manifest.
6. Tool/engine failure → capability becomes degraded → unrelated chat/task capability remains usable.
7. Unauthorized dangerous action → blocked before side effect.
8. Clean-install upgrade/restart → settings and task database preserved.

For each scenario record: environment, commit, steps, expected result, actual result, evidence, status and known limitation.

## 9. Workstream H — Android companion / Android-компаньон

**Priority:** P2; not part of a Windows-only MVP claim.

- Define supported Android scope separately from desktop parity.
- Specify authenticated local/remote transport, pairing, revocation, offline behavior and permission boundaries.
- Implement only after the desktop task protocol and capability API are stable.
- Validate on a physical Android device and document OS/device versions.

**Acceptance:** physical-device test report. Until then Android is planned, not supported.

## 10. Release gates / Блокирующие критерии релиза

| Gate | Required evidence | Status |
|---|---|---|
| Source reconciliation | Reviewed dev24 import commit and conflict report | NOT STARTED |
| Portable runtime | Clean-machine resource preflight | NOT STARTED |
| Windows package | EXE + archive + SHA256 + integrity test | CANDIDATE ONLY |
| Application startup | Real startup smoke test on clean Windows | NOT VERIFIED |
| Desktop E2E | Observe/action/verify/stop evidence | NOT VERIFIED |
| Video E2E | MP4/SRT/poster/source + QA manifest | NOT VERIFIED |
| Engine lifecycle | Lifecycle/concurrency test matrix | PARTIAL |
| Core regressions | Full CI test suite on current head | RUNNING / MUST RECHECK |
| Security | Permission and side-effect tests | PARTIAL |
| Android | Physical-device report | NOT STARTED |

A gate may move to PASS only when its evidence is linked from the repository. CI green alone cannot close a manual GUI or physical-device gate.

## 11. Execution order / Порядок выполнения

1. Freeze and identify the exact dev24 source snapshot.
2. Import and reconcile dev24; run static checks and full tests.
3. Make runtime assets portable and update the PyInstaller spec.
4. Finish EngineManager/dispatcher/UI lifecycle integration.
5. Integrate and test Desktop Agent and Video Agent.
6. Add/complete E2E and security acceptance scenarios.
7. Build clean Windows candidate; inspect warnings and run startup/feature smoke tests.
8. Complete user-workstation validation; publish release evidence and concept comparison.
9. Plan Android as a separate milestone.

## 12. Bilingual maintenance rule / Правило двуязычного сопровождения

All project-facing documentation, issue descriptions, pull-request descriptions and release notes must be maintained in Russian and English. Both language versions must remain semantically aligned.
