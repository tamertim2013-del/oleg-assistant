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
- Доступны пауза, продолжение, отмена и инспекция состояния.

### Границы безопасности

Сессия не обходит ToolRegistry, разрешения, проверки аргументов и подтверждения. Она не расширяет allow-list инструментов. Время не ограничивает длительность, но доступность ПК, питания, сети, локальной модели и дискового пространства остаётся физическим условием. Этот модуль не отключает сон Windows и не меняет системную политику питания.

### Следующий этап

Подключить движок к RuntimeServices и интерфейсу Олега, добавить локальный session-planner, resource-aware backoff, метрики и Windows soak-тесты. Движок подключён к RuntimeServices и ToolRegistry: доступны инструменты запуска, просмотра, паузы, продолжения и отмены сессии. Локальный планировщик использует выбранную модель Ollama; если модель не может безопасно определить следующий пакет, сессия блокируется, а не объявляет ложное завершение. UI-панель, resource-aware backoff и длительные Windows soak-тесты остаются следующим этапом.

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
- Pause, resume, cancel, and inspection controls are available.

### Safety boundaries

The session does not bypass ToolRegistry, permissions, argument validation, or approval gates, and it cannot expand the tool allow-list. Unlimited duration does not remove physical dependencies on PC power, network, local models, or disk capacity. This module does not disable Windows sleep or change system power policy.

### Next stage

Wire the engine into RuntimeServices and Oleg's UI, add the local session planner, resource-aware backoff, telemetry, and Windows soak tests. The engine is wired into RuntimeServices and ToolRegistry: start, inspect, pause, resume, and cancel operations are available. The local planner uses the configured Ollama model; if it cannot safely determine the next package, the session becomes blocked rather than reporting false completion. A dedicated UI panel, resource-aware backoff, and long Windows soak tests remain future work.
