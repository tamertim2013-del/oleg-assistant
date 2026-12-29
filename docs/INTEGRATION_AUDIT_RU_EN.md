# Integration Audit / Аудит интеграции

**Date / Дата:** 2026-12-29  
**Branch / Ветка:** `integration/oleg-single-branch-20261229`  
**Audited commit / Проверенный коммит:** `5ffabe5a0cb4bec9214e9b16ae964c6f01c48ebe`  
**Draft integration PR / Черновик интеграции:** [#58](https://github.com/tamertim2013-del/oleg-assistant/pull/58)

## Executive result / Итог

**RU:** Основные функциональные потоки присутствуют в интеграционной ветке как исходный код: UIA-X/Figma, Core Worker Gateway, Video Agent, накопительный Windows build orchestrator, Android Companion, Adult Creative Studio, video render pipeline и отдельный пакет `oleg_core`. Это подтверждение наличия файлов и истории, а не успешной сборки или runtime-приёмки.

**EN:** The integration branch contains source code for the major workstreams: UIA-X/Figma, Core Worker Gateway, Video Agent, the cumulative Windows build orchestrator, Android Companion, Adult Creative Studio, the video render pipeline, and the separate `oleg_core` package. This confirms source presence and history, not a successful build or runtime acceptance.

## Verified findings / Подтверждённые находки

1. **Integration PR / Интеграционный PR:** PR #58 is open and Draft, based on `main`, with 440 changed files. GitHub reports `mergeable=false`.
2. **History divergence / Расхождение истории:** comparison of `main...integration/oleg-single-branch-20261229` reports `diverged`, 1,173 commits ahead and 8 behind, with merge base `9b5b13c923f2b84c72d820e1be1b6ee1a863c08c`. Do not rebase, retarget, or merge this PR blindly. A separate main-based integration candidate and selective migration plan are required after feature verification.
3. **Core package / Пакет Core:** the repository contains a separately packaged project at `oleg_core/` with its own `pyproject.toml`, source tree, and regression tests. `Build-Oleg.ps1` installs `oleg_core[dev]` and runs its tests after the main project tests.
4. **Composition gap / Разрыв интеграции:** `app/bootstrap/runtime.py` currently constructs the legacy desktop graph (Database, EventBus, EngineManager, ToolRegistry, AgentRuntime and MobileGateway). It does not construct or expose the separate package's `SharedResourceStore`, `CoordinatedResourceManager`, `ModelCoordinationStore`, hardware monitor service, or model router. These components therefore exist in the repository but are not yet part of the desktop composition root.
5. **Separate persistence / Раздельное хранение:** `oleg_core` stores accept SQLite paths, but no verified desktop composition-root wiring currently supplies a common AppData database path to these stores. Do not describe cross-process resource/model coordination as active in the desktop app until this wiring and lifecycle are implemented.
6. **Build orchestrator / Сборщик:** `Build-Oleg.ps1` already installs the root project extras and the separate `oleg_core[dev]` package, runs both test suites, and proceeds to Video Agent runtime provisioning and Windows packaging. The script has not been run on the user's Windows PC.
7. **CI evidence / Данные CI:** workflow run [#552](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52465155891) for `5ffabe5` ended with Linux source validation and Windows test jobs marked `failure`; the Windows build job was skipped. Job logs could not be retrieved (GitHub log endpoint returned 404), so no test assertion or source failure is established. Treat this as a runner/job-startup blocker until a runner executes actual steps.

## Next implementation sequence / Следующая последовательность

1. Add a desktop composition adapter that creates one shared local SQLite coordination store under the existing per-user AppData directory.
2. Wire `SharedResourceStore`, `CoordinatedResourceManager`, `ModelCoordinationStore`, hardware telemetry, and the model lifecycle/router into the desktop runtime without replacing the existing SecurityManager, Database, ToolRegistry, or AgentRuntime.
3. Add focused composition, startup/shutdown, telemetry-degradation, and cross-process reservation tests.
4. Ensure CI installs both the root application and `oleg_core[dev]`; diagnose runner startup separately from test failures.
5. Create a fresh integration candidate based on `main` only after a selective migration inventory. Keep PR #58 Draft until its base-history problem is resolved and verification is available.
6. Preserve all existing branch tips and Draft PRs. No branch deletion, retargeting, force-push, or merge to `main` before explicit approval and acceptance.

## Acceptance boundary / Граница приёмки

- Source presence: **verified / подтверждено**.
- Unit tests: **authored, not executed / написаны, не запускались**.
- GitHub Actions: **failed before useful log evidence / завершились без доступных логов шагов**.
- Windows build and EXE startup: **not verified / не проверены**.
- GUI, Android device, multi-process resource coordination: **not accepted / не приняты**.

---

## Русский — краткое резюме

Код основных потоков собран, но интеграция desktop composition root ещё не завершена. Отдельный `oleg_core` существует и проверяется отдельным набором тестов сборщиком, однако его общие SQLite stores, аппаратная телеметрия и маршрутизация моделей пока не подключены к жизненному циклу desktop-приложения. PR #58 также нельзя безопасно объединять с `main`: история расходится, GitHub сообщает о 440 изменённых файлах и `mergeable=false`.

## English — short summary

Major source workstreams are present, but desktop composition-root integration is incomplete. The separate `oleg_core` project and its test suite are included in the build orchestrator, while its shared SQLite stores, hardware telemetry, and model routing are not yet wired into the desktop lifecycle. PR #58 must not be merged blindly into `main`: histories diverge, GitHub reports 440 changed files, and `mergeable=false`.
