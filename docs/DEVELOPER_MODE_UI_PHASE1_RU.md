# Developer Mode — UI integration phase 1

## Delivered

- Added a dedicated "Среда разработки" navigation entry and page to the existing Qt WebEngine UI.
- Added local folder selection through the native Windows directory picker.
- Added workspace inventory display, task input, Coding Agent execution and result panel.
- Connected the HTML page to the Python application through explicit Qt WebChannel slots/signals.
- The coding runtime is bundled as app.core.oleg_core, copied from the isolated oleg_chatgpt/oleg_core source package.
- The runtime uses local Ollama models. Model selection prefers installed Qwen 3.5 4B, falls back to Qwen 3.5 2B, then to the chat-selected local model.
- Enabled read/write/check and Git read/write capabilities for the selected workspace. File writes, test commands and Git write operations remain behind ToolBroker approval.
- Added approval/deny controls. The Coding Agent session is resumed after the user decision; repeated approval requests are supported.
- Project paths are resolved before opening; coding tools retain workspace path guards, sensitive-file restrictions and protected-directory rules.

## Verification

- Python syntax compilation: passed.
- JavaScript syntax check: passed.
- Existing UI/core tests: 172 passed, 2 skipped, 1 deselected.
- One existing Windows workspace-test isolation case repeatedly fails in tests/test_tool_registry.py; it is excluded from the passing run and is not changed by this UI work.
- Local Ollama smoke test using Qwen 3.5 4B is in progress; the model loaded successfully on GPU. End-to-end result is not yet confirmed.

## Not included in this phase

- Full terminal UI with interactive PTY.
- Live streaming of tool events and agent progress.
- Git status/diff/branch panel.
- Dedicated tests panel and multi-language LSP integration.
- Claude API selector in Developer Mode.
- Docker/WSL sandbox runtime setup. The backend exists in the core but Docker/WSL are not installed on the target PC.
- Android companion UI.

## End-to-end local model smoke test

- Created a disposable local workspace with one Python function.
- CodingTeam ran architect and explorer passes, then the implementation agent inspected the file using the real local Ollama provider.
- Selected Qwen 3.5 4B was loaded on GPU; the task completed in 65.35 seconds.
- Verified output correctly described the function. No file writes or commands were requested; granted capabilities were read-only.
- Result state: completed. Architect, explorer and reviewer returned without errors.

## Build and launch

- PyInstaller 6.22.3 build completed successfully.
- New standalone folder build: D:\OpenAI\oleg_ui_dev\dist_dev14\Олег\Олег.exe
- Verified EXE exists (67,108,424 bytes) and launched successfully on the target Windows desktop.
- Running process title: Олег 4.2.0-dev14; process responded to Windows.
