# Этап 6G — общий межпроцессный бюджет ресурсов

**Дата:** 29 декабря 2026 г.  
**Статус:** код и регрессионные тесты добавлены; CI и Windows-приёмка ожидаются.  
**Ветка:** `feat/phase-6g-shared-resource-budget`  
**База:** `feat/phase-6f-shared-model-coordination`

## Цель

В 6F несколько экземпляров Олега научились видеть активность одной и той же модели. Но локальные `ResourceManager` каждого процесса всё ещё считали RAM, VRAM и CPU slots независимо. Два процесса могли одновременно решить, что свободного ресурса достаточно, и превысить общий бюджет машины.

## Что добавлено

- `SharedResourceStore`: SQLite/WAL-хранилище общего бюджета и reservations RAM/VRAM/CPU.
- Атомарное выделение ресурсов в транзакции SQLite с учётом reservations всех cooperating Oleg processes.
- Общая очередь ожидания: приоритеты выше FIFO, FIFO внутри одинакового приоритета.
- Короткоживущие leases с heartbeat; после аварийного завершения reservations истекают.
- `CoordinatedResourceManager`: совместимый по основному интерфейсу адаптер над локальным `ResourceManager`, который удерживает и локальную, и общую reservation.
- Общий snapshot отражает остаток после reservations других процессов.
- Обновления аппаратного бюджета доступны всем процессам через один store.
- Отмена ожидающего запроса удаляет waiter; отмена в момент атомарного выделения очищает возможную reservation.
- Исключения и штатный выход освобождают оба уровня reservations.
- Публичные экспорты и тесты.

## Подключение

```python
from pathlib import Path

from oleg_core import (
    CoordinatedResourceManager,
    ResourceBudget,
    ResourceManager,
    SharedResourceStore,
)

database = Path(app_data_dir) / "runtime" / "resource-coordination.sqlite3"
local = ResourceManager(ResourceBudget(ram_mb=6000, vram_mb=5000, cpu_slots=8))
resources = CoordinatedResourceManager(
    local,
    SharedResourceStore(database),
    lease_ttl_seconds=120,
)
```

Все процессы на одном ПК должны использовать один локальный SQLite-файл и согласованную конфигурацию hardware monitor. При старте первый процесс инициализирует бюджет, если он ещё не сохранён. Последующие аппаратные замеры обновляют общий бюджет.

## Тесты

Добавлены сценарии:
- два независимых менеджера не могут превысить общий RAM/VRAM/CPU budget;
- общий приоритет и FIFO между процессами;
- heartbeat удерживает reservation дольше TTL;
- отменённый waiter не блокирует следующие запросы;
- обновление бюджета видно другим процессам;
- исключение освобождает локальную и общую reservation;
- запрос больше общего бюджета отклоняется типизированной ошибкой.

Тесты написаны, но пока не считаются пройденными: требуется успешный GitHub Actions run и Windows acceptance.

## Ограничения и безопасность

- Координация действует только для процессов, использующих этот адаптер и общий локальный SQLite-файл.
- Прямые Ollama-клиенты и другие приложения не резервируют ресурсы в этом store.
- Бюджет — оценка доступной для Олега ёмкости с резервами, а не аппаратная гарантия. Внешние приложения могут расходовать память после замера.
- Несогласованные/устаревшие конфигурации нескольких аппаратных мониторов могут обновлять общий budget по принципу последней записи; desktop composition root должен централизовать измерение и обновление.
- При потере heartbeat reservation истекает по TTL. Долгие операции требуют работающего heartbeat и локального диска.
- SQLite не размещать на сетевой папке или в облачной синхронизации.

## Следующее

6H — единая desktop composition root: один путь AppData, один shared store для model leases и resource reservations, один hardware telemetry publisher, единый provider/router/lifecycle. Затем — интеграция в Windows-приложение и многопроцессная проверка на реальной машине.

---

# Phase 6G — shared cross-process resource budget

Adds SQLite/WAL-backed shared RAM, VRAM, and CPU reservations across cooperating Oleg processes. The store uses atomic transactions, a priority/FIFO waiter queue, expiring reservations with heartbeat renewal, and cancellation-safe cleanup. `CoordinatedResourceManager` wraps the existing local manager and holds both local and shared reservations. Shared snapshots include reservations from all cooperating processes.

Regression tests cover cross-process overcommit prevention, priority/FIFO ordering, heartbeat, cancellation, shared budget updates, exception cleanup, and oversized requests. They are authored but not yet verified by CI or Windows acceptance.

The current hardware budget is a conservative application allowance, not a guarantee against memory use by external applications. Multiple independent telemetry publishers can overwrite the shared budget; the desktop composition root must centralize telemetry publication. Direct Ollama clients bypassing Oleg are not coordinated.

**Next:** Phase 6H — a single Windows desktop composition root with one AppData path, shared model/resource stores, one telemetry publisher, and unified provider/router/lifecycle wiring.
