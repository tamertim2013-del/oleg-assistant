# Oleg Build Migration Audit / Аудит миграции сборки Олега

**Date / Дата:** 2026-12-29  
**Working branch / Рабочая ветка:** `integration/oleg-single-mainline-20261229`  
**Audit baseline / База аудита:** `feat/phase-6h-desktop-core-composition` at `975fa92ffec6eca75368cbcef3a8ff3af77f6194`  
**Parent baseline / Родительская база:** `dev/4.3.0-dev29-core-baseline` at `76f86df0ec9dd3836721608a9b2f81bb7ae77b11`

---

## 1. Executive decision / Главное решение

### RU

Не использовать текущий `main` как базу для переноса приложения: на проверенном HEAD `1c419f6fbfe9a3e166029efbc77712640e5e5637` его дерево содержит всего 19 записей (13 файлов), среди которых нет полноценного Python desktop application, `Build-Oleg.ps1`, PyInstaller specs и большей части runtime. Сравнение `dev/4.3.0-dev29-core-baseline` → `main` показывает разошедшуюся историю: 8 коммитов только в main, 487 коммитов только в DEV29-линии, общий предок `9b5b13c923f2b84c72d820e1be1b6ee1a863c08c`.

Рабочая интеграционная линия гораздо полнее и технически пригоднее: `integration/oleg-single-branch-20261229` является потомком DEV29 Core baseline и содержит 688 коммитов поверх него; Phase 6H добавляет ещё 13 коммитов и 7 файлов. Итоговый HEAD `975fa92...` на 701 коммит впереди DEV29 baseline и не отстаёт от него. Это позволяет продолжать миграцию без переписывания истории и без слепого merge в main.

Создана отдельная рабочая ветка `integration/oleg-single-mainline-20261229` от проверенного Phase 6H HEAD и резервная ветка `backup/pre-single-mainline-20261229`. Также сохранён снимок main: `backup/pre-migration-main-20261229`. Предыдущая ошибочная рабочая ветка от main сохранена как `integration/main-based-migration-20261229`; она не является целевой линией.

**Стратегия:** один пользовательский PowerShell entry point `Build-Oleg.ps1`, единый декларативный реестр компонентов, отдельные внутренние handlers для разных типов упаковки, общий staging, общие release gates. Не пытаться превратить каждый Python-модуль в отдельный EXE. Не объединять feature branches целиком; переносить недостающие изменения выборочно.

### EN

Do not use the current `main` as the application migration base. At HEAD `1c419f6...`, its tree contains only 19 entries (13 files) and lacks the full Python desktop application, `Build-Oleg.ps1`, PyInstaller specs, and most runtime components. Comparing DEV29 to main shows divergent history: 8 main-only commits, 487 DEV29-only commits, common ancestor `9b5b13c...`.

The integration line is materially more complete and technically suitable. `integration/oleg-single-branch-20261229` descends from the DEV29 Core baseline and is 688 commits ahead. Phase 6H adds 13 more commits across 7 files. The selected HEAD `975fa92...` is 701 commits ahead of DEV29 with no commits behind, so migration can continue without rewriting history or blindly merging into main.

A dedicated working branch `integration/oleg-single-mainline-20261229` and backup `backup/pre-single-mainline-20261229` were created from the verified Phase 6H HEAD. The current main snapshot is preserved as `backup/pre-migration-main-20261229`. The earlier main-based scratch branch `integration/main-based-migration-20261229` is preserved but is not the target line.

**Strategy:** one user-facing PowerShell entry point, one declarative component registry, internal handlers for different packaging types, isolated staging, and shared release gates. Do not turn every Python module into a separate EXE. Do not merge feature branches wholesale; migrate missing changes selectively.

---

## 2. Verified Git topology / Подтверждённая топология Git

| Ref | Current evidence | Decision |
|---|---|---|
| `main` | `1c419f6...`; 19 tree entries; divergent from DEV29 | Preserve; not an application base |
| `dev/4.3.0-dev29-core-baseline` | `76f86df...`; 317 tree entries, 278 files | Common full application baseline |
| `integration/oleg-single-branch-20261229` | `ccfb8f6...`; 494 tree entries, 444 files; 688 commits after DEV29 | Preserve as prior integration checkpoint |
| `feat/phase-6h-desktop-core-composition` | `975fa92...`; 497 tree entries, 447 files; 13 commits after integration | Selected migration starting point |
| `integration/oleg-single-mainline-20261229` | Created from `975fa92...` | Active migration line |
| `backup/pre-single-mainline-20261229` | Snapshot of `975fa92...` | Pre-change recovery point |
| `backup/pre-migration-main-20261229` | Snapshot of current main | Main recovery point |

PR #57 is **merged into** `integration/oleg-single-branch-20261229`, not into `main`. Its base was the integration branch and its head was `feat/video-agent-animation-codegen`. PR #58 remains Draft/open and unmerged. PR #59 remains Draft/open and unmerged; its head is the selected Phase 6H commit.

---

## 3. Component migration matrix / Матрица переноса компонентов

Statuses distinguish presence in the selected tree from verification and build packaging.

