# Oleg MVP Integration Batches / Пакетная интеграция MVP Олега

**Updated / Обновлено:** 2027-01-01  
**Baseline / База:** `06e371bc1171bfdfdaa794384c7e7b32334e72e7` — verified Phase 6H Windows feature candidate  
**Target / Цель:** one reproducible Windows MVP containing the continuous execution engine, first-party Knowledge Core, protected integrations and session UI.

## Executive decision / Принятое решение

Do not merge PRs #69, #79, #81, #85 or #86 wholesale. Their histories diverge from the verified integration baseline and overlap in runtime, security, tool registry, UI, build metadata and video-runtime files. Integrate by functional package, preserve each source branch, and require a complete CI gate after each package.

Не сливать PR #69, #79, #81, #85 и #86 целиком. Их истории расходятся с проверенной интеграционной базой, а изменения пересекаются в runtime, безопасности, реестре инструментов, UI, метаданных сборки и Video Agent. Переносить изменения функциональными пакетами, сохраняя исходные ветки; после каждого пакета запускать полный CI.

## Batch 0 — Baseline freeze / Фиксация базы

- Pin the baseline commit and record its CI evidence.
- Keep the existing Phase 6H candidate immutable.
- Use a new integration branch for all consolidation work.
- Do not retarget, close, delete or force-push existing PR branches.

- Зафиксировать базовый commit и результаты CI.
- Не менять проверенный Phase 6H candidate.
- Все работы по консолидации вести в отдельной ветке.
- Не перенаправлять, не закрывать, не удалять и не force-push существующие PR.

**Exit gate:** baseline tree and CI evidence are recorded; no source branch is modified.

## Batch 1 — Security and external execution / Безопасность и внешнее исполнение

Sources: PR #69 and PR #79.

Scope:
- OpenClaw Gateway and scoped device identity.
- DPAPI protected identity storage and symlink rejection.
- Windows Job Object process-tree lifecycle for MCP stdio children.
- Protected provider secrets and connection settings.
- Tool permission, idempotency, lease and audit contracts.
- Google Workspace / external-agent adapters.

Conflict cluster:
- `app/core/mcp_stdio.py`
- `app/core/openclaw_gateway.py`
- `app/core/security.py`
- `app/core/protected_secrets.py`
- `app/core/knowledge_connection_settings.py`
- `app/core/task_delegation.py`
- `app/core/tool_registry.py`
- `app/bootstrap/runtime.py`

Integration rule: retain the newest security fixes from both branches; never resolve by blindly selecting an entire branch version. Add focused regression tests for symlink rejection, process-tree cleanup, protected-secret round trips, approval/idempotency and lease expiry.

**Exit gate:** focused security tests and full Windows/Linux CI pass on the batch branch.

## Batch 2 — First-party Knowledge Core / Собственное ядро знаний

Source: PR #81, reconciled with the security contracts from Batch 1.

Scope:
- Knowledge Core storage and lifecycle.
- Knowledge graph, semantic extraction and memory integration.
- Import/read adapters and source provenance.
- Backup, restore, scheduling and conflict/staleness metadata.
- Knowledge UI bridge and graph navigation.

Conflict cluster:
- `app/core/knowledge_core.py`
- `app/core/knowledge_graph.py`
- `app/core/knowledge_integrations.py`
- `app/core/knowledge_backup.py`
- `app/core/knowledge_extraction.py`
- `app/core/memory.py`
- `app/bootstrap/runtime.py`
- `app/ui/main_window.py`
- `app/ui/web_bridge.py`
- `app/webui/app.js`

Integration rule: keep Knowledge Core first-party; external vaults remain optional import/sync adapters. Preserve source references and backup compatibility. Verify graph CRUD, extraction, import restrictions, backup/restore and UI navigation.

**Exit gate:** knowledge-focused regression suite and full Windows/Linux CI pass.

## Batch 3 — Continuous execution and adaptive resources / Непрерывное исполнение и адаптивные ресурсы

Source: PR #85, reconciled with Batches 1–2.

Scope:
- Persistent continuous sessions and bounded child plans.
- Planner retry/backoff with persisted retry state.
- Pause/resume/cancel and safe-boundary semantics.
- Ambiguous interrupted external actions require reconciliation; no blind replay.
- Hardware monitor host, resource-aware dispatch and cooperative shutdown.

Conflict cluster:
- `app/core/continuous_execution.py`
- `app/core/agent_dispatcher.py`
- `app/core/agent_orchestrator.py`
- `app/core/hardware_monitor_host.py`
- `app/core/shutdown_coordinator.py`
- `app/bootstrap/runtime.py`
- `oleg_core/src/oleg_core/hardware_monitor.py`
- `oleg_core/src/oleg_core/hardware_monitor_service.py`

Integration rule: preserve SQLite migration compatibility and existing dispatcher/security gates. Confirm that measured resource budgets actually constrain concurrency; telemetry alone is not enforcement.

