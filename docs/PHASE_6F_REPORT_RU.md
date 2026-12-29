# Этап 6F — межпроцессная защита активных моделей

**Статус реализации:** код и тесты добавлены; CI-проверка ожидается.  
**Дата:** 29 декабря 2026 г.  
**Ветка:** `feat/phase-6f-shared-model-coordination`  
**База:** `chatgpt/oleg-research-2026-12-26`

## Зачем нужен этап

До 6F реестр активности и блокировка выгрузки модели существовали только внутри одного процесса Python. Если одновременно запущены два экземпляра Олега, один экземпляр мог не видеть генерацию другого и принять используемую модель за простаивающую.

## Что добавлено

- Новый `ModelCoordinationStore` на SQLite с WAL и транзакциями `BEGIN IMMEDIATE`.
- Короткоживущие leases для активных моделей: идентификатор владельца, модели, lease и срок действия.
- Heartbeat автоматически продлевает lease во время долгой генерации.
- Просроченные leases удаляются при чтении и записи — аварийное завершение процесса не оставляет бессрочную блокировку.
- Освобождение lease привязано одновременно к `lease_id` и `owner_id`; другой процесс не может снять чужую защиту.
- `ModelActivityRegistry` принимает необязательный общий SQLite store. Его `active_models` объединяет локальную активность с leases всех процессов.
- `ModelLifecycleManager` уже использует `activity_registry.active_models`; поэтому он автоматически исключает из eviction модели, занятые другим экземпляром Олега.
- Ошибка чтения shared store не игнорируется: операция подготовки/eviction завершается fail-closed.
- Новый класс экспортирован из публичного пакета `oleg_core`.

## Подключение

Все процессы Олега, работающие с одним локальным Ollama endpoint, должны использовать один и тот же путь к файлу координации:

```python
from pathlib import Path

from oleg_core import ModelActivityRegistry, ModelCoordinationStore, OllamaProvider

coordination = ModelCoordinationStore(
    Path(app_data_dir) / "runtime" / "model-coordination.sqlite3"
)
activity = ModelActivityRegistry(
    coordination_store=coordination,
    lease_ttl_seconds=120,
)
provider = OllamaProvider(activity_registry=activity)
```

Файл должен находиться в локальном каталоге данных Олега, доступном всем его процессам на этом ПК. Не размещать SQLite на сетевой папке или в синхронизируемом облачном каталоге.

## Добавленные тесты

- Видимость активной модели между двумя независимыми экземплярами registry/store.
- Продление lease во время долгой операции.
- Освобождение lease после отмены корутины.
- Удаление просроченной lease и запрет её повторного продления.
- Запрет освобождения lease с чужим owner ID.
- Запрет eviction при уже активной lease.
- Атомарная блокировка новых leases на время eviction и корректное ожидание после снятия fence.
- Соблюдение timeout запроса при ожидании eviction fence; timeout передаётся в model fallback.

**Граница проверки:** тесты написаны, но не выполнены. Два запуска GitHub Actions завершились до появления шагов задания (runner/job startup failure); это не результат pytest и не подтверждение прохождения тестов. Реальная многопроцессная проверка на Windows и подключение общего пути в desktop composition root ещё не выполнены.

## Ограничения

- Координация действует только для процессов, которые используют этот registry и один и тот же файл SQLite. Прямые обращения к Ollama в обход Олега не видны.
- Этап атомарно защищает конкретную модель от одновременного начала генерации и выгрузки среди cooperating Oleg processes, но пока не создаёт глобальную межпроцессную очередь и не объединяет RAM/VRAM бюджеты нескольких процессов.
- После интеграции в composition root нужно проверить общий путь AppData, права доступа, запуск двух процессов и crash recovery.
- Lease TTL — страховка от аварийного завершения; heartbeat должен оставаться включённым на всё время использования модели.

## Следующий этап

6G — единый desktop composition root: общий provider/registry/router, постоянный calibration path, профили моделей, lifecycle/telemetry service и диагностический экран очереди/ресурсов. Затем — Windows multi-process acceptance и сборка отдельного кандидата Олега.

---

# Phase 6F — cross-process protection for active models

**Implementation status:** code and tests added; CI verification pending.  
**Date:** 2026-12-29.

This phase adds a SQLite-backed `ModelCoordinationStore` with expiring leases, owner-scoped release, WAL transactions, and heartbeat renewal. A per-model eviction fence is acquired atomically only when no active lease exists; new requests wait while that model is being unloaded. Contention timeouts are handled by the model router as candidate failures so it can try another profile. `ModelActivityRegistry` can optionally share this store across Oleg processes. Its active-model view combines local activity with all unexpired shared leases, so the existing `ModelLifecycleManager` will not evict a model currently used by another cooperating Oleg process. Coordination read failures propagate and fail closed.

All processes targeting the same local Ollama server must use the same local AppData SQLite path. The store is optional and must be wired into the desktop composition root. The file should not be placed on a network share or cloud-synced folder.

Tests cover cross-registry visibility, heartbeat renewal, cancellation cleanup, expiry pruning, owner-scoped release, refusal to evict an active model, atomic blocking of new leases during eviction, and timeout propagation while waiting for an eviction fence. They are authored but have not yet been executed by CI. Two Actions attempts failed before job steps were created; this is an infrastructure/startup failure, not a pytest result.

This phase does not provide a global cross-process generation queue, shared RAM/VRAM reservations, or visibility into direct Ollama clients that bypass Oleg. Windows multi-process acceptance and composition-root integration remain pending.

**Next:** Phase 6G — desktop composition-root integration, persistent calibration, model profiles, lifecycle/telemetry service, resource diagnostics, and Windows acceptance.
