# RHVoice SAPI5 adapter for Oleg / Адаптер RHVoice SAPI5 для Олега

**Status / Статус:** implementation candidate in GitHub; Windows installation and playback are not yet verified.
**Target / Цель:** Windows 10/11 x64, existing Oleg speech-output toggle.

## RU — Решение

Добавлен локальный адаптер озвучивания через Windows SAPI5:

1. Олег ищет установленный русский голос SAPI5 RHVoice: проверяет описание/ID токена и LCID русского языка (`0419`), чтобы случайно не выбрать установленный голос другого языка.
2. Синтез выполняется отдельным процессом Windows PowerShell через COM `SAPI.SpVoice`; текст и путь передаются JSON через stdin, а не встраиваются в PowerShell-команду.
3. WAV временно сохраняется в системной временной папке и воспроизводится существующим локальным аудиоконтуром.
4. Если RHVoice не установлен, PowerShell/SAPI5 недоступен или синтез завершается ошибкой, Олег переключается на уже предусмотренный Piper Dmitri.
5. Переключатель озвучки и остановка воспроизведения остаются частью существующего UI.

RHVoice используется как независимо установленный SAPI5-провайдер и запускается отдельным процессом. Мы не копируем его runtime в репозиторий и не связываем его с Олегом. Лицензия проекта неоднородна: README помечает репозиторий GPL-2.0, а официальный License.md указывает LGPL-2.1+ для основной библиотеки и GPL-3.0+ для комбинации с MAGE. Лицензии голосовых пакетов отличаются; например, голоса RHVoice Lab распространяются по CC BY-NC-ND 4.0. Поэтому не встраивать и не распространять runtime/голоса вместе с Олегом без отдельной проверки лицензии конкретного компонента и сценария использования. Сам RHVoice использует статистический параметрический синтез: разработчики отмечают хорошую разборчивость, но меньшую естественность по сравнению с синтезом, склеивающим фрагменты записанной речи. Это лёгкий автономный вариант, а не прямой аналог качества ElevenLabs; качество нужно сравнить на слух.

### Установка на Windows

- Использовать только официальные сборки и русские SAPI5 voice packs из [официального списка бинарных пакетов](https://github.com/RHVoice/RHVoice/blob/master/doc/ru/Binaries.md). Windows Vista+ указан как минимальная системная версия; список включает Aleksandr, Anna, Elena, Irina и другие голоса.
- Установить один русский RHVoice voice pack с поддержкой SAPI5.
- Перезапустить Олега после установки, чтобы Windows зарегистрировала новый SAPI5 token.
- Включить «Озвучивание ответов» в Олеге. Если RHVoice не найден, приложение должно продолжить работу через Piper.
- Не скачивать и не устанавливать голосовой пакет автоматически из Олега: установка системного компонента остаётся явным действием пользователя.

### Границы и безопасность

- SAPI5/COM запускается только в Windows.
- PowerShell вызывается с `-NoProfile -NonInteractive -EncodedCommand`; скрипт фиксированный, UTF-8 явно задаётся для stdin/stdout, пользовательский текст передаётся отдельно через stdin JSON. Никакой `shell=True`, произвольных команд или удалённого кода.
- Вызов синтеза ограничен таймаутом 180 секунд; stop() пытается завершить активный процесс и остановить воспроизведение.
- Аудиофайлы хранятся во временной папке и удаляются после завершения utterance.
- RHVoice — primary candidate; Piper — fallback. Наличие установленного голоса не доказывает корректное русское произношение на конкретной машине.
- Реальное качество, выбранный voice token, отмена COM-вызова, корректное закрытие процесса и работа frozen EXE требуют теста на пользовательском ПК.

### Проверки в GitHub

Добавлены изолированные тесты выбора RHVoice, fallback на Piper, не-Windows fallback, безопасной передачи текста и WAV playback seam. Они используют заглушки и **не** доказывают, что RHVoice установлен или реально воспроизводит звук.

## EN — Decision

A local Windows SAPI5 speech-output adapter is added:

1. Oleg looks for an installed Russian RHVoice SAPI5 token. It checks the token description/ID and the Russian language LCID (`0419`) to avoid selecting an installed voice for another language.
2. Synthesis runs in a separate Windows PowerShell process through COM `SAPI.SpVoice`. Text and output path are passed as JSON over stdin rather than interpolated into PowerShell source.
3. A temporary WAV is written and played through Oleg's existing local audio path.
4. If RHVoice, PowerShell or SAPI5 is unavailable, or synthesis fails, Oleg falls back to the existing Piper Dmitri backend.
5. The existing speech-output toggle and stop behavior remain in place.

RHVoice is consumed as an independently installed SAPI5 provider in a separate process. Its runtime is not copied into this repository or linked into Oleg. Licensing is layered: the repository README labels the project GPL-2.0, while the official License.md describes the core library as LGPL-2.1+ and the MAGE combination as GPL-3.0+. Voice-pack licenses differ; for example, RHVoice Lab voices are CC BY-NC-ND 4.0. Do not bundle or redistribute runtime/voices with Oleg without reviewing the exact component license and use case. RHVoice uses statistical parametric synthesis: the project describes its voices as intelligible but less natural than synthesizers that concatenate recorded speech segments. Treat it as a lightweight offline option, not an ElevenLabs-quality clone; compare the actual output by listening on the target PC.

### Windows setup

- Use only official builds and Russian SAPI5 voice packs listed in the [official binaries documentation](https://github.com/RHVoice/RHVoice/blob/master/doc/en/Binaries.md). Windows Vista+ is listed as the minimum system version.
- Install one Russian RHVoice voice pack with SAPI5 support.
- Restart Oleg after installation so Windows can register the SAPI5 token.
- Enable speech output in Oleg. If RHVoice is not found, the app should continue with Piper.
- Oleg does not download or install system voice packs automatically; installing a system component remains an explicit user action.

### Boundaries and security

- SAPI5/COM is Windows-only.
- PowerShell is started with `-NoProfile -NonInteractive -EncodedCommand`. UTF-8 is explicitly configured for stdin/stdout; the fixed script receives user text separately as JSON on stdin. No `shell=True`, arbitrary commands or remote code.
- Synthesis is bounded by a 180-second timeout; stop() attempts to terminate the active process and stop playback.
- Audio is stored in a temporary directory and removed after the utterance.
- RHVoice is the primary candidate; Piper is the fallback. An installed voice does not prove correct Russian pronunciation on a specific machine.
- Real quality, selected voice token, COM cancellation, process shutdown and frozen-EXE behavior require validation on the user's PC.

### GitHub validation

Isolated tests cover RHVoice selection, Piper fallback, non-Windows fallback, safe text transport and the WAV playback seam. They use mocks and do **not** prove RHVoice is installed or that real audio playback works.


## Sources / Источники

- [RHVoice official repository and synthesis/platform overview](https://github.com/RHVoice/RHVoice)
- [Official Windows SAPI5 binaries and Russian voice list](https://github.com/RHVoice/RHVoice/blob/master/doc/ru/Binaries.md)
- [Official licensing details](https://github.com/RHVoice/RHVoice/blob/master/doc/en/License.md)