| Component / Поток | Source evidence | Selected tree status | Migration/build action |
|---|---|---|---|
| Desktop application + UI | DEV29 baseline, UIAX integration, PR #58 | Present | Keep as the single desktop executable |
| Core ToolRegistry, Security, Worker Gateway | PR #47 and descendants | Present | Verify contracts and PyInstaller collection |
| Video Agent process Worker + scenarios | PR #54/#56, merged PR #57 in integration line | Present | Keep separate Worker artifact, bundle into Core |
| Windows cumulative build script | PR #55, later changes | Present, 712-line script | Refactor behind one entry point; no second public build script |
| Build module registry | PR #55 + migration branch | Present, schema v2, 15 component entries | Component kinds, Windows target filtering, dependency edges and cycle detection are implemented; Android execution remains disabled |
| Shared `oleg_core` package | PR #58 integration line | Present | Verify package collection and runtime integration |
| Desktop Core composition | PR #59 / Phase 6H | Present in selected HEAD | Chat still does not route through ModelRouter; monitor service lifecycle incomplete |
| Figma Agent + plugin/export | PR #33–40 and UIAX integration line | Present | Treat as in-process Core capabilities; verify manifests, plugin assets, Qt imports |
| UIA-X / DeskDive | PR #41 and integration line | Present | UIA-X provisioning and MCP smoke are now wired; verify Windows packaging |
| Photoshop Agent | PR #21 ancestry | Present | Treat as in-process capability; verify imports/assets and runtime prerequisites |
| Google Workspace / Sheets | PR #15/#21 ancestry | Present | Verify OAuth assets, optional dependencies, safe first-run setup |
| Adult Creative Studio | PR #31 | Present | Treat as in-process capability; define optional Blender/runtime handling |
| Android Companion | PR #22 ancestry and PR #58 | Present, but Android files differ from PR #22 head | Reconcile `mobile_gateway.py`, Kotlin client and tests; separate Gradle target |
| Knowledge Graph + reminders + task DAG base | PR #19 ancestry | Present | Verify DB migrations, scheduler startup/shutdown and recovery |
| Visual Knowledge Graph privacy hardening | PR #16 | 🟢 Superseded by current line: graph schema/UI are present; current adds finance/archive/stale-source exclusions and expanded regression coverage | Keep current implementation; do not cherry-pick older branch |
| Task DAG state guardrails | PR #18 | 🟢 Superseded by current line: atomic dependency checks, cycle/state guards, crash recovery acknowledgement and reminder outbox are present; regression test file matches | Keep current implementation; do not cherry-pick older branch |
| RHVoice SAPI5 follow-up | `feat/rhvoice-sapi5-tts` | Not fully reconciled; 6 unique commits in its branch | Review speech output conflicts and port only missing improvements |
| Segmented Video render / style registry / checkpoint recovery | PR #32/#43 | Not integrated into selected line; divergent history | Separate high-risk video migration; port modules and tests by dependency slices |
| Build candidate manifest validator | PR #51 | Separate branch, not in selected line | Evaluate and integrate as the release-gate validator; avoid duplicate manifest formats |
| Windows build artifact retention | PR #50 | Separate CI branch | Port workflow behavior after CI workflow consolidation |
| Windows CI consolidation | PR #52 | Separate CI branch | Compare against Phase 6H workflow; port non-conflicting improvements |
| Source bootstrap / installer helper | PR #53 | Separate branch | Fold needed behavior into `Build-Oleg.ps1`; do not create a second user-facing entry point |
| Target root architecture scaffold | PR #49 | Documentation-only scaffold | Reference only; do not copy empty parallel architecture folders into runtime |

**Important:** a component marked “present” is only present in the selected source tree. It is not thereby proven to build, launch, or pass tests.

---

## 4. Current Build-Oleg.ps1 findings / Что обнаружено в сборщике

### RU

The current script is approximately 763 lines and has a useful foundation: Python 3.12 x64 checks, isolated build venv, registry validation, project and `oleg_core` pytest invocation, Video Agent/DeskDive provisioning, PyInstaller ordering, candidate manifest, SHA-256 verification, and packaged smoke hooks.

However, it is not yet a complete product orchestrator:

