# Skills and Plugins / Навыки и плагины

## RU

### Назначение и архитектура

Skills описывают встроенные возможности Олега и связывают их с инструментами Core. Plugins — устанавливаемые декларативные пакеты, которые могут владеть группой уже зарегистрированных инструментов. Это не микросервисы и не механизм произвольного запуска кода.

Единый `SkillRegistry` обнаруживает оба типа расширений. Каталоги:
- `app/skills/` — встроенные навыки, поставляемые вместе с приложением;
- `%LOCALAPPDATA%/OlegAssistant/skills/` — пользовательские declarative skill manifests;
- `%LOCALAPPDATA%/OlegAssistant/plugins/` — пользовательские plugin manifests.

### Реализовано в Skills & Plugins Management

Схема пользовательского manifest v1: `docs/architecture/user-extension-manifest-v1.schema.json`.

- Обнаружение и валидация встроенных Skills, пользовательских Skills и Plugins.
- Список, версия, описание, provider, список связанных инструментов, декларативные permissions, источник и состояние включения.
- Включение/отключение встроенных и пользовательских Skills, а также Plugins с сохранением состояния в SQLite settings.
- Установка пользовательских Skills и Plugins из JSON manifest через UI; новое расширение всегда устанавливается отключённым. При повторной установке stale/legacy settings не могут автоматически включить расширение.
- Обновление manifest пользовательского Skill или Plugin; после обновления расширение снова отключается, чтобы пользователь повторно проверил набор инструментов и разрешений.
- Удаление пользовательских Skills и Plugins. Встроенные Skills удалить нельзя.
- Для пользовательских Skills — декларативные последовательные цепочки до 20 шагов. Каждый шаг вызывает только зарегистрированный Core tool; запуск создаёт Agent Plan и использует существующие checkpoints, cancellation, recovery и Security Manager. Отключение, обновление или удаление расширения запрашивает отмену его активных цепочек; уже выполняющийся внешний tool call может завершиться, но следующие шаги не должны стартовать.
- Обновление каталога и обработка ошибок обнаружения.
- Пользовательские Skills и Plugins могут ссылаться только на инструменты из текущего Core allow-list. Один инструмент может принадлежать только одному расширению.
- В chain arguments запрещены поля с именами, похожими на password/secret/token/API key/cookie; секреты должны оставаться в локальном защищённом хранилище.
- Отключённое расширение блокирует все принадлежащие ему tool calls до Security Manager.
- Manifest — только данные. `entrypoint` не импортируется и не исполняется; установка не загружает Python/JS-код и не выполняет post-install scripts.
- JSON manifests загружаются с отклонением повторяющихся ключей, в том числе во вложенных объектах; неоднозначные конфигурации не принимаются.
- Удаление и обновление отказываются затрагивать каталоги с дополнительными файлами, которые менеджер не создавал.

### Границы безопасности

- Permissions в manifest — декларация запрашиваемых capabilities, а не самостоятельная выдача доступа.
- SecurityManager продолжает проверять каждый вызов инструмента, включая approval gates, аудит и правила риска.
- Пользовательский Skill или Plugin не может зарегистрировать новый tool, изменить Core allow-list или обойти SecurityManager.
- Пользовательское расширение должно привязываться только к существующим инструментам, не принадлежащим другому расширению.
- Пользовательские manifests хранятся отдельно от каталога приложения (`%LOCALAPPDATA%/OlegAssistant/skills/` и `%LOCALAPPDATA%/OlegAssistant/plugins/`); установка и обновление не меняют исходники приложения.

### Что сознательно не входит в эту безопасную версию

- Загрузка и выполнение стороннего Python/JavaScript-кода.
- Marketplace, подписи издателей и автоматические сетевые обновления каталога.
- Изолированные процессы/контейнеры для сторонних workers.
- Визуальный DAG-конструктор, ветвления, передача результатов между шагами и параллельное выполнение. Текущая цепочка последовательная, с заранее заданными JSON arguments; сложные планы по-прежнему создаются через Agent Task/Plan.
- Реальные сторонние интеграции, для которых ещё нет Core tool adapter: сначала требуется адаптер/worker и тесты, затем skill/plugin manifest может объявить его инструменты.

