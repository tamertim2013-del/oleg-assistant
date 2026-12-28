# Tool Execution Contracts / Контракты выполнения инструментов

**Date / Дата:** 2026-12-28  
**Status / Статус:** C1 contract types implemented; not connected to the runtime dispatcher. No ToolRegistry execution behavior changed.  
**Parent / Основа:** Draft PR #25 (`test/tool-registry-schema-contracts`).

## 1. Decision / Решение

**C1 implementation / Реализация C1:** `app/core/tool_domains/contracts.py` now defines frozen `ToolCall` and `ToolContext` dataclasses, plus structural `ToolHandler` and `ToolDomain` protocols, `CancellationPort` and `DomainEventPublisher`. Focused tests are in `tests/test_tool_domain_contracts.py`. These tests are authored but have not been run.

**RU.** Разделять ToolRegistry на доменные модули через один Core-owned execution gateway. Доменные обработчики получают только узкий контекст выполнения и свои зависимости. Они не получают полномочий самостоятельно авторизовывать вызов, запрашивать/потреблять подтверждение, писать security audit или обходить идемпотентность.

**EN.** Split ToolRegistry into domain modules behind one Core-owned execution gateway. Domain handlers receive a narrow execution context and their required dependencies. They must not authorize calls, request/consume approvals, write security audit records, or bypass idempotency.

This is a contract design, not an implementation. The current `ToolRegistry.execute()` remains authoritative until a later, separately reviewed migration step.

## 2. Current execution boundary / Текущая граница выполнения

Static inspection of `app/core/tool_registry.py` and `app/core/security.py` shows this current order:

1. Validate that arguments are a dictionary.
2. Check the tool name against the schema allow-list; unknown names are denied and audited.
3. Resolve the owning skill; a disabled skill is denied and audited.
4. Call `SecurityManager.authorize_tool()`. Missing policy is default-deny. Dangerous calls require a matching, unexpired, one-time approval; the approval is consumed during authorization.
5. If approval is required, publish `security.approval_required` and return without dispatching the tool body.
6. Build a deterministic call fingerprint from correlation ID, call index, tool name and canonical arguments; return a cached result for a duplicate completed, replay-safe call. Live observations (current time and engine status) bypass the result cache.
7. Execute the explicit tool dispatch branch.
8. Record the final execution audit decision; cache only terminal successful, replay-safe results in the bounded in-memory cache. Failed/transient outcomes and live observations neither enter the cache nor evict prior successful entries.

**RU.** Этот порядок — compatibility invariant на время миграции. Нельзя перемещать доменный handler перед skill/policy/approval gates, считать approval доказательством авторизации вне Core или кэшировать результат до завершения фактического handler. Любое изменение порядка — отдельное security-reviewed изменение с тестами.

**EN.** This order is a migration compatibility invariant. A domain handler must never run before the skill, policy and approval gates. An approval is not an authorization token that handlers may interpret independently. Result caching must not occur before handler completion. Any change to this order requires a separate security-reviewed change and tests.

## 3. Proposed contracts / Предлагаемые контракты

The following API is now implemented as dependency-light Python types in `app/core/tool_domains/contracts.py`. It is still not wired into `ToolRegistry.execute()`; this is a contract-only step.

```python
@dataclass(frozen=True, slots=True)
class ToolCall:
    name: str
    arguments: Mapping[str, Any]
    correlation_id: str
    call_index: int


@dataclass(frozen=True, slots=True)
class ToolContext:
    correlation_id: str
    call_index: int
    call_fingerprint: str
    cancellation: CancellationPort | None = None
    deadline_monotonic: float | None = None
    events: DomainEventPublisher | None = None


class ToolHandler(Protocol):
    def execute(
        self, arguments: Mapping[str, Any], context: ToolContext,
    ) -> dict[str, Any]: ...


class ToolDomain(Protocol):
    def definitions(self) -> tuple[Mapping[str, Any], ...]: ...
    def handlers(self) -> Mapping[str, ToolHandler]: ...
```

