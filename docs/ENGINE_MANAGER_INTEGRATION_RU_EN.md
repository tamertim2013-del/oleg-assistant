# EngineManager integration map / Карта интеграции EngineManager

**Status / Статус:** implementation map only; based on published dev23 + isolated dev25 preparation. It is not a merged implementation and does not verify unpublished dev24.  
**Purpose / Назначение:** define safe integration points before importing the actual dev24 source.

## 1. Verified composition-root facts / Подтверждённые факты composition root

Static inspection of the current dev25 snapshot shows:

- `MainWindow.__init__` already creates `self.engine_manager = EngineManager(self.bus)`.
- The same window creates `ToolRegistry`, obtains `AgentOrchestrator` from it and starts exactly one `agent_orchestrator.dispatcher`.
- `AgentOrchestrator` constructs `AgentTaskDispatcher(max_concurrent=1)`; its execution lock also serializes plan execution.
- No trusted engine adapters are registered in the inspected composition-root excerpt. Therefore the manager currently has no DeskDive/Video Agent lifecycle to supervise.
- `closeEvent` currently calls `engine_manager.stop_all()`, then `dispatcher.stop()`, then `tool_registry.shutdown()`, and accepts the close without checking whether engine stop timed out.

Подтверждённая статическим просмотром текущего снимка dev25 картина:

- `MainWindow.__init__` уже создаёт `self.engine_manager = EngineManager(self.bus)`.
- То же окно создаёт `ToolRegistry`, получает из него `AgentOrchestrator` и запускает ровно один `agent_orchestrator.dispatcher`.
- `AgentOrchestrator` создаёт `AgentTaskDispatcher(max_concurrent=1)`; блокировка исполнения также сериализует выполнение планов.
- В просмотренном composition root доверенные адаптеры движков не регистрируются. Поэтому сейчас менеджер фактически не контролирует жизненный цикл DeskDive/Video Agent.
- `closeEvent` сейчас вызывает `engine_manager.stop_all()`, затем `dispatcher.stop()`, затем `tool_registry.shutdown()` и принимает закрытие, не проверяя тайм-аут остановки движка.

These observations apply only to the published dev23-derived dev25 snapshot. Re-check after importing dev24.  
Эти наблюдения относятся только к опубликованному снимку dev25 на базе dev23. После импорта dev24 их необходимо перепроверить.

## 2. Target ownership / Целевое распределение ответственности

| Component | Owns | Must not own |
|---|---|---|
| MainWindow / composition root | Construct dependencies, register trusted adapters, coordinate lifecycle and UI | Tool execution policy or a second queue |
| EngineManager | Engine start/stop/health lifecycle and engine events | User task scheduling, permissions, capability invocation |
| AgentTaskDispatcher | The single persistent queue for user plans | Engine process lifecycle |
| AgentOrchestrator | Plan validation, checkpoints, ordered tool execution | A second scheduler or bypass of tool authorization |
| ToolRegistry + SecurityManager | Tool allow-list, argument validation, authorization, approvals, audit | Engine lifecycle polling |
| Engine adapters | Narrow integration with DeskDive, renderer, voice runtime | Arbitrary shell execution or permission escalation |
| UI health view | Display bounded status/events and allow safe lifecycle requests | Direct adapter calls |

| Компонент | Отвечает за | Не должен отвечать за |
|---|---|---|
| MainWindow / composition root | Создание зависимостей, регистрацию доверенных адаптеров, координацию жизненного цикла и UI | Политику исполнения инструментов или вторую очередь |
| EngineManager | Запуск/остановку/health движков и события жизненного цикла | Планирование пользовательских задач, права и вызов capabilities |
| AgentTaskDispatcher | Единую постоянную очередь пользовательских планов | Жизненный цикл процессов движков |
| AgentOrchestrator | Проверку планов, checkpoints, последовательное выполнение инструментов | Второй планировщик или обход авторизации |
| ToolRegistry + SecurityManager | Allow-list инструментов, проверку аргументов, авторизацию, подтверждения и аудит | Опрос жизненного цикла движков |
| Адаптеры движков | Узкую интеграцию с DeskDive, renderer и voice runtime | Произвольный shell или повышение прав |
| UI здоровья | Отображение ограниченного статуса/событий и безопасные запросы жизненного цикла | Прямые вызовы адаптеров |

## 3. Startup sequence / Последовательность запуска