1. **Registry v2 now describes the integrated component surface.** `build-modules.json` supports `pyinstaller_spec`, `runtime_bundle`, `python_package`, `in_process`, and `android_gradle`. It registers Core and Video Worker artifacts, `oleg_core`, Video/DeskDive/UIA-X runtimes, Figma/Photoshop/Desktop Agent/Adult Studio/Google Workspace/Video Agent/Knowledge+Task/Voice capabilities, and a disabled Android Gradle target. Windows dependency DAG validation, cycle detection and topological ordering are now implemented; Android target execution remains open.
2. **Dependency profile gap.** The registry installs `build, voice, automation, dev`, but omits declared `desktop_uia` and `mobile` extras. These must be mapped to target profiles rather than indiscriminately installed on every Windows build.
3. **Source-checkout mutation is now mitigated in the migration branch.** `Build-Oleg.ps1` dot-sources the internal `scripts/windows/Build-Oleg.Workspace.ps1` helper, which creates or reuses a detached Git worktree keyed by source commit under `%LOCALAPPDATA%/OlegAssistant/source-workspaces`. Video runtime patching, DeskDive/UIA-X provisioning, Worker bundling and PyInstaller now run against that worktree rather than the user's source checkout. The helper rejects unexpected source changes and permits only the known pinned Video Agent patch. This is code-level mitigation; PowerShell execution and Windows acceptance remain pending. A safe retention/cleanup policy for old worktrees is still needed.
4. **Registry dependency graph is now validated for the Windows target.** The builder validates dependency IDs and platform availability, rejects cycles, and computes a topological order. Numeric `build_order` is only a tie-breaker among ready nodes. Optional capability resolution and Android-specific dependency/acceptance gates remain open.
5. **Oleg Core collection was implicit and is now explicit in the migration branch.** `oleg.spec` now calls `collect_data_files("oleg_core")` and `collect_submodules("oleg_core")`, failing the packaging analysis if the installed package cannot be collected. Regression assertions were added. This is not yet a successful PyInstaller build; frozen-runtime acceptance remains pending.
6. **UIA-X orchestration was a confirmed gap and is now wired in the migration branch.** The first migration slice adds the `desktop_uia` dependency profile, invokes `scripts/setup_uiax.ps1` from `Build-Oleg.ps1`, records UIA-X runtime status in the candidate manifest, and performs pre-package plus packaged MCP handshake/tool-discovery smoke checks. This is code-level integration only; Windows execution and acceptance remain unverified.
7. **Android is declared but not built yet.** Registry v2 has a disabled `android_gradle` target with project/task/artifact metadata. It still needs Gradle wrapper/toolchain checks, an `AndroidBuild` action in the same root script, APK/AAB verification and device acceptance.
8. **Install/update lifecycle is incomplete.** The current script creates a build candidate and verifies files. It does not activate a new application version, migrate user data, health-check the installed app, or provide transactional rollback.
9. **Test dependencies and runtime dependencies are mixed.** The build environment installs `dev` and `oleg_core[dev]`; separate build/test/runtime profiles are needed.
10. **Update means source checkout update, not installed-app update.** It performs backup + fetch + fast-forward pull, then tests/builds. The user-facing action semantics must distinguish source update, build, install, app update and rollback.

### EN

The approximately 763-line script already has a useful base: Python 3.12 x64 validation, isolated build venv, registry validation, main and `oleg_core` pytest hooks, Video Agent/DeskDive provisioning, PyInstaller ordering, candidate manifest, SHA-256 verification and packaged smoke hooks.

It is not yet a complete product orchestrator:

1. The v1 registry only supports `pyinstaller_spec` and registers Core plus the Video Agent Worker.
2. Dependency profiles omit declared `desktop_uia` and `mobile` extras; these should be target-specific.
3. Provisioning and Worker bundling mutate the repository checkout. Generated assets must move into an isolated, versioned build workspace.
4. The registry validates dependency edges and cycles, then computes a topological order; `build_order` is only a tie-breaker.
5. `oleg_core` is now installed non-editably from its project metadata, and its package data/submodules are explicitly collected by the PyInstaller spec.
6. UIA-X assets are conditionally collected by the spec; the migration branch now invokes the UIA-X setup flow and verifies both the provisioned and packaged sidecar through MCP smoke checks. Windows acceptance remains pending.
7. Android needs a Gradle build target, not a PyInstaller module.
8. There is no transactional install, user-data migration, installed-app health check or rollback.
9. Test and runtime dependencies are mixed.
10. `Update` updates the source checkout and rebuilds; it does not update the installed application.

---

## 5. Target architecture / Целевая архитектура

One user-facing command file remains permanent:

```powershell
.\Build-Oleg.ps1 -Action FullBuild
```

The root script becomes a thin orchestrator over internal functions/modules. Internal helper scripts are allowed, but users must not need to launch them independently.

### Registry v2 concepts

Each component entry should declare:

- stable `id`, name, version source and enabled/optional state;
- component type: `in_process`, `pyinstaller_spec`, `python_package`, `runtime_bundle`, `android_gradle`, or `external_service`;
- target platforms and build profiles;
- source paths, entry points and package resources;
- dependencies/capabilities as a DAG, with cycle and missing-dependency validation;
- provision/build/verify handlers;
- expected artifacts, hashes, licenses and acceptance gates;
- whether the component is bundled into Core or shipped as a separate runtime.

Do not add one EXE per in-process agent. Figma, Photoshop and Adult Studio are capabilities inside the Core desktop application unless a measured isolation requirement justifies a Worker.

### Build pipeline

1. Preflight: OS, architecture, Python, PowerShell, Git, Java/Gradle (Android only), disk space and required tools.
2. Resolve: validate registry, selected profile, dependency DAG, versions and pinned sources.
3. Prepare: create immutable source snapshot and isolated workspace under LocalAppData; do not mutate the user checkout.
4. Provision: acquire pinned runtimes and verify signatures/hashes/licenses.
5. Build: package Core, Workers and optional platform targets in dependency order.
6. Test: unit, contract, integration, security, lifecycle/recovery and platform tests.
7. Package: create artifacts and a single candidate manifest with per-component evidence.
8. Verify: hashes, required files, Worker handshakes, MCP, video smoke, UI startup and Android package checks when selected.
9. Install: only after candidate verification; preserve existing installation and user data.
10. Health-check: launch new version, verify readiness and critical local services.
11. Rollback: restore previous app version atomically if activation/health-check fails.
12. Report: exact versions, source commit, component states, skipped gates, artifact hashes and recovery location.

