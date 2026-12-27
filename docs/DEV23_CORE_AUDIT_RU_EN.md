# DEV23 Core Audit / Аудит ядра DEV23

**Status / Статус:** static source review / статический аудит исходников  
**Baseline / База:** `dev/4.2.0-dev23-dispatcher-ui`  
**Purpose / Цель:** identify concrete hardening work before importing unpublished dev24 / зафиксировать конкретные задачи до импорта неопубликованного dev24.

> This review is based on the published dev23 files only. It does not certify the local unpublished dev24 implementation and is not a release approval.  
> Аудит основан только на опубликованных файлах dev23. Он не подтверждает корректность локальной неопубликованной реализации dev24 и не является разрешением на релиз.

## Executive summary / Краткий вывод

The baseline has useful safety foundations: plans are validated against the registered tool catalog, dangerous tool calls are gated by one-time approval, execution checkpoints are persisted, and an ambiguous in-flight step is not automatically repeated after recovery.

Базовая версия содержит важные механизмы безопасности: планы проверяются по каталогу зарегистрированных инструментов, опасные вызовы требуют одноразового подтверждения, контрольные точки сохраняются, а неоднозначный шаг после сбоя не повторяется автоматически.

The main hardening work is not adding more agents. It is making runtime lifecycle, concurrency semantics, recovery states, and UI status transitions explicit and testable.

Главная задача — не добавление новых агентов, а формализация жизненного цикла движков, семантики параллельности, восстановления и переходов статусов UI.

## Findings / Находки

### F-01 — Dispatcher executor is one-shot / Пул диспетчера нельзя перезапустить

**Evidence / Основание:** `app/core/agent_dispatcher.py`, `stop()` calls `ThreadPoolExecutor.shutdown(wait=False, cancel_futures=True)`; `start()` only recreates the polling thread and does not create a new executor.

**Impact / Последствие:** calling `start()` after `stop()` can start polling against a permanently shut-down executor. The next queued submission can fail with `RuntimeError: cannot schedule new futures after shutdown`.

**Severity / Важность:** medium; current MainWindow uses stop on application close, so the defect is primarily a lifecycle/API hazard rather than a demonstrated normal-close failure.

**Required change / Требуемое изменение:** define an explicit lifecycle state machine (NEW → RUNNING → STOPPING → STOPPED). Either make STOPPED terminal and reject restart clearly, or recreate the executor under the dispatcher lock before restarting. Prefer a deterministic restartable lifecycle for future engine management.

**Tests / Тесты:** start → enqueue → stop → start → enqueue; repeated stop; stop before start; start after failed worker; assert no submission to a shut-down executor.

### F-02 — Shutdown timeout can outlive dependent resource shutdown / Поток может пережить закрытие зависимостей

**Evidence / Основание:** `AgentTaskDispatcher.stop(timeout=2)` waits for active futures only up to the timeout, then calls `executor.shutdown(wait=False)`. `MainWindow.closeEvent` immediately calls `tool_registry.shutdown()` after dispatcher stop.

**Impact / Последствие:** a slow or blocked tool may still be running when the registry and its adapters are shut down. This creates a race between an active action and resource teardown.

**Severity / Важность:** high for reliable shutdown; actual occurrence depends on tool duration.

**Required change / Требуемое изменение:** shutdown must return a structured outcome (stopped, paused_at_boundary, still_running, timed_out). The application must not tear down dependent resources while an executor task can still use them. If timeout expires, keep the application open or continue asynchronous shutdown; do not pretend shutdown completed.

**Tests / Тесты:** blocking tool exceeding shutdown timeout; verify registry shutdown is deferred until worker completion; verify UI reports pending shutdown.

### F-03 — Concurrency configuration exceeds effective orchestrator concurrency / Настройка параллельности не соответствует фактической

**Evidence / Основание:** dispatcher accepts `max_concurrent` up to 4, while `AgentOrchestrator.execute_plan` wraps every plan in one process-wide `RLock`.

**Impact / Последствие:** multiple futures can be marked running and occupy worker slots, but actual plan execution is serialized by the global lock. UI and telemetry can imply concurrency that is not happening.

**Severity / Важность:** medium; current production default is 1.

**Required change / Требуемое изменение:** for the current safety model, enforce and document a single active plan (max_concurrent=1) end-to-end. If parallel execution is later required, replace the global lock with per-task locks and add resource-level concurrency policies; do not simply raise the worker count.

**Tests / Тесты:** assert the configured concurrency contract; if single-worker, reject values above 1; if per-task concurrency is implemented, verify two independent safe plans can progress without allowing duplicate execution of one task.

### F-04 — Durable payload merge needs explicit concurrency guarantees / Слияние payload требует явной гарантии атомарности

