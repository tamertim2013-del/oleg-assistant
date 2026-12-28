# Oleg concept comparison — DEV29 / Сравнение концепции Олега — DEV29

**Status snapshot:** 2026-12-27
**Branch:** dev/4.3.0-dev29-video-agent-full
**PR:** https://github.com/tamertim2013-del/oleg-assistant/pull/15

This document compares the broader Oleg concept with evidence available in the DEV29 feature candidate. A feature is marked done only when a concrete test or artifact confirms it. “Not accepted” means there is no completed acceptance evidence in this candidate; it does not assert that no earlier prototype exists.

## RU — Сравнение с исходной концепцией

### 🟢 Сделано и подтверждено

| Область | Подтверждённый результат |
|---|---|
| Windows feature candidate | CI #91 built the Windows x64 package, verified Node/FFmpeg/Canvas assets, passed silent Video Agent render and 15-second frozen-EXE startup, included the bilingual concept comparison; artifact #17970078694 uploaded with ZIP SHA-256 4154F01D5F308CECFAA180F0B8E35E921630C1DDC627C9FB280B73E743F6195F. |
| Runtime Video Agent | Node.js 26.15.1, FFmpeg 9.1 shared LGPL and Canvas 1.2.1 are pinned, downloaded with SHA-256 verification and locally validated. |
| Video render | Silent render passed locally and in CI #91; the new post-package render smoke also passed in CI #91 against the frozen app's actual _internal runtime. Narrated smoke passed locally from the source tree and through the frozen app's actual _internal runtime; produced H.264/AAC MP4 1920×1080, UTF-8 SRT and poster. |
| Encoder compatibility | Runtime encoder selection and upstream patch support libx264, h264_mf, h264_nvenc and mpeg4. LGPL shared build successfully rendered through h264_mf. |
| Local test suite | 253 passed, 2 skipped locally; CI #91 test job passed 255 tests. |
| Project documentation | DEV29 roadmap, MVP scope, user handoff, concept comparison and runtime licensing notes are bilingual RU/EN. |

### 🟡 Сделано частично

| Область | Что есть | Что ещё требуется |
|---|---|---|
| Windows Desktop Agent | DeskDive v0.5.2 runtime is staged; MCP initialize/tools/list pass; read-only desktop_observe returned a live screenshot on the target PC. The active browser semantic tree is truncated to one unknown root node; no desktop_act was performed. | Full observe → act → verify workflows across real Windows applications; interruption detection; risky-action confirmation; recovery after errors. |
| Video Agent | Pinned upstream renderer, local runtime provisioner, silent CI smoke, narrated source-tree smoke and narrated render through the frozen app's _internal runtime. | Validate narrated rendering on a clean Windows profile; install Python voice runtime and models there; full packaged E2E and longer multi-scene projects. |
| Voice output | Optional output toggle, RHVoice SAPI5 adapter, Piper Dmitri fallback; Piper audio and narrated video were verified. | RHVoice has not been installed because UAC elevation was cancelled; test its Russian voice, sound quality, cancellation and packaged-EXE path. |
| STT | Existing GigaAM v4 primary / Whisper Small fallback architecture is retained in the broader project. | Re-run the complete microphone, Russian recognition, interruption and packaged-EXE acceptance matrix on this DEV29 build. |
| Orchestration and skills | Dispatcher/engine integration work exists in the MVP line; tool/runtime status is surfaced. | Prove end-to-end task planning, multi-skill chaining, persistent execution, retries, pause/resume and evidence capture across several real apps. |
| Tasks, reminders and memory | Earlier CRUD components and tests exist in the project history. | Reconcile all modules with the current DEV29 branch; verify create/edit/delete, persistence, timezone handling and UI consistency in the packaged app. |
| Packaging | Windows x64 candidate ZIP, hashes and CI artifact workflow exist. | Fresh clean-machine install, installer/update/uninstall, signing, model provisioning and final release acceptance. |
| Security | Permission and confirmation rules are documented; runtime downloads are hash-pinned; FFmpeg is an external process. | Full security review, secret-handling tests, prompt-injection tests, crash/idempotency checks and complete action audit trail. |

### 🔴 Не сделано или не принято

| Область | Открытый пункт |
|---|---|
| Android companion | Kotlin/Compose client, HTTPS LAN gateway, one-time pairing and device revocation added in Draft PR #22; no validated Android build or real-device acceptance yet. |
| Finance / Google Sheets | Dictation-to-ledger, row-level persistence, summaries, filters and live Google Sheets integration are not accepted in DEV29. |
| Mail / messaging | Real account integrations, sending/receiving workflows and external-side-effect confirmations are not accepted. |
| Calendar / reminders | Full calendar provider integration, scheduling, timezone and notification E2E are not accepted. |
| Browser autonomy | Multi-site browser workflows with persistent state, evidence and recovery are not accepted end-to-end. |
| Figma / Photoshop | API-first plus GUI fallback integrations are not accepted end-to-end. |
| Full autonomous product | No evidence yet that the complete concept can accept an arbitrary goal and reliably finish multi-app work without manual intervention, while respecting permission boundaries. |
| Final MVP release | The PR is Draft. The candidate must not be labelled a completed MVP until all release gates pass. |

## EN — Comparison with the original concept

### 🟢 Done and evidenced