### User-facing actions

Keep one command surface, for example: `Preflight`, `Prepare`, `Build`, `Test`, `FullBuild`, `Verify`, `Install`, `Update`, `Rollback`, `AndroidBuild`. The final set must be small and documented; aliases should not create multiple entry points.

---

## 6. Migration order / Порядок переноса

| Phase | Work | Exit condition |
|---|---|---|
| M0 | Freeze source refs and preserve backups | Every source branch/PR has immutable SHA evidence |
| M1 | Complete branch/component inventory | No open PR or feature branch is unclassified |
| M2 | Port missing KG privacy + task DAG guardrails + RHVoice changes | Conflict review, focused tests and regression coverage |
| M3 | Reconcile Android, Figma/UIA-X, Photoshop, Google Workspace, Adult Studio | Runtime requirements and packaging paths explicit |
| M4 | Port segmented Video Agent renderer | Worker/API compatibility, runtime and license checks |
| M5 | Implement registry v2 + Windows dependency DAG | Implemented in code: component kinds, path/platform validation, dependency checks, cycle detection and topological order; runtime verification pending |
| M6 | Refactor Build-Oleg staging/provisioning | Implemented in code via reusable commit-keyed Git worktree; PowerShell/Windows verification pending |
| M7 | Integrate manifest validator, CI artifact retention and CI consolidation | One evidence-based candidate manifest and retained artifacts |
| M8 | Implement install/update/rollback through the same orchestrator | Transactional installation and data preservation tests |
| M9 | Windows acceptance; Android build/device acceptance | Real builds, tests, launch and health-check evidence |
| M10 | Promote one mainline and archive obsolete refs | All features migrated, tags/backups retained, no open migration work |

Do not delete branches before M10. Do not merge the current integration branch into main blindly. Keep all existing PRs Draft until their changes have been selectively migrated and verified.

---

## 7. Release gates / Критерии готовности

A successful PyInstaller command is not an accepted Oleg release. A candidate may be marked accepted only when required gates have evidence:

- [ ] Python and platform preflight passed.
- [ ] Registry schema and dependency DAG validated.
- [ ] Full application tests passed.
- [ ] `oleg_core` tests passed.
- [ ] Tool/security contract tests passed.
- [ ] Database migration and restart/recovery tests passed.
- [ ] Worker process and MCP handshakes passed.
- [ ] Video silent and narrated render smoke passed where Video Agent is enabled.
- [ ] UIA-X/DeskDive runtime checks passed where desktop automation is enabled.
- [ ] PyInstaller artifacts launch on Windows x64.
- [ ] User data remains intact after upgrade.
- [ ] Rollback restores the prior version after a simulated activation failure.
- [ ] SHA-256 manifest and third-party license inventory are complete.
- [ ] Android APK/AAB build and device checks passed when Android target is selected.

Current acceptance remains **unverified** for the selected integration head. Existing test files and historical branch test reports are evidence of authored work, not proof that the selected head currently passes.

---

## 8. Immediate next engineering tasks / Ближайшие инженерные задачи

1. Finish the branch inventory, including every open PR and all non-backup feature branches; record source SHA, unique file paths, overlap and migration decision.
2. Add PowerShell parser/negative DAG tests, target-specific profile resolution, and Android dependency validation.
3. PR #16/#18 review completed against current source: their older capabilities are already present in newer, safer implementations. Preserve the current Core/DB contracts; no cherry-pick is required.
4. PR #43 file-level reconciliation: 19/42 files are byte-identical; current versions of the remaining files retain newer Core/Worker/UI contracts. The provisioner now includes source-branch transactional rollback, manifest rollback and explicit native exit-code checks. Continue semantic review of renderer and UI contracts; do not merge the divergent PR.
5. Review the RHVoice SAPI5 follow-up and Android differences.
6. Reconcile PR #50–53 with the current Build-Oleg pipeline; retain useful manifest validation and artifact retention, but fold install/bootstrap behavior into the single root command.
7. Implement Android Gradle execution, safe old-worktree retention/cleanup, and transactional install/update/rollback.

**No tests, CI, Windows build, Android build or user acceptance are claimed by this audit.**


---

## 9. Migration implementation update / Обновление реализации миграции

### RU — UIA-X build path

В рабочей ветке добавлено первое функциональное расширение единого сборщика:

- `desktop_uia` включён в dependency profile реестра.
- `Build-Oleg.ps1` вызывает `Invoke-UIAXProvisioning` в рамках обычного полного build pipeline.
- Внутренний `scripts/setup_uiax.ps1` принимает Python executable из build virtualenv и отдельный target root; PyInstaller output/work paths направлены в LocalAppData build-work.
- Добавлен `scripts/smoke_uiax_mcp.py`: проверяет MCP initialize, discovery обязательных UIA-X tools и корректное закрытие процесса на mock backend.
- Build candidate manifest теперь записывает `uiax_runtime_status`.
- Post-package verification проверяет наличие sidecar внутри Core и повторяет MCP smoke против упакованного EXE.
- Добавлены regression assertions в `tests/test_build_module_registry.py`.

