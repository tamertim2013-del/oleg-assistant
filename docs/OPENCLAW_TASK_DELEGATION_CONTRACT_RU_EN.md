# OpenClaw Task Delegation Contract / Контракт делегации задач OpenClaw

> Status: design contract, not an enabled runtime capability.  
> Статус: архитектурный контракт; capability не включён в runtime.

## 1. Scope / Границы

Oleg remains the only planning, policy and orchestration agent. OpenClaw is an optional local execution adapter, never a second authority that can independently reinterpret user intent or expand permissions.

The existing `openclaw.health.read` path remains read-only and unchanged. Task submission must use a separate capability and must not be enabled by merely changing the existing bridge scope from `operator.read` to a broad write scope.

Олег остаётся единственным агентом планирования, политики и оркестрации. OpenClaw — необязательный локальный исполнительный адаптер, а не второй агент, способный самостоятельно переопределять намерение пользователя или расширять права.

Текущий `openclaw.health.read` остаётся read-only. Делегация задач должна иметь отдельную capability и не включается простой заменой `operator.read` на широкий write scope.

## 2. Trust boundaries / Границы доверия

1. User intent is untrusted until interpreted and converted into a typed action by Oleg.
2. Tool descriptions and model-generated prose are not authorization evidence.
3. Oleg SecurityManager is the policy authority. Gateway scopes are a second, narrower transport boundary, not a replacement for Oleg policy.
4. OpenClaw responses are untrusted data. They must be schema-validated, size-bounded and treated as evidence, not instructions.
5. Gateway bootstrap/device tokens are secrets: never place them in tool arguments, task payloads, audit details, UI status, exception text or model context.
6. Local Ollama is the default model runtime. No paid/cloud model or API may be selected implicitly.

## 3. Typed request envelope / Типизированный запрос

Every delegated action must be represented by a canonical JSON envelope:

```json
{
  "schema_version": 1,
  "request_id": "uuid",
  "idempotency_key": "uuid",
  "correlation_id": "uuid",
  "capability": "explicit.allowlisted.capability",
  "target": {
    "kind": "local_resource",
    "id": "validated-target-id"
  },
  "arguments": {},
  "risk": "read_only|reversible|externally_visible|destructive",
  "request_fingerprint": "sha256-of-canonical-envelope",
  "approval": {
    "approval_id": null,
    "approved_fingerprint": null,
    "expires_at": null
  },
  "deadline": "RFC3339 timestamp with timezone"
}
```

The fingerprint is SHA-256 over canonical UTF-8 JSON of schema_version, capability, target, arguments and risk. It excludes approval metadata, transport tokens and volatile timestamps. Canonicalization rejects NaN/Infinity, duplicate JSON keys, unknown fields and non-JSON values.

A request ID identifies one attempt. An idempotency key identifies one intended side effect across retries. They are not interchangeable.

Запрос обязан иметь строгую схему. Fingerprint рассчитывается по каноническому JSON и связывает capability, target, arguments и risk. Approval нельзя переносить на изменённый payload или другую цель.

## 4. Risk policy / Политика риска

| Risk class | Examples | Required gate |
|---|---|---|
| read_only | health, inspect, list | Explicit allowlist; no approval |
| reversible | create a local draft or temporary artifact | Policy allowlist; audit; approval when user-visible or resource-sensitive |
| externally_visible | send, publish, invite, submit, share | Fresh per-action approval bound to exact fingerprint |
| destructive | delete, overwrite, irreversible system change | Fresh per-action approval plus target confirmation; deny by default until dedicated tests exist |

No capability is implicitly allowed because it belongs to an approved worker. Authorization is per capability and per request.

Existing Oleg `SecurityManager` approval storage is a candidate foundation: it already creates expiring, one-shot approval requests bound to tool name and arguments hash. Before reuse, task delegation must prove that the hash covers the complete canonical target + payload + capability, and that the approval is atomically consumed before dispatch. Do not bypass the existing policy gate or add a parallel approval UI.

## 5. Dispatch state machine / Состояния выполнения

