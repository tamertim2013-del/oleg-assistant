# Oleg — Functional Development Blocks / Функциональные блоки разработки

**Дата актуализации / Updated:** 2026-12-29  
**Repository:** `tamertim2013-del/oleg-assistant`

Статусы отражают код и открытые PR на GitHub, а не субъективную оценку готовности продукта. Draft PR не считаются интегрированными и принятыми.

| Block | Scope / Состав | Status | Next acceptance gate |
|---|---|---|---|
| A. Core & orchestration / Ядро и оркестрация | Central agent, task DAG, event bus, workflow engine, composition root | 🟡 Foundations exist; composition-root PR #24 remains Draft | Wire one end-to-end task through the real desktop app |
| B. Models & resources / Модели и ресурсы | Ollama, model profiles, lifecycle, RAM/VRAM/CPU scheduling, cross-process coordination | 🟡 Phases 6A–6E documented; 6F PR #45 and 6G PR #46 are Draft | CI, Windows multi-process acceptance, composition-root wiring |
| C. Memory & knowledge / Память и знания | Persistent memory, knowledge graph, retrieval, reminders | 🟡 Knowledge Graph PR #16 and integration PR #19 remain Draft | Persist, retrieve, update, and visualize one knowledge item end-to-end |
| D. Tools & computer / Инструменты и компьютер | Typed tool contracts, security broker, Windows UIA-X, browser, Android companion | 🟡 PRs #22, #27, #28, #41 remain Draft | Safe Windows action with approval, audit, and recovery |
| E. Skills & self-development / Навыки и саморазвитие | Skill lifecycle, authoring, validation, versioning, approval before install | 🟡 Skills lifecycle PR #29 remains Draft | Create, test, review, approve, install, rollback a skill |
| F. Multimodal / Мультимодальность | Voice, STT/TTS, Video Agent, Figma/Photoshop, documents and screen understanding | 🟡 Video PRs #32/#43 and Figma PRs #33–#40 remain Draft | End-to-end local Windows workflow with exported artifact and QA |
| G. UI & interaction / Интерфейс | Windows UI, task center, status timeline, voice particle cloud, memory/tools/skills views | 🟡 Product requirements exist; integration/acceptance remains | Connect UI actions and live runtime state to the central agent |
| H. Reliability & security / Надёжность и безопасность | Tests, audit, policy, backups, permissions, telemetry, crash recovery | 🟡 Foundations and security PRs exist; full acceptance pending | Full CI + Windows regression + security acceptance |
| I. Build & release / Сборка и выпуск | Oleg.exe, installer, AppData migration, updates, diagnostics, release package | 🟡 Not accepted as an integrated release | Reproducible Windows build, install/upgrade/uninstall and smoke test |

## Parallel execution / Параллельное выполнение

1. **B + H:** stabilize shared model/resource scheduling, tests, Windows multi-process acceptance.
2. **A + D:** connect the Core composition root to the real Windows execution gateway.
3. **C + E:** integrate knowledge retrieval and governed skill lifecycle through typed tools.
4. **F + G:** connect Video/Figma/voice capabilities to the same task/workflow runtime and UI.
5. **I:** package only after the integrated runtime passes the release gates.

## Rules / Правила

- Each interdependent stream uses a dedicated branch and Draft PR.
- Create and verify a backup branch before modifying a stream.
- Do not merge, rebase, retarget, or change existing PR bases without explicit approval.
- A written test is not a passed test. Report CI, Windows runtime, and manual acceptance separately.
- Do not mark a feature complete until it is wired into the product path and accepted.
- Keep RU/EN docs and report blockers honestly.

## Current MVP exit criteria / Критерии выхода в MVP

- Oleg.exe starts reliably on Windows and exposes the central task interface.
- One user goal is planned, executed through approved tools, verified, and reported.
- Local Qwen/Ollama selection respects measured RAM/VRAM and active work across processes.
- Memory and skills are persisted and governed by approval/policy.
- Windows, browser, files, and terminal operations are auditable and recoverable.
- Voice and at least one multimodal workflow complete end-to-end.
- CI and Windows acceptance are green; install/update/rollback are documented.