Это закрывает только интеграцию UIA-X в сборочный pipeline. Тесты, PowerShell parsing, sidecar build и Windows packaged acceptance ещё не запускались в этой среде.

### EN — UIA-X build path

The first functional extension of the cumulative builder is now in the migration branch:

- Added `desktop_uia` to the registry dependency profile.
- `Build-Oleg.ps1` invokes `Invoke-UIAXProvisioning` as part of the normal full-build pipeline.
- The internal `scripts/setup_uiax.ps1` accepts the build-venv Python executable and target root; PyInstaller output/work paths are placed under LocalAppData build-work.
- Added `scripts/smoke_uiax_mcp.py` to verify MCP initialize, required UIA-X tool discovery, and process shutdown against the mock backend.
- The candidate manifest records `uiax_runtime_status`.
- Post-package verification checks the bundled sidecar and repeats the MCP smoke against the packaged EXE.
- Added regression assertions in `tests/test_build_module_registry.py`.

This closes only the UIA-X build-pipeline integration. Tests, PowerShell parsing, sidecar build, and Windows packaged acceptance have not been run in this environment.


### RU — Oleg Core packaging contract

Дополнительно закрыт риск скрытой зависимости от PyInstaller static import analysis:

- `oleg.spec` явно собирает package data через `collect_data_files("oleg_core")`.
- Все модули `oleg_core` добавляются через `collect_submodules("oleg_core")`.
- Если пакет недоступен в build environment, PyInstaller spec завершает анализ с понятной ошибкой вместо выпуска неполного EXE.
- Добавлены regression assertions в `tests/test_build_module_registry.py`.

Пакет устанавливается в build environment из `oleg_core/pyproject.toml`; фактическая сборка EXE и проверка запуска ещё не выполнены.

### EN — Oleg Core packaging contract

The migration branch now makes Core package collection explicit:

- `oleg.spec` collects package resources through `collect_data_files("oleg_core")`.
- All `oleg_core` modules are added through `collect_submodules("oleg_core")`.
- If the package is unavailable in the build environment, PyInstaller analysis fails with a clear error instead of silently producing an incomplete EXE.
- Regression assertions were added to `tests/test_build_module_registry.py`.

The package is installed non-editably from `oleg_core/pyproject.toml`; an actual EXE build and launch check have not yet been performed.

**Remaining build blocker:** the isolated worktree is implemented but not yet Windows-verified. A bounded cleanup/retention policy for old commit worktrees and full release/install lifecycle are still required.


### RU — Изоляция сборочного workspace

Следующий критический риск закрыт на уровне реализации:

- Внутренний helper `scripts/windows/Build-Oleg.Workspace.ps1` создаёт detached Git worktree в `%LOCALAPPDATA%\OlegAssistant\source-workspaces\<commit>`.
- Worktree повторно используется для того же commit, поэтому `Prepare` может подготовить окружение, а последующий `Build` — использовать его без повторной загрузки всех зависимостей.
- Проверяется чистота исходного checkout; допускается только известный pinned Video Agent patch.
- Video runtime, DeskDive, UIA-X, Worker bundling, pytest и PyInstaller теперь получают путь worktree, а не исходного checkout.
- При смене commit создаётся отдельный workspace; предыдущий сохраняется, пока не будет реализована безопасная политика очистки.
- Добавлены статические regression assertions для маршрутизации сборки через worktree.

PowerShell execution, pytest, PyInstaller и Windows acceptance не запускались. Это реализованная архитектурная изоляция, но ещё не подтверждённая работа на Windows.

### EN — Build workspace isolation

The next critical source-safety risk is now addressed in code:

- Internal helper `scripts/windows/Build-Oleg.Workspace.ps1` creates a detached Git worktree under `%LOCALAPPDATA%\OlegAssistant\source-workspaces\<commit>`.
- The worktree is reused for the same commit, allowing `Prepare` and a later `Build` to share the prepared environment.
- The source checkout is checked for local modifications; only the known pinned Video Agent patch is permitted.
- Video runtime, DeskDive, UIA-X, Worker bundling, pytest and PyInstaller now receive the worktree path instead of the user's source checkout.
- A new workspace is created when the source commit changes; previous workspaces are retained until a safe cleanup policy is implemented.
- Static regression assertions cover routing the pipeline through the isolated worktree.

PowerShell execution, pytest, PyInstaller and Windows acceptance have not run. This is implemented architectural isolation, not yet Windows-verified behavior.


---

## 10. CI evidence on current migration HEAD / Данные CI на текущем HEAD

The latest code head inspected is `8f422c502d0187082d730aefdff64afac526bc81`. GitHub Actions created these runs:

- Oleg Windows CI: run `52470310083` — failure; Linux validation and Windows test jobs both had empty step arrays; build job skipped.
- Oleg Core CI: run `52470310058` — failure; test job had an empty step array.
- Video Agent Windows Render Smoke: run `52470310051` — failure; job had an empty step array.
- UIA-X Windows integration: run `52470310047` — failure; job had an empty step array.
- Figma export tests: run `52470310098` — failure; job had an empty step array.

