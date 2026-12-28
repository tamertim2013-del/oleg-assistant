# Oleg 4.3.0 MVP Roadmap / Дорожная карта MVP Олега 4.3.0

**Last updated / Обновлено:** 2026-12-28
**Active integration candidate / Интеграционный кандидат:** PR #19, still Draft.
**Release completion branch / Ветка подготовки RC:** feat/dev29-release-completion.

## Newly prepared release work / Новая работа по подготовке релиза

| Area / Направление | Current evidence / Подтверждение | Remaining gate / Что осталось |
|---|---|---|
| Voice output / Голосовой вывод | RHVoice SAPI5 with Piper fallback, stop support, persisted UI toggle and unit tests already exist in DEV29. | Windows SAPI5 runtime, audio device, install and manual acceptance. |
| Google Sheets | Finance sync adapter and OAuth worker exist. | User OAuth, live API validation, error/permission review. |
| Gmail and Calendar | New isolated REST adapter added on feat/dev29-release-completion: list events, create events, search message headers/snippets, create drafts. | OAuth connect flow, ToolRegistry/UI wiring, live API acceptance. Sending mail is intentionally not exposed. |
| Figma | Read-only REST metadata and allow-listed local plugin bridge exist. | Photoshop integration is not present; Figma runtime/plugin acceptance remains. Figma write actions now require one-time approval and canvas inputs are bounded. |
| Skills / Plugins | EngineManager provides explicit engine lifecycle; built-in skill packages exist. | Dynamic skill manifest/catalog UX, install/disable/update lifecycle, and permission UX remain. |
| Autonomy | Agent Runtime, persistent plan orchestration, checkpoints, dispatcher, approval gates and recovery exist. | Cross-feature E2E, cancellation/idempotency and recovery acceptance remain. |
| Android | No verified Android companion implementation is included in this branch evidence. | Mobile client implementation, build, install and device acceptance remain. |

## EN — release status

Voice output, Google Sheets, Figma bridge, EngineManager and Agent Core have meaningful implementations in DEV29. The new release-completion branch adds isolated Gmail/Calendar REST operations and hardens Figma document mutations with bounded inputs and one-time approval.

The new Google Workspace adapter tests are added but have not been run. OAuth, UI/ToolRegistry wiring, Photoshop and Android are not claimed complete. Hosted GitHub runners remain blocked before job steps; no CI success is inferred.

## RU — статус релиза

В DEV29 уже есть реализация голосового вывода, Google Sheets, Figma bridge, EngineManager и Agent Core. Новая ветка подготовки релиза добавляет изолированные REST-операции Gmail/Calendar и усиливает защиту изменений документа Figma: ограничения размеров и одноразовое подтверждение.

Тесты нового Google Workspace адаптера добавлены, но не запускались. OAuth, подключение через UI/ToolRegistry, Photoshop и Android не объявляются завершёнными. GitHub hosted runners по-прежнему не доходят до шагов job; успешный CI не заявляется.
