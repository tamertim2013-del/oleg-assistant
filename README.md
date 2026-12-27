# Олег / Oleg AI — локальный исполнительный ИИ-агент

**Основная платформа / Primary platform:** Windows 11 x64  
**Технологии / Stack:** Python 3.12, PySide6, HTML/CSS/JavaScript, SQLite, Ollama  
**Текущая рабочая ветка / Current work branch:** `dev/4.3.0-dev29-video-agent-full`

Олег — локальный desktop-агент, который принимает поручения на естественном языке, уточняет недостающие требования, строит проверяемые планы, выполняет действия через разрешённые инструменты и проверяет результат. / Oleg is a local desktop agent that accepts natural-language tasks, clarifies missing requirements, creates verifiable plans, acts through approved tools and verifies outcomes.

## Возможности проекта / Project capabilities

- **Agent Runtime:** planning, task orchestration, checkpoints, persistent task state and safe cancellation.
- **Tools & security:** allow-listed tools, permission checks, approval gates and action audit.
- **Desktop & browser:** Windows automation and browser workflows, subject to platform and application support.
- **Memory & productivity:** local SQLite data, notes, tasks and reminders.
- **Voice:** GigaAM v4 primary STT, Whisper Small fallback; optional local speech output using RHVoice SAPI5 with Piper fallback. Silero remains an experimental, inactive candidate.
- **Workspace UI:** PySide6 host with HTML/CSS/JavaScript UI, Qt WebEngine and QWebChannel.
- **Skills:** modular skill catalog; specialized engines are integrated and verified independently.

## Архитектурный принцип / Architecture principle

Python/PySide6 remains the control plane. Optional engines must have explicit manifests, lifecycle and health checks, bounded permissions, timeouts, cancellation and graceful degraded mode. An optional engine failure must not disable chat, memory or the core workspace.

## Статус веток / Branch status

- `dev/4.2.0-dev23-dispatcher-ui` — published development baseline with persistent task dispatcher and task UI.
- `dev/4.2.0-dev24-video-desktop-agents` — local development work reported to include DeskDive Desktop Agent and Video Agent. This branch is **not yet published**; its exact source state must be imported and reviewed before it can be treated as the GitHub baseline.
- `dev/4.2.0-dev25-architecture-hardening` — documentation and architecture preparation branch created from published dev23. It is **not a release build** and does not yet contain the unpublished dev24 implementation.
- `dev/4.3.0-mvp-integration` — MVP integration candidate with dispatcher/engine lifecycle hardening and coordinated shutdown. It remains a separate integration baseline and is **not a complete MVP or release build**.
- `dev/4.3.0-dev29-video-agent-full` — published Draft PR #15 based on DEV28. It contains the Video Agent, pinned `blen-labs/explainer-video` submodule, RHVoice SAPI5 → Piper speech output and pinned runtime provisioning. Local tests: **253 passed, 2 skipped**. Node.js 26.15.1, FFmpeg 9.1 shared LGPL and Canvas 1.2.1 were provisioned; silent and narrated Video Agent smoke renders passed locally, including a narrated render through the frozen app's _internal runtime. Windows CI #96 passed **255 tests**, provisioned and verified the runtime, passed DeskDive MCP and pre-/post-package Video Agent render checks, built the frozen EXE, verified packaged assets and documentation, included the bilingual concept comparison and uploaded [latest feature candidate #17973681337](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52102437992/artifacts/17973681337). Inner ZIP SHA-256: `DBB3B038A850DE1AED9640B7532C635BB1E05B83D68822A6D97E2AD09A6288CC`; GitHub artifact digest: `sha256:acbb509798cb1ed3e744a19c2f6de2ca6ce101ea923975d1c01f5cca25761e07`; expires 2027-01-03. RHVoice installation was not completed because UAC elevation was cancelled; Piper fallback was verified. DeskDive read-only screenshot capture is confirmed on the target PC, but the active browser semantic tree is truncated and no desktop_act was performed. The HTML Security page now exposes one-time Approve/Reject controls; the live Notepad workflow is staged and awaits the user's approval. PR remains Draft.

## Текущие задачи / Current priorities

