# First-run Setup / Первоначальная настройка

## Purpose / Назначение

The first-run setup flow prepares the local Oleg runtime without silently installing software, downloading model weights, or contacting paid/cloud AI providers.

Мастер первого запуска подготавливает локальную среду Олега без скрытой установки программ, загрузки весов моделей и обращения к платным/cloud AI-провайдерам.

## Flow / Последовательность

1. Read-only diagnostics check the local Ollama API, selected model, GigaAM v4 package, Whisper fallback and Piper executable.
2. If the Ollama API is unavailable, Oleg separately checks whether the Ollama executable is already installed. An installed but stopped service is not treated as a missing installation.
3. If Ollama is absent, the user explicitly approves downloading the official Windows installer. The downloaded executable must pass Authenticode validation for Ollama Inc. before the normal interactive installer is launched.
4. After the user finishes installation, Oleg waits for an explicit recheck. It does not silently launch another installer.
5. If the selected model is absent, the user explicitly approves a local Ollama model pull. The UI displays streamed progress.
6. Oleg re-runs diagnostics and reports readiness only after the selected model is found.

## Safety / Безопасность

- Diagnostics are read-only and restricted to the loopback Ollama API.
- Installer download and launch are separate approval-gated operations.
- Model downloads require a separate approval and a validated model tag.
- The model provisioner refuses non-loopback endpoints and verifies the model after a successful pull response.
- A client-side stream ending early is not represented as cancellation: the Ollama server may still be processing the pull.
- Approval flags and credentials are never written to setup checkpoints.
- Setup runs outside the GUI thread. The UI prevents application shutdown while the worker is active.
- A previous model-pull checkpoint is never replayed automatically after restart. Oleg first asks the user to recheck local state to avoid duplicate pulls.
- User data and the setup checkpoint remain under the local Oleg data directory.

## Recovery / Восстановление

- installer_launched: finish the interactive installer, then choose **Check again**.
- downloading_model: after restart, Oleg asks for a fresh dependency check. It does not assume the previous server-side operation stopped and does not automatically retry.
- ready: the prior success is shown as context, but a fresh diagnostic still runs at application startup.
- Corrupt or unreadable checkpoints are ignored; they never block application startup.

## Current limitations / Текущие ограничения

- The installer download itself does not yet expose byte-level progress.
- There is no claim of server-side cancellation for Ollama model pulls.
- GigaAM, Whisper and Piper are currently detected, not automatically installed by this wizard. Voice runtime provisioning remains a separate workstream.
- Clean Windows install/upgrade/uninstall acceptance is still required before MVP release.
