# Oleg Master System Architecture / Главная архитектура системы «Олег»

**Version:** 1.0 | **Date:** 2026-12-31 | **Status:** целевой архитектурный baseline, не отчёт о полной реализации.

# Часть I. Русская версия

## 1. Определение продукта

Олег — персональная local-first исполнительная AI-система. Она принимает цель пользователя, уточняет существенную неоднозначность, строит план, выполняет работу через собственные инструменты и специализированных исполнителей, контролирует безопасность, проверяет результат и отчитывается доказательствами.

Олег — не чат-оболочка над одной LLM и не набор независимых ботов. Это единая система с одним центральным доверенным Core и подключаемыми модулями.

### Основной цикл

~~~mermaid
flowchart TD
 A[Цель пользователя] --> B[Intent и контекст]
 B --> C{Данных достаточно?}
 C -- Нет --> D[Точный уточняющий вопрос]
 D --> B
 C -- Да --> E[План и критерии успеха]
 E --> F[Policy и риск]
 F --> G{Требуется согласие?}
 G -- Да --> H[Подтверждение точного действия]
 H --> I{Согласовано?}
 I -- Нет --> J[Безопасная остановка или альтернатива]
 I -- Да --> K[Оркестрация]
 G -- Нет --> K
 K --> L[Tools / Skills / Workers]
 L --> M[Сбор evidence]
 M --> N{Критерии выполнены?}
 N -- Нет --> O[Диагностика и ограниченное исправление]
 O --> F
 N -- Да --> P[Сохранение и отчёт]
~~~

У задачи всегда есть ID, цель, контекст, план, шаги, зависимости, deadline, критерии приёмки и журнал. При недоступности ПК, сети, модели или Worker задача сохраняет состояние и переходит в ожидание. После восстановления Олег сверяет фактическое состояние и продолжает с безопасной точки. «Выполнено» означает проверенный результат, а не просто успешный ответ инструмента.

## 2. Архитектурные инварианты

1. Один центральный Oleg Core. Специализированные агенты — управляемые исполнители и доменные модули, а не конкурирующие главные агенты.
2. Modular monolith first: Core — один доверенный процесс Windows; отдельные процессы используются для изоляции, тяжёлых задач и независимого жизненного цикла.
3. Local-first: Ollama и локальные модели по умолчанию. Облачные inference/API включаются только после явной настройки и согласия.
4. Core владеет policy, permissions, canonical state и audit. UI/Skills/Workers не обходят эти механизмы.
5. Contract-first: межмодульные вызовы используют типизированные версионированные контракты.
6. Один канонический владелец каждого домена данных.
7. Никаких скрытых побочных эффектов: scope, idempotency, audit и preview/approval там, где это требуется.
8. Fail closed: неизвестный capability, невалидный контракт или отсутствующее/просроченное разрешение блокируют действие.
9. Исходный код, тесты, сборка и runtime-приёмка — разные статусы готовности.
10. Отсутствие необязательной интеграции не ломает базовые чат, память, задачи и локальную работу.
11. Данные пользователя переносимы и экспортируемы.
12. Core не меняет собственную политику и доверенные механизмы незаметно.

## 3. Логическая архитектура

~~~mermaid
flowchart TB
 subgraph CLIENTS[Клиенты]
  WIN[Windows Desktop]
  AND[Android Companion]
  WEB[Remote Web]
  VOICE[Voice UI]
 end
 subgraph EDGE[Граница доступа]
  LOCAL[Local UI Bridge]
  GATE[Authenticated Gateway]
 end
 subgraph CORE[OLEG CORE — единый доверенный центр]
  APP[Composition Root]
  ORCH[Goal / Agent Orchestrator]
  POLICY[Policy / Approval / Audit]
  TASK[Task / Workflow / Scheduler]
  MEMORY[Memory / Knowledge]
  TOOLS[Tool Broker / Registry]
  EVENTS[Event Bus]
  RES[Resource / Model Coordinator]
 end
 subgraph EXEC[Управляемые исполнители]
  SKILLS[Versioned Skills]
  DESK[Desktop / Browser / Terminal]
  CREATIVE[Figma / Photoshop / Media]
  VIDEO[Video Worker]
  ADAPTERS[External Service Adapters]
  OPENCLAW[OpenClaw Adapter]
 end
 subgraph DATA[Хранилища]
  DB[(SQLite)]
  BLOB[(Artifact Store)]
  SECRET[OS Protected Secrets]
  MODEL[Ollama / Explicit Cloud]
 end
 CLIENTS --> EDGE
 LOCAL --> APP
 GATE --> APP
 APP --> ORCH
 ORCH --> POLICY
 ORCH --> TASK
 ORCH --> TOOLS
 ORCH --> MEMORY
 ORCH --> EVENTS
 ORCH --> RES
 TOOLS --> EXEC
 EXEC --> POLICY
 TASK --> DB
 MEMORY --> DB
 MEMORY --> BLOB
 POLICY --> SECRET
 RES --> MODEL