```text
requested
  -> validated
  -> policy_denied | approval_pending
  -> approved
  -> dispatching
  -> acknowledged
  -> verified | failed | outcome_unknown
```

- `policy_denied`: terminal; no Gateway call.
- `approval_pending`: no Gateway call until the exact request is approved.
- `approved`: short-lived, one-shot approval; any payload/target/capability change invalidates it.
- `dispatching`: durable idempotency record is committed before network I/O.
- `acknowledged`: Gateway accepted the request; this is not proof of completed side effect.
- `verified`: Oleg independently checks the result against the requested postcondition.
- `outcome_unknown`: connection failed after dispatch may have begun. Never blindly retry; reconcile by idempotency key or require user-directed recovery.

The durable idempotency ledger must enforce a unique idempotency key and store fingerprint, state, creation/update timestamps and a redacted result reference. A repeated key with the same fingerprint returns the existing state/result. A repeated key with a different fingerprint is rejected as a conflict. Concurrent submissions must be serialized by a database uniqueness/transaction boundary, not an in-memory dictionary.

## 6. Approval binding / Привязка подтверждения

Approval is valid only when all of these match:
- exact capability;
- exact target identifier;
- exact canonical request fingerprint;
- user identity/session that approved it;
- expiry time;
- unused approval state.

Approval must be consumed atomically before dispatch. Expired, replayed, already consumed or altered approvals are rejected. No blanket session-level approval for external side effects.

## 7. Gateway transport requirements / Требования к Gateway

- Keep health and task execution on separate declared capabilities.
- Request the minimum documented scope for the specific operation; never request broad write scopes for convenience.
- Verify actual Gateway protocol methods and pairing semantics against a live local Gateway before implementation. Do not infer a task-submit RPC name.
- Enforce strict loopback endpoint policy, bounded frame/request/response sizes, timeouts and cancellation.
- Do not automatically retry a request after an ambiguous disconnect.
- Validate Gateway response schema and correlate every response with the original request ID and idempotency key.
- The Gateway must not receive a raw shell command or arbitrary URL/path unless a separately reviewed capability explicitly defines and constrains that target.

## 8. Audit / Аудит

Record these transitions: requested, validated, policy_denied, approval_pending, approved, rejected, expired, dispatching, acknowledged, verified, failed, outcome_unknown and reconciled.

Audit fields: request_id, correlation_id, idempotency_key hash, capability, target fingerprint, request fingerprint, risk class, transition, timestamp, actor and bounded redacted reason. Never record raw credentials, device tokens, bootstrap tokens, cookies or full sensitive payloads.

## 9. Acceptance gates / Ворота приёмки

A. Threat model and live protocol verification.  
B. Pure policy/envelope/fingerprint tests.  
C. Persistent idempotency ledger and concurrency tests.  
D. Approval binding, expiry, replay and atomic-consumption tests.  
E. Mock Gateway integration tests, including disconnect-after-send and outcome reconciliation.  
F. Windows DPAPI and packaged runtime checks.  
G. Live local Gateway acceptance with one narrow, reversible capability before any externally visible or destructive operation is considered.

Required negative tests: deny-by-default, unknown capability, scope escalation, malformed/oversized payload, duplicate JSON keys, payload tampering, wrong target, expired approval, approval replay, idempotency collision, concurrent duplicate, disconnect before send, disconnect after send, invalid response correlation and secret leakage.

## 10. Explicit non-goals / Что запрещено на этом этапе

- Universal remote shell or arbitrary command execution.
- Unbounded browser/computer control.
- Broad filesystem access or arbitrary deletion/overwrite.
- Automatic sending, publishing, payments or external submissions.
- Bypassing SecurityManager approval.
- Silent activation of paid/cloud model providers.
- Enabling task execution as part of the read-only bridge PR.

## 11. Definition of Done

The capability remains disabled by default until all acceptance gates pass. All security tests pass on supported CI, packaged Windows runtime is verified, live local Gateway pairing is proven, duplicate requests cannot duplicate side effects, approval is bound to the exact request and audit allows reliable reconciliation without exposing secrets.