| Area | Confirmed result |
|---|---|
| Windows feature candidate | CI #91 built the Windows x64 package, verified Node/FFmpeg/Canvas assets, passed the silent Video Agent render and 15-second frozen-EXE startup, included the bilingual concept comparison; artifact #17970078694 uploaded with inner ZIP SHA-256 4154F01D5F308CECFAA180F0B8E35E921630C1DDC627C9FB280B73E743F6195F. |
| Video Agent runtime | Node.js 26.15.1, FFmpeg 9.1 shared LGPL and Canvas 1.2.1 are pinned, SHA-256 verified and locally validated. |
| Video rendering | Silent render passed locally and in CI #91; the post-package render smoke also passed in CI #91 against the frozen app's actual _internal runtime. Narrated smoke passed locally both from the source tree and through the frozen app's actual _internal runtime; produced H.264/AAC 1920×1080 MP4, UTF-8 SRT and poster. |
| Encoder compatibility | Runtime encoder selection and upstream patch support libx264, h264_mf, h264_nvenc and mpeg4. The LGPL shared build rendered successfully through h264_mf. |
| Local test suite | 253 passed, 2 skipped locally; CI #91 test job passed 255 tests. |
| Project documentation | DEV29 roadmap, MVP scope, user handoff, concept comparison and runtime licensing notes are bilingual RU/EN. |

### 🟡 Partially done

| Area | Current evidence | Remaining work |
|---|---|---|
| Windows Desktop Agent | DeskDive v0.5.2 is staged; MCP initialize/tools/list pass; read-only desktop_observe returned a live screenshot on the target PC. The active browser semantic tree is truncated to one unknown root node; no desktop_act was performed. | Full observe → act → verify workflows in real Windows apps; interruption detection; risky-action confirmation; recovery after errors. |
| Video Agent | Pinned upstream renderer, local runtime provisioner, silent CI smoke, narrated source-tree smoke and narrated render through the frozen app's _internal runtime. | Validate narrated rendering on a clean Windows profile; install the Python voice runtime and models there; full packaged E2E and longer multi-scene projects. |
| Speech output | Optional output toggle, RHVoice SAPI5 adapter, Piper Dmitri fallback; Piper audio and narrated video verified. | RHVoice was not installed because UAC elevation was cancelled; test its Russian voice, quality, cancellation and packaged-EXE path. |
| STT | Existing GigaAM v4 primary / Whisper Small fallback architecture is retained in the broader project. | Re-run the full microphone, Russian recognition, interruption and packaged-EXE acceptance matrix on this DEV29 build. |
| Orchestration and skills | Dispatcher/engine integration work exists in the MVP line; tool/runtime status is surfaced. | Prove end-to-end task planning, multi-skill chaining, persistent execution, retries, pause/resume and evidence capture across real apps. |
| Tasks, reminders and memory | Earlier CRUD components and tests exist in project history. | Reconcile all modules with the current DEV29 branch; verify create/edit/delete, persistence, timezone handling and UI consistency in the packaged app. |
| Packaging | Windows x64 candidate ZIP, hashes and CI artifact workflow exist. | Fresh clean-machine install, installer/update/uninstall, signing, model provisioning and final release acceptance. |
| Security | Permission and confirmation rules are documented; runtime downloads are hash-pinned; FFmpeg is a separate process. | Full security review, secret-handling tests, prompt-injection tests, crash/idempotency checks and complete action audit trail. |

### 🔴 Not done or not accepted

| Area | Open item |
|---|---|
| Android companion | Kotlin/Compose client, HTTPS LAN gateway, one-time pairing and device revocation added in Draft PR #22; no validated Android build or real-device acceptance yet. |
| Finance / Google Sheets | Dictation-to-ledger, row-level persistence, summaries, filters and live Google Sheets integration are not accepted in DEV29. |
| Mail / messaging | Real account integrations, send/receive workflows and external-side-effect confirmations are not accepted. |
| Calendar / reminders | Full calendar-provider integration, scheduling, timezone and notification E2E are not accepted. |
| Browser autonomy | Multi-site browser workflows with persistent state, evidence and recovery are not accepted end-to-end. |
| Figma / Photoshop | API-first plus GUI fallback integrations are not accepted end-to-end. |
| Full autonomous product | There is no evidence yet that the complete concept can accept an arbitrary goal and reliably finish multi-app work without manual intervention while respecting permission boundaries. |
| Final MVP release | The PR is Draft. The candidate must not be labelled a completed MVP until all release gates pass. |

## Release decision / Решение о релизе

DEV29 is a meaningful Windows feature candidate, not the complete Oleg product. The strongest verified increment is the Video Agent runtime/render pipeline plus the Windows packaging path. CI #91 is complete and its artifact is available; keep PR #15 in Draft until clean-machine narrated voice, RHVoice, Desktop Agent E2E and the remaining acceptance gates are closed.

## Desktop Agent smoke test / Smoke-???? Desktop Agent

**EN:** To run the prepared Notepad smoke test, open Oleg ? Security. Scroll to the bottom of the pending request card, choose Approve once, then confirm the native Python/Windows dialog. This authorizes only the exact one-time workflow; DeskDive still requires its own local Confirm/Stop safeguard. Temporary file: `%LOCALAPPDATA%\Temp\OlegDesktopSmoke\desktop-agent-smoke-20261227.txt`. Expired approvals cannot be reused.

**RU:** Чтобы выполнить подготовленный smoke-тест Блокнота, открой Олег → «Безопасность». Прокрути карточку запроса вниз, нажми «Одобрить на один вызов», затем подтверди действие в системном окне. Это разрешает только точный одноразовый сценарий; DeskDive всё равно потребует собственное локальное подтверждение Confirm/Stop. Временный файл: `%LOCALAPPDATA%\Temp\OlegDesktopSmoke\desktop-agent-smoke-20261227.txt`. Истёкшие запросы нельзя использовать повторно.

The Notepad action has not yet been executed. It remains behind the one-time Security approval and DeskDive's separate local confirmation. / ???? ???????? ? ????????? ??? ?? ???????????: ??? ??????? ???????????? ????????????? ? ?????????????? ? ?????????? ?????????? ????????????? DeskDive.