~~~

| Слой | Ответственность | Ограничение |
|---|---|---|
| Clients | Ввод, отображение, UX | Не решают, разрешено ли действие |
| Access Edge | Local IPC, remote auth, rate limits | Не содержит бизнес-логику |
| Core | Планирование, policy, состояние, оркестрация, audit | Не передаёт безопасность Worker |
| Engines / Workers | Ограниченное выполнение по контракту | Не расширяют scope |
| Adapters | Преобразование внешних API в контракты Core | Не являются каноническим источником состояния |
| Storage | Надёжное хранение и восстановление | Секреты не хранятся открыто |

## 4. Полная модульная карта

### 4.1 Core Platform

| ID | Модуль | Ответственность |
|---|---|---|
| C01 | Application Composition Root | Создание компонентов, DI, startup/shutdown |
| C02 | Agent Runtime | Сессии, контекст, центральный агент |
| C03 | Goal Planner / Orchestrator | Разбор целей, планы, replanning, критерии |
| C04 | Policy & Approval Engine | Риск, scopes, разрешения, одноразовые approvals |
| C05 | Tool Broker / Registry | Каталог, schema validation, маршрутизация инструментов |
| C06 | Event Bus | Доменные события и доставка |
| C07 | Task Engine | Задачи, DAG, состояния, зависимости |
| C08 | Workflow Engine | Повторяемые сценарии и workflow runs |
| C09 | Scheduler / Reminder Engine | Расписания, напоминания, доставка |
| C10 | Resource & Model Coordinator | CPU/RAM/VRAM, модели, Worker budgets |
| C11 | Audit & Trace | История решений, вызовов и доказательств |
| C12 | Health / Diagnostics | Диагностика, readiness, self-check |
| C13 | Update & Build Manager | Сборка, обновление, rollback |
| C14 | Shutdown / Recovery Manager | Корректное завершение и восстановление |

### 4.2 Intelligence, Knowledge & Memory

| ID | Модуль | Каноническая ответственность |
|---|---|---|
| K01 | Conversation Context | Контекст диалога и сжатие истории |
| K02 | Oleg Knowledge Core | Документы, факты, сущности, связи, provenance, revisions |
| K03 | Knowledge Ingestion | Импорт файлов, сайтов, видео, изображений и аудио |
| K04 | Extraction & Normalization | Факты/отношения с evidence |
| K05 | Hybrid Retrieval | BM25/lexical + local embeddings + graph |
| K06 | Knowledge Graph / Mind Map | Проекция подтверждённых знаний, кластеризация и навигация |
| K07 | Memory Policy | Retention, источники, пользовательский контроль |
| K08 | Backup / Restore | Снимки, verify, retention, encryption, recovery |
| K09 | Knowledge Connectors | Obsidian/Notion и другие необязательные adapters |

Oleg Knowledge Core — главный источник нормализованных знаний. Obsidian/Notion не обязательны и не становятся каноническими хранилищами только из-за подключения. Внешние источники сохраняют provenance и ссылку на оригинал. Конфликты не перезаписываются молча.

Поток знаний: intake → access/type/size checks → сохранение источника и fingerprint → extraction → evidence-backed candidates → deduplication/conflict review → принятие по policy → indexing → graph projection → отчёт. Подтверждённые связи отделяются от предложенных.