- `docs/MVP_SCOPE_AND_RELEASE_GATES_RU_EN.md` — consolidated MVP feature inventory and hard release gates.
- `docs/EVENING_WINDOWS_MVP_TEST_RU_EN.md` — bilingual Windows evening test checklist and evidence record.
- The published MVP integration line produces a Windows x64 **core candidate** ZIP; it is not the full MVP package. DEV29's CI #96 provides a separate [Windows Video Agent feature candidate](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52102437992/artifacts/17973681337) with pinned Node 26, LGPL FFmpeg, Canvas, the bilingual concept comparison, pre- and post-package render smokes and frozen-EXE smoke. It is still not the complete Oleg MVP. Narrated local rendering, including through the packaged _internal runtime, is verified; clean-machine narrated voice, RHVoice, full Desktop Agent E2E and Android acceptance remain open.
- Опубликованная ветка MVP integration собирает ZIP **core candidate** для Windows x64, но это ещё не полный MVP. CI #96 для DEV29 сформировал отдельный [Windows feature candidate Video Agent](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52102437992/artifacts/17973681337) с Node 26, LGPL FFmpeg, Canvas, двуязычным сравнением концепции, проверенным беззвучным рендером и smoke запуска frozen EXE. Это всё ещё не полный MVP Олега. Локальный рендер с озвучкой, включая запуск через packaged _internal runtime, проверен; озвученный сценарий на чистой машине, RHVoice, полный Desktop Agent E2E и Android-приёмка остаются незавершёнными.
- [MVP delivery issue](https://github.com/tamertim2013-del/oleg-assistant/issues/6) — end-to-end implementation and tested handoff tracker.

1. Validate narrated Video Agent and Python voice runtime on a clean Windows profile; confirm models and first-run setup.
2. Install and validate RHVoice only after explicit UAC approval; compare Russian voice quality and cancellation.
3. Complete Desktop Agent observe → approve → act → verify, interruption and recovery E2E.
4. Finish and validate finance/Sheets, mail/calendar, browser, Figma and Photoshop workflows.
5. Implement and test the Android companion on a real device.
6. Run the full release acceptance matrix before removing Draft status or calling Oleg an MVP.

See:
- `docs/DEV24_ARCHITECTURE_AUDIT_RU_EN.md` — provisional dev24 architecture audit.
- `docs/DEV25_PLAN_RU_EN.md` — dev25 hardening plan.
- `docs/DEV25_ACCEPTANCE_MATRIX_RU_EN.md` — release acceptance matrix.
- `docs/AUTONOMOUS_EXECUTOR_ROADMAP_RU.md` — autonomous execution roadmap.
- `docs/architecture/ENGINE_CONTRACT_RU.md` — optional engine contract (API 1.1).
- `docs/architecture/engine-manifest-v1.schema.json` — JSON Schema for engine manifests.
- [Issue #3](https://github.com/tamertim2013-del/oleg-assistant/issues/3) — dev24 source import and verification blocker.
- `docs/DEV23_CORE_AUDIT_RU_EN.md` — static review of dispatcher lifecycle, shutdown, concurrency and security invariants.
- `docs/ENGINE_MANAGER_DESIGN_RU_EN.md` — isolated EngineManager lifecycle implementation and integration constraints.
- `docs/ENGINE_MANAGER_INTEGRATION_RU_EN.md` — concrete composition-root, single-dispatcher and shutdown integration map.
- [Issue #4](https://github.com/tamertim2013-del/oleg-assistant/issues/4) — dispatcher lifecycle and concurrency hardening.

## Сборка и проверки / Build and validation

Builds must be performed on Windows using the repository's pinned Python/runtime dependencies. Do not treat a successful unit-test run as proof that a packaged executable contains all optional engine assets. Release validation must include a clean PyInstaller one-folder build, launch from the packaged directory without a source checkout, Desktop Agent smoke tests and a real Video Agent MP4/SRT fixture.

Exact build instructions, test counts, hashes and artifact links belong to version-specific release notes. Do not reuse historical dev5/dev6 test results as evidence for newer builds.

## Безопасность / Security

Never commit user databases, browser profiles, tokens, passwords, local models, virtual environments, build/dist folders or personal data. Treat web pages and external files as untrusted input. Dangerous, external or irreversible actions require explicit approval. Physical user input takes priority over desktop automation. Never add cryptocurrency mining or idle-compute monetization.

---

# Русский / English documentation policy

Project-facing documentation, release notes, issues, pull requests and architecture records must be maintained in Russian and English. Keep both language versions aligned.
## DEV29 handoff / Передача DEV29

- User instructions / Инструкция: `docs/DEV29_USER_HANDOFF_RU_EN.md`
- Concept comparison / Сравнение концепции: `docs/DEV29_CONCEPT_COMPARISON_RU_EN.md`
- Video runtime licenses / Лицензии видеосреды: `docs/VIDEO_RUNTIME_LICENSES_RU_EN.md`


## Latest DEV29 Windows feature candidate / Последняя Windows-сборка DEV29

- **EN:** CI #102 passed end-to-end for commit `179a2c0160d5af4813d28d743022aa45dc7ab097`; local suite: **264 passed, 2 skipped**. The build validated DeskDive MCP, packaged Video Agent rendering and frozen `Олег.exe` startup. [Download Oleg-Windows-Feature-Candidate #17979896189](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52117277479/artifacts/17979896189). Size: 644,977,988 bytes; GitHub artifact digest: `sha256:a54b867e76b89382202ee5c6fba8107198e6729b4a5f6cd10311ae3bfc341530`; expires 2027-01-03. This is a feature candidate, not the complete MVP.
- **RU:** CI #102 полностью прошёл для commit `179a2c0160d5af4813d28d743022aa45dc7ab097`; локальные тесты: **264 passed, 2 skipped**. Сборка проверила DeskDive MCP, рендер Video Agent после упаковки и запуск frozen `Олег.exe`. [Скачать Oleg-Windows-Feature-Candidate #17979896189](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52117277479/artifacts/17979896189). Размер: 644 977 988 байт; GitHub artifact digest: `sha256:a54b867e76b89382202ee5c6fba8107198e6729b4a5f6cd10311ae3bfc341530`; срок хранения до 03.01.2027. Это feature candidate, а не полная MVP-сборка.
