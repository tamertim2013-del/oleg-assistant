# Task dependency guardrails / Защита зависимостей задач

## RU

- Зависимости DAG можно добавлять только до начала выполнения: состояния `created`, `scheduled` и `waiting_dependency`.
- Для активных, завершённых, отменённых или завершившихся ошибкой задач изменение графа зависимостей запрещено.
- Нельзя отменить задачу, пока у неё есть незавершённые зависимые задачи: сначала нужно завершить или отменить downstream-задачи, иначе они останутся заблокированными навсегда.\n- Отменённую задачу нельзя назначить новой зависимостью: она не может быть запущена повторно и иначе оставила бы зависимую задачу заблокированной навсегда. Проверка выполняется до создания дочерней задачи, чтобы не оставлять orphan-записи.
- Если к уже запланированной задаче добавлена незавершённая зависимость, задача немедленно переводится в `waiting_dependency`.
- Перед запуском задача повторно проверяет завершение всех зависимостей; UI-статус не заменяет проверку в исполнительном контуре.
- Повторные связи зависимостей обрабатываются идемпотентно; список зависимостей при создании дедуплицируется.
- Старые timezone-naive даты повторного запуска трактуются как локальное время и нормализуются перед сравнением с UTC.
- Добавлены регрессионные тесты на запланированную задачу, запрет позднего изменения зависимостей, дополнительные/повторные связи и legacy retry timestamps.

## EN

- DAG dependencies may be added only before execution, while a task is in `created`, `scheduled`, or `waiting_dependency`.
- Active, completed, cancelled, and failed tasks reject dependency-graph mutations.
- A prerequisite cannot be cancelled while it has unfinished dependents; resolve or cancel downstream tasks first to avoid permanently stranded work.\n- A cancelled task cannot be selected as a new prerequisite because it can never run again and would permanently block its dependent. The check runs before creating the dependent task, preventing orphan task records.
- Adding an incomplete dependency to an already scheduled task immediately moves it to `waiting_dependency`.
- The execution path still rechecks all dependencies before starting; UI state is not treated as an authorization or execution guard.
- Repeated dependency edges are idempotent; dependency lists are deduplicated during creation.
- Legacy timezone-naive retry timestamps are interpreted as local time and normalized before UTC comparison.
- Regression tests cover scheduled tasks, late dependency mutation rejection, additional/duplicate edges, legacy retry timestamps, and safe prerequisite cancellation.

## Validation / Проверки

This change is published for review. Windows CI and packaged/manual acceptance are pending; no passing result is claimed.