### Проверки и приёмка

В PR добавлены тесты для discovery, запрета неизвестных permissions, конфликтов владения tools, установки, default-disabled, allow-list validation, сохранения enabled state, обновления с повторным отключением, удаления, защиты встроенных plugins, отказа при дополнительных файлах и symlink root. Добавлены 5 UI integration tests: проверка гонки отмены, отказа при неотменяемом активном плане, fail-closed поведения (disable не применяется при неудачной отмене), корректного создания версионированного Agent Plan и запрета запуска отключённого Skill. Тесты подготовлены, но не запускались в текущем окружении. Нужны pytest, Windows UI и ручная проверка на целевой сборке.

## EN

### Purpose and architecture

Skills describe Oleg's built-in capabilities and bind them to Core tools. Plugins are installable declarative packages that may own groups of already registered tools. They are not microservices and do not provide arbitrary code execution.

A single `SkillRegistry` discovers both extension types:
- `app/skills/` — built-in skills shipped with the application;
- `%LOCALAPPDATA%/OlegAssistant/skills/` — user-installed declarative skill manifests;
- `%LOCALAPPDATA%/OlegAssistant/plugins/` — user-installed plugin manifests.

### Implemented in Skills & Plugins Management

User manifest v1 schema: `docs/architecture/user-extension-manifest-v1.schema.json`.

- Discovery and validation of built-in Skills, user-installed Skills and Plugins.
- Listing version, description, provider, mapped tools, declared permissions, origin and enabled state.
- Enable/disable built-in Skills and installed Plugins with state persisted in SQLite settings.
- Install user Skills and Plugins from JSON manifests through the UI; every new extension starts disabled. Reinstallation cannot be auto-enabled by stale/legacy settings.
- Update user Skill or Plugin manifests; after update the extension is disabled again so the user can re-review tools and permissions.
- Uninstall user-installed Skills and Plugins; built-in Skills cannot be removed.
- User Skills support declarative sequential chains of up to 20 steps. Each step invokes a registered Core tool; execution creates an Agent Plan and reuses existing checkpoints, cancellation, recovery and Security Manager. Disabling, updating or uninstalling an extension requests cancellation of its active chains; an already-running external tool call may finish, but subsequent steps must not start.
- Refresh the catalog and surface discovery errors.
- User Skills and Plugins may reference only tools in the current Core allow-list. A tool can have only one extension owner.
- A disabled extension blocks all its mapped tool calls before Security Manager authorization.
- Manifests are data only. `entrypoint` is never imported or executed; installation does not load Python/JS code or run post-install scripts.
- JSON manifests are parsed with duplicate-key rejection, including nested objects; ambiguous configurations are not accepted.
- Update/uninstall refuse to touch extension directories containing unmanaged extra files.

### Security boundaries

- Manifest permissions declare requested capabilities; they do not grant access.
- SecurityManager remains authoritative for every tool call, including approval gates, audit and risk rules.
- A user Skill or Plugin cannot register a new tool, modify the Core allow-list or bypass SecurityManager.
- User extensions can bind only existing tools not already owned by another extension.
- Chain arguments reject password/secret/token/API-key/cookie-like keys; credentials must remain in local protected storage.
- User manifests are stored outside the application package (`%LOCALAPPDATA%/OlegAssistant/skills/` and `%LOCALAPPDATA%/OlegAssistant/plugins/`); install/update does not modify application source files.

### Explicitly out of scope for this safe version

- Downloading or executing third-party Python/JavaScript code.
- Marketplace, publisher signatures and automatic network catalog updates.
- Isolated processes/containers for third-party workers.
- A visual DAG builder, branching, passing step outputs between steps and parallel execution. Current skill chains are sequential with predefined JSON arguments; complex plans remain available through Agent Task/Plan.
- External integrations without a Core tool adapter. An adapter/worker and tests must exist before a Skill or Plugin manifest can expose its tools.

