# Video Agent — спецификация и план реализации / Specification and Implementation Plan

**Статус / Status:** design baseline; provider generation and Windows acceptance are not yet verified.  
**Приоритет / Priority:** P1 — developed in parallel with Figma Agent after Core execution/security stabilization.

## 1. Цель / Goal

**RU:** Video Agent должен превращать запрос в готовый к производству видеопроект: концепция → сценарий → раскадровка → список кадров → промпты и ассеты → генерация через подключённый провайдер → проверка результата → экспорт/отчёт. Если генерация недоступна, агент всё равно должен подготовить проверяемый пакет производства, но не выдавать промпт за готовое видео.

**EN:** Video Agent turns a request into a production-ready video project: concept → script → storyboard → shot list → prompts/assets → generation through a connected provider → result review → export/report. If generation is unavailable, it must still deliver a reviewable production package without presenting a prompt as a rendered video.

## 2. MVP user journeys / Пользовательские сценарии MVP

1. **Brief intake:** identify purpose, audience, platform, duration, aspect ratio, language, tone and supplied assets. Ask only for essential missing information.
2. **Pre-production:** produce concept, hook/title options, script, storyboard, shot list, voice-over text, captions and asset checklist.
3. **Prompt preparation:** generate provider-specific prompts from a provider-neutral scene specification; validate duration, aspect ratio, character consistency and content constraints.
4. **Generation:** submit only through a configured provider adapter. Track job ID/status and preserve provider URLs/asset IDs.
5. **Review:** inspect returned preview/metadata when supported; compare against the brief; flag missing scenes, artifacts, unsupported text/audio and factual claims.
6. **Revision:** create a targeted revision plan; do not silently regenerate expensive outputs.
7. **Export:** collect final clips, audio, captions, project manifest and provenance into a deliverable package.

## 3. Architecture / Архитектура

- VideoAgent — creative direction, orchestration and user-facing report.
- VideoProject — durable project metadata, brief, script, scenes, assets, provider jobs and revisions.
- SceneSpec — typed scene description: duration, aspect ratio, shot, camera movement, subject, action, setting, lighting, style, audio direction and negative constraints.
- VideoProvider — provider-neutral contract: capabilities, submit, poll, cancel (if supported), retrieve output and estimate limits (only when provider supplies them).
- Provider adapters are independent; the agent must not hard-code one vendor's URL or claim model access from a skill name.
- AssetManager — local asset references, generated asset provenance and safe file handling.
- ReviewStage — checklist-based review with explicit unavailable checks; no invented quality scores.
- All provider actions use ToolRegistry, Core Execution Gateway and Security Manager. Credentials remain in protected local storage.

## 4. First MVP workflow / Первый рабочий конвейер

1. Create a project from a brief and persist it.
2. Generate a 3–6 scene storyboard with per-scene duration and total duration validation.
3. Produce one provider-specific prompt per scene.
4. Validate prompt and project constraints before submission.
5. Submit one scene or a bounded batch; persist provider job IDs before polling.
6. Recover polling after restart without duplicate submission.
7. Save returned media locally with source/provider metadata and checksums.
8. Build a review report and export manifest.

For providers limited to short clips, longer videos are assembled from separate clips. Audio, dialogue, on-screen text, lip-sync and multi-shot behavior are only promised when the selected provider explicitly supports them.

## 5. Safety, rights and reliability / Безопасность, права и надёжность

- Use original characters and user-authorized assets; do not imitate a real person's voice/likeness without appropriate authorization.
- Use original or licensed music; do not recreate copyrighted songs.
- Do not fabricate testimonials, factual events, sources, product claims or performance results.
- Respect provider duration, format, moderation and rate limits.
- Validate uploads, MIME type, file size and local destination; reject path traversal and unsafe archive extraction.
- Never store API keys in prompts, project JSON, logs or Git.
- Persist submission state before polling; use provider idempotency keys when supported.
- If a provider's submission outcome is ambiguous, inspect job history before retrying to avoid duplicate charges.
- User approval is required before paid generation, publication, deletion or external sharing unless a separate explicit policy authorizes it.

## 6. Initial logical tool contract / Начальный контракт инструментов

| Tool | Access | Purpose |
|---|---|---|
| video_project_create | local write | Create project and brief |
| video_storyboard_generate | local compute | Create script and scene specs |
| video_prompt_validate | local compute/provider | Validate prompt and constraints |
| video_provider_capabilities | read | Discover connected provider features |
| video_job_submit | external write | Submit approved generation |
| video_job_status | read | Poll persisted job |
| video_job_cancel | external write | Cancel when provider supports it |
| video_asset_import | local write | Safely import generated media |
| video_project_export | local write | Package final deliverables |

These are logical names for the planned contract, not a statement that these tools are already implemented or connected.

## 7. MVP acceptance criteria / Критерии приёмки

- A brief reliably produces a persisted project, script and scene list.
- Total duration and per-scene limits are validated.
- Every scene has a provider-neutral spec and a provider-specific prompt.
- A fake provider verifies submit/poll/restart recovery without duplicate jobs.
- A real connected provider can submit and return at least one test clip after user approval.
- Generated assets are stored with provenance and checksums.
- The agent distinguishes generated media, prompt-only output and provider failure.
- The export package contains media references, script, captions and project manifest.
- Windows acceptance verifies the end-to-end flow and recovery after app restart.

## 8. Delivery sequence / Очерёдность

1. Project/scene schemas and local persistence.
2. Brief → script → storyboard pipeline.
3. Prompt compiler and validation.
4. Fake provider, job state machine and restart recovery.
5. First real provider adapter.
6. Asset import, review and export.
7. Windows UI, progress display and user approvals.

## 9. Не входит в первый срез / Out of scope for first slice

Full nonlinear editor replacement, guaranteed perfect lip-sync, unlimited video length in one generation, automatic public posting, training custom foundation video models and unattended paid generation.

---

## English summary

The first Video Agent release is a durable production pipeline, not merely a prompt generator. It creates a project and storyboard, validates scene prompts, submits approved jobs through a provider adapter, recovers job tracking after restart, imports media safely, and exports a reviewable package. A fake provider enables deterministic tests before real paid generation is enabled.
