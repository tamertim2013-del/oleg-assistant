# Task dependency and recovery guardrails / Защита зависимостей и восстановления задач

## RU

- Зависимости DAG можно добавлять только до начала выполнения: состояния `created`, `scheduled` и `waiting_dependency`.
- Для активных, завершённых, отменённых или завершившихся ошибкой задач изменение графа зависимостей запрещено.
- Нельзя отменить задачу, пока у неё есть незавершённые зависимые задачи: сначала нужно завершить или отменить downstream-задачи, иначе они останутся заблокированными.
- Отменённую задачу нельзя назначить новой зависимостью. Проверка выполняется до создания дочерней задачи, чтобы не оставлять orphan-записи.
- Если к уже запланированной задаче добавлена незавершённая зависимость, задача немедленно переводится в `waiting_dependency`.
- Перед запуском задача повторно проверяет завершение всех зависимостей; UI-статус не заменяет проверку в исполнительном контуре.
- Повторные связи зависимостей обрабатываются идемпотентно; список зависимостей при создании дедуплицируется.
- Старые timezone-naive даты повторного запуска трактуются как локальное время и нормализуются перед сравнением с UTC.
- После аварийного завершения задача `running` переводится в `scheduled`, но получает флаг `recovery_required`. Повторный запуск блокируется до явного подтверждения.
- Перед подтверждением оператор должен сверить checkpoints и возможные внешние эффекты (например, отправленное письмо или опубликованный материал). Подтверждение не выполняет действие — оно только снимает защитную блокировку; время и тип подтверждения сохраняются в payload задачи.
- Checkpoints, payload, retry metadata и связи DAG сохраняются при восстановлении. Зависимые задачи остаются в `waiting_dependency`, пока prerequisite не будет завершена.
- Планировщик напоминаний не запускается в конструкторе: хост подключает обработчики уведомлений, затем вызывает `start()`; `stop()` безопасен и идемпотентен.
- События `agent_task.recovered` также откладываются до `start()`, чтобы не потерять уведомления до подключения подписчиков; при ошибке обработчика `start()` можно безопасно повторить.

## EN

- DAG dependencies may be added only before execution, while a task is in `created`, `scheduled`, or `waiting_dependency`.
- Active, completed, cancelled, and failed tasks reject dependency-graph mutations.
- A prerequisite cannot be cancelled while it has unfinished dependents; resolve or cancel downstream tasks first to avoid stranded work.
- A cancelled task cannot be selected as a new prerequisite. The check runs before creating the dependent task, preventing orphan task records.
- Adding an incomplete dependency to an already scheduled task immediately moves it to `waiting_dependency`.
- The execution path rechecks all dependencies before starting; UI state is not treated as an execution guard.
- Repeated dependency edges are idempotent; dependency lists are deduplicated during creation.
- Legacy timezone-naive retry timestamps are interpreted as local time and normalized before UTC comparison.
- After an unexpected shutdown, a `running` task is moved to `scheduled` with a `recovery_required` marker. Starting it is blocked until an explicit acknowledgement.
- Before acknowledging, the operator must inspect checkpoints and reconcile possible external side effects (for example, an email that may already have been sent). Acknowledgement does not execute the action; it only removes the safety gate. Its timestamp and confirmation type are retained in the task payload.
- Checkpoints, payload, retry metadata, and DAG edges are preserved during recovery. Dependents remain in `waiting_dependency` until the prerequisite is completed.
- The reminder scheduler does not start in the constructor: the host connects notification handlers first, then calls `start()`; `stop()` is safe and idempotent.
- `agent_task.recovered` events are also deferred until `start()` so notifications are not lost before subscribers connect; if a handler fails, `start()` can be retried safely.

## Validation / Проверки

- RU: Регрессионное покрытие восстановления проверяет, что все нетекущие состояния (`created`, `scheduled`, `waiting_dependency`, `waiting_resource`, `waiting_approval`, `failed`, `completed`, `cancelled`) не переписываются; повторный recovery не меняет уже восстановленную задачу; retry timestamp и DAG-связи сохраняются. Тесты добавлены, но ещё не запускались на этой ветке.
- EN: Recovery regression coverage asserts that every non-running state (`created`, `scheduled`, `waiting_dependency`, `waiting_resource`, `waiting_approval`, `failed`, `completed`, `cancelled`) remains unchanged; repeated recovery does not rewrite an already recovered task; retry timestamps and DAG edges are preserved. Tests are added but have not yet been executed on this branch.

Windows CI and packaged/manual acceptance are pending; no passing result is claimed.

### Recovery notification idempotency / Идемпотентность уведомлений восстановления

Recovery notifications have a persisted pending flag and event ID. The ID stays stable across retries within one recovery cycle, while a later crash of the same task receives a new ID. If the process exits before notification delivery, the next startup reloads the pending recovery and retries it. A successful publish clears the pending flag; a failed subscriber leaves it pending. Earlier successful events in a partially failed batch are not re-delivered in the same process.

У уведомлений восстановления есть сохраняемые в БД флаг ожидания и ID события. ID остаётся стабильным при повторах в рамках одного цикла, но новый сбой той же задачи получает новый ID. Если приложение закрылось до доставки уведомления, следующий запуск снова поднимет ожидающее событие. После успешной публикации флаг ожидания снимается; при ошибке обработчика событие остаётся ожидающим. Уже успешно доставленные события не отправляются повторно при повторе частично завершившегося пакета в том же процессе.


## Implementation follow-up / Доработка реализации

**RU:** Повторный аудит сопоставил документированные ограничения с фактическим TaskEngine и выявил отсутствующие runtime-проверки. Теперь `add_task_dependency` разрешён только для `created`, `scheduled`, `waiting_dependency`; отменённые prerequisite отклоняются; `create_agent_task` валидирует зависимости до создания записи и удаляет повторы; `cancel_agent_task` блокирует отмену prerequisite при незавершённых прямых зависимых задачах. Регрессионные тесты уже описывают эти сценарии. Выполнение тестов на текущей ветке не подтверждено.

**EN:** A follow-up audit compared the documented constraints with the actual TaskEngine and found missing runtime checks. `add_task_dependency` is now limited to `created`, `scheduled`, and `waiting_dependency`; cancelled prerequisites are rejected; `create_agent_task` validates dependencies before creating a row and deduplicates repeated IDs; `cancel_agent_task` blocks prerequisite cancellation while unfinished direct dependents exist. Existing regression tests cover these scenarios. Test execution on this branch is not confirmed.