1. Construct EventBus, database, SecurityManager and ToolRegistry as today.
2. Construct EngineManager with the same EventBus.
3. Explicitly construct and register only trusted adapters. Registration must not load code from an untrusted manifest or grant capabilities.
4. Start optional engines from a worker thread, never synchronously on the Qt GUI thread. The manager now exposes `start_async(name)`, which runs adapter startup on a daemon worker and returns its thread for observation/joining. The Qt integration must still marshal completion/status updates through queued signals; `start()` remains synchronous for tests and non-UI callers.
5. Start the existing AgentTaskDispatcher once. Do not add an engine queue or per-engine task scheduler.
6. Start a low-frequency UI health refresh; health output must remain bounded and must not mutate lifecycle state from stale observations.

1. Создать EventBus, базу, SecurityManager и ToolRegistry, как сейчас.
2. Создать EngineManager с тем же EventBus.
3. Явно создать и зарегистрировать только доверенные адаптеры. Регистрация не должна загружать код из недоверенного manifest или выдавать capabilities.
4. Запускать optional-движки в worker thread, никогда синхронно в Qt GUI thread. Менеджер теперь предоставляет `start_async(name)`: запуск адаптера выполняется в daemon worker, а вызывающий код получает поток для наблюдения/join. Qt-интеграция всё равно должна переносить завершение и обновление статуса через queued signals; синхронный `start()` остаётся для тестов и не-UI вызовов.
5. Один раз запустить существующий AgentTaskDispatcher. Не добавлять очередь движков или отдельный планировщик на каждый движок.
6. Запустить неторопливое обновление статуса UI; health output должен быть ограничен и не должен менять lifecycle state на основании устаревших наблюдений.

## 4. Shutdown sequence / Последовательность остановки

Required order:

1. Enter a closing state; reject new plans and new engine-dependent operations.
2. Stop the AgentTaskDispatcher from accepting/polling new work and request safe-boundary pause/cancellation according to its contract.
3. Wait for active plan workers to reach a safe checkpoint. If they do not, keep the application alive and report that shutdown is pending; do not destroy ToolRegistry, database or adapters underneath them.
4. Request EngineManager to stop engines in reverse dependency order.
5. If any engine remains `stopping` after its timeout, do not call dependent-resource shutdown and do not accept the close. Show which engine is still stopping and allow retry.
6. Only after workers and engines have stopped, call `ToolRegistry.shutdown()`, then close remaining shared resources and accept the window close.

Обязательный порядок:

1. Перейти в состояние закрытия; запретить новые планы и новые операции, зависящие от движков.
2. Остановить приём/опрос новых задач AgentTaskDispatcher и запросить безопасную паузу/отмену на границе шага согласно его контракту.
3. Дождаться безопасной контрольной точки активных workers. Если они не завершились, оставить приложение открытым и сообщить, что закрытие ожидает завершения; не уничтожать ToolRegistry, базу или адаптеры под работающими потоками.
4. Запросить остановку движков через EngineManager в обратном порядке зависимостей.
5. Если после тайм-аута движок остаётся в `stopping`, не закрывать зависимые ресурсы и не принимать событие закрытия. Показать, какой движок ещё останавливается, и разрешить повторить закрытие.
6. Только после остановки workers и движков вызвать `ToolRegistry.shutdown()`, затем закрыть остальные общие ресурсы и принять закрытие окна.

A timeout is not proof of termination. A daemon stop thread that remains alive must be visible as pending; never silently tear down resources it may still use.  
Тайм-аут не доказывает завершение. Если daemon stop thread продолжает работать, это состояние должно отображаться как pending; нельзя молча закрывать ресурсы, которыми он ещё может пользоваться.

## 5. Required hardening before wiring / Что исправить до подключения

- **EngineManager event ordering:** current stop worker is started before `engine.stopping` is published. A fast adapter can publish `engine.stopped` first. Publish/serialize the transition before the worker can finish, with concurrency tests.
- **EngineManager startup:** adapter `start()` and its immediate `health()` remain unbounded; `start_async()` prevents GUI blocking but does not yet provide a hard startup timeout or forced cancellation. Add adapter-specific timeout/process-exit handling.
- **Dispatcher restart:** current `AgentTaskDispatcher.stop()` shuts down its ThreadPoolExecutor, while `start()` only restarts the polling thread. A stop→start cycle can leave a live poller with a shut-down executor. Recreate executor safely or make the dispatcher explicitly one-shot; test stop/start and repeated shutdown.
- **Shutdown dependency ordering:** MainWindow currently stops engines before the dispatcher and does not inspect stop results. Reverse this and gate ToolRegistry shutdown on confirmed worker/engine termination.
- **Concurrency contract:** keep max_concurrent=1 until the orchestrator's global execution lock and database semantics are deliberately redesigned and tested. Do not advertise parallel execution meanwhile.
- **Event/UI thread boundary:** EventBus subscribers and Qt widgets must not be updated directly from adapter worker threads; marshal UI updates through Qt signals/queued connections.
- **Adapter lifecycle:** each process adapter must verify process exit, bound stdout/stderr and diagnostics, support cancellation, and report degraded/failed states without leaking secrets.