The inspected jobs failed before step execution. Their log endpoints continue returning 404 `BlobNotFound`. Therefore there is no evidence that pytest, PowerShell parsing, PyInstaller, or runtime smoke tests ran. Do not interpret these results as code-level test failures. GitHub Actions runner/billing infrastructure remains the immediate verification blocker.


---

## 11. Static migration validation / Статическая проверка миграционной линии

At HEAD `f02df82baf2d0129e59ce5ae8f729c35043b6072`:

- Registry schema: v2.
- Registered components: 15 total; 14 enabled Windows components; Android Gradle target is declared but disabled.
- Every registered in-process source path, Python package metadata path, Android project directory and PyInstaller spec path exists in the Git tree.
- Every dependency edge resolves to an enabled Windows component.
- The dependency graph is acyclic; topological order places Video Runtime before Video Worker and Core last.
- `Build-Oleg.ps1` contains 933 lines and has no duplicate function declarations.
- PR #60 is Draft/open, mergeable, based on `dev/4.3.0-dev29-core-baseline`; compare shows 750 commits ahead, 0 behind, 204 changed files.

These are Git-tree and static-structure checks only. They do not execute Python tests, parse PowerShell with the Windows parser, run PyInstaller, or prove runtime behavior.


---

## 12. Unified entry point and transactional deployment / Единая точка входа и транзакционное развёртывание

### RU
- Build-Oleg.ps1 остаётся единственной пользовательской точкой входа. Внутренние PowerShell/Python helpers вызываются оркестратором и не являются отдельными пользовательскими установщиками.
- Добавлены действия Deploy и Rollback. Deploy проходит через подготовку среды, тестовый gate, provisioning зарегистрированных runtime-компонентов, PyInstaller, проверку SHA-256 по Build Manifest и только затем заменяет каталог приложения.
- Перед заменой текущая версия копируется в %LOCALAPPDATA%\OlegAssistant\install-backups. Сначала готовится staging-каталог на том же диске, затем выполняется directory swap; при ошибке выполняется попытка вернуть прежний каталог.
- Rollback восстанавливает последнюю сохранённую версию для того же InstallPath. Резервные копии не удаляются автоматически. Пользовательские данные в AppData не затрагиваются.
- Для Deploy и Rollback требуется явный InstallPath; путь не угадывается и не меняется автоматически. Для обновления исходников, сборки и установки одним запуском передайте InstallPath в Update:
  ./Build-Oleg.ps1 -Action Update -InstallPath 'D:\OpenAI\oleg_build\dist\Олег'
- PR #16/#18 повторно сверены по файлам: текущая линия уже содержит Knowledge Graph, semantic extraction, визуальный UI и DAG guardrails. Текущие реализации строже исходных: privacy-фильтры исключают finance/archive/stale источники; Task Engine использует атомарные проверки зависимостей, crash-recovery acknowledgement и reminder outbox. Тесты графа расширены, тест guardrails совпадает с PR #18. Старые ветки не cherry-pick-ать.
- PR #43: 19 из 42 файлов совпадают побайтно. Текущие версии engine/runtime/UI отличаются, поскольку включают более новые Worker, сценарные, cancellation/progress и модульные контракты. В provisioner перенесены атомарная транзакция установки Node/FFmpeg/Canvas, rollback manifest и проверки exit code; PR #43 не объединять целиком.

### EN
- Build-Oleg.ps1 remains the only user-facing entry point. Internal PowerShell/Python helpers are orchestrated by it and are not separate user installers.
- Added Deploy and Rollback actions. Deploy runs environment preparation, the test gate, registered runtime provisioning, PyInstaller, Build Manifest SHA-256 verification, and only then replaces the application directory.
- Before replacement, the current version is copied to %LOCALAPPDATA%\OlegAssistant\install-backups. A staging directory is prepared on the same volume before the directory swap; failures trigger an attempt to restore the previous directory.
- Rollback restores the latest saved version for the same InstallPath. Backups are not automatically deleted. AppData user data is left untouched.
- Deploy and Rollback require an explicit InstallPath; no install location is guessed or silently changed. For a one-run source fast-forward, build and install, pass InstallPath to Update:
  ./Build-Oleg.ps1 -Action Update -InstallPath 'D:\OpenAI\oleg_build\dist\Олег'
- PR #16/#18 have been re-audited file by file: the current line already contains Knowledge Graph, semantic extraction, graph UI and DAG guardrails. Current implementations are stricter than the source branches: privacy filters exclude finance/archive/stale sources; Task Engine uses atomic dependency checks, crash-recovery acknowledgement and a reminder outbox. Graph tests are expanded, and the task guardrail test file matches PR #18. Do not cherry-pick the older branches.
- PR #43: 19 of 42 files are byte-identical. Current engine/runtime/UI versions differ because they contain newer Worker, scenario, cancellation/progress and modular contracts. The provisioner now includes a transactional Node/FFmpeg/Canvas install, manifest rollback and explicit exit-code checks; do not merge PR #43 wholesale.