**Exit gate:** restart/recovery, pause-at-safe-boundary, retry/backoff, ambiguous-child blocking and resource-throttling tests pass; full CI passes.

## Batch 4 — Session UI and unified workflow / UI сессий и единый сценарий

Source: PR #86, reconciled with Batches 1–3.

Scope:
- Session state, active plan and blocker visibility.
- Pause, continue and cancel controls.
- Completed/blocked package counts and last error.
- Consistent desktop and web bridge behavior.
- All controls remain actionable; unavailable modules show an explicit in-development state.

Conflict cluster:
- `app/ui/main_window.py`
- `app/ui/agent_pages.py`
- `app/ui/web_bridge.py`
- `app/webui/app.js`
- `app/webui/index.html`
- `app/webui/styles.css`

Integration rule: UI reflects persisted backend state; it must not simulate success locally. Verify control actions against the real session service.

**Exit gate:** desktop/web UI tests pass and a full end-to-end session scenario succeeds.

## Batch 5 — Release candidate / Кандидат релиза

- Run the full Windows and Linux test suites.
- Build the single `Олег.exe` application payload and the per-user `Oleg-Setup-<version>-x64.exe` installer from the same consolidated commit.
- Verify clean-profile startup, packaged tools, model connection, task execution, pause/resume, restart recovery and shutdown.
- Verify installer compilation, Windows x64 / Windows 10 22H2+ gating, per-user installation, shortcuts, version alignment and SHA256.
- Run clean-VM install → upgrade → uninstall acceptance; confirm user data under `%LOCALAPPDATA%\\OlegAssistant` survives upgrades and uninstall.
- Generate portable archive, installer and SHA256 files; record exact commit and artifacts.
- Keep Android, live OAuth and physical-device acceptance explicitly open until tested.

- Запустить полный Windows/Linux CI.
- Собрать payload приложения с `Олег.exe` и установщик `Oleg-Setup-<версия>-x64.exe` из одного consolidated commit.
- Проверить чистый профиль, упакованные инструменты, подключение модели, выполнение задач, паузу/продолжение, восстановление после перезапуска и завершение.
- Проверить компиляцию установщика, ограничения Windows x64 / Windows 10 22H2+, установку для пользователя, ярлыки, совпадение версий и SHA256.
- На чистой VM проверить установку → обновление → удаление; убедиться, что пользовательские данные в `%LOCALAPPDATA%\\OlegAssistant` сохраняются после обновления и удаления.
- Создать portable-архив, установщик и SHA256-файлы; зафиксировать commit и артефакты.
- Не объявлять Android, OAuth и физическую приёмку готовыми до фактической проверки.

**Final exit gate:** one consolidated commit has green mandatory CI, successful Windows packaging and recorded end-to-end acceptance. A CI artifact is still a candidate, not a production release.

## Dependency order / Порядок зависимостей

```text
Verified Phase 6H baseline
          |
          v
Batch 1: Security + external execution
          |
          v
Batch 2: First-party Knowledge Core
          |
          v
Batch 3: Continuous execution + resources
          |
          v
Batch 4: Session UI + workflow
          |
          v
Batch 5: Windows MVP candidate + acceptance
```

Batches 1 and 2 may be prepared in parallel at the file-analysis level, but Batch 2 must be integrated against the finalized security contracts. Batches 3 and 4 are similarly coupled through runtime and UI bridge contracts.

Пакеты 1 и 2 можно анализировать параллельно, но пакет 2 интегрируется поверх зафиксированных контрактов безопасности. Пакеты 3 и 4 также связаны через runtime и UI bridge.

## Evidence ledger / Реестр доказательств

| Item / Пункт | Current evidence / Текущее подтверждение | Status |
|---|---|---|
| Phase 6H baseline | Windows/Linux tests, Core, UIA-X, Figma and Video Agent CI green; Windows candidate artifact uploaded | 🟢 |
| PR #69 security/external execution | Feature-branch CI green; not integrated into baseline | 🟡 |
| PR #79 protected settings | Feature-branch CI green; not integrated into baseline | 🟡 |
| PR #81 Knowledge Core | Feature-branch CI green; not integrated into baseline | 🟡 |
| PR #85 continuous execution | Feature-branch CI green; not integrated into baseline | 🟡 |
| PR #86 session UI | Feature-branch CI green; not integrated into baseline | 🟡 |
| Windows setup.exe | PR #89 merged as `311867fa20daed7a20acd808e2ddd9716d64ed5e`; Windows/Linux tests, frozen-app startup, Inno Setup compilation, archive verification and SHA256 passed; Windows candidate artifact `18383497874` uploaded; installer `Oleg-Setup-4.3.0.dev12-x64.exe` SHA256 `c93bf0be1193f7e70d560264b3f90f7e3efb00abc25f8aa3e03ce7ee26ff1324`. Clean-VM install/upgrade/uninstall acceptance remains open. | 🟢 |
| Resource lease heartbeat | PR #88 merged as `5f8ae3d023d41abad56572881655168de3cd853e` after Oleg Core, full Windows/Linux suites and Windows feature-candidate packaging passed. | 🟢 |
| Installer upgrade safety | PR #89 includes `CloseApplications=yes`, stable AppId upgrade behavior and a regression contract; CI build and artifact upload passed. Clean-VM upgrade/data-preservation acceptance is still open. | 🟡 |
| Local dependency diagnostics | PR #90 read-only discovery: Linux and Windows full test suites passed; Windows candidate packaging is running. PR #91 first-run UI integration is open with Linux/Windows CI running. Neither is merged yet. | 🟡 |\n| Consolidated end-to-end MVP | Not yet run on one combined tree | 🔴 |

