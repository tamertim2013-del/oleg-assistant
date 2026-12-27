# Матрица приёмки dev25 / dev25 Acceptance Matrix

| ID | Проверка / Check | Ожидаемый результат / Expected result | Gate |
|---|---|---|---|
| BASE-01 | Dev24 source import | Published branch contains reviewed dev24 changes; no local work lost / Dev24 опубликован, diff проверен, локальные изменения сохранены | P0 |
| BASE-02 | Regression suite | Full test suite green; exact counts recorded / Полный набор тестов успешен, число тестов записано | P0 |
| ENG-01 | Manifest validation | Invalid/missing/incompatible manifests fail closed / Неверный или несовместимый manifest безопасно отклоняется | P1 |
| ENG-02 | Optional engine missing | Core chat, memory and task UI remain usable / Ядро, память и задачи работают при отсутствии optional engine | P1 |
| ENG-03 | Packaged path resolution | All resources resolve from PyInstaller one-folder root / Все ресурсы находятся относительно папки сборки | P1 |
| DESK-01 | Observe-only | No pointer/keyboard action occurs / Наблюдение не вызывает действий | P2 |
| DESK-02 | User input interruption | Physical input immediately pauses automation / Физический ввод немедленно приостанавливает автоматизацию | P2 |
| DESK-03 | Stale frame protection | Action is rejected or re-observed when target/frame is stale / Устаревший кадр не используется для действия | P2 |
| DESK-04 | Action verification | Post-action observation confirms intended state / Постнаблюдение подтверждает результат | P2 |
| VID-01 | Node sandbox | Generated scene cannot access network, secrets or arbitrary processes / Сценарий не имеет сети, секретов и произвольных процессов | P3 |
| VID-02 | Path containment | Reads/writes remain within approved project and asset roots / Доступ ограничен разрешёнными каталогами | P3 |
| VID-03 | Voice runtime missing | Clear degraded state and remediation, no false success / Понятная ошибка доступности, нет ложного успеха | P3 |
| VID-04 | Render QA | MP4 has expected streams/duration; SRT timestamps valid / MP4 и SRT проходят проверку метаданных | P3 |
| TASK-01 | Unified queue | Desktop/Video agents use the same dispatcher / Все агенты используют общий диспетчер | P4 |
| TASK-02 | Restart recovery | Ambiguous non-idempotent step is never blindly replayed / Неоднозначный шаг не повторяется автоматически | P4 |
| TASK-03 | Pause/resume/cancel | State transitions and checkpoints remain consistent / Состояния и checkpoints согласованы | P4 |
| TASK-04 | Dispatcher lifecycle | Start/stop/restart policy is explicit; no submit to a shut-down executor / Политика запуска, остановки и перезапуска определена; нет отправки задач в закрытый пул | P4 |
| TASK-05 | Shutdown/resource ordering | Active workers cannot use adapters after teardown; timeout is surfaced / Worker не использует адаптеры после закрытия; тайм-аут явно отображается | P4 |
| TASK-06 | Concurrency contract | Single-active-plan is enforced consistently or per-task locks are tested / Одновременность ограничена одним планом либо проверены блокировки по задачам | P4 |
| TASK-07 | Payload write safety | Concurrent disjoint-key updates do not lose data / Параллельное обновление разных ключей не теряет данные | P4 |
| E2E-01 | Video workflow | Research → script → voice → render → QA → user-approved open / Полная цепочка до проверенного артефакта | P5 |
| E2E-02 | Desktop workflow | Observe → approval → act → verify; manual input interrupts / Подтверждение, действие, проверка и прерывание вручную | P5 |
| REL-01 | Clean Windows launch | App runs from packaged folder without source checkout / Приложение запускается без исходников | P5 |
| REL-02 | Release integrity | Archive integrity, hashes, bilingual docs / Архив проверен, hashes и RU/EN документация готовы | P5 |

## Правило выпуска / Release rule

Любой провал security, runtime packaging, ambiguous-action recovery, dispatcher shutdown/lifecycle или end-to-end artifact verification блокирует релиз. Нельзя заменять этот gate зелёными unit-тестами. / Any failure in security, runtime packaging, ambiguous-action recovery, dispatcher shutdown/lifecycle or end-to-end artifact verification blocks release. Passing unit tests alone is not sufficient.

## Дополнительный аудит / Additional audit

Конкретные риски диспетчера, shutdown и конкурентной записи описаны в [DEV23 Core Audit](DEV23_CORE_AUDIT_RU_EN.md) и отслеживаются в [Issue #4](https://github.com/tamertim2013-del/oleg-assistant/issues/4). / Concrete dispatcher, shutdown and concurrent-write risks are documented in the [DEV23 Core Audit](DEV23_CORE_AUDIT_RU_EN.md) and tracked in [Issue #4](https://github.com/tamertim2013-del/oleg-assistant/issues/4).