### Verification and acceptance

The PR adds tests for discovery, unknown permissions, tool ownership conflicts, user Skill and Plugin install/update/uninstall, default-disabled behavior, allow-list validation, persisted enablement, strict declarative manifests, bounded skill-chain validation, unmanaged-file protection and user-root symlinks. Five UI integration tests cover cancellation races (a plan completing during cancel does not block mutation; a genuinely active uncancelled plan does), fail-closed disable behavior when cancellation fails, and skill launch (the UI creates a versioned Agent Plan with extension metadata; a disabled skill is rejected before plan creation). Tests are authored but have not run in the current environment. Pytest, Windows UI and target-build manual acceptance remain required.


## Discovery enablement invariant / Инвариант включения при обнаружении

**RU:** Поле `enabled` в пользовательском manifest не является разрешением на запуск. При каждом discovery реестр принудительно задаёт пользовательским Skills и Plugins `default_enabled=false`; включение возможно только отдельным локальным toggle после установки. Это также защищает от ручного копирования manifest в пользовательские каталоги.

**EN:** The `enabled` field in a user manifest is not execution authorization. On every discovery, the registry forces user Skills and Plugins to `default_enabled=false`; enabling requires the separate local toggle after installation. This also protects against manually copied manifests in user directories.


## Update gate ordering / Порядок блокировки при обновлении

**RU:** Обновление Skill или Plugin сначала записывает `extension_enabled:<name>=0`, и только затем читает/заменяет manifest. Если проверка или запись завершается ошибкой и старый manifest восстанавливается, расширение остаётся отключённым до явного повторного включения. Это закрывает окно, в котором ранее включённое расширение могло оставаться доступным во время замены manifest. Добавлен параметризованный регрессионный тест, проверяющий, что gate закрыт до атомарной замены для обоих типов расширений.

**EN:** Skill or Plugin update now persists `extension_enabled:<name>=0` before reading/replacing the manifest. If validation or writing fails and the old manifest is restored, the extension remains disabled until explicitly re-enabled. This closes the window in which a previously enabled extension could remain callable during manifest replacement. A parameterized regression test verifies the gate is closed before atomic replacement for both extension types.


## Uninstall quarantine / Изоляция при удалении

**RU:** Удаление сначала сохраняет `extension_enabled:<name>=0`, затем атомарно переносит каталог расширения за пределы discovery root и обновляет реестр. Только после этого удаляется изолированный каталог. Если очистка файловой системы не удалась, расширение остаётся отключённым и невидимым для discovery; операция сообщает об оставшемся временном каталоге вместо возврата частично удалённого расширения в реестр.

**EN:** Uninstall first persists `extension_enabled:<name>=0`, then atomically moves the extension directory outside the discovery root and refreshes the registry. Only then is the isolated directory deleted. If filesystem cleanup fails, the extension remains disabled and undiscoverable; the operation reports the leftover quarantine directory rather than exposing a partially deleted extension.


## Install gate ordering / Порядок блокировки при установке

**RU:** При установке Skill или Plugin значение `extension_enabled:<name>=0` сохраняется до создания каталога и появления manifest в discovery root. Это исключает окно, в котором повторная установка могла унаследовать старое разрешение из локальных настроек или legacy `skill_enabled`.

**EN:** Installing a Skill or Plugin now persists `extension_enabled:<name>=0` before creating the directory or making its manifest discoverable. This closes the window in which a reinstall could inherit a stale enablement value from local settings or the legacy `skill_enabled` key. A parameterized regression test covers both extension types.


## Failed update rollback / Ошибка отката обновления

**RU:** Если обновление manifest завершается ошибкой и автоматическое восстановление предыдущего файла тоже не удаётся, операция теперь возвращает отдельную ошибку восстановления. Execution gate остаётся закрытым; реестр повторно обновляется best-effort, а расширение нельзя случайно запустить. Требуется ручная проверка каталога.

**EN:** If manifest update fails and automatic restoration of the previous file also fails, the operation now raises an explicit rollback error. The execution gate remains closed; the registry is refreshed on a best-effort basis, preventing accidental execution. Manual inspection of the extension directory is required. Parameterized regression coverage exercises both Skills and Plugins.