Verification status: committed implementation and static assertions only. PowerShell parsing, pytest execution, PyInstaller, deploy/rollback on Windows and installed-app acceptance remain unverified while the Windows PC is offline and CI jobs fail before step execution.


### CI follow-up for unified build PR #61 / Повторная проверка CI для PR #61

- Runs 52471853241 and 52472244036 (Oleg Windows CI) completed with failure, but both test jobs (test-windows, validate-source-linux) contain empty step arrays and the build job was skipped.
- No test command, PowerShell parser, PyInstaller or runtime action was executed. Treat this as the same GitHub Actions runner/billing infrastructure blocker observed on the prior migration head, not as a code-level test failure.
- PR #61 remains Draft and mergeable. Windows acceptance remains 0%.


Для обновления исходной ветки, полной сборки и установки одним запуском используйте: ./Build-Oleg.ps1 -Action Update -InstallPath 'D:\OpenAI\oleg_build\dist\Олег'. Если InstallPath не передан, Update обновляет исходники и создаёт проверяемый build candidate без замены установленного приложения.
For a one-run source fast-forward, full build and install, use: ./Build-Oleg.ps1 -Action Update -InstallPath 'D:\OpenAI\oleg_build\dist\Олег'. Without InstallPath, Update refreshes the source and creates a verifiable build candidate without replacing the installed application.


## 13. Selective migration decisions / Решения по выборочной миграции

### RU
- PR #16: текущая линия содержит все проверенные базовые возможности Knowledge Graph/semantic extraction. Текущие graph/extractor и UI отличаются более строгими privacy/stale-source фильтрами и расширенными тестами; старые версии не переносить.
- PR #18: task DAG guardrails уже реализованы в текущих TaskEngine/Database: атомарные проверки статуса и циклов, отменённые prerequisites, crash recovery с явным acknowledgement, отложенный scheduler start и idempotent reminder outbox. Файл regression tests совпадает с PR #18; старую реализацию не переносить.
- PR #43: пофайловая сверка 42 путей: 19 файлов побайтно совпадают. В остальных текущие версии сохраняют более новые engine/runtime/UI контракты; исходная ветка не содержит текущих music mood, privacy/safety limits и части security policy tests. Из provisioner перенесены transactional rollback всех трёх runtime-компонентов и manifest, уникальные backup names и явные native exit-code checks. Остаётся финальный semantic review всех 42 путей и Windows acceptance; PR не объединять вслепую.
- PR #50: только GitHub Actions artifact retention; это не блокер единого локального сборщика.
- PR #51: release candidate manifest validator использует отдельную схему сервисов/контрактов и семи acceptance gates. Текущий Build Manifest имеет другую схему; сначала нужен adapter и реальные evidence для gates, иначе можно ошибочно маркировать кандидат accepted.
- PR #52: меняет только CI workflow. Не переносить без проверки job semantics; текущие runs всё ещё завершаются с пустыми step arrays.
- PR #53: отдельный Install-Oleg.ps1 намеренно не добавляется как второй пользовательский entry point. Его цель — покрыта Deploy/Update/Rollback внутри Build-Oleg.ps1.
- RHVoice follow-up и Android Companion deltas остаются отдельными потоками миграции.

### EN
- PR #16: the current line contains the reviewed Knowledge Graph/semantic-extraction capabilities. Current graph/extractor/UI versions add stricter privacy/stale-source filters and expanded tests; do not port the older versions.
- PR #18: task DAG guardrails already exist in current TaskEngine/Database: atomic state/cycle checks, cancelled-prerequisite rejection, crash recovery with explicit acknowledgement, deferred scheduler start and an idempotent reminder outbox. Its regression-test file matches PR #18; keep the newer implementation.
- PR #43: file-level review of 42 paths found 19 byte-identical files. Current versions of the remaining engine/runtime/UI files preserve newer scenario, Worker, cancellation/progress and modular contracts; the source branch also lacks some current music-mood and security-policy coverage. The provisioner now includes transactional rollback for Node/FFmpeg/Canvas and the manifest, transaction-scoped backup names and explicit native exit-code checks. Final semantic review and Windows acceptance remain; do not merge the PR blindly.
- PR #50: GitHub Actions artifact retention only; not a blocker for the unified local builder.
- PR #51: the release-candidate manifest validator uses a separate service/contract schema and seven acceptance gates. The current Build Manifest has a different schema; an adapter and real gate evidence are required before it can be used, otherwise a candidate could be incorrectly marked accepted.
- PR #52: CI workflow-only changes. Do not port without validating job semantics; current runs still fail with empty step arrays.
- PR #53: the separate Install-Oleg.ps1 is intentionally not added as a second user-facing entry point. Its purpose is covered by Deploy/Update/Rollback inside Build-Oleg.ps1.
- RHVoice follow-up and Android Companion deltas remain separate migration streams.


## 14. Branch consolidation and deletion gate / Консолидация и удаление веток

