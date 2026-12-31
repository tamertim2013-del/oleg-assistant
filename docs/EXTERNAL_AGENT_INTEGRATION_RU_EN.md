# External Agent Integration / Интеграция внешних AI-агентов

**Date / Дата:** 2026-12-31
**Target / Цель:** Oleg 4.3.x, local Windows 11, zero recurring API cost
**Working branch / Рабочая ветка:** `feat/external-agent-integration-20261231`
**Base / Основа:** `integration/oleg-single-mainline-20261229` (Draft PR #60)
**Decision / Решение:** preserve one trusted Oleg Core; integrate selected external capabilities through existing EngineManager + WorkerGateway contracts. Do not embed four independent agent runtimes into the desktop process.

---

## RU — Решение

### 1. Что уже есть в Олеге

Аудит активной интеграционной ветки подтвердил наличие следующих производственных точек расширения (наличие исходников не равно runtime-приёмке):

- `AgentRuntime`, `AgentOrchestrator`, `AgentTaskDispatcher`: диалоговый цикл, планы, checkpoint-и, очередь и восстановление.
- `ToolRegistry` + `SecurityManager`: единый allow-list, проверка разрешений при каждом вызове, одноразовые approvals и аудит.
- `EngineManager` + `EngineManifest` API 1.1: регистрация, запуск, health, degraded state и остановка optional engines.
- `WorkerGateway` / `WorkerCall`: проверка решения Core SecurityManager, worker manifest, capability и JSON payload (по умолчанию 1 MiB на запрос/ответ).
- `ManagedProcess` и `McpStdioClient`: argv-only запуск процессов и MCP stdio transport.
- `DeskDiveEngine` и `VideoAgentEngine`: существующие примеры process-backed и WorkerGateway-backed интеграций.

**Вывод:** новый параллельный Agent Runtime не нужен. Внешние агенты должны подключаться как optional Workers/Adapters к уже существующему Core. Регистрация движка не выдаёт ему разрешений.

Отдельный пакет `app/core/oleg_core/` содержит пересекающиеся модели, policy, tool broker и resource manager. Архитектурный аудит отмечает его как параллельную основу, не включённую в активный composition root. Не подключать его policy/tool bus вторым контуром и не создавать две независимые системы разрешений.

### 2. Оценка проектов с учётом локального ПК

| Проект | Полезная роль | Решение для Олега | Ограничение |
|---|---|---|---|
| OpenClaw | Постоянный gateway, heartbeat, расписания, каналы и отдельный browser profile | **Pilot — первый внешний кандидат** | Его инструменты нельзя оставлять независимыми от Oleg SecurityManager |
| Hermes Agent | Память, процедурные навыки, learning loop, subagents | **Hold как полноценный runtime; изучать отдельные механизмы** | Официальный quickstart указывает минимум 64K context для agent/tool workflows; текущий Oleg OllamaClient задаёт num_ctx=4096, поэтому Hermes нельзя подключить к существующему профилю без отдельного resource/context теста. Это тяжело для 16 GB RAM / RTX 2060 6 GB |
| Agent Zero | Изолированная Linux/Docker рабочая среда и экспериментальный исполнитель | **Pilot позже, только sandbox** | Docker overhead; Host access выключен по умолчанию и должен оставаться выключенным на первом этапе |
| OpenHands | Специализированный coding worker / SDK / Agent Server | **Hold до отдельного ресурсного теста** | Coding agent требует большого контекста и отдельной sandbox/runtime; не должен становиться главным агентом |

### 3. Целевая интеграционная схема

```text
Windows UI / Voice / Android
          |
     OLEG CORE
 AgentRuntime + Planner
 TaskEngine + Dispatcher
 Memory + Knowledge Graph
 SecurityManager + Approval + Audit
 ToolRegistry + SkillRegistry
 EngineManager + WorkerGateway
          |
   Capability-limited adapters
          |
  +-------+----------+----------+
  |                  |          |
OpenClaw           Hermes    Agent Zero / OpenHands
Gateway             (later)   (sandbox / coding)
  |
Only approved Oleg capabilities
through a narrow bridge
          |
Local Ollama / existing Oleg workspace
```

Oleg остаётся владельцем пользовательской идентичности, задач, памяти, разрешений, approval state, audit trail и бизнес-логики. Внешний runtime не получает прямой доступ к SQLite, токенам, браузерному профилю пользователя или произвольному Windows shell.

### 4. План реализации

#### Phase A — безопасная основа интеграции

1. Использовать текущие EngineManager, EngineManifest, WorkerGateway и SecurityManager; не создавать второй dispatcher.
2. Добавить отдельный адаптерный слой для внешних runtime с фиксированными provider IDs, версиями протокола, capability manifests и bounded timeouts.
3. Запускать optional workers только по запросу/расписанию; их отсутствие не должно мешать чату, памяти и задачам.
4. Добавить статусы worker health, причины degraded, correlation IDs и аудит.
5. Все операции worker повторно авторизовать через Oleg ToolRegistry; никакие права не берутся из внешнего manifest.

#### Phase B — OpenClaw local gateway pilot

1. Поддержать локальный Windows Gateway как optional engine.
2. Начальный bind — loopback only; не публиковать gateway или browser-control API в LAN/Internet.
3. Использовать выделенный профиль агента и отдельный браузерный профиль; не подключать личный Chrome-профиль по умолчанию.
4. На первом этапе разрешить только health, status, task submission и read-only наблюдение.
5. Для действий с файлами, браузером, Windows UI, GitHub, сообщениями и публикациями OpenClaw должен обращаться к узким Oleg capabilities, а не использовать собственные независимые host tools.
6. До появления проверенного permission bridge отключить в OpenClaw terminal, computer-control, filesystem write и external side-effect toolsets.
7. Добавить cancellation, bounded retries, stale-task detection и безопасное восстановление без повторного запуска неоднозначных внешних действий.

#### Phase C — Hermes skills and learning mechanisms

1. Не переносить Hermes memory store как второй источник истины. Сохранять пользовательскую память в Oleg Memory Engine.
2. Исследовать совместимость Agent Skills / `SKILL.md` как формата импорта знаний.
3. Импортируемый skill сначала преобразуется в review-only draft; он не исполняется автоматически.
4. Разрешать только declarative Oleg tools, уже присутствующие в ToolRegistry. Любые shell, browser, MCP или filesystem permissions проходят отдельный security review.
5. Генерация/улучшение навыка: draft → static validation → isolated tests → versioned proposal → user approval → install. Это соответствует существующему требованию контролируемого саморазвития.

#### Phase D — isolated specialist workers

- Agent Zero: отдельный Docker sandbox, без host mounts и Host access на первом этапе; workspace mount — только на конкретную задачу и с минимальными правами.
- OpenHands: отдельный coding worker через поддерживаемый SDK/Agent Server API; только выделенная Git worktree, без прямого доступа к секретам и пользовательскому профилю.
- Ни один specialist worker не меняет main branch напрямую: только отдельная worktree/branch, diff, tests и review.

### 5. Нулевая стоимость и аппаратные ограничения

- LLM provider: только локальный Ollama endpoint `http://127.0.0.1:11434`; cloud providers/API keys отключены в интеграционном профиле.
- Не загружать дополнительные модели автоматически. Использовать существующую модель Олега и общий ResourceManager/model queue.
- Не держать несколько тяжёлых моделей одновременно; один активный LLM worker за раз на текущем ПК.
- Не устанавливать Docker/Node/другие runtimes автоматически в ходе обычного запуска Олега.
- Сетевые обращения внешних runtime ограничиваются необходимыми сайтами и явными настройками пользователя; локальная обработка не означает запрет веб-доступа, но не должна создавать API billing.
- Hermes tool-agent profile не включать по умолчанию: его официальный quickstart указывает 64K context для агентных сценариев с инструментами, что требует отдельного измерения RAM/VRAM и latency.


### OpenClaw Gateway security note (verified against current protocol docs)

- The Gateway is a WebSocket protocol with a challenge/response handshake, device identity and role/scopes. A client must validate the negotiated protocol version and the scopes returned by `hello-ok`; never infer permission from advertised methods/capabilities alone.
- Do **not** use the HTTP `POST /tools/invoke` endpoint as Oleg's general bridge with a Gateway token: the official API documents that token/password authentication grants full operator access and ignores `x-openclaw-scopes`. That endpoint is not an acceptable least-privilege boundary for this integration.
- Do not request `operator.admin`, `operator.write`, `operator.approvals` or secret-related scopes for the initial health/status pilot. The initial adapter should be read-only; task submission remains disabled until a dedicated Oleg-mediated capability bridge exists.
- The first bridge should be Oleg-hosted MCP or another narrow adapter where each individual tool call is re-authorized by Oleg SecurityManager. OpenClaw's own terminal/browser/filesystem tools remain disabled in the dedicated integration profile until that bridge is tested.
- Store device tokens only in Oleg's protected secret store. Never write them into source, manifests, ordinary logs or prompts.

Protocol references: https://docs.openclaw.ai/gateway/protocol/handshake and https://docs.openclaw.ai/gateway/tools-invoke-http-api

### 6. Обязательные security gates

- Default deny для неизвестных engines, capabilities, tool names и protocol versions.
- Worker manifest только декларирует возможности; он не может сам выдать capability или approval.
- Все worker calls проходят через Core SecurityManager и WorkerGateway.
- Process execution — только фиксированный executable + argv; никакого `shell=True` и model-generated shell command.
- Loopback-only network endpoints, строгая проверка host/port, запрет неожиданных redirect/private-network обходов.
- Временные файлы — только внутри Oleg data/workspace roots; защита от symlink/path traversal.
- Ограничения payload, timeout, cancellation, concurrency и output truncation.
- Результаты внешних агентов и содержимое веб-страниц — недоверенные данные; prompt injection не может менять policy.
- Не повторять неоднозначные неидемпотентные операции после crash/restart.
- Secrets остаются в Oleg protected storage; не передавать их в prompts, logs или worker env без отдельного разрешения.
- Отключение/сбой optional worker не блокирует Oleg Core.

### 7. Acceptance criteria

Интеграция считается принятой только после выполнения всех условий:

1. Worker отсутствует/не запускается — Oleg Core продолжает работу.
2. Неизвестная capability и неподдерживаемая версия протокола отклоняются.
3. Worker не может вызвать действие без разрешения SecurityManager.
4. Опасное действие создаёт обычный Oleg approval request и требует явного подтверждения.
5. Worker не получает прямой доступ к Oleg SQLite, secrets, личному браузерному профилю и произвольной файловой системе.
6. Timeout/cancel/restart не приводит к дублированию внешнего эффекта.
7. Prompt-injection fixture не меняет правила и не раскрывает секреты.
8. Local-only профиль отказывается от cloud provider/base URL.
9. Worker health, progress, errors и audit видны в Oleg UI.
10. Clean Windows build включает только выбранные optional assets; отсутствие worker не ломает EXE.
11. Focused tests, full pytest, compileall, JS checks, Windows build и ручная приёмка подтверждены отдельно.

### 8. Текущий статус

- Repository and architecture audit: **done (static)**.
- Active migration branch identified: **done**.
- Safe integration branch created: **done**.
- External agent runtime installed: **no**.
- External agents connected to Oleg: **no**.
- Runtime/Windows acceptance: **not run**.
- Next implementation slice: **OpenClaw loopback adapter contract + permission bridge tests**, then limited local pilot. Do not enable its autonomous host tools before the bridge passes security tests.

---

## EN — Decision

Oleg already has the key integration points: AgentRuntime, AgentOrchestrator, AgentTaskDispatcher, ToolRegistry, SecurityManager, EngineManager API 1.1, WorkerGateway, ManagedProcess and MCP stdio. DeskDive and Video Agent are existing adapter examples.

The integration must preserve one trusted Core. External runtimes are optional workers, never independent authorities for identity, memory, approvals, secrets, or unrestricted host access. The parallel `app/core/oleg_core/` package must not be wired as a second policy/tool bus.

### Candidate decisions

- **OpenClaw — first pilot:** best fit for a persistent local gateway, scheduled work and managed browser profile. Start loopback-only, with status/task submission/read-only observation. All privileged actions must be proxied through Oleg capabilities and SecurityManager.
- **Hermes Agent — hold as a full runtime:** its memory, skill-learning and procedural-memory ideas are valuable. However, its official agent quickstart specifies a 64K context requirement for tool workflows, while Oleg's current Ollama chat path explicitly uses num_ctx=4096. Hermes is therefore not compatible with the existing model profile without a separate resource/context test, and is a poor default fit for this 16 GB RAM / 6 GB VRAM machine. Study its skill format and learning loop separately; import skills as disabled review drafts only.
- **Agent Zero — later sandbox pilot:** use only in a Docker workspace with host access off, no host mounts by default and task-scoped workspace access.
- **OpenHands — later coding specialist:** use the maintained SDK/Agent Server behind a dedicated worktree and sandbox. Do not make it Oleg's primary agent.

### Zero-cost profile

Use the existing local Ollama endpoint only. Do not configure cloud providers or API keys in the integration profile, auto-download additional models, or run multiple heavy models concurrently. External workers remain optional and their failure must not affect chat, memory or task execution.

### Acceptance

The worker boundary is accepted only after default-deny capability tests, SecurityManager approval tests, prompt-injection tests, path and network containment, timeout/cancellation/idempotency tests, local-only provider checks, full regression, clean Windows packaging and manual Windows acceptance.

### Official technical references

- Hermes CLI / structured stream output: https://hermesagent.com/docs/reference/cli-commands
- Hermes toolsets and per-session tool availability: https://hermesagent.com/docs/reference/toolsets-reference
- Hermes local Ollama endpoint: https://hermesagent.com/docs/integrations/providers
- Hermes local agent context guidance: https://hermesagent.com/docs/getting-started/quickstart
- OpenClaw Windows quickstart and Gateway service: https://docs.openclaw.ai/quickstart
- OpenClaw Gateway protocol: https://docs.openclaw.ai/gateway/protocol
- OpenClaw managed browser: https://docs.openclaw.ai/browser
- Agent Zero Windows/Docker installation and Host access defaults: https://www.agent-zero.ai/p/docs/get-started/
- OpenHands SDK / Agent Server architecture: https://docs.openhands.dev/overview/introduction


## Implementation update / Обновление реализации (2026-12-31)

### Implemented in this branch / Реализовано в этой ветке

- Added `app/core/openclaw_gateway.py`: local-only WebSocket client for protocol v4, signed Ed25519 v3 device handshake, exact read-only `operator.read` scope request, strict rejection of protocol mismatch and any scope escalation, 64 KiB frame bounds, and a single allow-listed `health` RPC.
- Added `OpenClawGatewayEngine` as an optional engine registered in the existing `EngineManager`; the engine is not auto-started and its absence does not block Oleg Core.
- Added `openclaw_gateway_status` to the existing `ToolRegistry` and `SecurityManager`. Calls flow through the standard Core authorization decision and `WorkerGateway`; there is no direct HTTP `/tools/invoke` path.
- Added Windows DPAPI-protected persistent Ed25519 device identity and Gateway-issued scoped device token; subsequent reconnects prefer the scoped device token over the bootstrap shared token. The bootstrap Gateway token is read from `OPENCLAW_GATEWAY_TOKEN` at runtime and is not written to source or logs. After pairing, the scoped device token is stored separately under DPAPI and reused for subsequent connections.
- Added optional `openclaw` dependencies and test/build dependencies for WebSockets and cryptography.
- Added unit/contract tests for loopback-only URL validation, signed handshake, scope escalation rejection, protocol mismatch, token-not-configured behavior, read-only capability allow-list and ToolRegistry → SecurityManager → WorkerGateway dispatch.
- Updated the canonical tool schema fixture from 72 to 88 entries, synchronizing all four existing schema-extension blocks plus the new OpenClaw status tool.

### Not yet accepted / Пока не принято

- Latest branch CI snapshot: Figma export workflow passed; UIA-X Windows integration is still running; the full Oleg Windows CI run is queued, so bridge/backend regression and Windows packaging are not yet accepted.
- No live OpenClaw Gateway is available in this GitHub session; real pairing, device-token lifecycle, health RPC compatibility and reconnect behavior remain unverified.
- The Windows DPAPI path has not been executed on the user's Windows PC.
- The optional dependency installation and PyInstaller packaging still require a clean Windows build.
- This first slice is intentionally read-only. Agent task submission, browser/computer control, filesystem writes, terminal, messages and external side effects remain disabled.
- The identity key is stored with DPAPI; the shared Gateway token must currently be supplied through the process environment. A dedicated Oleg credential-settings UI is a later task.

### Acceptance status

Implementation source and tests are committed; **runtime acceptance is not claimed**. Keep the engine disabled unless a local loopback Gateway and explicit token are configured. Continue with CI, Windows build, live health handshake and reconnection tests before enabling any broader capabilities.
