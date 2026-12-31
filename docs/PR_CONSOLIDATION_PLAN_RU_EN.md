# Oleg PR Consolidation Plan / План объединения PR Олега

**Date / Дата:** 2026-12-31  
**Repository / Репозиторий:** `tamertim2013-del/oleg-assistant`  
**Evidence / Основание:** open PR metadata, branch/base relationships and changed-file lists retrieved from GitHub. This is a consolidation proposal, not permission to merge unreviewed code.

## RU — Рекомендуемая стратегия

### 1. Основная линия интеграции

| Приоритет | PR | Содержание | Решение |
|---|---:|---|---|
| P0 | #60 | Единая основная линия Oleg 4.3, миграция и аудит компонентов | Сначала завершить проверку и принять как базу |
| P0 | #61 | Единый build/deploy/rollback поверх #60 | Держать следующим PR в стеке; принять после clean Windows build |
| P0 | #63 → #66 → #67 | Video Agent: topic/scenario → persistence → first render queue | Линейный стек; объединить в один релизный пакет после CI и реального MP4 |
| P1 | #62 | Motion-reference contracts | Включить в тот же Video Agent пакет после контрактных тестов |
| P1 | #64 + #65 | Две документационные ветки Video Agent | Объединить в один docs-only PR или включить в #63–#67 |

**Важно:** #63 базируется на #61, #66 — на #63, #67 — на #66. Это уже стек зависимостей. Не пытаться сливать их в произвольном порядке. Практичный вариант — один release PR после прохождения всех тестов; если GitHub review/CI удобнее по частям, сливать строго по цепочке #60 → #61 → #63 → #66 → #67, затем #62.

### 2. Старые ветки, которые не следует сливать повторно без diff-а

| PR | Содержание | Рекомендация |
|---:|---|---|
| #58 | Старая mega-consolidation ветка, 1175 commits, 441 files, mergeable=false | Не сливать; #60 — более новая линия. После проверки ancestry закрыть как superseded |
| #59 | Phase 6H composition, основан на #58 | Проверить, что изменения уже перенесены в #60; не вливать поверх новой линии вслепую |
| #47 | Worker Gateway foundation | Контракты WorkerGateway уже присутствуют в #60; проверить ancestry, вероятно source PR |
| #48 | Старый Video MCP worker, mergeable=false | Не сливать; конфликтующая/устаревшая ветка |
| #54 | Video Agent process worker v2, основан на #47 | Сверить с worker/process кодом #60; не дублировать при наличии в migration baseline |
| #55 | Ранняя версия cumulative build orchestrator | Сверить с #61; вероятно superseded, не сливать параллельно |
| #56 | Animation codegen на старой build/video цепочке | Перенести только уникальные изменения, если отсутствуют в #60/#67 |

#60 содержит ключевые файлы нового Core/Worker/Video/Build состава, включая `worker_contracts.py`, `EngineManager`, `ToolRegistry`, `Video Agent process worker`, `Build-Oleg.ps1` и build manifest. Это сильный признак того, что часть старых веток уже была перенесена в новую линию, но перед закрытием каждой ветки нужно проверить commit ancestry и точный diff.

### 3. Core, Skills, Memory и безопасность

| Группа PR | Тематика | Решение |
|---|---|---|
| #23–#29 | Modular Core, composition root, schema contracts, typed domains, security, Skills lifecycle | Логически один Core Foundation пакет. Проверить включение в #60; не вливать повторно, если код уже в baseline |
| #16–#19 | Knowledge Graph, reminders/timezone, task DAG/guardrails | Один Memory + Tasks package. #19 — интеграционный стек; проверить, что #60 содержит все миграции и тесты |
| #45 + #46 | Отдельный `oleg_core`: model coordination + RAM/VRAM resource coordination | Не подключать как второй Core. Перенести полезные алгоритмы в существующий ResourceManager/CoreCoordination только после аудита API и ownership |
| #28 | Security gates | Не отделять от ToolRegistry/typed contracts при интеграции; проверять как обязательную часть Core Foundation |
| #29 | Skills & Plugins lifecycle | Интегрировать в единую SkillRegistry; не создавать второй каталог навыков |

### 4. Build, CI и release engineering

| PR | Содержание | Решение |
|---:|---|---|
| #50 | Retention Windows artifacts | Объединить с CI workflow hardening |
| #51 | Build candidate manifest validator | Включить в Build & Release пакет |
| #52 | Windows CI consolidation | Объединить с #50 и release checks |
| #53 | One-command Windows bootstrap installer | Включить в единый Windows setup/release пакет после smoke |
| #61 | Transactional deploy and rollback | Главная реализация; принять поверх #60 |
| #11 | Frozen EXE startup smoke | Включить в обязательные release gates |
| #55 | Старый cumulative build orchestrator | Не сливать параллельно с #61; проверить уникальные части |