### RU
- На последней полной пагинации GitHub API найдено 202 ветки. В репозитории остаются несколько открытых Draft PR, включая #58–#61 и отдельные feature streams.
- Рабочая линия: integration/unified-build-compilation-20261229; PR #61 открыт как Draft и основан на integration/oleg-single-mainline-20261229. PR #60 также остаётся Draft; default branch main ещё не является проверенной итоговой линией.
- До удаления веток необходимо: закончить file-level migration review, проверить Build-Oleg.ps1, получить исполняемые CI jobs, выполнить Windows acceptance, зафиксировать release tags и сохранить только нужные recovery backups.
- PR #16/#18 нельзя считать мигрированными целиком: их уникальные изменения затрагивают Core/Memory/Task Engine и должны быть приведены к правилу неизменяемого ядра.
- В текущем GitHub connector нет операции удаления branch refs. Поэтому destructive cleanup не выполнялся. После подтверждённой миграции ветки будут удаляться централизованно, с сохранением одной рабочей линии и необходимых резервных точек.

### EN
- The latest fully paginated GitHub API inventory returned 202 branches. Several Draft PRs remain open, including #58–#61 and separate feature streams.
- Working line: integration/unified-build-compilation-20261229; PR #61 is open as Draft against integration/oleg-single-mainline-20261229. PR #60 also remains Draft; default branch main is not yet a verified final line.
- Before deleting branches: finish file-level migration review, validate Build-Oleg.ps1, obtain executable CI jobs, complete Windows acceptance, create release tags and retain only necessary recovery backups.
- PR #16/#18 cannot be treated as fully migrated: their unique changes touch Core/Memory/Task Engine and must comply with the immutable-Core constraint.
- The current GitHub connector does not expose a branch-ref deletion operation. No destructive cleanup has been performed. Once migration is verified, branch deletion will be centralized, leaving one working line and the required recovery points.


## 15. Build orchestrator runtime dispatch repair / Восстановление диспетчеризации runtime в сборщике

### RU
- Повторная проверка Build-Oleg.ps1 выявила, что основной сценарий вызывал Invoke-RegisteredRuntimeProvisioning и Invoke-PackagedRuntimeVerification, но определения отсутствовали. Реальная FullBuild/Build ветка могла останавливаться до PyInstaller. Восстановлены пять функций: Invoke-VideoRuntimeProvisioning, Invoke-DeskDiveProvisioning, Invoke-UIAXProvisioning, Invoke-RegisteredRuntimeProvisioning и Invoke-PackagedRuntimeVerification.
- Все три runtime handlers теперь вызываются из build registry и получают только изолированный commit-keyed worktree:
  - Video: transactional Node.js/FFmpeg/Canvas provisioning; voice Python venv is staged, import-verified and moved atomically, while incompatible existing environments are preserved.
  - DeskDive: официальный pinned v0.5.2 archive, SHA-256 verification, MCP handshake, staged install/rollback.
  - UIA-X: build sidecar из build Python, MCP handshake, backup/rollback.
- После PyInstaller проверяются фактические runtime-файлы внутри dist, SHA-256 сверяется с источником; выполняются packaged UIA-X и DeskDive MCP smoke, Node/FFmpeg/ffprobe и Canvas smoke.
- Устранён duplicate key desktop_uia в pyproject.toml, из-за которого TOML parser мог отвергать project metadata.
- Allow-list известных изменений pinned explainer-video submodule расширен на score.mjs: caption-disable patch больше не блокирует повторное использование build worktree и безопасный Update.
- Обновлены статические regression tests и workflow path/test list. Тесты пока не запускались: Oleg Windows CI run 52496679290 и Video Agent Render Smoke run 52496679270 завершились до первого шага (steps=null), Windows PC offline. PowerShell parser, PyInstaller и packaged smoke acceptance остаются непроверенными.

### EN
- A fresh Build-Oleg.ps1 audit found that the main flow called Invoke-RegisteredRuntimeProvisioning and Invoke-PackagedRuntimeVerification without defining them. FullBuild/Build could stop before PyInstaller. Restored five functions: Invoke-VideoRuntimeProvisioning, Invoke-DeskDiveProvisioning, Invoke-UIAXProvisioning, Invoke-RegisteredRuntimeProvisioning and Invoke-PackagedRuntimeVerification.
- All three runtime handlers are now dispatched from the build registry and receive only the isolated commit-keyed worktree:
  - Video: transactional Node.js/FFmpeg/Canvas provisioning; voice Python venv is staged, import-verified and atomically installed without overwriting an incompatible existing environment.
  - DeskDive: official pinned v0.5.2 archive, SHA-256 verification, MCP handshake and staged install/rollback.
  - UIA-X: sidecar build with the build Python, MCP handshake and backup/rollback.
- After PyInstaller, actual runtime files inside dist are verified and SHA-256 compared with their sources; packaged UIA-X and DeskDive MCP smoke plus Node/FFmpeg/ffprobe and Canvas smoke are run.
- Removed the duplicate desktop_uia key from pyproject.toml, which could make TOML parsing reject project metadata.
- Extended the pinned explainer-video submodule allow-list to include score.mjs, so the caption-disable patch no longer blocks reusable worktrees or safe Update.
- Updated static regression tests and workflow path/test lists. Tests remain unexecuted: Oleg Windows CI run 52496679290 and Video Agent Render Smoke run 52496679270 failed before step 1 (steps=null), and the Windows PC is offline. PowerShell parsing, PyInstaller and packaged-smoke acceptance remain unverified.
