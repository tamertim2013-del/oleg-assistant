# Core and Microservices Architecture / Архитектура ядра и микросервисов

## RU — Целевая структура

Олег развивается как монорепозиторий с единым корнем `core/`. Внутри него размещаются центральное ядро и отдельная папка каждого микросервиса.

```text
oleg-assistant/
├── core/
│   ├── kernel/                 # Runtime, lifecycle, configuration
│   ├── orchestrator/           # Goal decomposition and task coordination
│   ├── gateway/                # Authorized service invocation
│   ├── registry/               # Service manifests and capabilities
│   ├── security/               # Policies, approvals, audit
│   ├── event_bus/              # Internal events
│   ├── contracts/              # Versioned service contracts
│   ├── shared/                 # Small, stable shared primitives
│   └── microservices/
│       ├── video_agent/
│       ├── browser_agent/
│       ├── computer_agent/
│       ├── coding_agent/
│       ├── research_agent/
│       ├── image_agent/
│       ├── audio_agent/
│       ├── memory_service/
│       └── knowledge_service/
├── interfaces/
│   ├── windows/
│   ├── web/
│   └── android/
├── integrations/
├── plugins/
├── skills/
├── data/
├── tests/
├── docs/
└── tools/
```

### Границы ответственности

- **Kernel** управляет запуском платформы, конфигурацией, жизненным циклом и базовыми системными службами.
- **Orchestrator** принимает цели, строит планы, распределяет задачи и проверяет результаты.
- **Gateway** — контролируемая точка вызова микросервисов; авторизация выполняется до передачи команды.
- **Registry** хранит manifests, API-версии, capabilities, runtime и состояние каждого сервиса.
- **Каждый микросервис** имеет собственный пакет, manifest, зависимости, тесты, настройки и журнал состояния.
- **Contracts** задаёт версионированные схемы запросов, ответов и событий. Сервисы не импортируют внутренние модули друг друга.
- **Data** содержит пользовательские данные вне исходников и поставляемого пакета приложения.

### Правила изоляции

1. Межсервисное взаимодействие — только через Gateway/контракты или явно зарегистрированный event bus.
2. Секреты и полномочия интеграций остаются в Core; Worker получает только минимальный runtime environment.
3. Каждый сервис может быть остановлен, перезапущен, обновлён или заменён независимо.
4. Для каждого сервиса задаются API compatibility, health contract, timeout, resource budget и policy.
5. Процессная изоляция сама по себе не является security sandbox. Для Windows Worker отдельно требуется restricted token/ACL и проверка границ доступа.
6. Общие библиотеки должны оставаться небольшими: не превращать `shared/` в скрытую точку связанности.

### Поэтапная миграция

1. Завершить текущий Core Worker Gateway и Video Agent Process Worker в существующих путях.
2. Создать backup branch и отдельный Draft PR для перемещения компонентов без изменения поведения.
3. Переместить Core runtime и контракты в `core/kernel`, `core/gateway`, `core/contracts`.
4. Переместить Video Agent в `core/microservices/video_agent`, сохранив совместимые import shims на переходный период.
5. Переносить остальные сервисы по одному, с тестами и проверкой packaged Windows build на каждом шаге.
6. Не менять base/rebase/merge существующих Draft PR без отдельного согласования.

## EN — Target structure

Oleg is organized as a monorepo with one `core/` root. The central kernel and every independently managed microservice live below that root.

The directory tree above is normative. The kernel owns platform lifecycle and policy; the orchestrator coordinates goals and tasks; the gateway authorizes service calls; the registry tracks manifests and capabilities; contracts define versioned APIs; and each microservice owns its implementation, dependencies, tests, health checks, and runtime lifecycle.

### Isolation rules

1. Services communicate through the Gateway, versioned contracts, or explicitly registered events.
2. Integration credentials remain in Core. Workers receive only a minimal runtime environment.
3. A service can be stopped, restarted, upgraded, or replaced independently.
4. Each service declares API compatibility, health contract, timeouts, resource budget, and security policy.
5. Process separation is not a security sandbox. Windows restricted-token and ACL isolation remain a separate security milestone.
6. Keep shared libraries small to avoid hidden coupling.

### Migration sequence

Finish the current Worker Gateway and Video Agent process-worker milestone first. Then create a backup branch and a separate Draft PR for the structural move, preserving behavior and compatibility shims. Move the Video Agent independently, validate source tests and packaged Windows builds, and migrate remaining services one at a time. Existing Draft PR bases and merge states must remain unchanged without explicit approval.

## Status

- Target architecture: specified.
- Repository-wide structural migration: not started.
- Existing Video Agent process-worker implementation: remains in its current package until the dedicated migration PR.
