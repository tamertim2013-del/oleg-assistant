# Oleg MVP progress register / Реестр требований и прогресса MVP

**Baseline date / Дата базовой оценки:** 2027-01-02  
**Scope / Объём:** Windows-first Oleg MVP. Android is a separate platform milestone and is not included in the Windows MVP denominator.  
**Status / Статус:** first controlled register; percentages below are inherited engineering estimates and remain provisional until each weighted requirement is audited against the current candidate head.

## 1. Measurement contract / Правила измерения

Three independent measures are reported. They must never be merged into one ambiguous "verified" percentage.

- **Implementation / Реализация:** proportion of weighted acceptance criteria implemented in the candidate source. A test written but not run is not proof of implementation.
- **CI verification / Проверка CI:** proportion of weighted criteria exercised successfully by automated tests or build/packaging acceptance on a real CI runner. Source tests alone do not prove packaging or runtime acceptance.
- **Target-PC acceptance / Приёмка на целевом ПК:** proportion of weighted criteria actually exercised on the user's Windows PC using the candidate under evaluation. Hosted CI and a previous candidate do not count.

For each criterion, record a state: 0 = absent; 0.25 = skeleton; 0.5 = partial implementation; 0.75 = implemented with meaningful automated coverage; 1 = complete for that criterion. CI and target-PC state use the same scale but require their own evidence. Weighted percentage:

P = 100 × Σ(weight × state) / Σ(weight)

Weights are frozen for this MVP baseline. New ideas and post-MVP scope go into a separate backlog; they do not silently increase the denominator. A criterion may be counted only once even if multiple PRs contain overlapping code. Draft PRs count as candidate implementation, not integrated release completion.

## 2. Frozen Windows MVP requirement groups / Зафиксированные группы требований

| ID | Weight | Requirement group / Группа требований | Exit evidence / Критерий выхода |
|---|---:|---|---|
| R1 | 8 | Windows application, UI, startup/shutdown / Приложение, интерфейс, запуск и закрытие | Frozen app launches, reaches usable UI, handles graceful shutdown and clean profile. |
| R2 | 8 | Local model routing and chat / Локальная модель и чат | Model discovery, routing, timeout/error handling and real local Qwen conversation on target PC. |
| R3 | 12 | Autonomous execution, task DAG, checkpoints and recovery / Автономное выполнение и восстановление | Multi-step task execution, pause/resume/cancel, restart recovery, idempotency and long-run resource control. |
| R4 | 10 | Security, approvals and tool execution gateway / Безопасность, подтверждения и шлюз инструментов | Default-deny, one-time approval, audit, path/network boundaries, typed contracts and end-to-end authorization. |
| R5 | 10 | Knowledge Core, memory, RAG and interactive mind map / База знаний, память, RAG и mind map | SQLite persistence, search, source provenance/privacy, graph navigation/editing and recovery. |
| R6 | 8 | Voice input/output / Голосовой ввод и вывод | GigaAM primary, Whisper fallback, optional TTS, packaged models/runtime, real microphone and playback. |
| R7 | 10 | Desktop/browser automation / Управление ПК и браузером | Real GUI/browser workflows, visible progress, interruption, approvals and verified task outcome. |
| R8 | 8 | Video Agent / Видеоагент | Complete packaged runtime, render workflow, output QA, approval and AgentRuntime E2E. |
| R9 | 15 | Unified setup, update, rollback and uninstall / Установщик, обновление, откат и удаление | setup.exe preflight, per-user install, transactional update, cross-version upgrade, rollback/recovery, data preservation, hashes. |
| R10 | 6 | Local data integrity, diagnostics and resource coordination / Целостность данных, диагностика и ресурсы | SQLite migration/backup/integrity, process locks, logs, resource limits and restart resilience. |
| R11 | 5 | MVP integrations / Интеграции MVP | Required provider adapters, explicit permissions, safe failure modes and live validation for integrations included in the Windows MVP release. |
|  | **100** | **Total / Итого** | **Frozen denominator / Знаменатель зафиксирован.** |

Android Companion, Photoshop/Figma advanced workflows and optional future integrations are tracked separately unless explicitly promoted into this Windows MVP scope through a documented scope change.

## 3. Provisional module snapshot / Предварительный срез модулей

These are the last available engineering estimates before the requirement-by-requirement audit. They are not calculated from the frozen weights yet and must not be presented as precise release-readiness scores.

| Module / Модуль | Implementation / Реализация | CI verified / Проверено CI | Target-PC acceptance / Приёмка ПК |
|---|---:|---:|---:|
| Central executor / Центральный исполнитель | 84% | 82% | 0% on current candidate |
| Task recovery / Восстановление задач | 82% | 82% | 0% on current candidate |
| Knowledge Core + Mind Map / Ядро знаний и mind map | 88% | 84% | 0% on current candidate |
| SQLite and process locks / SQLite и блокировки | 90% | 95% | 0% on current candidate |
| ModelRouter / Маршрутизация моделей | 85% | 78% | 0% on current candidate |
| Windows UI / Интерфейс Windows | 86% | 82% | 0% on current candidate |
| Voice / Piper / Голос | 80% | 78% | 0% on current candidate |
| Desktop automation / Управление ПК | 76% | 70% | 0% on current candidate |
| Video Agent / Видеоагент | 75% | 72% | 0% on current candidate |
| Security / Безопасность | 82% | 82% | 0% on current candidate |
| Installer / Установщик | 84% | 84% | 0% on current candidate |
| Skills & Plugins / Навыки и плагины | 75% | 75% | 0% on current candidate |
| Execution Gateway / Шлюз выполнения | 85% | 90% | 0% on current candidate |

