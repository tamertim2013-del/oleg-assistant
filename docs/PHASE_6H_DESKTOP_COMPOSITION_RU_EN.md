# Phase 6H — Desktop Core Composition / Этап 6H — подключение Core к Desktop

**Date / Дата:** 2026-12-29  
**Implementation PR / PR реализации:** [#59 — Draft](https://github.com/tamertim2013-del/oleg-assistant/pull/59)  
**Base / База:** `integration/oleg-single-branch-20261229`

## RU — Реализация

### Что подключено

- `app/bootstrap/coordination.py` создаёт единый coordination graph для desktop composition root.
- `SharedResourceStore` и `ModelCoordinationStore` используют один локальный SQLite-файл:
  `%LOCALAPPDATA%/OlegAssistant/runtime/coordination.sqlite3`.
- `CoordinatedResourceManager` резервирует RAM/VRAM/CPU одновременно в локальном процессе и в общем store.
- `CoordinatedOllamaProvider` удерживает межпроцессную model lease во время генерации; heartbeat продлевает lease, а потеря lease отменяет операцию.
- Выгрузка модели получает отдельную eviction lease. Если другой процесс использует модель, выгрузка отклоняется.
- `HardwareMonitor` обновляет локальный и общий resource budget через один адаптер.
- `ModelResourceEstimator` сохраняет калибровку в AppData.
- `ModelLifecycleManager` и `ModelRouter` создаются для выбранной в настройках модели и экспортируются через `RuntimeFoundation` / `RuntimeServices`.
- Существующие SecurityManager, Database, ToolRegistry, AgentRuntime и MobileGateway не заменяются.

### Важные границы

- Текущий desktop chat ещё использует прежний путь генерации. Новый ModelRouter доступен в composition root, но пока не подменяет chat path.
- `HardwareMonitorService` создаётся, но периодический worker ещё не запущен. Перед запросом через ModelRouter lifecycle manager делает аппаратный refresh.
- Общая координация действует только для процессов, которые используют этот общий AppData SQLite-файл и новый coordinated provider/resource manager.
- Начальный RAM/VRAM budget равен нулю до первого успешного аппаратного refresh. Это fail-closed поведение: модель не должна запускаться на непроверенном бюджете.
- Модельные лимиты по умолчанию: 4096 MiB RAM / 3072 MiB VRAM для загрузки и 1024 / 1024 MiB для inference; значения можно переопределить через настройки `model_load_ram_mb`, `model_load_vram_mb`, `model_inference_ram_mb`, `model_inference_vram_mb`.
- Автоматическое управление моделями не должно считаться активным в существующем UI до отдельного подключения его chat/agent path.

### Тесты и CI

Добавлены тесты:
- один общий SQLite path для resource/model coordination;
- связь ModelRouter, ModelLifecycleManager и CoordinatedResourceManager;
- освобождение межпроцессной model lease после генерации;
- запрет выгрузки модели, удерживаемой другим процессом.

Windows CI обновлён:
- установка `oleg_core[dev]` в Linux и Windows test jobs;
- отдельный запуск `oleg_core/tests`;
- запуск workflow для `feat/**` и PR в `integration/**`.

GitHub Actions Run для текущего feature head завершился с `failure` на Linux/Windows jobs, а build job был skipped. Логи job недоступны через GitHub (404); фактические тестовые шаги не подтверждены. Нельзя считать тесты пройденными.

## EN — Implementation

The desktop composition root now creates a shared coordination graph backed by one local AppData SQLite file. Resource reservations span the local process and cooperating Oleg processes. The coordinated Ollama adapter acquires model leases for generation, renews them with heartbeats, and blocks eviction while another process is using the model. Hardware telemetry updates the shared resource budget; model calibration is persisted in AppData. Model lifecycle and routing services are exposed through RuntimeFoundation/RuntimeServices without replacing the existing security, database, tool registry, agent runtime, or mobile gateway.

The existing desktop chat path is not yet migrated to ModelRouter. The periodic HardwareMonitorService is constructed but not started by a dedicated worker; model preparation performs a hardware refresh before routing. Coordination applies only to processes using the same local SQLite store and coordinated adapters. Initial RAM/VRAM capacity is zero until a successful telemetry refresh, intentionally failing closed.

Focused composition and cross-process lease tests were added. CI now installs and runs the separate Core test suite and includes feature/integration branch filters. The current Actions run failed on both test jobs, with the build job skipped; job logs returned 404, so test execution is unverified.
