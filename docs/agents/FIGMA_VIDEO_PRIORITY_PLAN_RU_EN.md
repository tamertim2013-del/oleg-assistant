# Figma + Video Agent — план приоритетной разработки / Priority Delivery Plan

**Decision date / Дата решения:** 2026-12-28  
**Priority / Приоритет:** Figma Agent and Video Agent are promoted to the first product capabilities after Core execution/security stabilization.

## 1. Product decision / Продуктовое решение

**RU:** Figma Agent и Video Agent не откладываются на неопределённый этап «после MVP». Они становятся первыми пользовательскими агентами, которые строятся поверх общего Core. При этом безопасность, единый execution gateway, task recovery и Windows shell остаются фундаментом: параллельная реализация агентов не должна создавать второй механизм выполнения.

**EN:** Figma Agent and Video Agent are no longer deferred to an undefined post-MVP phase. They become the first user-facing agents built on the shared Core. Security, the unified execution gateway, task recovery and the Windows shell remain foundational; parallel agent work must not create a second execution mechanism.

## 2. Parallel workstreams / Параллельные потоки

| Stream | First deliverable | Depends on |
|---|---|---|
| Core foundation | Stable tool execution, approvals, task persistence/recovery | Existing Core work |
| Figma Agent | Read-only connection, file metadata, screenshot, then approved frame edits | Core tool contracts; Figma connection |
| Video Agent | Durable project/scene model, storyboard, prompt compiler, fake provider | Core tool contracts; local persistence |
| Windows UX | Agent selection, project/task progress, review and approval surfaces | Shared UI shell |

## 3. Critical path / Критический путь

1. Freeze the shared agent invocation contract: AgentRequest, AgentPlan, AgentStep, AgentResult, cancellation and recovery.
2. Build Video Agent's local project/storyboard pipeline and fake provider. This work can proceed without a connected generation provider.
3. Build Figma read-only adapter and metadata/screenshot flow. Do not mutate a user's file until exact target resolution and approval are in place.
4. Add one real provider integration to each agent, with capability discovery and explicit connection status.
5. Add Windows UI workflows and evidence-based acceptance tests.
6. Expand provider coverage only after the first vertical slice works.

## 4. Definition of done / Критерии завершения

A feature is not marked complete merely because its design document or tool schema exists. Track separately:
- **Specified:** contract and behavior documented.
- **Implemented:** code and adapter exist.
- **Unit verified:** tests executed and passed.
- **Integration verified:** real provider tested.
- **Windows accepted:** complete flow manually verified in the Windows build.

## 5. Risk controls / Контроль рисков

- No credentials in Git, manifests, prompts or logs.
- Paid video generation requires explicit approval before submission.
- Destructive Figma operations require explicit approval.
- No silent retries when provider submission outcome is ambiguous.
- Every operation produces auditable correlation IDs and evidence.
- Keep provider-specific behavior behind adapters; missing capabilities are reported, not simulated.
- Do not rebase or merge the existing Draft PR stack without explicit authorization.

## 6. Roadmap status / Статусы дорожной карты

| Area | Status |
|---|---|
| Core execution/security foundation | In progress; tests and Windows verification pending |
| Figma Agent specification | Documented in this branch |
| Figma read-only adapter | Not yet implemented |
| Figma write operations | Not yet implemented |
| Video Agent specification | Documented in this branch |
| Video project/storyboard pipeline | Not yet implemented |
| Video fake provider and recovery | Not yet implemented |
| Real video provider | Not yet integrated/verified |
| Windows agent UX and acceptance | Pending |

## 7. First implementation batch / Первый пакет реализации

- Add shared agent request/result contracts without duplicating Task Engine or Dispatcher.
- Implement VideoProject and SceneSpec persistence with schema/versioning.
- Implement storyboard generation as a local deterministic stage, with LLM output validated into typed data.
- Implement a fake VideoProvider and durable job state machine.
- Implement Figma provider capability discovery and read-only metadata/screenshot operations.
- Add tests for cancellation, restart recovery, duplicate submission prevention, stale Figma node IDs and approval gates.

---

## Итог / Outcome

**RU:** С этого решения приоритет разработки — не «сначала все второстепенные интеграции, а потом агенты», а два видимых пользовательских результата: работа с макетами в Figma и производство видео. Сначала безопасные вертикальные срезы, затем расширение возможностей.

**EN:** From this decision onward, development prioritizes two visible user outcomes—working with Figma designs and producing videos—instead of postponing both behind unrelated integrations. Deliver safe vertical slices first, then expand capabilities.