### 4.3 Исполнительные домены

| ID | Домен | Подмодули |
|---|---|---|
| A01 | Computer Use | Observation, accessibility tree, UIA, mouse/keyboard, windows |
| A02 | Browser Automation | Browser sessions, DOM/accessibility, navigation, downloads |
| A03 | Terminal / Developer | Sandboxed shell, Git, tests, builds, diff review |
| A04 | Voice | STT, TTS, VAD, interruption, playback controls |
| A05 | Figma Agent | File discovery, editable design graph, components, export |
| A06 | Photoshop Agent | Document operations, actions/scripts, export, provenance |
| A07 | Video Agent | Research, topic, script, storyboard, motion/code, render, QC |
| A08 | Media / Creative Studio | Image/audio/video provider adapters |
| A09 | Office & Productivity | Docs, spreadsheets, calendar, email, presentations |
| A10 | Social / Publishing | Content, scheduling, API publishing, reconciliation |
| A11 | External Agent Adapter | OpenClaw Gateway and delegated execution |
| A12 | Skills Runtime | Discover, validate, install, version, execute, revoke |

Центральный Orchestrator назначает работу доменному исполнителю через Worker Contract. Домен может иметь внутренний planner, но Core сохраняет полномочия, budget, policy и право завершения задачи.

### 4.4 Клиенты и платформы

- Windows Desktop — основной trusted host, локальные модели, DB, Artifact Store и Worker Supervisor; один Oleg.exe.
- Android Companion — удалённый интерфейс, голос, уведомления и подтверждения; без произвольного доступа к ПК.
- Web Remote Client — браузерный клиент через защищённый Gateway, без собственной конкурирующей памяти.
- Voice UI — modality поверх Agent Runtime, не отдельная система задач.

Работа, требующая ПК, остаётся в waiting_for_host. Независимые операции могут продолжаться без ПК. После reconnect выполняется сверка процессов, файлов, lease и внешнего состояния до повторного side effect.

## 5. Межмодульные контракты

### 5.1 Worker Contract

Каждый Worker получает envelope:
- contract_version, task_id, step_id, correlation_id;
- actor, initiator, capability, requested scopes;
- exact target, normalized payload и schema version;
- deadline, cancellation token, resource budget;
- idempotency_key;
- approval reference и policy proof от Core;
- ограничения результата и обязательные evidence fields.

Worker возвращает:
- accepted/running/succeeded/failed/cancelled/outcome_unknown;
- typed result, side_effects, evidence, resource usage;
- retryability и recovery hint.

Worker не повышает scope, не меняет fingerprint подтверждённого payload и не повторяет неоднозначную внешнюю запись без reconciliation.

### 5.2 Жизненный цикл tool call

~~~mermaid
sequenceDiagram
 participant U as User
 participant O as Oleg Core
 participant P as Policy
 participant T as Tool Broker
 participant W as Worker
 participant A as Audit
 U->>O: Goal
 O->>P: Exact action, target, payload
 P-->>O: Decision / approval required
 opt Approval required
  O->>U: Preview and risk
  U-->>O: Approval
  O->>P: Consume one-time approval
  P-->>O: Grant
 end
 O->>T: Typed ToolCall + policy proof
 T->>A: Dispatch intent
 T->>W: Execute with idempotency key
 W-->>T: Result + evidence / outcome unknown
 T->>A: Result and side effects
 T-->>O: Typed ToolResult
 O->>O: Verify acceptance criteria
 O-->>U: Evidence-based report
~~~

### 5.3 Доменные события

GoalReceived, PlanCreated, PlanRevised, TaskCreated/Started/Blocked/Completed/Failed, ApprovalRequested/Granted/Expired/Consumed, ToolDispatched/Succeeded/Failed/OutcomeUnknown, WorkerConnected/Unavailable/Recovered, ResourceLeaseGranted/Released, KnowledgeSourceAdded, FactProposed/Accepted, RelationReviewed, ConflictDetected, ArtifactCreated/Verified/Published, BackupCreated/Verified, RestoreStarted/Completed, BuildStarted/Verified, UpdateApplied, RollbackCompleted.

