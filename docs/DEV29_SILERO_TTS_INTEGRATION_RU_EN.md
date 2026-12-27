# Silero TTS integration / Интеграция Silero TTS

## RU — Решение

Silero v5 CIS Base сохранён в DEV29 как экспериментальный кандидат и отдельный worker, но больше не используется активным путём SpeechOutput. Основной кандидат для Windows — RHVoice SAPI5; резервный движок — уже установленный локальный Piper Dmitri. Silero не считается проверенным и не должен автоматически задерживать или блокировать озвучивание.

- Модель: `v5_cis_base`, русский диктор `ru_roman`.
- Лицензия весов: MIT (`LICENSE_CIS` upstream). Не подменять её лицензией основного репозитория Silero: обычные `v5_ru` checkpoints имеют другие условия.
- Ограничение: CIS Base не выполняет автоматическую расстановку ударений и разрешение омографов. В дальнейшем можно добавить Silero Stress/RUAccent; сейчас пользовательские ударения можно передавать через `+` в тексте.
- Модель хранится отдельно от EXE: `%LOCALAPPDATA%\\OlegAssistant\\models\\silero\\v5_cis_base.pt`.
- Вычислительная среда изолирована в `%LOCALAPPDATA%\\OlegAssistant\\tools\\voice-python`; используется Python 3.12 и CPU PyTorch. GPU не используется.
- Тексты и WAV остаются локально. Первичная загрузка весов требует интернета; дальнейший синтез выполняется офлайн.
- Текущий активный путь не запускает Silero; RHVoice SAPI5 → Piper Dmitri. Silero оставлен для отдельного сравнения после проверки лицензии и стабильности.

Подготовка runtime и smoke test: `powershell -ExecutionPolicy Bypass -File scripts/setup_silero_tts.ps1`.

## EN — Decision

Silero v5 CIS Base remains in DEV29 as an experimental candidate and separate worker, but it is no longer used by the active SpeechOutput path. RHVoice SAPI5 is the primary Windows candidate and the already-installed local Piper Dmitri voice is the fallback. Silero is not considered verified and must not delay or block normal speech output.

- Model: `v5_cis_base`, Russian speaker `ru_roman`.
- Model weights license: MIT (`LICENSE_CIS` upstream). Do not confuse it with the main Silero repository license: regular `v5_ru` checkpoints have different terms.
- Limitation: CIS Base does not automatically resolve Russian stress and homographs. Silero Stress/RUAccent can be evaluated later; explicit stress can currently be supplied with `+` markers.
- Model location: `%LOCALAPPDATA%\\OlegAssistant\\models\\silero\\v5_cis_base.pt` (kept outside the EXE).
- Isolated runtime: `%LOCALAPPDATA%\\OlegAssistant\\tools\\voice-python`, Python 3.12 with CPU PyTorch. CUDA is not used.
- Text and WAV files stay local. Initial model download requires internet; subsequent synthesis is offline.
- The active path does not launch Silero; it uses RHVoice SAPI5 → Piper Dmitri. Silero is retained for separate evaluation after license and stability checks.

Runtime provisioning and smoke test: `powershell -ExecutionPolicy Bypass -File scripts/setup_silero_tts.ps1`.

## Upstream references

- https://github.com/snakers4/silero-models
- https://github.com/snakers4/silero-models/blob/master/LICENSE_CIS
- https://github.com/snakers4/silero-models/blob/master/models.yml
