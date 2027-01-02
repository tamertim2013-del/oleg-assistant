# Windows MVP Test Session / Тестовая сессия Windows MVP

**Purpose / Цель:** run a controlled first-pass test of the Oleg Windows candidate on the target PC without treating CI results as target-machine acceptance and without risking the existing user profile.

## 0. Release gate / Условия допуска

Do not install a candidate until all of these are available:

- [ ] The combined integration branch has passed Linux and Windows source tests.
- [ ] The frozen Windows application build completed.
- [ ] `setup.exe` compiled and its SHA-256 sidecar was independently verified.
- [ ] Silent CI install, same-version repair, uninstall and user-data-preservation acceptance passed.
- [ ] The candidate artifact has a run URL, artifact ID, size and SHA-256.
- [ ] The test operator has a backup of `%LOCALAPPDATA%\\OlegAssistant`.

A successful source-test job or a successful setup compiler exit code is not sufficient to release the installer for a PC test.

## 1. Target machine preflight / Проверка ПК

Run the read-only preflight first: `powershell -NoProfile -ExecutionPolicy Bypass -File .\\scripts\\windows\\Get-Oleg-TestPreflight.ps1`. It reports OS/build, architecture, RAM, CPU, GPU, install/temp volume capacity and whether Oleg is still running. It does not install, stop, delete or modify anything. Then run the verified backup helper: `powershell -NoProfile -ExecutionPolicy Bypass -File .\\scripts\\windows\\Prepare-Oleg-TestBackup.ps1`.

Record before installation:

| Check | Expected / requirement | Observed |
|---|---|---|
| OS | Windows 10 build 19045+ / Windows 11, x64 | |
| RAM | At least 4 GiB | |
| Destination free space | At least 4 GiB | |
| Temporary volume free space | At least 2 GiB | |
| GPU | Record model and VRAM; do not make GPU mandatory for basic app launch | |
| Existing Oleg install | Record path and version | |
| Ollama | Record presence/version; optional integration | |
| Existing user data | Backup completed and backup path recorded | |

The target PC was previously reported as Windows build 26300, 12 CPU cores, 15.9 GiB RAM and RTX 2060 6 GiB. Recheck actual values during the session; historical inventory is not a live preflight.

## 2. Data protection / Защита данных

1. Close Oleg and confirm no `Олег.exe` process remains.
2. Copy the complete `%LOCALAPPDATA%\\OlegAssistant` directory to a timestamped backup outside the application install directory.
3. Confirm the backup contains the database, settings, task state, Knowledge data and model/runtime metadata where present.
4. Record the backup path and verify that the copied SQLite database passes `PRAGMA integrity_check` on a copy.
5. Do not delete the backup until the test is accepted and a later restore drill succeeds.

Do not uninstall an existing production/test installation or overwrite its database merely to make a clean-install test. Use a disposable Windows account/profile or a separate test machine for destructive clean-install tests. If neither is available, limit the target-PC test to an in-place upgrade after backup and explicit operator approval.

## 3. Installation / Установка

- [ ] Verify downloaded installer SHA-256 against the published `.sha256` sidecar.
- [ ] Verify artifact name, workflow run and commit SHA match the approved candidate.
- [ ] Start installer interactively; review destination and preflight warnings.
- [ ] Confirm no large LLM or speech model is downloaded without separate consent.
- [ ] Complete installation; record exact install path and installer log.
- [ ] Verify `Олег.exe`, uninstaller and expected runtime files exist.
- [ ] Launch Oleg and record startup time, visible version and first-run state.

## 4. Core smoke tests / Основные проверки

### Application and UI
- [ ] Main window opens without an unhandled exception.
- [ ] Russian UI renders correctly; no missing glyphs or broken layout.
- [ ] Navigation between main sections works.
- [ ] App can close normally and relaunch.
- [ ] User data/settings remain present after relaunch.

### Agent and local model
- [ ] Ollama connection state is explicit and understandable.
- [ ] List available local models without crashing.
- [ ] Run a short non-destructive prompt using the configured local model.
- [ ] Confirm the selected provider/model is shown correctly.
- [ ] Disconnect Ollama and verify graceful error/recovery; no hidden cloud fallback.

### Tasks, recovery and Knowledge
- [ ] Create a harmless test task and observe status transitions.
- [ ] Pause/resume/cancel controls do not corrupt task state.
- [ ] Restart Oleg and verify the test task state is recovered consistently.
- [ ] Add and retrieve one disposable Knowledge entry.
- [ ] Confirm Knowledge and task state persist after app restart.

### Voice
- [ ] Check microphone selection and permission status.
- [ ] Test recording only after explicit microphone permission.
- [ ] Verify GigaAM/Whisper fallback state is reported accurately.
- [ ] Test Piper playback only when a compatible voice model is already installed or separately approved for download.
- [ ] Confirm voice failure does not block text interaction.

### Desktop / Video
- [ ] Do not allow autonomous mouse/keyboard actions during the first smoke test.
- [ ] Test only explicitly selected, reversible desktop actions.
- [ ] Run the smallest Video Agent sample; verify output file exists and can be opened.
- [ ] Record render duration, output size and any missing runtime/dependency errors.

## 5. Update, repair and rollback / Обновление, ремонт и откат

These are separate acceptance scenarios; do not combine them into one unrecorded operation.

- [ ] Same-version repair preserves user data and returns a launchable application.
- [ ] Upgrade from the currently installed version preserves settings, tasks and Knowledge.
- [ ] The installed executable SHA-256 matches the candidate manifest after upgrade.
- [ ] A deliberately interrupted update is tested only on a disposable profile/VM.
- [ ] Rollback restores the prior executable and leaves new user data intact.
- [ ] Uninstall removes application binaries but preserves `%LOCALAPPDATA%\\OlegAssistant`.

Never simulate power loss or corrupt the active user's installation during the first target-PC session.

## 6. Evidence to capture / Что зафиксировать

For each test record **PASS / FAIL / BLOCKED / NOT TESTED**, exact timestamp, candidate commit, Windows build, install path, steps, expected result, actual result and relevant log path.

Collect:
- Installer `/LOG` output.
- Oleg application logs from `%LOCALAPPDATA%\\OlegAssistant\\logs` when present.
- Transaction journal from the installer backup root when present.
- Windows Event Viewer application error entry if startup fails.
- SHA-256 of downloaded installer and installed `Олег.exe`.
- Screenshots only where they help reproduce a UI issue; redact personal data.

## 7. Exit criteria / Критерии завершения

**Pass for limited MVP trial** requires: installation, launch, local text interaction, task persistence/restart, Knowledge persistence, clean close/relaunch, and no loss of existing user data.

**Pass for installer release** additionally requires: CI install/repair/uninstall acceptance, target-PC upgrade acceptance, verified hashes, and a successful restore/rollback drill on a disposable profile or VM.

Voice, desktop automation, Video Agent, Android and long-running autonomous execution are reported as separate feature gates; a failure in one must not be hidden by a general “MVP passed” label.

## Test report / Протокол результата

| Area | Status | Evidence / notes |
|---|---|---|
| Preflight and backup | NOT TESTED | |
| Installer integrity | NOT TESTED | |
| Install and first launch | NOT TESTED | |
| Local model | NOT TESTED | |
| Tasks and restart recovery | NOT TESTED | |
| Knowledge persistence | NOT TESTED | |
| Voice | NOT TESTED | |
| Desktop automation | NOT TESTED | |
| Video Agent | NOT TESTED | |
| Upgrade and repair | NOT TESTED | |
| Rollback and uninstall | NOT TESTED | |
| User-data preservation | NOT TESTED | |