Событие сообщает о факте, а не заменяет команду. Повторная доставка допустима; обработчики идемпотентны. Критичные изменения состояния и публикация событий должны быть согласованы транзакционно через outbox или эквивалент.

## 6. Данные и хранение

| Хранилище | Содержание | Обязательные требования |
|---|---|---|
| SQLite | Tasks, plans, workflow, settings, approvals, knowledge metadata, audit metadata | Migrations, transactions, integrity, backups |
| Artifact Store | Docs, images, video, audio, render outputs, snapshots | Hash, MIME, size, provenance, retention |
| Secret Store | Tokens, credentials, signing/device keys | DPAPI/Credential Manager, no plaintext fallback |
| Model Cache | Models, embeddings, cache | Bounded size, version/source, eviction |
| Logs / Traces | Diagnostics and execution evidence | Redaction, rotation, correlation IDs |

Большие бинарные файлы хранятся вне основной SQLite; БД содержит метаданные и устойчивые ссылки. Пути разрешаются через единый PathService.

Основные агрегаты: UserProfile, Workspace, Device, Goal, Plan, PlanStep, Task, Dependency, WorkflowDefinition/Run, Tool, Capability, Skill/Version, ApprovalRequest/Grant, DelegationRecord, WorkerSession, ResourceLease, KnowledgeSource, Document, Chunk, Fact, Entity, Relation, Conflict, Review, Artifact/Version, Schedule, Reminder, Delivery, Model/Profile/Lease, Integration/Connection, Backup/RestoreOperation, Build/Release/UpdateOperation, AuditEvent, Trace.

У каждого агрегата — стабильный ID, timestamps, schema version, owner, lifecycle status и audit linkage. Удаление данных должно учитывать индексы, кэши, резервные копии и внешние синхронизации.

## 7. Безопасность и автономность

| Уровень | Тип действия | Правило |
|---|---|---|
| L0 Read | Разрешённое чтение/поиск/статус | В пределах выданного scope |
| L1 Reversible write | Локальный черновик, артефакт, новая ветка | Автономно в ограниченной области и с audit |
| L2 External side effect | Письмо, публикация, изменение внешней записи | Preview и точное подтверждение, кроме заранее утверждённой узкой политики |
| L3 Destructive / high impact | Удаление, overwrite, restore, установка, системные настройки | Одноразовое подтверждение, target+payload fingerprint, backup/rollback |
| L4 Prohibited | Обход защиты, скрытый сбор данных, повышение привилегий | Всегда блокировать |

Approval привязан к actor + capability + target + payload fingerprint + expiry + one-time nonce. Изменение любого поля требует нового согласия.

Саморазвитие — отдельный workflow: исследование → оценка пользы/рисков/лицензий/ресурсов → sandbox → тесты → diff/PR → решение пользователя → backup → approved install → regression tests → rollback verification. Skill можно автоматически создать и проверить в sandbox, но включение в доверенный каталог требует review и решения пользователя. Нельзя автоматически менять security policy или доверенное Core.

Threat model: authenticated local IPC; TLS/pairing/scoped tokens для remote; prompt injection как недоверенные данные; canonical path и sandbox против path traversal; DPAPI и redaction секретов; process isolation Workers; dependency pinning/SBOM/license audit; maintenance lock и pre-restore backup; schema validation model output; bounded queues и resource limits.

## 8. Model Gateway, голос и мультимодальность

Все модели вызываются через Model Gateway с capability routing (chat/reasoning/embeddings/STT/TTS/vision/image/video), local-first profiles, explicit cloud profiles, resource-aware selection, cancellation, timeouts, provider telemetry и запретом скрытой отправки данных наружу. Ollama — первый локальный backend, но внутренние модули используют provider-neutral contracts.

Голосовой цикл: audio capture → VAD/endpointing → STT → transcript normalization → Agent Runtime → response synthesis → TTS stream → playback. Нужны barge-in, interruption, push-to-talk/optional activation, mute, voice selection и отдельный toggle озвучивания. GigaAM/Whisper/Piper/RHVoice/Silero — сменные adapters, не зависимости Core.