**Целевая форма:** один Build & Release PR с единым orchestrator, manifest validation, transactional rollback, artifact retention, installer/bootstrap, clean Windows EXE smoke и единым workflow. Сохранить один главный PowerShell entrypoint.

### 5. Video Agent: не смешивать две конкурирующие реализации

- #32 / #42 / #43 — более ранняя линия Remotion/render pipeline. #43 — крупный, неmergeable PR с 344 commits.
- #63 / #66 / #67 — новая линия с отдельными стадиями topic/scenario, persistence и first render; #67 содержит 436 commits и 63 файла, но в описании CI и настоящий MP4 всё ещё не подтверждены.

**Рекомендация:** считать #63–#67 основной линией, но не объявлять её готовой до успешного CI, реального Windows MP4, подтверждённых аудио- и subtitle-stream через ffprobe. Из #32/#42/#43 переносить только уникальные проверенные улучшения. Не включать две конкурирующие очереди/renderer в один продукт.

### 6. Другие продуктовые направления

| PR | Направление | Решение |
|---:|---|---|
| #33–#40 | Figma export, document model, plugin import, UI bridge | Объединить как один Figma feature package, если не включено в #60; #39 research можно оставить как docs sub-PR |
| #41 | UIA-X desktop backend | Отдельный Desktop Agent пакет; интегрировать через ToolRegistry/SecurityManager |
| #21 + #44 | Google Workspace/Photoshop release integration + email regex fix | #44 включить в Google Workspace часть #21, если fix не перенесён в #60 |
| #13 + #15 | Voice engine audit + RHVoice/Silero/Video voice integration | Один Voice & Speech package, но не блокировать Windows MVP несвязанными TTS экспериментами |
| #22 | Android Companion | Отдельный Android milestone; не смешивать с Windows MVP |
| #31 | Adult Creative Studio | Изолированный optional module; отложить за пределы MVP |
| #1 + #2 | Старые UI/research ветки к main | Не вливать в main напрямую; сохранить полезные артефакты и закрыть после проверки новой линии |

### 7. Правила объединения