Handler-specific repositories and adapters are injected into handler instances through narrow domain interfaces; they are deliberately not collected in a generic `ToolContext`. The context contains invocation metadata and only optional, invocation-scoped capabilities.

### Context rules / Правила контекста

- **RU:** Контекст создаёт только Core dispatcher после центральных gates. В нём нет `SecurityManager`, прямого доступа к approval storage, глобального `Database`, `ToolRegistry` или произвольного контейнера зависимостей.
- **EN:** Only the Core dispatcher creates the context, after the central gates. It must not expose `SecurityManager`, approval storage, the global `Database`, `ToolRegistry`, or an unrestricted dependency container.
- Context is immutable for one invocation. Domain ports are narrow interfaces scoped to the handler's domain.
- Correlation and call identifiers are propagated unchanged to events, diagnostics and downstream worker requests.
- Cancellation and deadline are cooperative controls. A handler that cannot safely cancel must document that limitation; the dispatcher still enforces an outer timeout where the underlying execution model supports it.
- Do not pass raw user credentials, OAuth tokens, approval IDs or secrets through generic context fields. Provider credentials are obtained through their dedicated trusted adapter.

### Handler rules / Правила обработчиков

1. A handler owns domain input validation, domain operation and domain result shaping.
2. A handler does not decide whether the caller is allowed to invoke the tool.
3. A handler does not request, consume or persist approvals.
4. A handler does not write central security audit records. It may publish domain events through a narrow publisher; the Core writes invocation/execution audit.
5. A handler must not silently retry non-idempotent external side effects.
6. A handler returns a bounded JSON-serializable dictionary, preserving the existing public result shape during migration.
7. Expected domain failures use typed/domain exceptions mapped by the gateway to the existing public error contract. Unexpected exceptions are sanitized at the boundary; secrets and raw provider payloads must not leak into logs or agent context.
8. A handler must not import or call another handler directly. Cross-domain orchestration belongs in Core application services.

## 4. Registry and dispatcher responsibilities / Ответственность реестра и диспетчера

| Component | Owns / Ответственность |
|---|---|
| Domain definition provider | Ordered JSON function schemas for one domain; no execution or policy decisions. |
| Domain handler map | Explicit tool-name-to-handler mapping; duplicate names fail closed. |
| Tool catalog/registry | Combines domain definitions in a deterministic order; validates unique names and schema/handler parity. |
| Core execution gateway | Allow-list, skill enabled-state, central SecurityManager authorization, approval response, correlation, idempotency, audit, exception mapping and result compatibility. |
| Domain handler | Input validation, domain-specific service calls and bounded result mapping only. |
| Worker adapter | Narrow transport/lifecycle operation; no independent user approval or global policy authority. |

**RU.** Registry не должен превращаться во второй SecurityManager. Он описывает доступные capabilities и маршрутизацию. Решение о доступе принимает единый Core execution gateway при каждом вызове.

**EN.** The registry must not become a second SecurityManager. It describes capabilities and routing. A single Core execution gateway makes the access decision on every invocation.

## 5. Error and result contract / Контракт ошибок и результатов

Preserve the current external behavior first:

- Successful handler: return the existing tool result dictionary.
- Approval pending: return `success=false`, `status=approval_required`, approval identifier and user-facing message; do not invoke a handler.
- Policy/skill/unknown-tool denial: reject before handler execution and record the central audit decision.
- Expected domain error: map to the existing `ToolExecutionError`/agent-facing error shape without exposing secrets.
- Unexpected exception: record a sanitized failure centrally and preserve the application's established exception propagation semantics; do not convert every exception into success-shaped output.
- Lifecycle/cancellation/timeout errors: use stable error codes in internal diagnostics; preserve backward-compatible public output until clients are migrated.

No new public error envelope is introduced in this phase.