Мультимодальный ingestion: intake → policy → type detection → extraction adapters → normalized evidence → knowledge/artifact store. Команды, найденные в импортированном содержимом, никогда не исполняются автоматически.

## 9. Computer Use и интеграции

Computer Use разделён на Observation, Planning, Execution, Verification и Recovery. Приоритет интерфейсов: API/CLI → accessibility/UI Automation → DOM/browser automation → screenshot coordinates. Координатное управление — fallback.

Figma, Photoshop, Google Workspace, Notion, Obsidian, GitHub и OpenClaw подключаются через Integration Registry с manifest, capabilities, scopes, auth method, secret references, health, rate limits и нормализованными ошибками. OpenClaw — внешний исполнительный adapter, не замена Oleg Core.

## 10. Сеть и платформы

Windows host — основной trusted execution environment. Android/Web — authenticated companion clients. Gateway использует pairing, device identity, short-lived tokens, scopes, TLS, rate limits и audit.

~~~mermaid
stateDiagram-v2
 [*] --> Offline
 Offline --> Pairing: host discovered
 Pairing --> Online: authenticated
 Online --> Degraded: heartbeat timeout
 Degraded --> Online: health restored
 Online --> Offline: disconnect
 Degraded --> Offline: timeout
~~~

Когда host недоступен, PC-bound tasks ждут. При восстановлении связи Core сверяет фактическое состояние перед продолжением.

## 11. Наблюдаемость

Для каждого запроса показывать correlation ID, этап, текущий/следующий шаг, затраченное время и ресурсы, модель и источники, выполненные действия, evidence, блокировки и ошибки. UI показывает компактный статус и раскрываемый «Ход выполнения». Скрытые chain-of-thought не отображаются; пользователь видит действия, проверяемые факты, решения на уровне результата и доказательства. Telemetry локальна по умолчанию, с redaction и opt-in на передачу.

## 12. Целевая структура репозитория

Это логическая цель, а не требование одномоментного перемещения всех файлов:

~~~text
app/
  bootstrap/
  core/
    agent/ policy/ tasks/ tools/ events/ resources/
    knowledge/ memory/ storage/ security/ lifecycle/
  engines/
  workers/
  agents/
  skills/
  integrations/
  clients/windows/
  clients/web/
  media/
  shared/
  tests/
docs/
  architecture/
  operations/
~~~

Миграция — по bounded context за раз. Нельзя создавать второй Core, Task Engine или источник истины ради новой структуры.

## 13. Build, release и recovery

Транзакционный pipeline: чистота workspace → version/manifests/dependencies/licenses → unit/contract/integration tests → build host и Workers → packaged smoke → resource/path/permission/migration checks → build manifest + hashes → staging → health check → atomic switch → rollback при ошибке.

Успешный pytest не подтверждает работу Oleg.exe. Созданный EXE не подтверждает интеграции. Для релиза нужны оба типа проверки плюс acceptance на целевой Windows-машине.

## 14. Релизные уровни

**P0 — Executive MVP**
- стабильный Oleg.exe на целевой Windows;
- центральный Agent Runtime и локальная модель;
- диалог, контекст и долговременная память;
- Goal → Plan → Task → Tool → Verify → Report;
- задачи, зависимости, напоминания, persistence/recovery;
- ограниченный allowlisted Computer Use;
- policy, approval, audit и защищённые secrets;
- first-party Knowledge Core, поиск и базовая mind map;
- backup/restore с verify и подтверждением;
- Build-Oleg.ps1, rollback, packaged smoke и Windows acceptance.

**P1 — Productive MVP+**
- локальный голосовой режим;
- browser automation и terminal workflows;
- Skill lifecycle и managed Workers;
- resource/model gateway;
- базовые Figma/Photoshop workflows;
- Android Companion и Web remote;
- локальный multimodal ingestion.

**P2 — Advanced**
- полный Video Agent pipeline;
- расширенный multimodal knowledge;
- controlled self-development;
- внешние интеграции и OpenClaw delegation;
- расширенная observability и device management.

