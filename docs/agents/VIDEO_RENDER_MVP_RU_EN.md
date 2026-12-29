# Integrated Video Agent render MVP / MVP рендеринга встроенного Video Agent

## RU

### Выбранный путь

Основным рендерером Олега остаётся уже подключённый `VideoEngine` на базе закреплённого git submodule `blen-labs/explainer-video`. Новый Remotion-контур не становится обязательным для MVP: он остаётся отдельным экспериментом.

### Найденная блокировка и исправление

Закреплённый upstream renderer вызывал FFmpeg с жёстко заданным `libx264`, но Windows runtime Олега специально собирается из LGPL-only FFmpeg и предоставляет `h264_mf`. Это несовместимость кодировщика: наличие FFmpeg само по себе не гарантировало успешный рендер.

`scripts/provision_video_bundle.ps1` теперь применяет идемпотентный проверяемый patch к закреплённому `film.mjs`:
- `h264_mf` получает Media Foundation quality mode и NV12 input;
- `libx264` сохраняет прежний CRF/preset режим, если он доступен;
- для NVENC и MPEG-4 предусмотрены отдельные аргументы;
- неизвестная версия исходника останавливает provisioning вместо небезопасной подмены.

Перед упаковкой приложения необходимо выполнить `scripts/provision_video_bundle.ps1 -Target Repo`: этот режим применяет patch к исходникам до сборки. Режим `-Target AppData` только проверяет наличие patch и никогда не изменяет установленный каталог приложения. Олег проверяет наличие patch до объявления Video Agent готовым. Без него runtime остаётся degraded и рендер не стартует.

### Сегментное выполнение и восстановление

Для проектов до 60 минут renderer делит таймлайн на пятиминутные сегменты. `render_plan.json` хранит отдельные результаты draft/final: статус каждого сегмента, повторное использование кэша, размер и SHA-256 артефакта, а также состояние сборки полной видеодорожки. `render_state.json` отдельно ведёт журнал этапов всего запуска. Эти механизмы реализованы в коде, но до фактического запуска smoke test их работоспособность не подтверждена.

### Контрольный рендер

Добавлен Windows smoke сценарий:
1. Проверяет submodule, Node.js 26, LGPL FFmpeg, ffprobe, Canvas и encoder patch.
2. Создаёт 5-секундный проект 1280×720 / 24 FPS без платных API и без загрузки голосовых моделей.
3. Генерирует оригинальную сцену на Canvas, с движением, текстом и сильным hook.
4. Запускает штатный безопасный pipeline: timeline → draft render → visual QA → final render → sound mix/fallback → poster → ffprobe.
5. Проверяет MP4, длительность, размер, разрешение и результат visual QA.
6. Сохраняет MP4, постер, проект и JSON-отчёт как CI artifact.

Это настоящий рендер через действующий Video Agent, не mock-файл и не Remotion demo.

### Бесплатность

- `explainer-video` — MIT.
- Node.js — бесплатный runtime.
- FFmpeg поставляется в проверенной LGPL-сборке; patch не требует GPL-кодека.
- Canvas — локальная MIT-библиотека.
- Озвучка на пользовательском ПК остаётся локальной через Piper Dmitri + Whisper Small.
- Видеорендер не использует облачные API, кредиты или подписочные квоты.

Ограничения — ресурсы ПК, время рендера, доступность локальных моделей для озвучки и аппаратного Media Foundation encoder. «Безлимитно» здесь означает отсутствие тарификации/квот сервиса, а не бесконечные вычислительные ресурсы.

### Граница приёмки

Smoke test подтверждает silent MP4 и визуальный QA на Windows runner. Он отдельно не подтверждает наличие Piper/Whisper моделей на конкретном ПК, word-level alignment, аудиомикс с голосом и пользовательскую Windows acceptance. Эти проверки идут следующим пакетом, не блокируя базовый MP4 render.

## EN

### Selected path

Oleg keeps the already-integrated `VideoEngine` based on the pinned `blen-labs/explainer-video` git submodule as its primary renderer. The separate Remotion implementation remains experimental and is not required for the MVP.

### Root cause and fix

The pinned upstream renderer hard-coded FFmpeg `libx264`, while Oleg's Windows runtime intentionally ships an LGPL-only FFmpeg build exposing `h264_mf`. Having FFmpeg installed therefore did not guarantee a successful render.

`scripts/provision_video_bundle.ps1` now applies an idempotent, source-checked patch to the pinned `film.mjs`:
- `h264_mf` uses Media Foundation quality mode and NV12 input;
- `libx264` keeps its existing CRF/preset options when available;
- NVENC and MPEG-4 receive separate argument sets;
- an unexpected upstream source revision fails closed.

Before packaging, run `scripts/provision_video_bundle.ps1 -Target Repo`; this mode patches source files before the build. The `-Target AppData` mode only verifies the patch and never mutates the installed application directory. Oleg checks for the patch before reporting the Video Agent ready. An unpatched runtime remains degraded and cannot start a render.

### Real render smoke test

