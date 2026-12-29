# Video Agent — Development Process and Status / Процесс разработки и статусы

Дата актуализации / Status date: 2026-12-29

## RU

### 1. Зафиксированный порядок разработки

Video Agent — первый приоритет среди специализированных агентов Олега. Разработка ведётся этапами с явными воротами приёмки. Следующий основной этап не начинается до закрытия предыдущего; независимые технические блоки могут разрабатываться параллельно, если не меняют пользовательский порядок.

1. **Планирование темы и сценарии** — анализ темы, редакционный бриф, не менее трёх отличающихся сценарных концепций, полный текст сценария и дикторский текст, выбор и редактура пользователем, сохранение версий.
2. **Раскадровка** — после выбора сценария: сцены, действия, композиция, длительность, визуальные ассеты, переходы, дикторская синхронизация и проверяемый storyboard.
3. **Визуальная концепция и параметры выхода** — варианты стиля/тестовые кадры, выбор формата, разрешения, FPS и длительности.
4. **Производство** — генерация/создание ассетов, анимация и процедурный рендер, озвучка, музыка, монтаж, субтитры.
5. **Рендер, контроль качества и экспорт** — реальные видеофайлы, проверка метаданных и визуального результата, пакетные форматы, возобновление прерванных задач.
6. **Интеграция и приёмка** — UI, проектная история, end-to-end workflow на Windows и подключение к единому установщику/обновлятору Олега.

### 2. Архитектура режимов

Video Agent — единый агент и общий производственный движок. Внутри него предусмотрены:
- **Standard Video** — обычные видеопроекты.
- **Adult Video Studio (18+)** — специализированный режим/подмодуль внутри Video Agent, а не отдельный автономный агент.

Режимы используют общие поддерживаемые сервисы планирования, storyboard, анимации, рендера, озвучки, монтажа и экспорта. Данные проектов, настройки, история, библиотеки и политики режимов изолируются. Adult mode не должен менять состояние или поведение Standard Video. Любая генерация проходит проверку правил и ограничений провайдеров; запрещённый контент не реализуется.

### 3. Параллельные технические потоки

- Motion Transfer: типизированные контракты и математическая основа могут развиваться параллельно. Реальный ingest видео, pose estimation, skeleton mapping, preview и renderer integration не считаются готовыми.
- CI/инфраструктура: восстановить достоверный запуск проверок и диагностику Windows jobs.
- Persistence/revision: сохранить сценарии, выбор, редакции и версии проектов до перехода к storyboard.
- Research/fact-check: определить и реализовать проверку фактов/источников для сценариев.
- UI и end-to-end: подключать после стабилизации контрактов этапов, не объявляя модуль готовым по наличию API.

### 4. Правила статусов и качества

Каждый поток отражается отдельно по двум шкалам:
- **Реализация** — доля требуемого функционала, присутствующая в исходниках.
- **Проверено** — доля функционала, подтверждённая выполненными автоматическими тестами, интеграционными проверками или реальным runtime acceptance.

Написанные тесты не равны пройденным тестам. Наличие render worker/queue не равно подтверждённому созданию корректного MP4. PR остаётся Draft, пока не пройдены относящиеся к нему проверки и не выполнен review. Не сливать PR на основании только наличия кода.

### 5. Состояние на дату актуализации