## 6. Idempotency and side effects / Идемпотентность и побочные эффекты

- Preserve the corrected fingerprint inputs (`correlation_id`, `call_index`, tool name, canonical arguments) during extraction. `correlation_id` must be a non-empty string of at most 256 characters; `call_index` must be a non-negative integer (booleans are invalid). Same call identity is idempotent; distinct indexes in one correlation scope are distinct invocations.
- Keep the current cache ownership and bounded-cache behavior in the gateway initially. Do not move cache state into individual handlers.
- Cache only terminal successful outcomes for replay-safe operations. Live observations such as `get_current_datetime`, `desktop_agent_status` and `video_engine_status` must be refreshed on each invocation even when the call identity repeats.
- A failed/transient or non-cacheable invocation must not evict an existing completed entry; apply the 256-entry eviction only when inserting a new cacheable success.
- For durable/external side effects, use domain-specific idempotency keys and provider idempotency where supported. The in-memory duplicate-call cache is not a substitute for durable idempotency across process restarts.
- Do not automatically retry create/send/publish/write operations unless the operation has a verified idempotency strategy.
- Approval consumption remains centralized and one-time. The approval gate must not be bypassed by a direct handler call.

## 7. Migration sequence / Последовательность миграции

| Step | Scope | Exit criteria |
|---|---|---|
| C0 — Contract | This design and review of the current security order. | Contract approved; no runtime change. |
| C1 — Types | Add ToolCall, ToolContext, ToolHandler and domain protocols in a dependency-light module. | Type/import tests; no behavior change. |
| C2 — Gateway seam | Extract only the pre-dispatch and post-dispatch orchestration behind a compatibility facade. | Existing public ToolRegistry API and execution order preserved; security regression tests. |
| C3 — Pure handlers | Move calculation and read-only/system handlers first. | Schema parity, dispatch parity and focused behavior tests. |
| C4 — Local state handlers | Move notes/tasks/reminders with narrow repository/event ports. | Persistence, event and idempotency tests. |
| C5 — Platform handlers | Move Windows/browser/creative/integration domains one at a time. | Approval, policy, cancellation, timeout and platform tests per domain. |
| C6 — Thin facade | Reduce ToolRegistry to compatibility facade and catalog wiring. | Full regression suite and Windows acceptance; no direct handler access from agent runtime. |

Do not combine C1–C6 in one PR. Each runtime step must be small, stacked, Draft and independently reviewable. Do not merge without explicit user approval.

## 8. Required tests / Обязательные проверки

Before any runtime extraction, add tests proving:

- Unknown tool names never reach a handler and produce a denial audit.
- Disabled skill tools never reach a handler.
- Missing policy remains default-deny.
- Dangerous tools with pending, rejected, expired, mismatched or absent approvals never reach a handler.
- A valid one-time approval is consumed once and cannot authorize a second call.
- Approval-required responses do not dispatch handlers.
- Duplicate completed calls with the same correlation ID, call index, tool name and canonical arguments return the cached result; a different call index remains a distinct invocation.
- Handler exceptions do not produce a success cache entry.
- Repeated live clock/engine-status calls return refreshed observations rather than stale cached values.
- Failed/transient results do not evict previously completed cache entries.
- Every schema has exactly one handler; no handler is exposed without a schema.
- Domain schema order and complete JSON schema content match the canonical fixture.
- Audit redaction and correlation IDs remain intact.
- Shutdown still closes owned resources exactly once.

Tests must be run on the user's Windows environment or a functioning CI runner before marking runtime migration complete. Authored tests are not passing tests.

## 9. Explicit non-goals / Не входит в этап

- No runtime ToolRegistry extraction in this document.
- No new microservices, message broker, distributed database or network tool endpoint.
- No change to approval UX, risk classifications, SecurityManager policy or OAuth handling.
- No plugin/skill manifest entrypoint execution.
- No change to tool schemas or public names.
- No claim that tests or CI passed.