## 2027-01-01 independent integration audit / Независимый интеграционный аудит

**Finding / Вывод:** feature-branch CI success is not equivalent to product integration. The current PR graph contains two materially divergent foundations and a later linear stack of dependent changes.

| PR | Base vs head comparison | Current gate |
|---|---|---|
| #81 Knowledge Core | 125 commits ahead, 53 behind; compare status: diverged | Open, Draft, GitHub mergeable=false |
| #85 Continuous execution | 116 ahead, 50 behind; compare status: diverged | Open, Draft, GitHub mergeable=false |
| #112 Reconciliation | 4 ahead, 0 behind | Windows tests, Linux validation and candidate packaging passed |
| #113 Security approval | 9 ahead, 0 behind | Windows tests, Linux validation, UIA-X and Figma passed |
| #115 Planner context | 2 ahead, 0 behind | Windows tests, Linux validation, UIA-X and Figma passed; candidate packaging was still running at audit time |
| #116 Recovery UI | 9 ahead, 0 behind | Windows tests, Linux validation, UIA-X and Figma passed; candidate packaging was still running at audit time |
| #117 Worker idempotency | 3 ahead, 0 behind | Windows tests, Linux validation, UIA-X and Figma passed; candidate packaging was still running at audit time |

The #112–#117 stack is internally linear, but it does not resolve the #81/#85 divergence. Do not treat the number of green feature-branch workflows as an integrated MVP score.

Цепочка #112–#117 линейна внутри себя, но не устраняет расхождение #81/#85. Нельзя считать количество успешных CI на отдельных feature-ветках показателем интегрированной готовности MVP.

### Corrective delivery policy / Корректирующая политика поставки

1. **Freeze feature expansion:** do not open additional feature PRs until the current integration blockers have an explicit resolution plan.
2. **Reconcile the foundations:** compare the 53-commit and 50-commit divergence against the pinned Phase 6H baseline; integrate by functional batches, never by blindly merging the whole divergent branch.
3. **Promote one integration line:** security/external execution → Knowledge Core → continuous execution/resource enforcement → session UI → recovery/idempotency.
4. **Build vertical acceptance tests:** one real goal must be planned, executed through tools, grounded in Knowledge Core, paused/resumed, recovered after restart, and reported with evidence. A second scenario must cover an ambiguous external side effect and require explicit user reconciliation before any retry.
5. **Use one release-candidate commit:** full Windows/Linux tests, UIA-X, Figma export, Windows packaging, installer acceptance and end-to-end scenarios must run against the same consolidated commit.
6. **Measure product outcomes:** report both implementation and verification only on the consolidated line. Keep isolated branch work visible as pending integration, not as MVP completion.
7. **Preserve all existing PRs and source branches** until the consolidated replacement is tested; no force-push, history rewrite, or merge bypass.

### Audit exit criteria / Критерии выхода из аудита

- [ ] #81 and #85 divergence resolved through reviewed functional integration.
- [ ] No unresolved merge conflicts in the consolidated runtime, security, tool registry, Knowledge Core or UI bridge.
- [ ] #112–#117 capabilities integrated without duplicate or contradictory recovery/idempotency paths.
- [ ] End-to-end goal execution and restart-recovery tests pass on the same commit.
- [ ] Windows candidate and setup installer built from that exact commit.
- [ ] Roadmap percentages recalculated from consolidated-branch evidence.

## Working rules / Правила работы

1. Preserve all source branches and PRs until the consolidated replacement is reviewed and verified.
2. Never resolve a shared-file conflict by taking “ours” or “theirs” without inspecting the behavioral delta.
3. Keep a file-level provenance map for every transplanted change.
4. After each batch, run focused tests first, then the full platform matrix.
5. Update percentages only from code and test evidence on the consolidated branch.
6. No merge bypass, no force push, no claim of completion from authored tests or unverified artifacts.
7. Treat `setup.exe` as a required Windows MVP artifact; a successful compile is not a substitute for clean-machine install/upgrade/uninstall acceptance.
