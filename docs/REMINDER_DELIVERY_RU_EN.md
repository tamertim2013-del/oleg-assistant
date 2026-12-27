# Reliable reminder delivery / Надёжная доставка напоминаний

## RU

Напоминания используют SQLite outbox, чтобы не терять уведомление при закрытии приложения после наступления срока.

### Поток обработки
1. Планировщик проверяет сроки в UTC.
2. В одной транзакции SQLite напоминание переводится в `completed`, а событие записывается в `reminder_deliveries`.
3. После транзакции событие публикуется в EventBus и сигнал Qt.
4. После успешной обработки EventBus и сигнала Qt запись помечается доставленной.
5. При следующем запуске необработанные записи outbox отправляются повторно.

### Семантика доставки
Гарантия — **at-least-once (как минимум один раз)**. Если приложение аварийно завершится после побочного эффекта обработчика, но до отметки `delivered_at`, обработчик может получить событие повторно. Обработчики, выполняющие внешние побочные эффекты, должны использовать `event_id` как ключ идемпотентности. Не заявляется exactly-once delivery.

Некорректные legacy-даты остаются видимыми, но не запускают уведомления. Новые даты нормализуются в UTC.

## EN

Reminders use a SQLite outbox so a due notification is not lost if the app exits after the due time.

### Processing flow
1. The scheduler checks due instants in UTC.
2. One SQLite transaction marks the reminder `completed` and inserts a row into `reminder_deliveries`.
3. After commit, the event is published to EventBus and the Qt signal.
4. After successful EventBus and Qt signal handling, the outbox row is marked delivered.
5. On the next app start, undelivered outbox rows are retried.

### Delivery semantics
The guarantee is **at-least-once**. If the app crashes after a handler's side effect but before `delivered_at` is persisted, that handler may receive the event again. Handlers with external side effects should use `event_id` as an idempotency key. Exactly-once delivery is not claimed.

Malformed legacy dates remain visible but never fire notifications. New timestamps are normalized to UTC.

## Validation / Проверки

Regression tests cover restart recovery, stable event IDs, subscriber failure and retry. Windows CI and manual UI acceptance remain pending.


## Startup ordering / Порядок запуска

**RU:** Планировщик не запускает таймер в конструкторе. Главное окно сначала подключает обработчик уведомлений и настраивает системный трей, затем вызывает `TaskEngine.start()`. При старте сразу выполняется проверка просроченных напоминаний, чтобы не ждать первый 15-секундный интервал. Это предотвращает потерю уведомления во время долгой инициализации UI.

**EN:** The scheduler does not start its timer in the constructor. The main window first connects the notification handler and configures the system tray, then calls `TaskEngine.start()`. A due check runs immediately so overdue reminders do not wait for the first 15-second interval. This prevents a notification from being consumed while the UI is still initializing.


**Shutdown / Завершение работы:** MainWindow stops reminder polling in `closeEvent` before shutting down voice and worker components. This prevents a timer callback from opening a notification while the window is closing.


## Startup ordering / Порядок запуска

- RU: События о восстановленных после аварии задачах отправляются не в конструкторе, а при `TaskEngine.start()`, после того как хост подключил подписчиков. Если обработчик падает, запуск остаётся повторяемым, а EventBus может доставить событие повторно.
- EN: Events for tasks recovered after a crash are emitted by `TaskEngine.start()`, not by the constructor, after the host has connected subscribers. If a handler fails, startup remains retryable and EventBus can redeliver the event.


## Recovery acknowledgement UI / Интерфейс подтверждения восстановления

- RU: В разделе «Задачи агента» аварийно восстановленные задачи помечаются предупреждением с перечнем контрольных точек. Повторный запуск заблокирован, пока пользователь не подтвердит сверку внешних эффектов через отдельную кнопку и диалог подтверждения; в диалоге показываются данные контрольных точек.
- EN: In Agent Tasks, crash-recovered tasks display a warning and their checkpoint list. Restart remains disabled until the user confirms external-side-effect reconciliation through a dedicated button and confirmation dialog; checkpoint data is shown in the dialog.

### Recovery notification idempotency / Идемпотентность уведомлений восстановления

Recovery notifications have a persisted pending flag and event ID. The ID stays stable across retries within one recovery cycle, while a later crash of the same task receives a new ID. If the process exits before notification delivery, the next startup reloads the pending recovery and retries it. A successful publish clears the pending flag; a failed subscriber leaves it pending. Earlier successful events in a partially failed batch are not re-delivered in the same process.

У уведомлений восстановления есть сохраняемые в БД флаг ожидания и ID события. ID остаётся стабильным при повторах в рамках одного цикла, но новый сбой той же задачи получает новый ID. Если приложение закрылось до доставки уведомления, следующий запуск снова поднимет ожидающее событие. После успешной публикации флаг ожидания снимается; при ошибке обработчика событие остаётся ожидающим. Уже успешно доставленные события не отправляются повторно при повторе частично завершившегося пакета в том же процессе.

### Crash-recovered agent tasks / Аварийно восстановленные задачи агента

**RU:** При старте незавершённые задачи переводятся в `scheduled`, но в `payload_json` сохраняется флаг `recovery_required`. Движок запрещает повторный запуск такой задачи. В интерфейсе «Задачи агента» оператор видит предупреждение и контрольные точки, сверяет возможные внешние эффекты (например, отправку письма или публикацию), затем явно подтверждает безопасное возобновление. Подтверждение атомарно снимает блокировку и записывает время и тип подтверждения. Без него задача остаётся заблокированной даже после перезапуска приложения.

**EN:** On startup, interrupted tasks return to `scheduled`, while `recovery_required` is persisted in `payload_json`. The engine blocks execution until the operator reviews checkpoints and possible external effects (such as sending an email or publishing), then explicitly acknowledges safe resumption in Agent Tasks. Acknowledgement atomically clears the gate and records its timestamp and type. The task remains blocked across app restarts until acknowledged.

Regression coverage verifies persistence, blocked execution, checkpoint preservation, successful acknowledgement, and rejection of acknowledgement for ordinary tasks. Windows CI and manual UI acceptance remain pending.