A Windows smoke scenario:
1. Verifies the submodule, Node.js 26, LGPL FFmpeg, ffprobe, Canvas and encoder patch.
2. Creates a five-second 1280×720 / 24 FPS project without paid APIs or voice-model downloads.
3. Generates an original animated Canvas scene with motion, typography and an opening hook.
4. Runs the integrated safe pipeline: timeline → draft render → visual QA → final render → sound mix/fallback → poster → ffprobe.
5. Validates the MP4, duration, size, dimensions and visual QA result.
6. Uploads the MP4, poster, source project and JSON report as a CI artifact.

This is a real render through Oleg's integrated Video Agent, not a mock file or a Remotion demo.

### Free use

- `explainer-video` is MIT licensed.
- Node.js is a free runtime.
- FFmpeg is the verified LGPL build; the patch does not require a GPL codec.
- Canvas is a local MIT library.
- Narration on the user's PC remains local through Piper Dmitri + Whisper Small.
- Video rendering uses no hosted APIs, credits or subscription quotas.

The remaining limits are PC resources, render time, local voice-model availability and Media Foundation encoder support. “Unlimited” means no service metering or subscription quota, not infinite compute resources.

### Acceptance boundary

The render smoke proves silent MP4 rendering and visual QA on a Windows runner. The procedural sound smoke separately verifies scenario-bound effects/music, a narration ducking window, MP4 audio-stream muxing, and finite mean/peak levels below clipping. It does not prove subjective listening quality, voice/music masking, Piper/Whisper availability on the user's PC, word-level alignment, or user-PC Windows acceptance. These checks remain open.


## Engine consolidation and final artifact verification / Консолидация движка и проверка итогового файла

### RU
- Удалены затенявшие друг друга повторные определения методов VideoEngine. Оставлена одна каноническая реализация с сохранением отмены рендера, progress callbacks, сценарной привязки film.mjs/sound.mjs и безопасного восстановления checkpoint.
- Возвращена проверка quality preset (draft/standard/high/maximum), ошибки сегментного рендера фиксируются в render_plan.json; провал визуального QA не запускает финальный рендер.
- Финальный MP4 теперь проверяется по фактическому кодеку, разрешению, FPS, длительности и размеру файла через ffprobe. Постер обязателен и проверяется на целостность.
- Добавлены regression tests против повторных методов, нарушения static binding, неправильного профиля и подмены размера файла. Тесты написаны, но ещё не исполнены из-за инфраструктурной ошибки GitHub Actions.

### EN
- Removed shadowing duplicate VideoEngine method definitions, leaving one canonical implementation while preserving render cancellation, progress callbacks, scenario binding for film.mjs/sound.mjs and checkpoint recovery.
- Restored strict quality-preset validation (draft/standard/high/maximum); segment failures are recorded in render_plan.json, and failed visual QA prevents final rendering.
- Final MP4 is now checked through ffprobe for actual codec, dimensions, FPS, duration and file size. The poster is mandatory and validated.
- Regression tests cover duplicate methods, static binding, profile mismatch and file-size tampering. Tests are authored but not executed because GitHub Actions fails before steps start.


## Transactional runtime provisioning / Транзакционная установка runtime

### RU
- scripts/provision_video_bundle.ps1 теперь устанавливает Node.js, FFmpeg и Canvas как одну транзакцию. Сначала все три компонента скачиваются/распаковываются и проходят проверки, затем заменяются по очереди.
- Для каждой замены создаётся уникальная резервная копия, привязанная к ID транзакции. При ошибке любой последующей установки или финальной проверки выполняется rollback всех уже заменённых компонентов в обратном порядке.
- VIDEO_RUNTIME_MANIFEST_RU_EN.txt также записывается во временный файл, проверяется и включается в ту же rollback-транзакцию.
- Для нативных команд PowerShell отключён автоматический throw по stderr; вместо этого явно проверяются $LASTEXITCODE для Node, FFmpeg license/build/encoder/version probes и Canvas smoke.
- Старые runtime backups удаляются только после успешной проверки всех компонентов и manifest. До этого они сохраняются для восстановления.
- Добавлен статический regression contract test tests/test_video_runtime_provisioner_contract.py. Он проверяет структуру транзакции и rollback, но ещё не исполнялся из-за недоступного GitHub Actions runner.

### EN
- scripts/provision_video_bundle.ps1 now installs Node.js, FFmpeg and Canvas as one transaction. All three components are staged and verified before replacement begins.
- Each replacement receives a unique transaction-scoped backup. If any later installation or final verification fails, all replaced components are rolled back in reverse order.
- VIDEO_RUNTIME_MANIFEST_RU_EN.txt is written to a staging file, validated and included in the same rollback transaction.
- PowerShell native-command stderr auto-termination is disabled; $LASTEXITCODE is checked explicitly for Node, FFmpeg license/build/encoder/version probes and the Canvas smoke test.
- Previous runtime backups are removed only after every component and the manifest pass verification.
- The voice Python runtime is also built in a separate staging venv, verified by importing PyAV/faster-whisper/Piper, and only then moved into AppData. An existing incompatible venv is preserved and never overwritten.
- Голосовой Python runtime теперь также собирается в отдельной staging venv, проверяется импортами PyAV/faster-whisper/Piper и только затем атомарно переносится в AppData. Существующая несовместимая venv сохраняется и не перезаписывается.
- Added tests/test_video_runtime_provisioner_contract.py to guard the transaction/rollback structure. It is authored but has not run because GitHub Actions runners remain unavailable.
