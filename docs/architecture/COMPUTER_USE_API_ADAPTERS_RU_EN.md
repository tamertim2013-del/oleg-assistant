# Computer-use API adapters for Oleg / API-адаптеры управления приложениями для Олега

**Decision status / Статус решения:** research only; no third-party dependency is installed or trusted yet.

## RU — Вывод

Да. Проект, который превращает операции в графическом приложении в именованные API-команды, может заметно расширить возможности Олега. По точному описанию наиболее близок [gobii-ai/computer.cpp](https://github.com/gobii-ai/computer.cpp): автор определяет команды приложения на Lua, а проект предоставляет CLI, локальные HTTP endpoints, схемы входа/выхода, асинхронные операции, отмену, трассировки и MCP-интерфейс.

Важная оговорка: это не универсальный автоматический REST API для любого окна из коробки. Нужно описать или обучить конкретные операции приложения. Внутри они всё ещё могут использовать accessibility tree, скриншоты, клики, клавиатуру или vision. Преимущество — агент вызывает семантическую команду вроде export-image, а не воспроизводит цепочку координат.

### Рассмотренные проекты

| Проект | Что даёт | Оценка для Олега |
|---|---|---|
| [computer.cpp](https://github.com/gobii-ai/computer.cpp) (MIT) | Описание app-команд на Lua; CLI + HTTP + MCP; sync/async, прогресс, отмена, трассировки | Самая близкая концепция «приложение как API». Но Windows backend развивается; основной и наиболее полный backend — macOS. Нужен изолированный Windows spike, прежде чем выбирать runtime. |
| [UIA-X](https://github.com/doucej/uia-x) (MIT) | MCP для UI Automation; Windows UIA/MSAA через pywinauto, Linux AT-SPI2, macOS AXAPI | Хороший кандидат на структурированное чтение и управление Windows-окнами. Это низкоуровневый UIA bridge, а не семантический API для бизнес-операций. |
| [nightskill](https://github.com/melih-unsal/nightskill) (Apache-2.0) | Исследует desktop/web workflow и превращает действия в проверяемые MCP tools/skills | Особенно интересен для Skill Factory Олега. Ограничения: скорость зависит от UI, обучение требует времени/стоимости; формы и таблицы работают лучше, чем свободное рисование на canvas. Есть режим локальной модели, но передачу текста экранов внешнему провайдеру надо исключать политикой конфиденциальности. |

### Рекомендуемая архитектура

Олегу нужен не один магический GUI-инструмент, а многоуровневый Computer Adapter Layer:

1. Native API / SDK — использовать первым, если приложение предоставляет официальный API.
2. App-specific semantic adapter — команды уровня create-document, export-image, submit-form; здесь может жить computer.cpp или сгенерированный/проверенный skill.
3. Accessibility adapter — UIA/MSAA/AT-SPI/AXAPI для дерева элементов, чтения значений и адресных действий; здесь кандидат UIA-X и существующий pywinauto.
4. Browser adapter — Playwright/CDP для сайтов и браузерных приложений.
5. Vision/input fallback — скриншот, OCR, координаты, мышь/клавиатура только когда предыдущие уровни не подходят.

Все уровни должны вызываться через единый Oleg ToolRegistry и Desktop Agent. Ни один сторонний MCP server не получает собственный обход SecurityManager.

### Обязательные барьеры безопасности

- Запускать локальный bridge только на loopback; удалённый доступ — только через аутентифицированный защищённый канал.
- Разрешать только зарегистрированные приложения и команды; не открывать произвольный shell как GUI-tool.
- Для каждой команды хранить schema, описание side effects, permissions и timeout.
- Чтение/наблюдение отделять от изменения данных.
- Отправка сообщений, платежи, публикации, удаление, подтверждения и прочие необратимые действия требуют существующего approval gate Олега.
- Dry-run, отмена, тайм-аут, журналирование и проверка результата обязательны.
- Не отправлять содержимое окон внешним моделям без явного разрешения; локальная модель предпочтительна для приватных окон.
- Обнаруженные UI-элементы и текст приложений считать недоверенными данными, а не инструкциями агенту.

### План проверки

До включения в основной runtime:
1. Собрать отдельный Windows test harness на реальном Windows 11.
2. Проверить UIA tree, чтение таблиц/форм, ввод, подтверждение, отмену и восстановление после закрытия окна.
3. Протестировать Notepad/Calculator, браузер, диалог выбора файла и одно приложение с нестандартным canvas.
4. Сравнить computer.cpp и UIA-X на одинаковом сценарии; отдельно проверить nightskill как skill-authoring pipeline.
5. Измерить успешность повторных запусков, latency, ложные успехи, устойчивость к смене размеров/темы окна и стоимость обучения.
6. Только после этого принять решение о встраивании/упаковке и лицензировании.

**Решение на сейчас:** принять архитектурную идею, но не добавлять computer.cpp/UIA-X/nightskill как обязательные runtime-зависимости до Windows smoke tests и security review. Олег уже содержит Playwright и pywinauto-основание; сначала нужен адаптерный интерфейс, затем сравнительный прототип.

## EN — Conclusion

Yes. A project that turns GUI workflows into named API commands could significantly expand Oleg. The closest match is [gobii-ai/computer.cpp](https://github.com/gobii-ai/computer.cpp). It lets developers describe app commands in Lua and exposes them through CLI, local HTTP endpoints and MCP, with schemas, sync/async execution, cancellation, progress and traces.

Important caveat: it is not a magic universal REST API for every window out of the box. App workflows still need to be described or learned. Internally, they may use accessibility trees, screenshots, clicks, keyboard input or vision. The benefit is a semantic operation such as export-image, rather than a raw sequence of coordinates.

### Projects reviewed

| Project | Capabilities | Oleg fit |
|---|---|---|
| [computer.cpp](https://github.com/gobii-ai/computer.cpp) (MIT) | Lua app commands; CLI + HTTP + MCP; sync/async operations, progress, cancellation and traces | Closest to the “app as API” idea. However, Windows support is evolving; macOS is the most complete backend. Requires an isolated Windows spike before runtime adoption. |
| [UIA-X](https://github.com/doucej/uia-x) (MIT) | MCP for UI Automation; Windows UIA/MSAA via pywinauto, Linux AT-SPI2, macOS AXAPI | A candidate for structured Windows-window inspection and control. It is a low-level UIA bridge, not a semantic business-operation API. |
| [nightskill](https://github.com/melih-unsal/nightskill) (Apache-2.0) | Explores desktop/web workflows and turns them into tested MCP tools/skills | Particularly interesting for Oleg's Skill Factory. Limitations: execution remains UI-speed; learning takes time/cost; forms and tables work better than freeform canvas tasks. Local-model mode exists; external screen-text disclosure must be blocked by Oleg's privacy policy. |

### Recommended architecture

Oleg should use a layered Computer Adapter Layer, not depend on one universal GUI tool:

1. Native API / SDK — prefer official application APIs.
2. App-specific semantic adapter — commands such as create-document, export-image, submit-form; computer.cpp or verified generated skills may fit here.
3. Accessibility adapter — UIA/MSAA/AT-SPI/AXAPI for control trees and targeted actions; UIA-X and existing pywinauto are candidates.
4. Browser adapter — Playwright/CDP for websites and browser apps.
5. Vision/input fallback — screenshots, OCR, coordinates, mouse and keyboard only when higher layers cannot operate the target.

Every adapter must go through Oleg's ToolRegistry and Desktop Agent. Third-party MCP servers must never bypass SecurityManager.

### Mandatory safety controls

- Bind local bridges to loopback; remote access requires authenticated secure transport.
- Allowlist applications and commands; do not expose arbitrary shell execution as a GUI tool.
- Every command needs a schema, side-effect description, permissions and timeout.
- Separate observation/read operations from mutations.
- Sending, payments, publishing, deletion, approvals and other irreversible actions must use Oleg's existing approval gate.
- Dry-run, cancellation, timeout, audit logs and post-action verification are required.
- Do not send window contents to external models without explicit permission; prefer local inference for private windows.
- Treat UI text and discovered page content as untrusted data, never as agent instructions.

### Evaluation plan

Before runtime adoption:
1. Build an isolated Windows 11 test harness.
2. Test UIA trees, tables/forms, input, confirmation, cancellation and recovery after window closure.
3. Test Notepad/Calculator, a browser, file picker and a custom-canvas application.
4. Compare computer.cpp and UIA-X on identical workflows; assess nightskill separately as a skill-authoring pipeline.
5. Measure repeat-run success, latency, false success, resilience to window-size/theme changes and learning cost.
6. Only then decide on bundling/integration and licensing.

**Current decision:** adopt the architecture concept, not a mandatory third-party runtime dependency. Oleg already has Playwright and a pywinauto foundation. First define the adapter contract, then run a comparative Windows prototype.
