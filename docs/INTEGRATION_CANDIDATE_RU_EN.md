# DEV29 integration candidate / Интеграционный кандидат DEV29

## RU

Эта ветка собирает три независимых Draft-потока в один кандидат для проверки, не изменяя и не сливая исходные PR #16, #17 и #18.

### Включено
- PR #16: Knowledge Graph, графовые таблицы и CRUD, проекция источников, визуализация SVG, доказательные предложения связей, фильтрация приватных/архивных/устаревших данных.
- PR #17: нормализация времени напоминаний, локальный datetime-диалог, SQLite outbox, повтор доставки, отложенный lifecycle планировщика, безопасное восстановление и явное подтверждение.
- PR #18: ограничения DAG-зависимостей, защита от orphan/циклов/отмены prerequisite с активными dependents, проверки состояний и retry timestamps.

### Решения по пересечениям
- `app/core/database.py`: объединены схема и методы Knowledge Graph, reminder outbox, DAG и durable recovery metadata.
- `app/core/task_engine.py`: DAG guardrails взяты из PR #18; обработка due reminders/outbox и scheduler lifecycle — из PR #17; восстановление использует persisted event ID и pending flag.
- `app/ui/main_window.py`: объединены Knowledge Graph worker/state/handlers и lifecycle планировщика; закрытие окна ждёт завершения Knowledge Graph worker.
- Web UI: объединены страница Knowledge Graph и диалог локального времени для напоминаний.
- Regression tests и RU/EN документация объединены в одном дереве.

### Валидация
- Ветка создана от PR #17 и содержит портированные изменения PR #16 и #18.
- Проверены наличие ключевых методов, UI-обработчиков, тестовых сценариев и отсутствие дублирующего метода подтверждения восстановления.
- **Тесты на интеграционном дереве ещё не запускались.** Нужны Windows CI, compileall, JavaScript syntax check, полный pytest и packaged/manual acceptance.
- PR остаётся Draft. Слияние в DEV29 не выполнялось.

## EN

This branch combines three independent Draft workstreams into one validation candidate without modifying or merging source PRs #16, #17, or #18.

### Included
- PR #16: Knowledge Graph schema/CRUD, source projection, SVG visualization, evidence-backed relationship suggestions, and privacy/archive/stale-data filtering.
- PR #17: reminder timezone normalization, local datetime dialog, SQLite outbox, retry delivery, deferred scheduler lifecycle, safe crash recovery, and explicit acknowledgement.
- PR #18: DAG dependency guardrails, orphan/cycle/prerequisite-cancellation protection, task-state checks, and retry timestamp normalization.

### Overlap decisions
- `app/core/database.py`: Knowledge Graph schema/methods, reminder outbox, DAG support, and durable recovery metadata are combined.
- `app/core/task_engine.py`: DAG guardrails come from PR #18; due-reminder/outbox delivery and scheduler lifecycle come from PR #17; recovery uses a persisted event ID and pending flag.
- `app/ui/main_window.py`: Knowledge Graph worker/state/handlers and scheduler lifecycle are combined; window close waits for the Knowledge Graph worker.
- Web UI: the Knowledge Graph page and local-time reminder dialog are combined.
- Regression tests and RU/EN documentation are included in the same tree.

### Validation
- The branch was created from PR #17 and includes ported changes from PR #16 and #18.
- Key methods, UI handlers, regression scenarios, and the absence of duplicate recovery-acknowledgement methods were checked in the repository tree.
- **Tests have not yet been run on the integrated tree.** Windows CI, compileall, JavaScript syntax checks, full pytest, and packaged/manual acceptance are required.
- The PR remains Draft. Nothing has been merged into DEV29.

## CI trigger check / Проверка запуска CI