- **Порядок событий EngineManager:** сейчас stop worker запускается до публикации `engine.stopping`. Быстрый адаптер может опубликовать `engine.stopped` раньше. Публиковать/сериализовать переход до возможности завершения worker и покрыть это конкурентными тестами.
- **Запуск EngineManager:** `start()` адаптера и немедленный `health()` остаются без жёсткого ограничения времени; `start_async()` не блокирует GUI, но пока не обеспечивает принудительный тайм-аут или отмену запуска. Добавить тайм-ауты адаптеров и контроль завершения процесса.
- **Перезапуск диспетчера:** текущий `AgentTaskDispatcher.stop()` завершает ThreadPoolExecutor, а `start()` запускает только polling thread. Цикл stop→start может оставить работающий poller с уже завершённым executor. Нужно безопасно пересоздавать executor либо явно сделать диспетчер одноразовым; добавить тесты stop/start и повторной остановки.
- **Порядок зависимостей при закрытии:** MainWindow сейчас останавливает движки до диспетчера и не проверяет результаты остановки. Порядок нужно изменить, а закрытие ToolRegistry разрешать только после подтверждённой остановки workers/движков.
- **Контракт параллельности:** оставить max_concurrent=1, пока глобальная блокировка orchestrator и семантика базы намеренно не переработаны и не протестированы. До этого не заявлять параллельное исполнение.
- **Граница EventBus/UI:** подписчики EventBus и Qt widgets не должны обновляться напрямую из worker threads адаптеров; переносить UI-обновления через Qt signals/queued connections.
- **Жизненный цикл адаптеров:** каждый process adapter обязан проверять завершение процесса, ограничивать stdout/stderr и диагностику, поддерживать отмену и сообщать degraded/failed без утечки секретов.

## 6. Integration acceptance tests / Приёмочные тесты интеграции

- [ ] Existing single dispatcher remains the only plan scheduler; no duplicate queue is created.
- [ ] Engine start does not block the GUI; startup timeout and cancellation are deterministic.
- [ ] Engine stop event order is always starting → stopping → stopped/failed.
- [ ] Dispatcher stop→start either works with a fresh executor or is explicitly rejected as one-shot.
- [ ] Closing while a plan is active does not close ToolRegistry or database underneath the worker.
- [ ] Closing while an engine stop is pending keeps the window alive and exposes the pending engine.
- [ ] ToolRegistry shutdown occurs only after dispatcher workers and engine adapters have stopped.
- [ ] Engine failure degrades only the optional feature; core chat/tasks remain usable.
- [ ] UI status updates are marshalled onto the Qt thread.
- [ ] DeskDive physical-input interruption, process exit and Video Agent sandbox/output tests pass after actual dev24 import.

- [ ] Сохраняется единственный диспетчер планов; вторая очередь не создаётся.
- [ ] Запуск движка не блокирует GUI; тайм-аут и отмена запуска детерминированы.
- [ ] Порядок событий всегда: starting → stopping → stopped/failed.
- [ ] Цикл stop→start диспетчера работает с новым executor либо явно запрещён для одноразового объекта.
- [ ] При закрытии во время активного плана ToolRegistry и база не закрываются под worker.
- [ ] При ожидающей остановке движка окно остаётся открытым и показывает pending engine.
- [ ] ToolRegistry закрывается только после остановки workers диспетчера и адаптеров.
- [ ] Сбой движка ухудшает только optional-функцию; основной чат/задачи остаются доступны.
- [ ] Обновления UI выполняются в Qt thread.
- [ ] После импорта фактического dev24 проходят тесты прерывания DeskDive физическим вводом, завершения процесса, sandbox и результата Video Agent.

## 7. Non-goals / Не входит в задачу

No second task dispatcher, no capability execution from manifests, no automatic permission grants, no untrusted dynamic plugin loading, no silent retries of ambiguous side effects, and no claim of packaged/portable support before clean-machine Windows validation.

Не создавать второй диспетчер задач, не исполнять capabilities из manifest, не выдавать права автоматически, не загружать динамически недоверенные плагины, не повторять молча неоднозначные побочные эффекты и не заявлять переносимость сборки до проверки Windows на чистой машине.