Релиз определяется end-to-end acceptance на собранном продукте, а не количеством закрытых PR.

## 15. Текущий inventory и разрывы

Ниже — наличие исходных кодовых потоков и открытых PR в репозитории на 2026-12-31. Это не означает runtime acceptance.

| Область | Уже присутствует в потоках | Что остаётся проверить/сделать |
|---|---|---|
| Modular Core | Core package, composition root, Engine/Worker contracts, resource/model coordination | Единая release baseline, contract coverage, end-to-end startup |
| Agent / Tasks | AgentRuntime, task engine, DAG, workflows, reminders | Goal lifecycle, recovery, Windows smoke |
| Tool execution | ToolRegistry, typed domains, security gates | Unified broker and audit proof on every path |
| Knowledge | Knowledge Graph, first-party Knowledge Core/retrieval/ingestion PR stack | Интеграция PR, schema migration, UI acceptance, restore verification |
| Computer Use | Desktop automation, UIA-X, browser/terminal modules | Safe end-to-end Windows scenarios |
| Voice | STT/TTS adapters and voice UI | Unified Model Gateway, interruption, packaged offline test |
| Figma / Photoshop | Domain skills and agent modules | Real account/file workflows and output verification |
| Video | Scenario planning and worker/render streams | Prompt-to-QC-passed-MP4 in packaged runtime |
| Android / Web | Companion and gateway streams | Pairing, auth, reconnect, host-offline tests |
| OpenClaw | Gateway bridge, delegation lifecycle/transport PR stack | Runtime integration, Windows handshake, adversarial tests |
| Build / release | Build-Oleg.ps1, manifests, rollback streams | One release branch, reproducible package, install/upgrade smoke |

## 16. Основные риски

| Риск | Решение |
|---|---|
| Много параллельных PR и баз | Одна mainline, dependency graph, integration gates, закрытие дублей |
| Несколько владельцев задач/памяти | Один canonical Task Engine и Knowledge Core |
| UI напрямую вызывает Worker | Только Core Tool Broker |
| Retry неоднозначной внешней записи | Idempotency + outcome reconciliation |
| Сложность раньше MVP | P0/P1/P2 и вертикальные acceptance-сценарии |
| ПК временно недоступен | Durable queue, host state, checkpoints |
| Неограниченный Skill | Manifest, scopes, sandbox, review, revoke |
| Недостаточная Windows-проверка | Windows CI + packaged smoke + target machine acceptance |

## 17. План архитектурной реализации

| Пакет | Содержание | Gate |
|---|---|---|
| M0 | Master architecture, ADR, module map, inventory | Baseline published |
| M1 | Сведение PR, единый release baseline, устранение дублей | Clean integration graph |
| M2 | Runtime/Policy/Tool Broker/Event/Worker contracts | Contract suite green |
| M3 | Task/Workflow/Reminder + durable recovery | End-to-end task acceptance |
| M4 | Knowledge Core, ingestion, retrieval, mind map, backup | Knowledge acceptance |
| M5 | Computer Use + browser + terminal through broker | 3 verified workflows |
| M6 | Model/resource gateway + voice | Offline voice/resource acceptance |
| M7 | Isolated creative/video workers | Worker acceptance |
| M8 | Android/Web gateway | Remote client acceptance |
| M9 | Build/release/update/rollback | Reproducible Windows release |
| M10 | Controlled self-development | Safe maintenance acceptance |

Правила ускорения: группировать изменения по общим контрактам и зависимостям; перед новой реализацией проверять существующие PR; общие файлы менять в одной активной интеграционной линии; объединять только проверенные PR в правильном порядке; для каждого пакета выполнять source validation, tests, Windows CI, packaged smoke и acceptance. Пока ПК недоступен, продолжать код, документацию и CI, но не имитировать физическую приёмку.

## 18. Критерий «спроектировано целиком»

Архитектура считается полной, когда все capabilities имеют bounded context и owner; определены зависимости и запретные направления; описаны versioned contracts; назначены canonical data owners и миграции; определены trust boundaries, threat model, permissions и approval lifecycle; описаны offline/restart/recovery; есть deployment/build/update/rollback; каждый P0/P1/P2 capability имеет acceptance criteria; текущие PR и файлы сопоставлены с target architecture; нет конкурирующих источников истины.

