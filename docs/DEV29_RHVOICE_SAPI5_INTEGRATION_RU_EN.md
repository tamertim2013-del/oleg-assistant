# RHVoice SAPI5 speech output / Озвучивание RHVoice SAPI5

## RU — Реализация и проверка

В локальной рабочей ветке DEV29 активный путь озвучивания изменён на **RHVoice SAPI5 → Piper Dmitri**. Переключатель озвучивания ответов в интерфейсе сохранён. Silero остаётся экспериментальным worker и не запускается в обычном пути.

### Адаптер
- RHVoice вызывается через отдельный процесс Windows PowerShell в режиме STA и SAPI5 COM.
- Код worker статический, передаётся PowerShell через `-EncodedCommand`; текст и путь WAV передаются отдельно как UTF-8 JSON через stdin.
- Worker выбирает только токен с RHVoice в описании/ID и русским LCID `0419`.
- Синтез ограничен 90 секундами на фрагмент. `stop()` завершает активный дочерний процесс и останавливает воспроизведение.
- При отсутствии голоса или ошибке синтеза оставшиеся фрагменты автоматически озвучиваются существующим локальным Piper Dmitri.
- Установщик и голосовые данные не встраиваются в EXE.

### Установщик и безопасность
- Использован прямой URL, опубликованный в официальной документации RHVoice: [Aleksandr SAPI5 4.2.2010.15](https://rhvoice.eu-central-1.linodeobjects.com/RHVoice-voice-Russian-Aleksandr-v4.2.2010.15-setup.exe).
- Локальный файл: `artifacts_dev29/rhvoice/RHVoice-voice-Russian-Aleksandr-v4.2.2010.15-setup.exe`.
- SHA-256: `97EC3261BE71DAC08DF26E3F9A9AF72A4013F9D16C7041CDDF374BCEE461BB42`.
- Authenticode: `NotSigned`; официальная страница бинарных пакетов не публикует checksum для этого файла. Windows Defender custom scan завершился без обнаруженных угроз (0 записей угроз).
- Запуск установщика запросил elevation через UAC, но Windows вернула ошибку «операция отменена пользователем». В SAPI5 RHVoice не появился; установка не выполнена и повторно не запускается без нового явного подтверждения.
- Не устанавливать пакет повторно и не менять системные политики. Если Windows показывает запрос UAC для этого установщика, пользователь должен подтвердить его локально; автоматическое одобрение UAC не выполняется.

### Проверки
- Локально: `py -3.12 -m pytest tests/test_speech_output.py -q` — **10 passed** после добавления адаптера и mocked tests.
- Реальная генерация WAV через RHVoice, выбор голоса, качество звучания, cancellation и playback в frozen EXE остаются pending до подтверждённой установки.
- Piper Dmitri уже присутствует в `%LOCALAPPDATA%\\OlegAssistant\\models\\piper\\ru_RU-dmitri-medium.onnx`. Реальный fallback smoke test создал WAV 22 050 Hz / mono / 16-bit длительностью 3,924 с; воспроизведение через `sounddevice` на Realtek Audio завершилось успешно. Затем полный `SpeechOutput.speak()` с отсутствующим RHVoice сам переключился на Piper и проиграл короткую русскую фразу; `last_backend=Piper · CPU`.

## EN — Implementation and validation

The active speech-output path in the local DEV29 worktree is now **RHVoice SAPI5 → Piper Dmitri**. The UI speech-output toggle is preserved. Silero remains an experimental worker and is not launched by the normal path.

### Adapter
- RHVoice is invoked through a separate Windows PowerShell process in STA mode using SAPI5 COM.
- The worker code is static and passed with `-EncodedCommand`; text and WAV path are sent separately as UTF-8 JSON over stdin.
- The worker selects only a token whose description/ID contains RHVoice and whose language LCID is Russian `0419`.
- Synthesis is limited to 90 seconds per chunk. `stop()` terminates the active child process and stops playback.
- If the voice is unavailable or synthesis fails, remaining chunks automatically fall back to the existing local Piper Dmitri voice.
- The installer and voice data are not bundled into the EXE.

### Installer and security
- Downloaded from the direct URL listed in the official RHVoice documentation: [Aleksandr SAPI5 4.2.2010.15](https://rhvoice.eu-central-1.linodeobjects.com/RHVoice-voice-Russian-Aleksandr-v4.2.2010.15-setup.exe).
- Local file: `artifacts_dev29/rhvoice/RHVoice-voice-Russian-Aleksandr-v4.2.2010.15-setup.exe`.
- SHA-256: `97EC3261BE71DAC08DF26E3F9A9AF72A4013F9D16C7041CDDF374BCEE461BB42`.
- Authenticode: `NotSigned`; the official binary page does not publish a checksum for this file. Windows Defender custom scan completed with no detected threats (0 threat records).
- Running the installer requested UAC elevation, but Windows returned an “operation cancelled by the user” error. RHVoice did not appear in SAPI5 enumeration; installation did not complete and will not be retried without fresh explicit approval.
- Do not retry installation or change system policies blindly. If Windows shows a UAC prompt for this installer, the user must approve it locally; UAC approval is never automated.

### Tests
- Local: `py -3.12 -m pytest tests/test_speech_output.py -q` — **10 passed** after adding the adapter and mocked tests.
- Real RHVoice WAV generation, voice selection, speech quality, cancellation and frozen-EXE playback remain pending until installation is confirmed.
- Piper Dmitri is already present at `%LOCALAPPDATA%\\OlegAssistant\\models\\piper\\ru_RU-dmitri-medium.onnx`. A real fallback smoke test generated a 22,050 Hz / mono / 16-bit WAV of 3.924 seconds; playback through `sounddevice` on Realtek Audio completed successfully. The full `SpeechOutput.speak()` path then detected missing RHVoice, automatically switched to Piper and played a short Russian phrase; `last_backend=Piper · CPU`.

## Official upstream references / Официальные источники

- [RHVoice prebuilt Windows SAPI5 binaries](https://github.com/RHVoice/RHVoice/blob/master/doc/en/Binaries.md)
- [RHVoice Windows installation guidance](https://rhvoice.org/installation/)
- [RHVoice synthesis method and supported platforms](https://github.com/RHVoice/RHVoice)