**Legacy overall baseline / Предыдущая общая оценка:** 81% implementation / 81% CI-verified. This remains a provisional reference only. It is not recalculated by averaging module rows because modules overlap and have unequal weights. The first requirement-level audit must replace it with weighted scores and an evidence ledger.

**Target-PC acceptance note / Примечание по приёмке:** 0% means no acceptance evidence has been recorded for the current integrated candidate on the target PC. It does not mean that no earlier local experiments ever ran. The remote workstation is currently offline; hosted CI cannot substitute for this gate.

## 4. Current CI evidence update / Обновление подтверждений CI

- PR #134, run [#53340735656](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53340735656): Linux and Windows source jobs passed; Windows app freeze, DeskDive MCP, packaged Video Agent runtime/render, and `setup.exe` plus installer SHA-256 generation passed. **Silent setup install/uninstall acceptance failed**, so archive/hash verification and artifact upload were skipped. The failure is superseded by the integrated investigation in PR #150.
- PR #150, run [#53340882608](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53340882608): Linux and Windows source validation and isolated transactional rollback/recovery acceptance passed; `setup.exe` and SHA-256 were generated. Cross-version acceptance failed because the legacy fixture returned exit code 0 while `Олег.exe` was absent from the requested directory. Inno Setup's AfterInstall exception did not propagate a non-zero process exit code. The run log confirms that only uninstaller files remained in the target directory; archive and artifact upload were skipped.
- PR #150 follow-up, run [#53344155450](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53344155450): Linux validation passed; Windows source suite passed **453 tests, 3 skipped, 2 warnings**; isolated transactional rollback/recovery acceptance passed. DeskDive, Video Agent runtime/render, frozen Windows app startup, desktop-folder build and `setup.exe` + SHA-256 compilation passed. Cross-version acceptance failed during the legacy fixture install with correctly propagated exit code **4**; `update-last-failure.log` was absent, and install/uninstall, archive/hash verification and artifact upload were skipped. PR #150 commits `e90a3c4` and `2c642ef` add an outer diagnostic boundary and a preflight-reporting contract test; this follow-up has not yet been CI-verified and the root cause remains open.
- PR #151, run [#53341785107](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53341785107): Linux validation passed; Windows full suite passed **884 tests, 10 skipped**, followed by **99 Core regression tests**. Two datetime deprecation warnings remain. Candidate-build job was skipped.
- PR #152, run [#53343036294](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53343036294): Linux and Windows source validation passed; candidate packaging was skipped for the documentation branch. The latest documentation commit was subsequently validated by run [#53344307839](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53344307839): Linux and Windows source jobs passed; candidate packaging was skipped as expected.
- PR #29 Skills & Plugins, run [#53343594660](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53343594660): Linux and Windows source/test jobs passed; candidate packaging was skipped. The single-doc-commit base divergence was isolated and reconciled by retargeting the Draft PR to a new baseline branch at the common ancestor; GitHub now reports `mergeable=true`. The source code is unchanged from the tested head; the later documentation-only reconciliation is covered by PR #152's fresh source CI, not a new PR #29 source run.
- PR #154 was closed after its base moved. Its security fix was rebased into Draft PR #155 on the latest PR #29 head. Previous equivalent code passed Windows **455 tests, 3 skipped** and Linux **455 tests, 3 skipped** in run [#53343708019](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53343708019); the rebased PR #155 run [#53345002745](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53345002745) has Linux validation passed and Windows full tests still running. No packaging or target-PC acceptance is claimed.

- PR #146 is the clean reconciled replacement for historical PR #29, based on the verified PR #28 Security Baseline; it remains Draft. PR #156 carries the legacy enablement security fix on top of PR #146. Exact run [#53345567899](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53345567899) passed Windows and Linux source suites: **511 passed, 3 skipped** on each platform (2 Windows warnings). Packaging skipped; no target-PC acceptance.
- PR #147 Core Execution Gateway adds an authorization-before-cache regression: a cached success must not bypass a newly changed SecurityManager denial. Exact-head run [#53345894282](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53345894282) is running; no pass is claimed yet.

See the phase-1 bilingual criterion evidence inventory in [MVP_REQUIREMENT_EVIDENCE_RU_EN.md](MVP_REQUIREMENT_EVIDENCE_RU_EN.md). It maps R1–R11 source/tests, observed CI and remaining acceptance without assigning unsupported weighted scores.

## 5. Reporting rules / Правила отчётности

1. Recalculate weighted percentages after every coherent, verified package; never hold a percentage constant just because a different gate is pending.
2. Keep implementation, CI and target-PC acceptance separate.
3. Cite the exact PR, commit, workflow run, job and acceptance step for every changed score.
4. Distinguish a source-test pass from packaging, installer acceptance, live provider use and target-PC acceptance.
5. Deduplicate overlapping implementation across PRs.
6. If evidence is insufficient, mark the criterion **not assessed** rather than inventing a score.
7. Keep Draft PRs Draft until dependency reconciliation and CI are green. Do not merge automatically.
8. Update this register and the executive roadmap together; preserve prior snapshots as dated history.

## 6. Next audit sequence / Следующий аудит

1. Complete PR #150 follow-up CI and inspect the emitted transactional failure report; finish cross-version upgrade, install/repair/uninstall and archive/hash acceptance.
2. Validate the synthetic previous-version fixture's limitations and, where possible, test against a genuinely prior released installer; PR #151 source CI alone is insufficient.
3. Audit each R1–R11 criterion against the current candidate branches and map each criterion to one canonical PR/test.
4. Recalculate weighted implementation and CI percentages from the register.
5. Record target-PC acceptance as pending until the device is online and the current candidate is installed and exercised.
6. Reconcile integration dependencies and publish a single bilingual release checklist.
