# EngineManager lifecycle implementation / Реализация жизненного цикла EngineManager

**Branch / Ветка:** `dev/4.2.0-dev25-architecture-hardening`  
**Status / Статус:** isolated preparation against published dev23 / изолированная подготовка на базе опубликованной dev23.

## Existing contract reused / Использован существующий контракт

The implementation extends the existing `Engine`, `EngineManifest`, `EngineHealth` and `EngineState` abstractions. It does not create a parallel engine API or a second task dispatcher.

Реализация использует существующие абстракции `Engine`, `EngineManifest`, `EngineHealth` и `EngineState`. Параллельный API движков и второй диспетчер задач не создаются.

## Contract version / Версия контракта

The Python `ENGINE_API_VERSION` constant is aligned to manifest schema API `1.1`; a regression test asserts the default. / Константа Python `ENGINE_API_VERSION` синхронизирована с API `1.1` схемы манифеста; добавлен regression test для значения по умолчанию.

## Lifecycle guarantees / Гарантии жизненного цикла

- Repeated start on a running engine is idempotent.
- Start while starting/stopping is rejected without concurrent adapter calls.
- Optional startup/health failures are represented as degraded; required engine failures remain failed.
- Stop runs outside the caller/UI thread and is bounded by the caller's wait timeout.
- A stop timeout returns false and leaves the state at stopping; it never reports a stopped engine while adapter shutdown is still running.
- A stop exception is surfaced as degraded for optional engines or failed for required engines.
- Health refresh cannot overwrite a concurrent stopping/stopped transition.
- Diagnostics are bounded before being exposed in status/event payloads.

- Повторный запуск работающего движка идемпотентен.
- Запуск во время starting/stopping отклоняется без конкурентных вызовов адаптера.
- Ошибки запуска/health optional-движка отображаются как degraded; сбой required-движка — как failed.
- Остановка выполняется вне потока вызывающего/UI-потока и ограничена временем ожидания.
- Тайм-аут остановки возвращает false и сохраняет состояние stopping; менеджер не объявляет движок остановленным, пока адаптер действительно не завершил остановку.
- Ошибка остановки отображается как degraded для optional и failed для required.
- Поздний health check не может перезаписать конкурентный переход в stopping/stopped.
- Диагностика ограничивается перед публикацией в статусах и событиях.

## Security boundary / Граница безопасности

Registration is not authorization. The manager only starts/stops trusted adapters created by application code. It does not invoke capabilities or grant permissions. All user-visible operations remain routed through ToolRegistry/SecurityManager and the central task dispatcher.

Регистрация не является разрешением. Менеджер запускает и останавливает только доверенные адаптеры, созданные кодом приложения. Он не вызывает capabilities и не выдаёт права. Все пользовательские операции по-прежнему проходят через ToolRegistry/SecurityManager и единый диспетчер задач.

## Files / Файлы

- `app/core/engine_manager.py`
- `tests/test_engine_manager.py`

## Verification boundary / Граница проверки

The changes are committed as source preparation only. They have not been executed in the user's Windows environment, merged with unpublished dev24, or validated in a packaged executable. Run focused tests and full regression after importing the actual dev24 source.

Изменения опубликованы только как подготовка исходников. Они не запускались в Windows-среде пользователя, не объединены с неопубликованным dev24 и не проверены в EXE. После импорта фактического dev24 необходимо выполнить focused tests и полный regression suite.