Этот документ фиксирует целостный архитектурный baseline. Следующий шаг — code-to-architecture reconciliation и первая интеграционная волна M1–M4, а не новый разрозненный концепт.

---

# Part II. English version

## Product and architecture

Oleg is a local-first executive AI system. It receives a goal, resolves essential ambiguity, plans, executes through governed tools and specialized workers, enforces policy, verifies outcomes, and reports evidence. It has one trusted central Core; domain agents are managed executors, not independent top-level agents.

## Invariants

- Modular monolith first; isolate processes only for security, resource, lifecycle, or platform reasons.
- Local-first inference; cloud use requires explicit configuration and consent.
- Core owns policy, permissions, canonical state, and audit.
- Versioned typed contracts between modules.
- One canonical owner per data domain.
- No hidden side effects; external writes are scoped, idempotent, and auditable.
- Fail closed on unknown capabilities, invalid contracts, or missing approvals.
- Source presence, tests, packaged build, and runtime acceptance are distinct.
- Optional integrations cannot break core offline workflows.
- User data remains portable.
- Core self-modification requires review, backup, approval, tests, and rollback.

## System layers

Clients (Windows, Android, Web, Voice) connect through a local bridge or authenticated remote Gateway to the Oleg Core. Core includes composition root, central Agent Runtime, goal planner/orchestrator, policy/approval/audit, tasks/workflows/scheduler, Tool Broker, Event Bus, knowledge/memory, resource/model coordination, persistence and recovery. Managed executors include Skills, desktop/browser/terminal, Figma/Photoshop/media/video workers, external adapters and OpenClaw. Storage is split into SQLite metadata/state, file-based artifacts, OS-protected secrets and bounded model caches.

## Knowledge

Oleg Knowledge Core owns normalized documents, facts, entities, relations, provenance, revisions and conflicts. Obsidian and Notion are optional connectors. Ingestion is evidence-backed; proposed relations remain separate from confirmed graph edges. Retrieval combines lexical, local embedding and confirmed graph signals.

## Worker contracts

Every Worker receives a versioned envelope with task/correlation IDs, actor, capability, exact scopes, target, normalized payload, deadline, cancellation, resource budget, idempotency key, approval reference and Core policy proof. It returns typed status, result, side effects, evidence, resource usage and recovery metadata. It cannot broaden scope or replay ambiguous external writes.

## Safety and autonomy

Read actions run within granted scopes. Reversible local writes may run autonomously within a bounded workspace. External side effects require exact preview and approval unless a narrow recurring policy was explicitly authorized. Destructive actions require one-time approval bound to actor, capability, target, payload fingerprint, expiry and nonce. Prohibited actions are blocked.

Controlled self-development follows research, risk/license/resource assessment, sandbox validation, tests, diff/PR, user decision, backup, approved installation, regression tests and rollback verification.

## Platforms and release

Windows is the primary trusted host. Android and Web are authenticated companion clients, not alternate authorities. PC-bound tasks wait while the host is unavailable and reconcile state before resuming.

P0 Executive MVP includes packaged Oleg.exe, local Agent Runtime, memory, goal-to-verified-task lifecycle, task/reminder persistence, safe Computer Use, policy/approval/audit, first-party Knowledge Core, backup/restore, reproducible build and Windows acceptance. P1 adds voice, browser/terminal, Skills/Workers, resource/model gateway, Figma/Photoshop, Android/Web and multimodal ingestion. P2 adds the full Video Agent, richer knowledge, controlled self-development and advanced integrations.

The delivery sequence is M0 architecture baseline, M1 integration cleanup, M2 Core contracts, M3 durable tasks/workflows, M4 Knowledge, M5 Computer Use, M6 model/resource/voice, M7 creative/video workers, M8 Android/Web, M9 build/release, M10 controlled self-development. A release is accepted by end-to-end scenarios on the packaged product, not by PR count.

This document establishes the whole-system target architecture. The next phase is code-to-architecture reconciliation and implementation of the first integration wave.
