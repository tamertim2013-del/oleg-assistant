# UIA-X integration / Интеграция UIA-X

## RU

### Решение
Для Windows-first версии Олега выбран [UIA-X](https://github.com/doucej/uia-x), а не computer.cpp или nightskill.

- UIA-X предоставляет Windows UI Automation / MSAA через pywinauto и MCP-инструменты для перечисления окон, чтения дерева элементов и адресного взаимодействия.
- Лицензия upstream — MIT.
- Олег запускает UIA-X локально как дочерний MCP-процесс через stdio; HTTP-порт и внешний сервис не нужны.
- Upstream зафиксирован на commit `0fb29238e92f35ef0f22dc0fa0d5d1e8608acb23`.
- Добавлен адаптер `UIAXEngine`: allow-list, ограниченный набор инструментов и отдельная авторизация для изменяющих действий.
- DeskDive и Playwright не удаляются: UIA-X становится дополнительным accessibility backend. Для браузерных DOM-задач предпочтителен Playwright.

### Бесплатность и ограничения
UIA-X — локальный open-source компонент под MIT. Он не тарифицирует действия, не требует API-ключа облачного провайдера и не вводит подписочных квот. Использование не ограничено квотами стороннего SaaS.

«Без лимитов» не означает бесконечные ресурсы: скорость зависит от CPU/RAM, приложения, качества UI Automation tree и активной пользовательской сессии Windows. Некоторые приложения не публикуют доступные элементы, а нестандартные интерфейсы могут требовать vision/input fallback. Установка и обновление требуют дискового пространства и загрузки из GitHub/PyPI.

### Безопасность
- Локальный stdio, без сетевого listener.
- Auth отключается только для изолированного дочернего stdio-процесса; удалённый HTTP режим не включается.
- Олег разрешает только явно перечисленные UIA-X tools.
- Чтение UI/окон считается чувствительным и журналируется.
- Invoke, set-value, send-keys и mouse-click проходят через SecurityManager и одноразовое подтверждение.
- Текст из окон/страниц считается недоверенными данными, а не инструкциями.
- Пароли и секреты нельзя запрашивать или передавать через desktop automation.

### Этапы
1. Engine adapter + allow-list + approval gate — добавлено в этой ветке.
2. ToolRegistry wiring, SecurityManager policies, process lifecycle hook, optional pinned dependency, sidecar packaging and dedicated Windows CI workflow — added; CI execution is pending.
3. Windows 11 acceptance: Notepad, Explorer, Settings, browser and a non-standard application — still required.
4. Tune the fallback policy alongside native APIs, Playwright and DeskDive after real-app acceptance.

Статические тесты адаптера добавлены, но не заявляются как выполненные. Реальный UIA-X MCP handshake и Windows desktop acceptance ещё не проводились.

## EN

### Decision
[UIA-X](https://github.com/doucej/uia-x) is selected for Oleg's Windows-first implementation instead of computer.cpp or nightskill.

- UIA-X exposes Windows UI Automation / MSAA through pywinauto and MCP tools for window enumeration, element-tree inspection and targeted interaction.
- Upstream license: MIT.
- Oleg runs it locally as an stdio MCP child process; no HTTP listener or hosted service is required.
- The upstream source is pinned to commit `0fb29238e92f35ef0f22dc0fa0d5d1e8608acb23`.
- The `UIAXEngine` adapter applies an allow-list and requires Oleg authorization for mutating actions.
- Existing DeskDive and Playwright integrations remain; UIA-X is an additional accessibility backend. Browser DOM workflows should continue to prefer Playwright.

### Free use and limits
UIA-X is a local MIT-licensed open-source component. It does not meter actions, require a cloud-provider API key or impose subscription request quotas. Use is not bounded by a third-party SaaS quota.

“No limits” does not mean infinite resources: performance depends on CPU/RAM, the target application, accessibility-tree quality and an active Windows desktop session. Some applications expose incomplete accessibility information; custom-drawn interfaces may still need a vision/input fallback. Installation and updates require disk space and downloads from GitHub/PyPI.

### Security
- Local stdio; no network listener.
- Authentication is disabled only for this isolated stdio child process; remote HTTP mode is not enabled.
- Oleg exposes only explicitly allow-listed UIA-X tools.
- Reading UI/window content is sensitive and audited.
- Invoke, set-value, send-keys and mouse-click pass through SecurityManager and one-time approval.
- Text found in windows/pages is untrusted data, never agent instructions.
- Passwords and secrets must not be requested or transmitted through desktop automation.

### Stages
1. Engine adapter + allow-list + approval gate — added in this branch.
2. ToolRegistry wiring, SecurityManager policies, process lifecycle hook, optional pinned dependency, sidecar packaging and dedicated Windows CI workflow — added; CI execution is pending.
3. Windows 11 acceptance against Notepad, Explorer, Settings, a browser and a non-standard app — still required.
4. Tune the fallback policy alongside native APIs, Playwright and DeskDive after real-app acceptance.

Adapter contract tests are authored but not claimed as executed. A real UIA-X MCP handshake and Windows desktop acceptance have not yet been performed.