| Поток | Реализация (оценка) | Проверено | Фактическое состояние |
|---|---:|---:|---|
| Анализ темы и сценарные концепции (PR #63) | 65–70% | 0% подтверждено | Код и тесты добавлены; запуск тестов не подтверждён |
| Выбор и редактура сценария (PR #63) | 60% | 0% подтверждено | API выбора/редактуры добавлены; persistence/version history не закрыты |
| Завершение этапа сценариев | 54% | 0% подтверждено | Оценка этапа, не acceptance |
| Motion Transfer contracts (PR #62) | 25% | 0% подтверждено | Контракты/интерполяция добавлены; видео ingest и интеграции отсутствуют |
| Storyboard | Не оценено отдельно | 0% | Следующий основной этап; не начинать до закрытия сценарного этапа |
| Adult Video Studio mode | Архитектурно зафиксировано | 0% | Требуются mode/profile contracts, изоляция и policy tests |
| Windows end-to-end | Не подтверждено | 0% | ПК Shishkin_TN был Offline при последней проверке |
| CI | Блокер | Не подтверждено | Последние runs #52509058220 и #52509058109 завершились failure; jobs вернули steps=null. Это не позволяет утверждать, что pytest запускался или упал |

Проценты — рабочая оценка объёма реализации, а не измеренная тестовая готовность. Пересматривать их после аудита кода и появления воспроизводимых проверок.

### 6. Открытые PR

- PR #63 — [Video Agent: separate topic analysis and scenario writing from storyboarding](https://github.com/tamertim2013-del/oleg-assistant/pull/63), Draft, не сливать.
- PR #62 — [Video Agent: motion-reference transfer contracts](https://github.com/tamertim2013-del/oleg-assistant/pull/62), Draft, не сливать.

### 7. Ближайшая последовательность работ

1. Разобрать причину CI failure до выполнения job steps; добиться видимых логов и реального запуска тестов.
2. Проверить downstream consumers контрактов PR #63 и сериализацию/сохранение выбранного сценария.
3. Довести сценарный этап: persistence/versioning, revision workflow, research/fact-check и UI contract.
4. Выполнить unit/integration tests, затем реальный вызов Ollama и Windows acceptance при подключении ПК.
5. Закрыть критерии приёмки сценарного этапа.
6. Только после этого перейти к storyboard. Motion Transfer contracts и CI могут продвигаться параллельно.
7. Затем последовательно интегрировать Standard Video и Adult Video Studio mode в общий движок с изоляцией.

### Что осталось до полноценного MVP

- Завершить и проверить все стадии сценарного workflow.
- Реализовать storyboard и визуальные ассеты.
- Подтвердить реальную генерацию/анимацию и MP4 render.
- Подключить озвучку, музыку, субтитры, монтаж и экспорт.
- Реализовать устойчивую очередь, resume/retry и историю проектов.
- Реализовать Motion Transfer end-to-end.
- Встроить Standard и Adult режимы с изоляцией и policy enforcement.
- Подключить интерфейс Video Agent, выполнить Windows end-to-end acceptance.
- Подключить модуль к единому оркестратору сборки/обновления Олега.

## EN

### Development order

Video Agent is the first specialized-agent priority. Work proceeds through gated stages: (1) topic planning and scenario options; (2) storyboard only after a scenario is selected and the scenario stage is accepted; (3) visual direction and output settings; (4) asset production, animation, voice, music and editing; (5) real rendering, QA and export; (6) UI integration and Windows end-to-end acceptance.

Independent engineering tracks may proceed in parallel only when they do not bypass the user's stage order.

### Modes

Video Agent is one agent with a shared production engine. It contains Standard Video and Adult Video Studio (18+) as specialized modes, not separate autonomous agents. Shared supported services may be reused, while project data, settings, history, libraries and policy boundaries remain isolated. Adult mode must not affect Standard Video. Provider policies and content restrictions must be enforced.

### Status discipline

Track implementation and verified completion separately. Authored tests are not passed tests. A render worker or queue in source is not proof of a valid MP4. Keep PRs in Draft until relevant checks and review pass.

### Current state

- PR #63: topic analysis, three scenario concepts, selection/revision APIs and a storyboard gate are present in source. Tests are authored but execution is unconfirmed. Scenario-stage implementation estimate: 54%; verified: 0%.
- PR #62: Motion Transfer contracts and interpolation are present; video ingest, pose estimation, skeleton mapping, preview and renderer integration remain open. Tests are authored but execution is unconfirmed.
- Latest CI runs #52509058220 and #52509058109 failed with jobs reporting `steps=null`; this does not establish a pytest failure.
- Windows end-to-end acceptance is pending because the remote PC was offline at the latest check.
- Storyboard is the next main stage, but remains gated on scenario-stage acceptance.

### Immediate next steps

1. Diagnose CI failures before job steps and restore actionable logs.
2. Audit PR #63 downstream consumers and scenario persistence/versioning.
3. Complete revision, research/fact-check and UI contracts for the scenario stage.
4. Run tests, real Ollama generation and Windows acceptance when the PC is online.
5. Accept the scenario stage before starting storyboard.
6. Continue Motion Transfer contracts and CI work in parallel without changing the stage order.
