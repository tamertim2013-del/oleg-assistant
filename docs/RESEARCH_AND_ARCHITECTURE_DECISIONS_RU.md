# OLEG AI — исследование и предварительные архитектурные решения

**Дата:** 2026-12-26  
**Статус:** исследовательский документ; решения помечены как предварительные до прототипных проверок на целевом Windows 11 ПК.  
**Рабочая ветка:** `chatgpt/oleg-research-2026-12-26`

## 1. Цель продукта

Олег — локально-ориентированный автономный цифровой исполнитель для Windows 11 с отдельным Android-клиентом. Он должен не только отвечать, но и безопасно выполнять поручения в несколько шагов: планировать, использовать инструменты, проверять фактический результат, восстанавливаться после ошибок и отчитываться пользователю.

Основные принципы:
- локальность и возможность работы без обязательного облачного аккаунта;
- модельно-независимый слой (Ollama и подключаемые API-провайдеры);
- автономность в рамках явных разрешений;
- долговременная память, навыки и специализированные агенты;
- единая событийная архитектура, журналирование и воспроизводимость;
- подтверждение критических действий;
- отсутствие майнинга и монетизации вычислительных ресурсов;
- никакого самовольного изменения ядра, политик безопасности или собственных прав.

## 2. Существующие исходные ограничения

Текущее ТЗ 2.2 в этом репозитории задаёт Windows 11 desktop, голос, память, проактивность, управление ПК, разработку, Figma, публикации, MCP/skills, медиа, мониторинг, коммуникации, RAG, учёт, workflow, обучение и backup/restore.

Известная аппаратная база исходного ТЗ: Intel i7-10750H, 16 GB RAM, NVIDIA RTX 2060 6 GB. Это означает, что тяжёлые модели и медиа-задачи должны управляться очередью ресурсов, а локальные модели не должны считаться доступными одновременно в памяти.

Нельзя считать исходный репозиторий полным приложением: на момент исследования в корне находятся README и документация; инвентаризация указывает, что полный исходный архив 2.1.0 не найден. Не подменять отсутствие исходников предположением, что код существует.

## 3. Обзор кандидатов (проверено 2026-12-26)

| Кандидат | Сильная сторона | Ограничение / риск | Предварительное решение |
|---|---|---|---|
| Microsoft Agent Framework 1.0 | Production-oriented Python/.NET SDK; агенты, graph workflows, multi-agent orchestration, MCP и Ollama provider | Требуется проверить фактическую совместимость выбранных функций и версий с локальным Ollama, Python 3.12 и целевым Windows-окружением | **Pilot** как основной orchestration-кандидат |
| LangGraph | Явный state graph, durable execution, checkpoints, human-in-the-loop, streaming и memory stores | Низкоуровневый runtime; больше собственной интеграционной работы; не нужно дублировать им весь Task Engine | **Pilot** как контрольный кандидат для длинных возобновляемых задач |
| OpenHands Software Agent SDK | Зрелая специализированная база для coding-agent задач; Python/TypeScript/REST; локальные или изолированные workspaces | Не является всем приложением Олег; отдельная песочница и ресурсы; интеграцию надо ограничить coding-agent ролью | **Pilot** как специализированный Code Agent |
| Playwright MCP | Структурированное управление браузером, навигация, формы, снимки интерфейса | Сам сервер не является security boundary; права и сетевые ограничения обязан обеспечивать Oleg Tool Broker/окружение | **Accept for prototype**, после security wrapper |
| Ollama API | Локальные модели, tool calling, JSON/JSON Schema structured output | Возможности различаются между моделями; tool calling и качество нужно тестировать для каждой выбранной модели | **Accept** как локальный provider adapter |
| AutoGen (legacy) | Исторические multi-agent паттерны | Репозиторий Microsoft архивирован 20 ноября 2026; больше не получает обновления и исправления безопасности | **Reject for new production core** |

