# Parallel Core + Microservice Development / Параллельная разработка ядра и микросервисов

**Status / Статус:** adopted target workflow; first application is Video Agent.
**Scope / Область:** every new or substantially changed Oleg microservice.

## RU — Обязательный принцип

Каждый микросервис разрабатывается одновременно в двух связанных потоках:

- **Поток A — Service implementation:** функциональность, внутренний runtime, собственные зависимости, данные, обработка ошибок, health, тесты.
- **Поток B — Core adaptation:** контракты, регистрация, авторизация, Gateway, EngineManager lifecycle, orchestration/tool exposure, события, UI/state mapping, конфигурация и упаковка.

Потоки могут выполняться параллельно разными исполнителями/ветками, но используют один согласованный контракт и синхронизируются на интеграционных контрольных точках. Нельзя объявлять микросервис готовым только потому, что его автономные тесты прошли.

## Результат каждой итерации

Каждая функциональная итерация должна выпускать **Integrated Build Candidate = pinned Core baseline + конкретная версия микросервиса + совместимые contracts + конфигурация/зависимости + тестовые свидетельства**.

Для каждого кандидата фиксируются:
- Core commit SHA и версия;
- service commit SHA и версия;
- contract/API version;
- manifest и capabilities;
- runtime/dependency lock;
- security policy/required approvals;
- build artifact identity;
- результаты unit, contract, integration, packaged smoke и E2E gates;
- известные ограничения и rollback target.

Сборка не считается принятой, если отсутствует любой обязательный gate. Не выдавать исходники, описание или локальный unit test за готовую интегрированную сборку.

## Parallel workflow / Этапы

1. **Joint design:** определить service boundary, contract schemas, capabilities, errors, timeouts, resource budget, security policy и acceptance tests.
2. **Contract-first:** зафиксировать версионированные request/response/event schemas и compatibility rules. Изменения контракта согласуются обоими потоками.
3. **Parallel implementation:** сервис реализует бизнес-функции; Core реализует адаптер, регистрацию, авторизацию, lifecycle, инструменты/события и UI mapping. Контрактные тесты создаются одновременно.
4. **Continuous integration:** каждый поток регулярно запускает contract tests против общей версии контрактов. Breaking changes требуют новой API major version или совместимого migration adapter.
5. **Integration candidate:** собрать pinned Core + Service, без плавающих зависимостей и скрытых локальных файлов. Сформировать manifest/build metadata.
6. **Acceptance:** пройти обязательные gates: unit → contract → integration → security → packaged smoke → end-to-end. Для Windows проверить именно собранный пользовательский пакет.
7. **Release/rollback:** публиковать версионированную пару Core/Service; сохранять предыдущую рабочую пару и понятную процедуру отката.

## Definition of Done

Микросервис готов только если:
- [ ] Автономные unit tests проходят.
- [ ] Contract tests подтверждают совместимость с целевой версией Core.
- [ ] Core регистрирует сервис и видит его capabilities/health.
- [ ] Все вызовы проходят через Gateway и SecurityManager; approvals работают по политике.
- [ ] Lifecycle управляет start/stop/restart и сообщает деградацию.
- [ ] Timeout, cancellation, crash, malformed response и recovery обработаны.
- [ ] События, задачи и статусы корректно отображаются в orchestration/UI, если применимо.
- [ ] Сборка содержит сервис, его runtime и конфигурацию; не требует неописанных ручных действий.
- [ ] Packaged smoke и end-to-end сценарии пройдены на целевой ОС.
- [ ] Есть версия, release metadata, backup/rollback и RU/EN документация.
- [ ] Есть явное подтверждение acceptance; Draft PR/непроверенный CI не считается релизом.

## First application — Video Agent

Для Video Agent два потока идут одновременно:

**Service stream**
- VideoRenderEngine, сценарии/раскадровка, timeline, voice/subtitles, render, QA, job queue, progress/cancel/recovery, artifact validation.

**Core adaptation stream**
- WorkerGateway authorization/capability checks;
- EngineManager registration and lifecycle;
- VideoAgentProcessWorker adapter and health/heartbeat;
- ToolRegistry submit/status/cancel;
- orchestration approval and job tracking;
- packaged worker discovery and process-tree lifecycle;
- Core-side resource/security policy and UI job status.

**Integrated candidate:** Windows package containing Oleg Core and the pinned Video Agent Worker executable, with a manifest binding both versions and a packaged E2E proof that creates a project and produces a validated MP4 with expected audio/subtitles/poster metadata.

Current status: Core Worker Gateway and process-worker adapter exist in PR #47/#48; the heartbeat implementation and its new test have been committed but are not yet verified by a successful CI run. Packaged MP4 acceptance remains pending. Therefore there is not yet an accepted Core + Video Agent release candidate.

## Branch and PR discipline

- Create a backup branch before structural or behavioral changes.
- Keep service implementation and Core adaptation independently reviewable, but pin their compatible commits in an integration candidate.
- Use Draft PRs until automated gates and review evidence are available.
- Do not merge, rebase, retarget, or change existing PR bases without explicit approval.
- A stacked PR is not a release candidate by itself; the final integrated candidate must identify the exact base and service commits.

## EN — Mandatory development model

Every microservice is developed in two synchronized streams: (A) service implementation and (B) Core adaptation. Both streams share a versioned contract and meet at continuous contract/integration checkpoints.

Each iteration must produce an **Integrated Build Candidate** consisting of a pinned Core baseline, a specific service version, compatible contracts, configuration/dependencies, and verifiable test evidence. A standalone service build is not a completed Oleg feature.

The workflow is joint design → contract-first → parallel implementation → continuous contract tests → pinned integration candidate → unit/contract/integration/security/packaged/E2E acceptance → versioned release with rollback. Breaking API changes require an explicit major version or a compatibility adapter.

A microservice is done only when Core registers it, authorizes calls through Gateway/SecurityManager, controls its lifecycle, surfaces health and task state, handles timeout/cancel/crash/recovery, and the packaged target-OS end-to-end scenario passes. Draft PRs, documentation, or unverified CI are not release acceptance.

For Video Agent, the service stream owns rendering and media workflows; the Core stream owns WorkerGateway, EngineManager, SecurityManager, ToolRegistry, orchestration, job tracking, process lifecycle, packaging and UI integration. The release candidate is a Windows Oleg package with a pinned Worker executable and an E2E-validated MP4 output.

## Status

- Development principle: specified.
- Video Agent dual-stream mapping: specified.
- Integrated Windows build: pending.
- CI/E2E acceptance: pending.
