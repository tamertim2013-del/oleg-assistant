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
- `dev/4.3.0-dev29-video-agent-full` — published Draft PR #15 based on DEV28. It contains the Video Agent, pinned `blen-labs/explainer-video` submodule, RHVoice SAPI5 → Piper speech output and a pinned runtime provisioner. Local tests: **251 passed, 2 skipped**. Node.js 26.15.1, FFmpeg 9.1 shared LGPL and Canvas 1.2.1 were provisioned and verified; silent and narrated Video Agent smoke renders passed locally (H.264/AAC MP4 + UTF-8 SRT). Windows CI #85 passed 250 tests and built a core candidate, but its artifact predates Video Agent runtime staging. The updated CI #86 will provision runtimes and run a silent video render before packaging. The previous local EXE test build predates the LGPL runtime swap and is not a release package. RHVoice installation was not completed because UAC elevation was cancelled; Piper fallback was verified. PR remains Draft.

## Текущие задачи / Current priorities

- `docs/MVP_SCOPE_AND_RELEASE_GATES_RU_EN.md` — consolidated MVP feature inventory and hard release gates.
- `docs/EVENING_WINDOWS_MVP_TEST_RU_EN.md` — bilingual Windows evening test checklist and evidence record.
- The published MVP integration line produces a Windows x64 **core candidate** ZIP; it is not the full MVP package. DEV29 is published as Draft PR #15. CI #85 passed 250 tests and built a core candidate; the updated CI in DEV29 adds pinned Node 26, LGPL FFmpeg, Canvas and a real silent Video Agent render smoke. CI #86 is pending. Narrated local rendering is verified; RHVoice installation and full feature E2E remain open.
- Опубликованная ветка MVP integration собирает ZIP **core candidate** для Windows x64, но это ещё не полный MVP. DEV29 опубликована как Draft PR #15. CI #85 прошёл 250 тестов и собрал core candidate; обновлённый CI DEV29 добавляет закреплённые Node 26, LGPL FFmpeg, Canvas и реальный smoke test беззвучного рендера Video Agent. CI #86 ожидает запуска. Локальный рендер с озвучкой проверен; установка RHVoice и полный E2E функций остаются незавершёнными.
- [MVP delivery issue](https://github.com/tamertim2013-del/oleg-assistant/issues/6) — end-to-end implementation and tested handoff tracker.

1. Complete DEV29 feature-level E2E and clean-machine acceptance; keep PR #15 Draft until all required gates pass.
2. Complete runtime manifests and portable path resolution for optional engines.
3. Verify Node.js 26, FFmpeg, DeskDive, renderer assets and voice fallback in a clean packaged Windows candidate.
4. Harden DeskDive observe → approve → act → verify behavior.
5. Verify the Video Agent sandbox and MP4/SRT output in a clean packaged Windows environment.
6. Run full regression, end-to-end and packaged smoke tests before release.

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