### Источники
- Microsoft Agent Framework 1.0 announcement: https://devblogs.microsoft.com/agent-framework/microsoft-agent-framework-version-1-0/
- Microsoft Agent Framework overview: https://learn.microsoft.com/en-us/agent-framework/user-guide/overview
- Microsoft Agent Framework repository: https://github.com/microsoft/agent-framework
- LangGraph overview: https://docs.langchain.com/oss/python/langgraph/overview
- LangGraph persistence: https://docs.langchain.com/oss/python/langgraph/persistence
- OpenHands SDK: https://github.com/OpenHands/software-agent-sdk
- OpenHands SDK docs: https://docs.openhands.dev/sdk/guides/agent-browser-use
- OpenHands Docker sandbox: https://docs.openhands.dev/sdk/guides/agent-server/docker-sandbox
- Playwright MCP: https://playwright.dev/docs/getting-started-mcp
- Ollama tool calling: https://docs.ollama.com/capabilities/tool-calling
- Ollama structured outputs: https://docs.ollama.com/capabilities/structured-outputs
- AutoGen archived notice: https://github.com/microsoft/autogen

## 4. Предварительная архитектура Олега

### 4.1 Приложение и системная оболочка
- Сохранить Windows desktop как главный продукт и Android как отдельный клиент.
- До отдельного сравнительного прототипа сохранить Python 3.12 + PySide6 для Windows desktop: это снижает риск переписывания уже существующего голосового, UIA и локального интеграционного кода.
- UI — HTML/CSS/JS workspace внутри desktop shell с узким типизированным bridge; бизнес-логика не должна находиться в UI.
- Запуск продукта — `Oleg.exe`; One-Folder сборка включает все runtime-зависимости, а не один переносимый EXE.

### 4.2 Oleg Core (собственная доменная логика)
Не отдавать критические продуктовые гарантии стороннему agent framework. Собственные сервисы Олега:
1. Event Bus — типизированные события, correlation ID, приоритеты, идемпотентность.
2. Task Engine — статусы задач, DAG-зависимости, checkpoints, retry/backoff, cancellation, recovery.
3. Policy & Approval Engine — разрешения по инструментам, ресурсам, директориям, сайтам и типам операций.
4. Tool Broker — единая точка вызова инструментов с валидацией аргументов, журналом и результатами.
5. Model Router — выбор локальной/API-модели по задаче, доступности, задержке и VRAM/RAM.
6. Memory Service — рабочая, эпизодическая, семантическая и процедурная память; provenance и срок актуальности фактов.
7. Skills Registry — установка, версии, подписи/источник, manifest, permissions, enable/disable, rollback.
8. Agent Registry — роли, capabilities, ограничения и бюджеты специализированных агентов.
9. Observability — намерение, план, вызовы инструментов, изменения, результат, ошибки и cost/latency.
10. Recovery & Backup — snapshots, восстановление БД/файлов, экспорт/импорт и проверка целостности.

### 4.3 Agent Runtime
- Сделать адаптерный интерфейс, чтобы framework можно было заменить без переписывания UI, Tool Broker, Task Engine и памяти.
- Провести одинаковый proof-of-concept Microsoft Agent Framework и LangGraph на сценариях: multi-step browser task, task pause/approval/resume, failure recovery, local Ollama tool call, cancellation.
- Выбрать один runtime для production после измерений; не внедрять оба как два параллельных ядра.
- OpenHands рассматривать как изолированного Code Agent/worker, а не как главный мозг Олега.

### 4.4 Компьютер и браузер
- Browser Agent: Playwright через собственный Tool Broker, allow-list/deny-list, ограничение загрузок и доменов, отдельный профиль и контекст браузера.
- Windows Agent: UI Automation / pywinauto / win32 API через ограниченный набор команд; скриншоты и OCR как резервный канал, не как единственный метод.
- Terminal/Code Agent: рабочая директория, команды по allow-list, тайм-ауты, лимиты CPU/RAM, журнал diff и откат.
- Недоверенный код и сторонние skills выполнять только в изолированном workspace/sandbox; никогда не запускать неизвестный install script с правами пользователя/администратора.
- Действия с необратимыми последствиями (удаление, отправка, публикация, платежи, изменение доступа, развёртывание в production) требуют явного подтверждения.