**Evidence / Основание:** `Database.merge_agent_task_payload` performs SELECT → JSON merge → UPDATE inside the connection context. The method documents atomic merge, but the code does not explicitly acquire a write lock before reading.

**Impact / Последствие:** concurrent writers updating different payload keys may race depending on SQLite transaction mode and connection configuration. This needs a targeted test; do not assume the comment alone guarantees no lost updates.

**Severity / Важность:** medium; currently limited worker concurrency reduces exposure but UI/runtime writes may overlap.

**Required change / Требуемое изменение:** use an explicit transaction strategy that serializes read-modify-write (for example BEGIN IMMEDIATE where compatible with the connection wrapper), or normalize dispatcher metadata into dedicated columns/table. Preserve unrelated payload keys.

**Tests / Тесты:** concurrent updates to disjoint keys; verify both survive; stress repeated writes and validate JSON integrity.

### F-05 — Interrupted-step safety is a strength to preserve / Безопасность прерванного шага — сильная сторона

**Evidence / Основание:** `AgentOrchestrator._execute_plan_locked` persists a running checkpoint before invoking a tool and converts a leftover running checkpoint to interrupted instead of retrying automatically. `resolve_interrupted_step` requires explicit user resolution.

**Impact / Последствие:** this materially reduces duplicate side effects after process interruption.

**Required change / Требуемое изменение:** preserve this invariant in every future engine adapter. Engine actions must expose idempotency/reconciliation metadata where possible; unknown outcomes must remain blocked pending user review.

**Tests / Тесты:** crash before side effect, crash after side effect but before completion checkpoint, explicit retry, explicit mark-completed, and ensure no implicit retry.

### F-06 — Approval is rechecked at execution boundary / Подтверждение проверяется на границе выполнения

**Evidence / Основание:** ToolRegistry is the execution boundary; SecurityManager denies unregistered tools and dangerous tools require a matching, expiring, one-time approval.

**Impact / Последствие:** a plan cannot rely only on the approval state that existed when it was drafted.

**Required change / Требуемое изменение:** preserve execution-time authorization when introducing manifest-based engines. A manifest permission declaration must never grant user approval or bypass the existing security manager.

**Tests / Тесты:** unknown engine capability denied; dangerous action with no approval not invoked; approval is one-time, tool-specific, argument-specific, and expires.

## Implementation order / Порядок реализации

1. Import and review the actual local dev24 source without overwriting it.
2. Add lifecycle and shutdown result model to the dispatcher/engine manager.
3. Enforce the single-active-plan contract until per-task locking is deliberately implemented.
4. Make payload updates transactionally safe and test concurrent writers.
5. Introduce the engine manifest loader/validator behind a feature boundary; invalid or missing optional engines must degrade safely.
6. Extend the acceptance matrix and run the complete Windows test/build/smoke suite.

1. Импортировать и проверить фактический локальный dev24 без перезаписи.
2. Добавить модель жизненного цикла и результата остановки диспетчера/менеджера движков.
3. Зафиксировать правило одного активного плана до осознанной реализации блокировок по задачам.
4. Обеспечить транзакционную безопасность обновления payload и проверить параллельных писателей.
5. Подключить загрузчик/валидатор манифестов движков за feature boundary; отсутствие необязательного движка должно приводить к безопасному degraded mode.
6. Дополнить матрицу приёмки и выполнить полный Windows suite: тесты, сборку и smoke tests.

## Not verified / Не проверено

- The unpublished dev24 files and their integration with dev23.
- Windows runtime packaging for Node 26, FFmpeg, DeskDive, Canvas cache, and the voice environment.
- End-to-end GUI automation with physical-user interruption.
- Full packaged EXE behavior and portability to another Windows machine.
- Actual concurrency stress behavior of SQLite payload updates.

- Не проверены неопубликованные файлы dev24 и их интеграция с dev23.
- Не проверена упаковка Node 26, FFmpeg, DeskDive, Canvas cache и voice environment.
- Не проверена GUI-автоматизация с физическим вмешательством пользователя.
- Не проверено поведение полной EXE-сборки и переносимость на другой ПК.
- Не проверено поведение SQLite payload при стрессовой параллельной записи.

## Review boundary / Граница аудита

This is a static review of published source, not a claim that the findings have been reproduced in a running Windows build. F-01 and F-02 are direct lifecycle hazards from the implementation; F-04 is a concurrency risk requiring a reproducer before it is treated as a confirmed data-loss defect.

Это статический аудит опубликованного исходного кода, а не утверждение, что дефекты воспроизведены в работающей Windows-сборке. F-01 и F-02 непосредственно следуют из реализации жизненного цикла; F-04 — риск конкурентной записи, для которого нужен воспроизводящий тест, прежде чем считать потерю данных подтверждённым дефектом.