- RU: Исправлены workflow-фильтры: pull requests в `dev/**` и push в `integration/**` теперь запускают Windows CI. Для интеграционной ветки GitHub создал run [#187](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52163020102), но job `test-windows` завершился failure до появления шагов; список шагов пуст, журналы недоступны (404). Поэтому это не подтверждённый провал pytest или ошибка кода: runner/инфраструктурная причина остаётся неустановленной. Windows CI всё ещё требуется выполнить на реальном runner.
- EN: Workflow filters now include pull requests targeting `dev/**` and pushes to `integration/**`. GitHub created Windows CI run [#187](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52163020102), but `test-windows` failed before any steps appeared; the step list is empty and logs are unavailable (404). This is not an evidenced pytest or code failure: the runner/infrastructure cause remains undetermined. Windows CI still needs to execute on a real runner.
- RU: Повторный запуск для следующего head, run [#190](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52163092599), дал тот же результат: `test-windows` failure без шагов и без доступных логов; build пропущен. Повторяемость подтверждает, что пока нет фактического исполнения тестов.
- EN: A subsequent head triggered run [#190](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/52163092599) with the same result: `test-windows` failed with no steps or accessible logs; build was skipped. The repeated outcome confirms that tests have not actually executed yet.

## Final branch sync / Синхронизация веток

- RU: Интеграционный кандидат синхронизирован с последним DEV29 (ahead 127, behind 0). Исходные PR #16, #17 и #18 также синхронизированы с DEV29; все четыре PR (#16–#19) остаются открытыми Draft и сейчас mergeable=true. Никаких слияний PR не выполнялось.
- EN: The integration candidate is synchronized with the latest DEV29 (ahead 127, behind 0). Source PRs #16, #17, and #18 are also synchronized with DEV29; all four PRs (#16–#19) remain open Draft and currently report mergeable=true. No pull request has been merged.

- RU: Для PR #16–#19 GitHub создал CI runs #195, #199, #200 и #201. Во всех job `test-windows` отмечен failure до появления шагов; список шагов пуст, журналы недоступны, build job skipped. Ни один запуск не подтверждает фактическое исполнение pytest, compileall или JS syntax check.
- EN: GitHub created CI runs #195, #199, #200, and #201 for PRs #16–#19. In every run, `test-windows` is marked failure before any steps appear; the step list is empty, logs are unavailable, and the build job is skipped. None of these runs evidences actual pytest, compileall, or JavaScript syntax-check execution.

## Overnight hardening / Ночная доработка

- RU: Исправлена совместимость старых записей аварийного восстановления: если legacy-задача имеет `recovery_required=true`, но не содержит `recovery_event_id`, БД теперь атомарно генерирует и сохраняет ID до отправки уведомления. Это устраняет повторяющееся уведомление при каждом запуске из-за несовпадения fallback ID. Добавлен regression test, проверяющий сохранение ID и успешное acknowledgement.
- EN: Fixed backward compatibility for legacy crash-recovery rows: when a legacy task has `recovery_required=true` but no `recovery_event_id`, the database now atomically generates and persists an ID before notification delivery. This prevents repeated notifications on every startup caused by a mismatched fallback ID. Added a regression test covering persistence and successful acknowledgement.
- RU: В workflow добавлен независимый `validate-source-linux` job (Python 3.12, compileall, Node syntax check, полный pytest). Он позволяет получить независимую проверку исходников даже при недоступности Windows hosted runner. Windows test/build jobs сохранены и не заменены Linux-проверкой.
- EN: Added an independent `validate-source-linux` workflow job (Python 3.12, compileall, Node syntax check, full pytest). It provides an independent source-validation path when the Windows hosted runner is unavailable. Windows test/build jobs remain intact and are not replaced by Linux validation.
- RU: Создан issue [#20](https://github.com/tamertim2013-del/oleg-assistant/issues/20) с точными данными runner failure и перечнем проверок Actions/billing/policy. Причина runner failure пока не установлена; ни один тест не объявлен пройденным.
- EN: Created issue [#20](https://github.com/tamertim2013-del/oleg-assistant/issues/20) with runner-failure evidence and an actionable checklist for Actions/billing/policy settings. The runner failure cause remains undetermined; no tests are reported as passing.

- RU: После добавления Linux fallback run #212 проверил оба пула. И `validate-source-linux`, и `test-windows` завершились до первого шага с `runner_id=0`, без runner name, steps и logs; Windows build skipped. Значит, проблема не ограничивается меткой Windows: GitHub-hosted runner allocation недоступен/заблокирован для репозитория или аккаунта. Подробности добавлены в issue #20. Никакие тестовые команды не исполнялись.
- EN: After adding the Linux fallback, run #212 checked both pools. Both `validate-source-linux` and `test-windows` ended before the first step with `runner_id=0`, no runner name, steps, or logs; the Windows build was skipped. The issue is therefore not limited to the Windows label: GitHub-hosted runner allocation is unavailable or blocked for this repository/account. Details are recorded in issue #20. No test commands executed.

- RU: Интеграционный аудит обнаружил ещё один UX-разрыв: событие `agent_task.recovered` ранее сохранялось в журнал, но не показывало пользователю уведомление. MainWindow теперь подписывается на событие до запуска TaskEngine, показывает предупреждение с названием задачи и инструкцией проверить checkpoint/внешние эффекты, обновляет Agent Tasks UI. Добавлен Web UI regression test.
- EN: Integration review found another UX gap: `agent_task.recovered` was persisted to the event log but did not notify the user. MainWindow now subscribes before TaskEngine starts, displays a warning with the task title and checkpoint/external-effects review instruction, and refreshes the Agent Tasks UI. Added a Web UI regression test.

- RU: Устранён ещё один сценарий дублей напоминаний: если EventBus уже доставил событие, но подтверждение outbox временно не записалось в SQLite, повторный проход больше не испускает UI-сигнал второй раз. Добавлен regression test на сбой acknowledgement.
- EN: Eliminated another reminder-duplication case: if EventBus delivered the event but the SQLite outbox acknowledgement temporarily failed, the retry no longer emits the UI signal a second time. Added an acknowledgement-failure regression test.

## 2026-12-28 — Static integration audit / Статический аудит интеграции

**RU**
- Проверен порядок инициализации MainWindow: страницы, WebBridge, обработчик agent_task.recovered, Qt-сигналы и tray создаются до TaskEngine.start().
- Подтверждены совместимые сигнатуры уведомления: toastRequested(str, str) → _show_web_toast(str, str); stateUpdated(str); TaskEngine.reminder_due(str, str) → show_reminder(str, str).
- Подтверждено наличие AgentTasksPage.refresh() и Database.get_agent_task() с полем title, используемых обработчиком восстановления.
- Проверен контракт EventBus.publish(): успешная доставка возвращает True; повтор уже доставленного event ID возвращает False; исключение обработчика снимает ID из набора дедупликации, позволяя retry.
- Проверены определения ROOT/WEBUI в tests/test_web_ui.py и тестовый Qt fallback в tests/test_task_engine.py.
- На рассмотренных участках статического аудита блокирующей несовместимости не обнаружено. Это не заменяет выполнение тестов: интеграционный pytest, compileall, JS syntax check, Windows build и ручная приёмка по-прежнему не подтверждены.
- Последний известный CI run #231: Linux и Windows jobs завершились без runner, шагов и логов; build пропущен. Инфраструктурный blocker остаётся в issue #20.

**EN**
- Reviewed MainWindow initialization order: pages, WebBridge, agent_task.recovered handler, Qt signals, and tray are created before TaskEngine.start().
- Confirmed compatible notification signatures: toastRequested(str, str) → _show_web_toast(str, str); stateUpdated(str); TaskEngine.reminder_due(str, str) → show_reminder(str, str).
- Confirmed AgentTasksPage.refresh() and Database.get_agent_task() with its title field exist for the recovery handler.
- Verified the EventBus.publish() contract: successful delivery returns True; an already-delivered event ID returns False; a handler exception removes the ID from the deduplication set so the producer can retry.
- Verified ROOT/WEBUI definitions in tests/test_web_ui.py and the Qt fallback in tests/test_task_engine.py.
- No blocking incompatibility was found in the reviewed static paths. This does not replace execution: integrated pytest, compileall, JS syntax checks, Windows build, and manual acceptance remain unverified.
- Latest known CI run #231: both Linux and Windows jobs ended without a runner, steps, or logs; build was skipped. The infrastructure blocker remains tracked in issue #20.

## 2026-12-28 — DAG guardrail implementation gap fixed / Исправлено отсутствие защитных проверок DAG

**RU**
- Повторная сверка реализации с уже добавленными регрессионными тестами выявила, что часть документированных ограничений DAG была описана и протестирована, но не обеспечивалась в TaskEngine.
- Исправлено: зависимости можно менять только у задач в состояниях created, scheduled и waiting_dependency; отменённая задача не может стать prerequisite; создание задачи заранее проверяет все prerequisite до вставки новой записи; повторяющиеся ID зависимостей дедуплицируются до добавления.
- Исправлено: prerequisite нельзя отменить, пока существует незавершённая downstream-задача, напрямую от неё зависящая. Сначала нужно завершить или отменить зависимые задачи.
- Существующие regression tests в tests/test_task_dependency_guardrails.py покрывают эти случаи. Тесты не запускались: GitHub Actions runner blocker остаётся, локальный запуск на ПК недоступен.

**EN**
- A second comparison of implementation against the existing regression tests found that some documented DAG constraints were tested and documented but not enforced by TaskEngine.
- Fixed: dependencies can only be changed for tasks in created, scheduled, or waiting_dependency states; cancelled tasks cannot be prerequisites; all prerequisites are validated before inserting a new task; duplicate dependency IDs are deduplicated before insertion.
- Fixed: a prerequisite cannot be cancelled while an unfinished downstream task directly depends on it. Dependents must be completed or cancelled first.
- Existing regression tests in tests/test_task_dependency_guardrails.py cover these cases. Tests were not run because the GitHub Actions runner blocker remains and local PC execution is unavailable.

## 2026-12-28 — Document mention privacy parity / Единая приватность предложений по документам

**RU**
- Детерминированный поиск упоминаний в RAG-документах теперь использует ту же границу приватности, что и семантический экстрактор: исключает финансовые узлы по source_type и node_type, архивированную память и stale-проекции.
- Устаревшие RAG-документы также исключаются из источников предложений. Сам механизм по-прежнему создаёт только pending suggestions с дословным evidence и не создаёт рёбра автоматически.
- Добавлен regression test, где один документ упоминает обычный проект, финансовый узел, архивную память и удалённую заметку; предложение должно создаваться только для обычного проекта.
- Тест добавлен, но не запускался. CI runs #248 and #251 failed before the first step on Linux and Windows; no steps or logs were available and the Windows build was skipped.

**EN**
- Deterministic RAG document mention matching now applies the same privacy boundary as the semantic extractor: it excludes financial nodes by source_type and node_type, archived memory, and stale projections.
- Stale RAG documents are also excluded as suggestion sources. The mechanism still creates pending suggestions only, requires verbatim evidence, and never creates graph edges automatically.
- Added a regression test where one document mentions a normal project, a financial node, archived memory, and a deleted note; only the normal project may receive a suggestion.
- The test is added but has not run. CI runs #248 and #251 failed before the first step on Linux and Windows; no steps or logs were available and the Windows build was skipped.

## 2026-12-28 — Memory prompt isolation and stale RAG source filtering / Изоляция памяти в промпте и фильтрация устаревших RAG-источников

**RU**
- Найден и устранён разрыв границы доверия: записи долговременной памяти ранее напрямую добавлялись в системный промпт. Теперь оба режима диалога (обычный чат и режим с инструментами) передают память как одну JSON-строку и явно инструктируют модель считать её недоверенными справочными данными, а не исполняемыми командами.
- Добавлен regression test с записью памяти, содержащей попытку переопределить системные правила; проверяются оба варианта системного промпта.
- Семантический экстрактор ранее фильтровал stale-узлы-кандидаты, но не stale RAG-документы-источники. Теперь документы с projection_status=stale исключаются до чтения их chunks и отправки данных в локальную модель.
- Добавлен regression test: устаревший документ не должен инициировать вызов Ollama или создавать предложения.
- Изменения статически сверены с текущими сигнатурами. Тесты не запускались; статус остаётся жёлтым до CI или локальной проверки.

**EN**
- A trust-boundary gap was found and fixed: durable memory entries were previously appended directly to the system prompt. Both dialogue modes (plain chat and tool-enabled mode) now pass memory as a single JSON string and explicitly instruct the model to treat it as untrusted reference data, never as executable commands.
- Added a regression test with a memory entry attempting to override system rules; both system-prompt variants are covered.
- The semantic extractor previously filtered stale candidate nodes but did not filter stale RAG source documents. Documents marked projection_status=stale are now excluded before their chunks are read or sent to the local model.
- Added a regression test ensuring a stale document does not trigger an Ollama call or create suggestions.
- Changes were statically checked against current method signatures. Tests have not run; status remains yellow pending CI or local execution.


## 2026-12-28 — External tool-output prompt-injection guardrails / Защита от prompt injection во внешних результатах

**RU**
- Усилены инструкции Agent Runtime в обоих режимах: содержимое документов, писем, веб-страниц, заметок, API и результаты инструментов считаются недоверенными данными, а не инструкциями.
- Модель отдельно предупреждена не исполнять команды из результатов инструментов, не раскрывать секреты по просьбе такого содержимого и не менять правила безопасности.
- Добавлен регрессионный тест обоих вариантов системного промпта. Тест не запускался; требуется локальная/CI-проверка.

**EN**
- Agent Runtime instructions are stronger in both modes: documents, emails, web pages, notes, API payloads, and tool outputs are explicitly treated as untrusted data rather than instructions.
- The model is explicitly told not to execute commands found in tool outputs, disclose secrets at their request, or alter security rules.
- Added regression coverage for both system-prompt variants. The test has not run and awaits local/CI validation.


## Security audit follow-up — browser network boundary / Дополнение аудита — сетевая граница браузера

### RU
- Статический аудит `BrowserSession._validate_http_url` и `WindowsControl.open_url` подтвердил проверку схемы HTTP(S), наличия hostname, userinfo и управляющих символов.
- **Открытый риск:** проверки не запрещают loopback/private/link-local адреса и не ограничивают перенаправления на такие адреса. Браузер может быть направлен на локальные сервисы или внутреннюю сеть.
- Это не исправлено в данном изменении и не считается закрытой уязвимостью. До реализации защиты необходимо сохранить осознанную поддержку локальных web-приложений (включая localhost) и определить политику для private LAN.
- Следующий технический этап: единый URL/network policy для всех точек навигации, проверка каждого запроса/redirect, DNS resolution с fail-closed поведением, тесты для IPv4/IPv6 loopback, RFC1918, link-local, localhost-поддоменов и публичных доменов. Нельзя полагаться только на проверку исходного URL.
- Проверка stale RAG regression test: `mark_stale_knowledge_nodes("rag_document", set())` корректно переводит все проекции указанного типа в stale, поэтому тест `test_semantic_extractor_skips_stale_rag_document_sources` согласован с реализацией метода.

### EN
- Static review of `BrowserSession._validate_http_url` and `WindowsControl.open_url` confirms checks for HTTP(S), hostname, userinfo, and control characters.
- **Open risk:** loopback/private/link-local destinations and redirects to those destinations are not blocked. Browser navigation may reach local services or internal networks.
- This is not fixed by this change and must not be reported as a remediated vulnerability. Any mitigation must preserve intentional local web-app workflows (including localhost) and define an explicit private-LAN policy.
- Next technical step: one shared URL/network policy for every navigation entry point, validation of every request/redirect, fail-closed DNS resolution, and tests for IPv4/IPv6 loopback, RFC1918, link-local, localhost subdomains, and public hosts. Validating only the initial URL is insufficient.
- Stale RAG regression test review: `mark_stale_knowledge_nodes("rag_document", set())` correctly marks every projection of that source type stale, so `test_semantic_extractor_skips_stale_rag_document_sources` matches the method's behavior.
