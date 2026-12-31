# Continuous Autonomous Execution Engine

## RU — Непрерывное автономное исполнение

Олег получает долгосрочную цель и выполняет её как непрерывную последовательность небольших проверяемых планов. У сессии нет тайм-лимита и автоматического завершения по длительности: она заканчивается по результату, явной отмене или блокирующему условию.

### Реализованный фундамент

- Состояние сессии хранится в существующей SQLite-записи задачи.
- Планировщик выдаёт следующий независимый пакет работы через внедряемый интерфейс `plan_next(snapshot)`.
- Каждый пакет исполняется существующим AgentOrchestrator/AgentTaskDispatcher и сохраняет собственные контрольные точки.
- Вывод планировщика сохраняется до отправки на исполнение; идентификатор дочернего плана детерминирован от ID сессии и номера пакета.
- После перезапуска незавершённая сессия обнаруживается по сохранённому состоянию.
- Неоднозначный прерванный дочерний план блокирует сессию до явной сверки; повтор внешнего действия вслепую запрещён.
- Ошибки и запросы подтверждения дочерних планов записываются в список блокировок; планировщик может продолжить независимые пакеты.
- Временная недоступность Ollama не завершает сессию: состояние ожидания и время следующей попытки сохраняются в SQLite, задержка увеличивается от 5 секунд до 5 минут; UI показывает причину и срок повтора. Отсутствие нужного инструмента или необходимость решения пользователя переводит сессию в устойчивый `blocked`, без бесконечных повторов.
- Доступны запуск из отдельной формы в разделе «Задачи», пауза, продолжение, отмена и инспекция состояния.

### Границы безопасности

Сессия не обходит ToolRegistry, разрешения, проверки аргументов и подтверждения. Она не расширяет allow-list инструментов. Время не ограничивает длительность, но доступность ПК, питания, сети, локальной модели и дискового пространства остаётся физическим условием. Этот модуль не отключает сон Windows и не меняет системную политику питания.

### Интеграция и оставшаяся работа

Движок подключён к RuntimeServices и ToolRegistry: доступны инструменты запуска, просмотра, паузы, продолжения и отмены сессии. Локальный планировщик использует выбранную модель Ollama; при временной недоступности модели сессия сохраняет состояние ожидания и повторяет запрос с экспоненциальной задержкой; ошибки некорректного плана по-прежнему не превращаются в ложное завершение. В RuntimeServices подключён отдельный HardwareMonitorHost: он выполняет первичный замер до запуска диспетчера, затем обновляет бюджет каждые 5 секунд. При ошибке телеметрии сохраняется последний достоверный бюджет, а повторные попытки используют экспоненциальную задержку до 60 секунд. Каждый замер ресурсов передаётся диспетчеру: лимит новых параллельных планов рассчитывается консервативно по CPU, свободной RAM и VRAM (не более четырёх, ориентир 4 ГБ RAM и VRAM на слот). При снижении бюджета уже выполняющиеся планы не прерываются, но новые не запускаются сверх нового лимита. Для видеокарты с 6 ГБ VRAM остаётся один слот. Неизвестная VRAM-телеметрия не трактуется как нулевой объём памяти. Сервис останавливается до закрытия диспетчера и общих ресурсов. Остаются длительные Windows soak-тесты, проверка после сна/пробуждения и верификация адаптивного поведения на реальном ПК.

## EN — Continuous autonomous execution

Oleg accepts a long-running goal and advances it as a continuous sequence of small, verifiable plans. Sessions have no duration limit and do not terminate because a timer expires; they end when the goal is complete, the user cancels it, or a blocking condition requires intervention.

### Implemented foundation

- Session state is persisted in the existing SQLite task record.
- An injected `plan_next(snapshot)` interface supplies the next independent work package.
- Each package runs through the existing AgentOrchestrator/AgentTaskDispatcher and keeps its own checkpoints.
- Planner output is persisted before dispatch; child-plan IDs are deterministic from the session ID and package sequence.
- Active sessions are discoverable after process restart.
- An ambiguous interrupted child plan blocks the session until explicitly reconciled; blind replay of external actions is prohibited.
- Child-plan failures and approval requests are recorded as blockers; the planner can continue with independent packages.
- Temporary Ollama outages do not terminate a session: the waiting state and next retry deadline are persisted in SQLite, with exponential backoff from 5 seconds to 5 minutes; the UI displays the reason and retry time. A missing required tool or genuine need for user input moves the session into a durable `blocked` state instead of retrying forever.
- A dedicated launch form is available in the Tasks section, alongside pause, resume, cancel, and inspection controls.

### Safety boundaries

The session does not bypass ToolRegistry, permissions, argument validation, or approval gates, and it cannot expand the tool allow-list. Unlimited duration does not remove physical dependencies on PC power, network, local models, or disk capacity. This module does not disable Windows sleep or change system power policy.

### Integration and remaining work

The engine is wired into RuntimeServices and ToolRegistry: start, inspect, pause, resume, and cancel operations are available. The local planner uses the configured Ollama model; on temporary model unavailability, the session persists a waiting state and retries with exponential backoff; invalid plans still cannot be reported as successful completion. RuntimeServices now owns a dedicated HardwareMonitorHost. It primes the resource budget before dispatcher startup, then refreshes telemetry every five seconds. Failed probes preserve the last known budget and retry with exponential backoff up to 60 seconds. Every telemetry sample updates dispatcher admission: the limit for new parallel plans is conservatively derived from CPU slots and free RAM/VRAM (maximum four, with a 4 GiB RAM and VRAM envelope per slot). Lowering the budget never kills active plans; it only limits new dispatches. A 6 GiB GPU remains at one slot. Missing VRAM telemetry is treated as unknown rather than zero. Shutdown stops the monitor before closing the dispatcher and shared resources. Remaining work: long Windows soak tests, sleep/resume validation, and verification of adaptive behavior on the target PC.
