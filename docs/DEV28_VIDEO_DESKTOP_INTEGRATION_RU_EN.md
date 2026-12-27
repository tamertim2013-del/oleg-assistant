# DEV28 — Video Agent и DeskDive / Video Agent and DeskDive

## RU — Цель

DEV28 начинает перенос интеграции двух внешних движков в актуальную линию разработки Олега. Ветка основана на `dev/4.3.0-mvp-integration`; она **не содержит автоматически исходники локальной ветки dev24**. Перенос dev24 будет отдельным сверяемым этапом после восстановления доступа к рабочему ПК.

## Уже добавлено в код

- `ManagedProcess`: безопасный запуск bundled executable через argv без shell, проверка раннего завершения, ограниченная остановка с terminate/kill.
- `DeskDiveEngine`: адаптер жизненного цикла нативного процесса DeskDive. Он явно сообщает, что MCP transport ещё не подключён; живой процесс не считается готовым desktop automation.
- `VideoRuntimeLayout` и `VideoAgentEngine`: проверка переносимых Node 26, FFmpeg, отдельного Python runtime и checkout explainer-video. Не используются абсолютные пути среды разработки.
- Unit tests для запуска/остановки процесса, отсутствующего бинарного файла и неполного Video runtime.

## Ограничения этого этапа

- DeskDive MCP stdio handshake, screenshot/UI-tree transport и безопасные action calls ещё не реализованы в этой ветке.
- Video renderer не вызывается: точный API/CLI должен быть перенесён из dev24 и подтверждён исходным кодом, а не угадан.
- Агенты пока не объявляются готовыми пользовательскими функциями и не подключены к UI/ToolRegistry.
- Нужны проверка PyInstaller datas/binaries, Windows CI, frozen EXE и последующий ручной E2E на ПК пользователя.

## Следующие этапы

1. Сверить и перенести исходники dev24.
2. Реализовать DeskDive MCP client и карту разрешённых операций.
3. Подключить Video renderer, голос, word alignment, субтитры и QA.
4. Зарегистрировать optional engines через единый EngineManager и общий dispatcher.
5. Добавить интеграционные тесты, packaging assets и release gates.

## EN — Goal

DEV28 starts bringing both external engines into Oleg's current development line. The branch is based on `dev/4.3.0-mvp-integration`; it does **not** automatically contain the unpublished local dev24 sources. Reconciliation and import of dev24 will be a separate evidence-based step once the workstation is available.

## Implemented in code

- `ManagedProcess`: safe bundled-executable launch via argv without a shell, early-exit detection, and bounded terminate/kill shutdown.
- `DeskDiveEngine`: lifecycle adapter for the native DeskDive process. It explicitly reports that MCP transport is not connected; a live process is not treated as ready desktop automation.
- `VideoRuntimeLayout` and `VideoAgentEngine`: portable preflight for Node 26, FFmpeg, a dedicated Python runtime, and the explainer-video checkout. No developer-machine absolute paths are used.
- Unit tests for process start/stop, missing executables, and incomplete Video runtime.

## Current limitations

- DeskDive MCP stdio handshake, screenshot/UI-tree transport, and safe action calls are not implemented in this branch yet.
- The video renderer is not invoked: its exact API/CLI must be imported from dev24 and verified against source rather than guessed.
- The agents are not yet user-facing features and are not wired into the UI/ToolRegistry.
- PyInstaller resources, Windows CI, frozen EXE, and manual user-PC E2E validation remain required.

## Next steps

1. Reconcile and import dev24 sources.
2. Implement the DeskDive MCP client and allow-listed operations.
3. Connect the Video renderer, voice, word alignment, subtitles, and QA.
4. Register optional engines through the single EngineManager and shared dispatcher.
5. Add integration tests, packaging assets, and release gates.