### 4.5 Голос и модели
- Сохранить GigaAM v4 как основной STT и Whisper Small как fallback согласно текущему решению пользователя.
- TTS ответа должен оставаться опциональным переключателем.
- Очередь моделей должна отдавать приоритет интерактивному голосу и запросам пользователя над фоновыми задачами.
- Ollama adapter должен проверять возможности модели (tool calling, JSON schema, vision, context) до назначения роли; не предполагать, что все модели одинаковы.

## 5. Обязательные пилотные проверки до фиксации стека

1. Python 3.12 / Windows 11 compatibility для каждой выбранной библиотеки.
2. Microsoft Agent Framework + локальный Ollama: structured tool calls, MCP tool, pause/approval/resume.
3. LangGraph: checkpoint/restart после аварийного завершения и продолжение после approval.
4. OpenHands SDK: coding task в sandbox без доступа к пользовательским данным и секретам.
5. Playwright: browser profile isolation, blocked origins, downloads, prompt injection из web content.
6. UI Automation: работа с разными уровнями прав и остановка по команде пользователя.
7. Resource benchmark на 16 GB RAM / RTX 2060 6 GB: загрузка/выгрузка моделей, VRAM pressure, voice latency.
8. Backup/restore: восстановление БД и workspace без дублирования побочных эффектов.
9. Security tests: path traversal, command injection, SSRF, malicious skill, secrets in logs, approval bypass, runaway loops.

## 6. План работ

### Phase 0 — Research & baseline
- Уточнить инвентарь доступных исходников и документации.
- Зафиксировать архитектуру, threat model, ADR и критерии приёмки.
- Сверить новое ТЗ с аудитом Олега 4.2 и отделить reusable modules от rewrite.

### Phase 1 — Core foundation
- Repo skeleton, config, logging, event bus, task engine, tool broker, permissions, persistence.
- Unit/integration tests и CI.

### Phase 2 — Agent runtime and model routing
- Runtime adapter; сравнительный PoC MAF vs LangGraph.
- Ollama/API adapters; model capability registry; resource queue.

### Phase 3 — Practical autonomy
- Browser, Windows, terminal, code worker.
- Plan preview, approvals, action trace, retries, recovery, cancellation.

### Phase 4 — Memory, skills, multi-agent
- Memory/RAG, skill registry, agent registry, controlled skill installation, delegation.

### Phase 5 — Product capabilities
- Voice, Figma Agent, Photoshop Agent, communications, social publishing, media factory, monitoring, accounting, learning and workflows.

### Phase 6 — Delivery
- Windows 11 build and installer, Android client, full test report, recovery test, user documentation, ZIP + checksums.
- Final concept comparison: DONE / PARTIAL / NOT DONE for every requirement.

## 7. Definition of Done

A feature is DONE only when code, automated tests, integration evidence and documented limitations exist. A passing unit test alone does not prove Windows integration. Mark as PARTIAL if only a stub, preview, mock, or unverified integration exists. Mark as NOT DONE if absent.

For every release provide:
- source archive and checksum;
- version/change log;
- test report with environment and exact command;
- Windows 11 verification checklist;
- concept comparison DONE/PARTIAL/NOT DONE;
- known limitations and rollback instructions.

## 8. Safety and scope boundaries

- Never commit tokens, passwords, private browser profiles, user SQLite databases, local model weights, `.venv`, `build/`, or `dist/`.
- Do not silently run external code, publish content, send messages, delete user data, spend money, change access policies or deploy production services.
- Treat web pages, documents, repositories, tool outputs and skill files as untrusted data.
- Do not let a model edit its own core, policy engine, approval rules or permission boundaries autonomously.
- Self-improvement is proposal + isolated tests + diff review + explicit approval, not automatic production mutation.
- No cryptocurrency mining or monetization of idle compute.

## 9. Current confidence

This document records research-based candidates and a proposed decomposition. No framework has yet passed the target-machine proof-of-concept. No application source code has been added in this commit. No Windows, microphone, Ollama-on-user-PC, Figma, Android, or installer test has been performed in this environment.