## 10. Source inspection / Проверенные исходники

- `app/core/tool_registry.py`: schema allow-list, skill gate, authorization call, approval response, fingerprint/cache, dispatch and post-execution audit.
- `app/core/security.py`: default-deny policy, argument-hash approval matching, expiry, one-time consumption and audit redaction.
- `app/core/skill_registry.py`: declarative manifest validation, tool ownership and enabled-state checks.
- `docs/TOOL_REGISTRY_MODULARIZATION_RU_EN.md`: 72-schema inventory and staged extraction plan.

Static inspection only. No local tests, CI runs, Windows runtime checks or manual acceptance were performed for this document.

## 11. C2a security-gate baseline / Базовые тесты защитных шлюзов

**RU.** Перед извлечением Core Execution Gateway добавлены регрессионные проверки текущего поведения `ToolRegistry.execute()`:
- отключённый Skill блокирует вызов до доменной диспетчеризации;
- отсутствие явной политики остаётся default-deny;
- ожидающее подтверждение опасное действие не вызывает адаптер;
- одноразовое подтверждение допускает ровно один фактический вызов; повтор с той же идентичностью снова требует подтверждения, поскольку authorization выполняется до cache lookup;
- подтверждение привязано к исходному `correlation_id`; идентичный инструмент и аргументы из другого запуска агента не могут использовать чужое подтверждение;
- исключение dispatch не создаёт запись в completed-call cache;
- замена `ToolRegistry.security` после создания ToolRegistry влияет на фактическую авторизацию;
- замена `ToolRegistry.event_bus` после создания ToolRegistry влияет на публикацию события approval;
- замена `_schemas` после создания ToolRegistry меняет активный allow-list;
- замена `_completed_calls` после создания ToolRegistry влияет на результат idempotency lookup;
- одинаковые аргументы с одинаковым `call_index` дают replay из cache, а разные `call_index` в одном `correlation_id` выполняются как отдельные вызовы; отрицательные, нецелые и boolean индексы отклоняются.
Существующий тест отключённого Skill также проверяет, что используется актуальная ссылка `skill_registry`, а не снимок из конструктора.

**EN.** Before extracting the Core Execution Gateway, regression tests characterize the current `ToolRegistry.execute()` behavior:
- a disabled Skill blocks execution before domain dispatch;
- a missing explicit policy remains default-deny;
- a dangerous call awaiting approval never invokes its adapter;
- a one-time approval permits exactly one dispatch; repeating the same call identity requires fresh approval because authorization precedes cache lookup;
- approval is scoped to its originating `correlation_id`; an identical tool/argument request from another agent run cannot consume it;
- a dispatch exception does not populate the completed-call cache;
- replacing `ToolRegistry.security` after construction changes the authorization dependency used by execution;
- replacing `ToolRegistry.event_bus` after construction changes where approval events are published;
- replacing `_schemas` after construction changes the active allow-list;
- replacing `_completed_calls` after construction changes the idempotency lookup result;
- identical arguments with the same `call_index` replay from cache, while different indexes under one `correlation_id` remain distinct invocations; negative, non-integer and boolean indexes are rejected.
The existing disabled-Skill test also verifies that the live `skill_registry` reference is observed rather than a constructor-time snapshot.

These tests protect the dependency seam required by the future gateway extraction. They are authored but not executed. This is a security-baseline step, not the gateway extraction itself; runtime implementation and public API remain unchanged.

## 12. C2 extraction seam / Точка извлечения C2

The current source layout supports a narrow extraction without moving domain operations in the same change:

1. Keep the existing public ToolRegistry.execute(name, arguments, *, correlation_id, call_index) signature unchanged.
2. Move the current pre-dispatch sequence into CoreToolExecutionGateway: dictionary validation, schema allow-list, Skill ownership/enabled check, SecurityManager authorization, approval-required event/result, canonical fingerprint (`correlation_id:call_index:name:canonical_json(arguments)`) and completed-call lookup.
3. Extract the existing long name-based operation body into ToolRegistry._dispatch_authorized(name, arguments, correlation_id, call_index, call_fingerprint). It remains a compatibility dispatcher in this step; no domain handler classes are introduced yet.
4. After the callback returns, the gateway preserves the current result-status classification, final security audit payload, bounded 256-entry cache and returned dictionary.
5. Keep exception semantics unchanged: if the dispatch callback raises, do not create a completed-call cache entry; do not silently turn the exception into a success-shaped result.

**RU — важные детали совместимости:**
- `ToolRegistry.execute()` остаётся публичной точкой входа для AgentRuntime и TaskOrchestrator.
- Gateway должен получать актуальные ссылки на `skill_registry`, `security`, `event_bus`, schemas и `_completed_calls`; тесты и bootstrap сейчас могут подменять эти зависимости после создания ToolRegistry. Нельзя захватить устаревшие ссылки при инициализации.
- `call_fingerprint` рассчитывается строго по формуле: SHA-256 от `correlation_id:call_index:name:canonical_json(arguments)`. `correlation_id` — непустая строка длиной до 256 символов; `call_index` — неотрицательное целое; `bool` отклоняется. Одинаковый индекс при том же correlation ID означает повтор того же вызова, другой индекс — самостоятельный вызов.
- Проверка approval выполняется до fingerprint/cache lookup — даже повторный опасный вызов без нового действующего подтверждения не должен обходить gate через кэш.
- Финальный audit выполняется после возврата dispatch callback. В кэш попадают только терминальные успешные результаты (`audit_decision == completed`) для операций, безопасных для replay. `get_current_datetime`, `desktop_agent_status` и `video_engine_status` не кэшируются, поскольку должны отражать актуальное состояние. `success=false` и временные статусы `paused`, `waiting_resource`, `waiting_approval`, `approval_required` не кэшируются; неуспешные и некэшируемые вызовы не вытесняют старые успешные записи.
- `shutdown()` и владение automation/Figma остаются у ToolRegistry на этом этапе.

**EN — compatibility constraints:**
- `ToolRegistry.execute()` remains the public entry point used by AgentRuntime and TaskOrchestrator.
- The gateway must observe the current `skill_registry`, `security`, `event_bus`, schemas and `_completed_calls` references. Bootstrap and tests may replace these dependencies after ToolRegistry construction; capturing stale references is unsafe.
- Preserve the exact fingerprint formula: SHA-256 of `correlation_id:call_index:name:canonical_json(arguments)`. `correlation_id` is a non-empty string of at most 256 characters. `call_index` is a non-negative integer; booleans are rejected. The same index under the same correlation ID identifies a replay; a different index identifies a distinct call.
- Approval must remain before fingerprint/cache lookup, so a cached result cannot bypass a required fresh approval for a later dangerous invocation.
- Final audit happens after the dispatch callback returns. Cache only terminal successful outcomes (`audit_decision == completed`) for replay-safe operations. Live observations bypass the cache, including clock/engine status, desktop and browser inspection, notes/tasks/skills listings, Figma/Photoshop status and document reads, Google Calendar/Gmail searches, plan inspection, and workspace file/search/git/syntax reads. The authoritative set is `ToolRegistry._NON_CACHEABLE_TOOLS`; keep it aligned with newly added read-only handlers. Do not cache `success=false` or transient statuses such as `paused`, `waiting_resource`, `waiting_approval` or `approval_required`; failed and non-cacheable calls must not evict existing successful entries.
- ToolRegistry retains automation/Figma shutdown ownership in this step.

**Exit gate / Критерий выхода:** baseline tests in PR #28 must execute successfully on a supported runner or the target Windows environment before runtime extraction. Then implement the gateway seam as a separate Draft PR stacked on this baseline, with parity tests for all existing schema names and the full dispatch branch inventory. No domain handlers move in C2.
