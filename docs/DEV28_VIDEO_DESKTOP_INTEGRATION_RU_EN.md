# DEV28 — Video Agent и DeskDive / Video Agent and DeskDive

## RU — Цель

DEV28 переносит integration foundation двух внешних движков в актуальную линию разработки Олега. Ветка основана на `dev/4.3.0-mvp-integration`; она **не содержит автоматически исходники локальной ветки dev24**. Перенос dev24 будет отдельным сверяемым этапом после восстановления доступа к рабочему ПК.

## Уже добавлено в код

- `ManagedProcess`: безопасный запуск bundled executable через argv без shell, проверка раннего завершения, ограниченная остановка с terminate/kill.
- `McpStdioClient`: JSON-RPC 2.0 по MCP stdio, initialize handshake, уведомление initialized, discovery tools/list, tools/call, таймауты запросов, ограничение размера сообщений, сбор stderr и завершение процесса.
- `DeskDiveEngine`: по умолчанию запускает официальный подкомандный режим `deskdive mcp`, проверяет initialize и tools/list, разрешает только шесть известных DeskDive tools, требует execution-time authorization для `desktop_act` и перед завершением запрашивает `session_stop`, чтобы освободить ввод. Локальный Confirm DeskDive остаётся независимым барьером.
- Проверен публичный контракт DeskDive v0.5.2: Windows x64 release asset и stdio MCP transport. В этой ветке сам бинарный файл ещё не включён.
- `VideoRuntimeLayout` и `VideoAgentEngine`: проверка переносимых Node 26, FFmpeg, отдельного Python runtime и checkout explainer-video. Не используются абсолютные пути среды разработки.
- Unit tests для запуска/остановки процесса, MCP handshake, discovery/call, отказа неизвестного инструмента и неполного Video runtime.

## Ограничения этого этапа

- MCP transport реализован и проверяется fake MCP server, но DeskDive v0.5.2 binary ещё не включён в сборку и не проверен на реальном скриншоте/UI tree или физическом действии.
- Video renderer не вызывается: точный API/CLI должен быть перенесён из dev24 и подтверждён исходным кодом, а не угадан.
- Агенты пока не объявляются готовыми пользовательскими функциями и не подключены к UI/ToolRegistry/общему диспетчеру.
- Нужны проверка PyInstaller datas/binaries, Windows CI, frozen EXE и последующий ручной E2E на ПК пользователя.

## Следующие этапы

1. Сверить и перенести исходники dev24.
2. Подключить реальный DeskDive executable, проверить скриншот/UI tree и построить allow-list безопасных действий.
3. Подключить Video renderer, голос, word alignment, субтитры и QA.
4. Зарегистрировать optional engines через единый EngineManager и общий dispatcher.
5. Добавить интеграционные тесты, packaging assets и release gates.

## EN — Goal

DEV28 brings the integration foundation for both external engines into Oleg's current development line. The branch is based on `dev/4.3.0-mvp-integration`; it does **not** automatically contain the unpublished local dev24 sources. Reconciliation and import of dev24 will be a separate evidence-based step once the workstation is available.

## Implemented in code

- `ManagedProcess`: safe bundled-executable launch via argv without a shell, early-exit detection, and bounded terminate/kill shutdown.
- `McpStdioClient`: MCP stdio with JSON-RPC 2.0, initialize handshake, initialized notification, tools/list discovery, tools/call, request timeouts, message-size limits, stderr capture, and process shutdown.
- `DeskDiveEngine`: launches the official `deskdive mcp` subcommand by default, verifies initialize and tools/list, allows only six known DeskDive tools, requires execution-time authorization for `desktop_act`, and requests `session_stop` before process teardown to release input. DeskDive's local Confirm remains an independent safety barrier.
- The public DeskDive v0.5.2 contract was checked: Windows x64 release asset and stdio MCP transport. The binary itself is not bundled in this branch yet.
- `VideoRuntimeLayout` and `VideoAgentEngine`: portable preflight for Node 26, FFmpeg, a dedicated Python runtime, and the explainer-video checkout. No developer-machine absolute paths are used.
- Unit tests for process lifecycle, MCP handshake, discovery/call, rejection of unknown tools, and incomplete Video runtime.

## Current limitations

- MCP transport is implemented and tested against a fake MCP server, but the DeskDive v0.5.2 binary is not bundled in the build yet and no real screenshot/UI-tree or physical action has been verified.
- The video renderer is not invoked: its exact API/CLI must be imported from dev24 and verified against source rather than guessed.
- The agents are not yet user-facing features and are not wired into the UI/ToolRegistry/shared dispatcher.
- PyInstaller resources, Windows CI, frozen EXE, and manual user-PC E2E validation remain required.

## Next steps

1. Reconcile and import dev24 sources.
2. Connect the actual DeskDive executable, verify screenshot/UI-tree and define an allow-list of safe actions.
3. Connect the Video renderer, voice, word alignment, subtitles, and QA.
4. Register optional engines through the single EngineManager and shared dispatcher.
5. Add integration tests, packaging assets, and release gates.
