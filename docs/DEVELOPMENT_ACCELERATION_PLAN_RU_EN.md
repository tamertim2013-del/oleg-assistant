# План ускорения разработки Олега / Oleg Development Acceleration Plan

**Дата / Date:** 2026-12-28  
**Цель / Goal:** сократить путь до надёжного Windows MVP без снижения требований к безопасности, восстановлению и проверяемости.

## 1. Принцип / Operating principle

**RU:** Перейти от параллельной разработки множества компонентов к коротким вертикальным срезам: цель пользователя → план → разрешение → инструмент → сохранённый результат → восстановление/отмена → понятный UI-отчёт. Каждый срез должен работать целиком, даже если часть внешних интеграций пока заменена тестовыми адаптерами.

**EN:** Shift from parallel development of many components to short vertical slices: user goal → plan → authorization → tool → persisted result → recovery/cancellation → clear UI report. Each slice must work end-to-end, even when some external integrations are temporarily represented by test adapters.

## 2. Что ускоряем / What to optimize

1. **Один критический путь / One critical path.** Сначала Core execution + Security + Task Engine + минимальный Windows UI. Остальные функции подключаются к стабильным контрактам.
2. **Один владелец каждого контракта / One owner per contract.** ToolRegistry, ToolContext, SecurityManager, Task Engine и event contracts не дублируются в отдельных агентах или интеграциях.
3. **Вертикальные PR вместо микропатчей / Vertical PRs instead of micro-patches.** Объединять взаимосвязанные изменения и тесты в один Draft PR; не плодить новые ветки для каждой мелкой доработки.
4. **Повторное использование / Reuse first.** Сначала адаптировать уже имеющиеся инструменты и плагины; новый модуль создавать только при доказанном отсутствии подходящего контракта.
5. **Проверка по слоям / Layered verification.** Статические проверки и unit-тесты → интеграционные тесты с fake adapters → один end-to-end сценарий → Windows acceptance. Не ждать готовности всех интеграций для проверки ядра.
6. **Не блокировать разработку на CI / Do not block all work on CI.** Продолжать статический аудит и независимые изменения, пока runner infrastructure восстанавливается; не создавать повторные workflow без исправления инфраструктуры.
7. **Заморозить scope Windows MVP / Freeze Windows MVP scope.** Новые крупные возможности после MVP помещать в post-MVP backlog, если они не являются обязательными для основного сценария.

## 3. Последовательность / Delivery sequence

| Фаза / Phase | Результат / Outcome | Что входит / Scope | Критерий выхода / Exit gate |
|---|---|---|---|
| A. Надёжность ядра / Core reliability | Безопасное выполнение и восстановление | C2a: checkpoint consistency, lock ordering, cancel/complete race, persistence failure paths | Тесты на переходы состояний и отсутствие автоматического повтора неоднозначных действий |
| B. Единый Gateway / Unified gateway | Один путь вызова всех инструментов | C2: validate → allow-list → extension enabled → SecurityManager → approval → idempotency → dispatch → audit | Все tool calls проходят один gateway; нет обходных путей |
| C. Рабочий Windows vertical slice | Полезный продукт без ожидания всех интеграций | Goal → plan → approval → execute → verify → report; задачи, файлы и базовый браузерный сценарий | Сценарий проходит на Windows от ввода цели до проверенного отчёта |
| D. Расширения / Extensions | Подключаемые Skills/Plugins и внешние сервисы | Стабильные manifests, адаптеры, permissions, OAuth storage | Одна интеграция добавляется без изменений Core execution flow |
| E. Релиз / Release | Устанавливаемая Windows MVP | Packaging, migrations, backup/restore, logs, crash recovery, acceptance | Чистая установка, обновление, восстановление и smoke tests подтверждены |

## 4. Что переносим за пределы Windows MVP / Post-MVP

**RU:** Чтобы сократить срок, не включать в блокирующий критический путь:
- расширенные Android-функции; оставить базовый Companion/API контракт;
- полноценные Figma и Photoshop agents;
- сложного Video Agent и продвинутый генератор видео;
- широкую матрицу внешних интеграций; оставить наиболее востребованные и проверяемые;
- продвинутую визуализацию Knowledge Graph, если базовый поиск и сохранение памяти работают;
- автоматическое самоизменение Core. В MVP — только предложения улучшений, diff, резервная копия и явное подтверждение.

**EN:** To shorten the schedule, keep these out of the Windows MVP critical path:
- advanced Android features; retain the basic Companion/API contract;
- full Figma and Photoshop agents;
- advanced Video Agent and video generation;
- a broad matrix of external integrations; retain only the most useful, testable integrations;
- advanced Knowledge Graph visualization while basic memory storage and retrieval are sufficient;
- autonomous Core self-modification. For MVP, provide improvement proposals, diffs, backups, and explicit approval only.

## 5. Параллельная работа без конфликтов / Safe parallel work

| Поток / Stream | Разрешённая параллельная работа | Не делать одновременно |
|---|---|---|
| Core & Security | C2a/C2 и их тесты | Не менять ToolRegistry/security contracts параллельно в другом PR |
| Windows UX | UI states, status reporting, accessibility using stable service interfaces | Не создавать второй execution/planning engine |
| Extensions | Manifest validation, install/update UX, adapter contracts | Не обходить SecurityManager или allow-list |
| Release engineering | CI diagnostics, packaging scripts, migration/backup docs | Не менять Core runtime behavior без согласования |

## 6. Правила PR и проверок / PR and verification rules

- Держать существующие PR #15–#29 Draft до отдельного решения пользователя.
- Не делать автоматический merge, не менять базовые ветки stacked PR без согласования.
- Для каждой функции указывать отдельно: код опубликован, тест написан, тест выполнен, CI выполнен, ручная приёмка выполнена.
- Не считать написанный тест доказательством работоспособности.
- При изменении публичного контракта обновлять RU/EN документацию и тесты в том же PR.
- Если CI runner недоступен, фиксировать инфраструктурный блокер один раз и продолжать независимую работу; повторные пустые запуски не ускоряют разработку.

## 7. Следующие конкретные шаги / Immediate next actions

1. Закрыть аудит C2a: согласованность статусов task/dispatcher/checkpoint; DB failure paths; lock ordering; cancellation and recovery.
2. После аудита собрать один контрактный C2 Gateway, а не создавать параллельные альтернативные execution paths.
3. Определить минимальный Windows MVP acceptance сценарий и привязать к нему тесты.
4. Пройти вертикальный сценарий с fake adapters до восстановления CI runner.
5. Подключать внешние интеграции по одной, не расширяя критический путь.

## 8. Оценка эффекта / Expected impact

**RU:** План снижает повторную работу, интеграционные конфликты и объём тестирования на позднем этапе. Это организационный план, а не обещание конкретной даты: срок можно пересчитать после закрытия C2a и получения первого измеримого сквозного прогона.

**EN:** This plan reduces duplicated work, integration conflicts, and late-stage testing scope. It is an execution strategy, not a date guarantee; the schedule should be recalculated after C2a closes and the first measurable end-to-end run is available.