## Failed install quarantine / Изоляция при неудачной установке

**RU:** Если установка не проходит повторную проверку после записи manifest, каталог частичной установки сначала атомарно переносится за пределы discovery root, затем реестр обновляется и только после этого выполняется рекурсивная очистка. Если очистка не удалась, расширение остаётся отключённым и невидимым для discovery; операция сообщает об оставшемся изолированном каталоге. Это также защищает от вложенных файлов/каталогов, которые нельзя удалить прежней очисткой только верхнего уровня.

**EN:** If post-write validation fails during installation, the partial extension directory is atomically moved outside the discovery root, the registry is refreshed, and only then is recursive cleanup attempted. If cleanup fails, the extension remains disabled and undiscoverable and the operation reports the isolated leftover directory. This also handles nested files/directories that the previous top-level-only cleanup could leave behind. Parameterized regression coverage exercises both Skills and Plugins.


## UI manifest parser parity / Единая проверка JSON в UI

**RU:** Все четыре UI-пути установки и обновления Skill/Plugin используют общий `SkillRegistry.parse_manifest_json`. Он отклоняет повторяющиеся JSON-ключи на любой глубине и требует корневой JSON-объект. Это важно, потому что обычный `json.loads` в UI до передачи данных в реестр схлопывал повторяющиеся ключи и обходил защиту, применяемую при повторном discovery manifest с диска. Для update разбор выполняется до отмены активных Agent Plans. Добавлены проверки parser и UI lifecycle; они подготовлены, но не запускались.

**EN:** All four UI install/update paths for Skills and Plugins now use the shared `SkillRegistry.parse_manifest_json`. It rejects duplicate JSON keys at every nesting level and requires a top-level JSON object. This closes a gap where ordinary UI `json.loads` collapsed duplicate keys before the registry could enforce its on-disk discovery protection. Update parsing happens before active Agent Plan cancellation. Parser and UI lifecycle regression tests have been authored but not executed.

## UTF-8 manifest size guard / Ограничение размера manifest в UTF-8

**RU:** UI проверяет лимит manifest в 32 КБ по фактическому размеру UTF-8 (`encode("utf-8")`), а не по числу символов. Это исключает обход лимита много-byte символами и гарантирует, что oversized update отклоняется до отмены активных Agent Plans. Добавлены регрессионные UI-тесты для Skill и Plugin; выполнение пока не подтверждено.

**EN:** The UI enforces the 32 KB manifest limit using the actual UTF-8 byte length (`encode("utf-8")`), not the character count. This prevents multibyte characters from bypassing the limit and ensures an oversized update is rejected before active Agent Plans are cancelled. Added UI regression tests for both Skills and Plugins; execution remains unverified.


## CI verification update / Обновление проверки CI — 2027-01-02

- **RU:** Для кода Skills & Plugins на commit `22bdb52e086b8aff872b7ca9010de90f79a2baec` workflow run [#53314595744](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53314595744) завершился успешно: Windows source/test job и Linux source-validation job прошли. Candidate packaging job был пропущен по конфигурации feature-ветки. Это подтверждает автоматические тесты исходников на hosted runners, но не ручную UI-приёмку или проверку на целевом ПК. Последующее изменение workflow branch filters находится в commit `c798096b0189b31bb9bee38e199f59c840cfce74` и требует отдельного CI подтверждения.
- **EN:** For the Skills & Plugins code at commit `22bdb52e086b8aff872b7ca9010de90f79a2baec`, workflow run [#53314595744](https://github.com/tamertim2013-del/oleg-assistant/actions/runs/53314595744) completed successfully: Windows source/tests and Linux source validation passed. Candidate packaging was skipped by feature-branch workflow policy. This verifies automated source tests on hosted runners, not manual UI acceptance or target-PC behavior. The subsequent workflow branch-filter change is commit `c798096b0189b31bb9bee38e199f59c840cfce74` and still requires its own CI evidence.