1. Сначала выбрать единую базовую линию (#60), затем проверять каждую ветку относительно неё.
2. Перед закрытием ветки сверять commit ancestry, changed files и diff; название PR не является доказательством включения.
3. Не объединять ветки, если они меняют один и тот же файл разными версиями реализации (особенно `tool_registry.py`, `security.py`, `runtime.py`, `windows-ci.yml`, `Build-Oleg.ps1`).
4. Использовать squash для feature bundles, сохраняя авторство/ссылки на исходные PR в merge description.
5. Не сливать Draft PR, пока не выполнены CI, Windows packaging и ручные acceptance gates.
6. Не закрывать старые PR как superseded, пока не подтверждено, что все уникальные изменения перенесены или сознательно отброшены.

---

## EN — Consolidation strategy

### Primary integration spine

- **#60** is the proposed single Oleg 4.3 migration baseline.
- **#61** is the build/deploy/rollback layer on top of #60.
- **#63 → #66 → #67** is a linear Video Agent stack: topic/scenario separation, persistence, then first render queue.
- **#62** is a related motion-reference contract; **#64 and #65** are documentation-only work that can be consolidated.

Merge strictly in dependency order or combine into one release PR only after full CI and real Windows MP4 acceptance.

### Likely superseded source branches

#58 is a 1,175-commit, 441-file mega-consolidation branch and is currently non-mergeable; #59 depends on it. Prefer the newer #60 line. #47/#48/#54/#55/#56 are earlier Worker/Video/Build streams whose core files appear in the #60 migration surface. Verify ancestry and exact diffs before closing; do not merge duplicate implementations.

### Core and resource coordination

#23–#29 form one Core/Skills/security foundation package. #16–#19 form one Knowledge/Memory/Reminders/Task-DAG package. Verify their inclusion in #60 before integrating. #45/#46 introduce a parallel `oleg_core` package; do not connect it as a second Core. Port only useful model/resource coordination into the existing CoreCoordination/ResourceManager contracts after API ownership review.

### Build and release

Consolidate #50 artifact retention, #51 manifest validation, #52 CI workflow hardening, #53 bootstrap installer and #11 frozen EXE smoke around #61's transactional build/deploy/rollback implementation. Treat #55 as an earlier candidate and avoid parallel orchestrators.

### Video Agent

Do not combine the competing old render line (#32/#42/#43) with the newer #63/#66/#67 implementation blindly. Prefer the newer staged/persistent/First Render line only after full CI, real Windows MP4, audio-stream and subtitle-stream validation. Cherry-pick only unique verified fixes from the older pipeline.

### Other streams

- #33–#40: one Figma export/document/plugin package, if not already present in #60.
- #41: separate UIA-X Desktop Agent package through Core security.
- #21 + #44: Google Workspace/Photoshop integration, folding the email validation fix into the parent feature when needed.
- #13 + #15: Voice & Speech package.
- #22: separate Android milestone, not a Windows MVP dependency.
- #31: optional Adult Creative Studio, defer beyond MVP.
- #1/#2: preserve useful legacy UI/research artifacts, but do not merge them directly into main.

No PRs were merged or closed as part of this analysis. Every supersession decision requires an ancestry and diff check before destructive cleanup.


## Update 2026-12-31 — OpenClaw bridge PR / Обновление: PR моста OpenClaw

A new draft PR **#69** (`feat/external-agent-integration-20261231`) now contains the first local OpenClaw Gateway bridge and targets `integration/oleg-single-mainline-20261229`.

- #69 overlaps with #60 and #61 in `app/bootstrap/runtime.py`, `app/core/security.py`, `app/core/tool_registry.py` and `pyproject.toml`.
- Do not merge #69 blindly alongside #60/#61. Recommended sequence: accept #60 baseline first; then integrate #69 into the mainline and reconcile the #61 build branch against the updated runtime composition; or absorb #69's commits into the #60/#61 integration stack and close the duplicate PR after verifying the final diff.
- #69 is read-only and optional; no live Gateway acceptance is claimed.
- CI surfaced baseline issues (PEP 508 marker formatting, PowerShell native-command error propagation, missing Qt Linux system libraries, and incomplete Video Agent style-preview exports / misplaced future import). Fixes have been committed to the #69 branch so the branch can be validated end-to-end. Treat the next Actions run as the acceptance gate.


### Verified file-overlap notes / Уточнение по фактическим файлам

The second page of PR #60's changed-file list confirms that #60 itself includes the complete `oleg_core/` package (model/resource coordination, policy, tool broker, workflow store and tests), plus the canonical tool schema fixture and the core integration tests. Therefore #45/#46 are not missing source streams that need a second merge: their code is already represented inside #60. The decision is now a Core-ownership decision: keep `oleg_core` isolated as an experimental package or selectively port its resource-coordination algorithms into the active Core; do not instantiate it as another application Core.

PR #60 also contains the active WorkerGateway/EngineManager/ToolRegistry/SecurityManager integration surface and Video Agent process-worker files that overlap older #47/#48/#54/#55/#56 streams. Treat those older PRs as source history, not additional merge candidates, unless a diff identifies a unique missing fix.

PR #61 and PR #67 deliberately share files such as `security.py`, `tool_registry.py`, `video_agent/runtime.py`, `Build-Oleg.ps1`, `pyproject.toml`, and UI files because #67 is downstream of #66 → #63 → #61. This overlap is expected for a stacked PR chain, not evidence that both implementations should be merged independently.


### Additional verified source-stream coverage in PR #60

PR #60's changed-file lists also confirm that the migration candidate already carries:
- **Figma #33–#40:** Figma document/export/plugin modules and their tests.
- **UIA-X #41:** `app/skills/desktop_agent/uiax_engine.py`, UIA-X workflow and test coverage.
- **Android #22:** Android companion activity plus the Oleg mobile gateway and Android documentation.
- **Adult Studio #31:** the optional `app/agents/adult_studio/` package and tests.
- **Core/Skills #23–#29 and Memory/Tasks #16–#19:** skill registry, typed tool domains, WorkerGateway, Knowledge Graph, Memory, task engine and their tests.

These should be treated as already carried by #60, not re-merged from their source PRs. Keep Android and Adult Studio as separate release/feature acceptance gates even though their source files are present in the migration candidate.

The current PR #60 changed-file list does **not** show the Google Workspace or Photoshop engine modules from #21, nor the email validation fix from #44. Keep #21/#44 as a distinct optional integration package and merge them only after the mainline is stable. The desktop voice/TTS stream (#13/#15) also remains a separate acceptance track; do not mistake Video Agent voiceover code for desktop STT/TTS completion.
