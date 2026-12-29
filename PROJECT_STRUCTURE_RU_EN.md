# Oleg Project Structure / Структура проекта Олег

> Status / Статус: scaffold only / создан каркас. Existing runtime source files have NOT been moved.
> Исходники действующего приложения пока НЕ перемещены.

## Root layout / Структура корня

```text
.
├── core/
│   ├── kernel/
│   ├── microservices/
│   │   └── video_agent/
│   ├── contracts/
│   ├── gateway/
│   ├── registry/
│   ├── security/
│   ├── orchestrator/
│   ├── event_bus/
│   └── shared/
├── interfaces/
│   ├── windows/
│   ├── web/
│   └── android/
├── integrations/
├── plugins/
├── skills/
├── data/
├── tests/                 # existing test suite remains here
├── docs/                  # existing documentation remains here
└── tools/
```

## Architectural ownership / Назначение каталогов

- `core/kernel` — process bootstrap, lifecycle, configuration and runtime foundation.
- `core/microservices` — independently versioned services. Every service is delivered together with its Core adaptation.
- `core/contracts` — versioned schemas, DTOs, API and event contracts.
- `core/gateway` — controlled entry points for tools, workers and interfaces.
- `core/registry` — service, capability and component registration.
- `core/security` — authorization, policy enforcement, secrets boundaries and audit.
- `core/orchestrator` — planning, task execution, approvals and coordination.
- `core/event_bus` — internal events and service messaging.
- `core/shared` — small cross-cutting primitives; avoid turning this into a dumping ground.
- `interfaces/*` — platform-specific user interfaces. Business logic stays in Core/services.
- `integrations` — adapters to external applications and providers.
- `plugins` — installable extensions and plugin manifests.
- `skills` — versioned agent skills and their tests/metadata.
- `data` — schemas, migrations and non-secret reference data. Runtime user data and secrets must not be committed.
- `tests` — unit, contract, integration, security, packaged and end-to-end tests.
- `docs` — architecture, decisions, operations, development and user documentation.
- `tools` — build, packaging, validation and developer utilities.

## Migration policy / Правила миграции

1. This scaffold is additive. Do not move or delete current `app/`, `android/`, `runtime/`, `scripts/` or other working paths in this change.
2. Finish and validate the current Core Worker Gateway + Video Agent Process Worker milestone first.
3. Migrate in small, reviewable steps with a fresh backup branch before source changes.
4. Keep compatibility shims/import paths until tests and the packaged Windows build prove the new layout works.
5. Each microservice change has two synchronized streams: service implementation and Core adaptation.
6. Every integrated candidate pins Core SHA, service version/SHA, contract versions, dependencies and test evidence.
7. Do not treat placeholder folders or documentation as implemented runtime functionality.

## Delivery gates / Контроль готовности

Unit → contract → integration → security/policy → lifecycle/health/recovery → packaged smoke → target-OS E2E → manifest/release metadata → rollback evidence → RU/EN docs.

## Existing paths / Действующие каталоги

The current implementation remains under `app/`; the current Android app remains under `android/`. These are legacy/current source locations pending a dedicated migration plan. Their presence is intentional and must not be interpreted as a second active implementation.
