# Speech Studio voice-engine audit / Аудит Speech Studio как голосового движка

**Date / Дата:** 2026-12-27  
**Repository reviewed / Проверенный репозиторий:** [timoncool/speech-studio](https://github.com/timoncool/speech-studio)  
**Reviewed release / Проверенный релиз:** [v0.6.0](https://github.com/timoncool/speech-studio/releases/tag/v0.6.0), published 2026-12-10  
**Target / Целевой проект:** Oleg Assistant

---

## RU — Результат аудита

### 1. Краткий вывод

Speech Studio — перспективная готовая локальная голосовая подсистема, а не только TTS-обёртка. Она объединяет:

- Speech: синтез, клонирование и дизайн голоса, проекты, диалоги, озвучку книг и экспорт;
- Listening: ASR, таймкоды слов, разделение говорящих, субтитры и проверку озвучки по исходному тексту;
- Live: голосовой диалог с AI-агентом;
- MCP Streamable HTTP и OpenAI-compatible Audio API.

**Решение:** одобрить как исследуемый внешний voice backend и источник архитектурных решений. Не включать в обязательную поставку Олега и не устанавливать на основную машину без отдельного аппаратного пилота. Для Олега сохранить собственный EngineManager, permission gate, fallback и lifecycle; Speech Studio должен быть необязательным адаптером, а не вторым оркестратором.

### 2. Совместимость с текущим ПК

Проверка подключённого ПК 2026-12-27 показала:

- GPU: NVIDIA GeForce RTX 2060, 4 GB VRAM;
- RAM: 16 GB;
- Speech Studio README указывает NVIDIA-карту минимум с 8 GB VRAM как системное требование.

Следовательно, текущая конфигурация ниже заявленного требования. Это не доказывает, что приложение вообще не запустится: в проекте упоминаются CPU/Vulkan варианты, но они не являются подтверждённым режимом для этой машины. Нельзя обещать стабильную работу Qwen3-TTS, Audio8 или других тяжёлых движков без отдельного теста. Само приложение пока не подтверждено установленным: оно не обнаружено в проверенных стандартных каталогах установки, Start Menu и среди запущенных процессов; переносная копия в произвольной папке этим поиском не исключается.

**Рекомендация:** не скачивать сразу полный набор моделей (README оценивает стандартный набор примерно в 9 GB). Сначала — отдельный portable-пилот, контроль SHA-256/подписи, telemetry opt-out, проверка запуска и одного малого движка. Затем отдельно измерить VRAM/RAM, скорость и качество русского синтеза. Не запускать одновременно тяжёлые движки с другими GPU-задачами Олега.

### 3. Архитектура и возможности

Репозиторий описывает нативное приложение Tauri 2 + Rust + C++/ONNX/GGUF, без Python runtime внутри приложения. Windows — основная платформа; Linux и macOS в README обозначены как экспериментальные варианты.

В релизе 0.6.0 подтверждены release notes:
- Qwen3-TTS перенесён на audio.cpp, добавлены CUDA performance build и кэш voice prompt;
- обновлены ONNX Runtime, audio.cpp и другие компоненты;
- каталог моделей/движков подписывается и проверяется через minisign; файлы моделей сверяются с закреплёнными SHA-256;
- есть Windows installer и portable ZIP, SHA256SUMS.txt, а также .sig для установщика.

Это хорошие практики поставки, но проверка исходников не равна независимому security audit или запуску бинарника на целевом ПК.

### 4. Голосовые модели: что рассматривать

| Движок | Сильные стороны | Лицензия / ограничения | Решение для Олега |
|---|---|---|---|
| Qwen3-TTS 1.7B | Русский, streaming, voice cloning, VoiceDesign, управление речью инструкцией; модельная линейка указывает 10 языков | Официальный Qwen3-TTS repo и модельные карточки указывают Apache-2.0; проверять лицензию конкретных весов и вспомогательных компонентов | **Первый кандидат для сравнительного теста** |
| Supertonic 3 | Небольшой размер и быстрый синтез; в Speech Studio указано около 1 GB VRAM в опубликованном бенчмарке | Отдельно проверить поддержку русского и лицензию конкретных весов | Кандидат на low-resource fallback только после проверки русского |
| Audio8 TTS | В Speech Studio заявлены 23 языка, клонирование и около 2 GB VRAM в опубликованном бенчмарке | Модельная лицензия в рамках этого аудита не подтверждена | Не включать в коммерчески ориентированный default до проверки лицензии |
| Fish Audio Drama 3 | Эмоциональная речь, несколько персонажей, выразительная генерация | Fish Audio Community License v1.0: коммерческое использование разрешено на ограниченных условиях при годовой выручке ниже USD 500,000; Hosted TTS/voice-cloning/inference service требует отдельного письменного разрешения. Клонирование реального человека без согласия запрещено | Не делать базовой моделью продукта; использовать только после отдельной юридической проверки |
| Higgs Audio v3 | Клонирование, эмоции, звуковые элементы | Research and Non-Commercial License; production/revenue-generating use требует отдельной коммерческой лицензии | Не использовать как коммерческий default |
| VoxCPM | В lib.rs Speech Studio присутствует комментарий об экспериментальном native VoxCPM adapter, но он не опубликован в production engine catalog | Наличие комментария не доказывает готовую или поддерживаемую интеграцию VoxCPM2 | Не считать доступным движком Speech Studio |

Публичные цифры Speech Studio для Qwen3-TTS — около 2.2 GB загрузки и 3.1 GB VRAM на RTX 4090 в конкретном опубликованном бенчмарке. Это не гарантия требований на RTX 2060 4 GB: свободная память, CUDA runtime, дисплей и другие процессы меняют реальную доступность.

### 5. MCP/API и интеграционная поверхность

Speech Studio при открытом окне поднимает MCP Streamable HTTP на:

- http://127.0.0.1:8797/mcp

И предоставляет OpenAI-compatible API на том же локальном сервисе:

- POST /v1/audio/speech
- POST /v1/audio/transcriptions
- GET /v1/models

MCP-каталог содержит read tools, synthesis, recognition, project operations, voice library, settings, model downloads, key management и UI controls. Результаты аудио возвращаются как локальные пути в agent-files; README skill указывает, что файлы хранятся там один день. Олегу потребуется копировать нужные артефакты в собственное управляемое хранилище и записывать происхождение/хэш.

### 6. Безопасность — обязательные ограничения интеграции

**Положительные свойства, подтверждённые исходниками и документацией:**
- сервер привязывается к IPv4 loopback 127.0.0.1, а не ко всем сетевым интерфейсам;
- middleware проверяет Host и Origin, включая защиту от DNS rebinding;
- CORS разрешает локальные источники;
- в MCP skill заявлено, что агент не может самостоятельно включить обычную Live microphone session или начать voice recording; пользователь запускает запись из окна;
- key-status инструменты возвращают наличие/источник ключа, а не сам секрет;
- ключ OpenAI-compatible API может быть обязательным для внешних программ;
- скачиваемые компоненты проверяются по закреплённым SHA-256, удалённый каталог подписан.

**Ограничения, которые нельзя игнорировать:**
- MCP handler не показывает отдельной bearer-authentication проверки для /mcp; MCP защищён прежде всего loopback binding и Host/Origin guard. Поэтому любой процесс, который уже может обращаться к localhost на этой машине, потенциально может вызывать MCP tools. Это не межпользовательская граница безопасности и не замена Oleg permission gate.
- tools/list отдаёт readOnlyHint, destructiveHint, openWorldHint и idempotentHint. Это MCP annotations/подсказки клиенту, а не самостоятельный механизм авторизации. Сам MCP handler находит tool и передаёт его в общий executor; Олег не должен считать эти hints enforcement.
- Каталог MCP включает операции удаления, замены текста, изменения настроек, загрузки/удаления моделей, управления API keys, скачивания по URL и UI automation. Не выдавать агенту весь каталог без фильтра.
- Программный доступ к cloud tools и key-management требует отдельной проверки. Нельзя полагаться только на подтверждения в интерфейсе Speech Studio: внешнее приложение должно иметь собственные разрешения и лимиты.
- Анонимная статистика включена по умолчанию в first-run checkbox. Документация говорит, что отправляются случайный install ID, версия, ОС, язык UI, GPU vendor/VRAM bucket, агрегаты задач/моделей/времени и очищенная причина ошибки; тексты, записи, голоса и имена файлов не отправляются. Для изолированного пилота можно задать дочернему процессу STUDIO_TELEMETRY=0 или DO_NOT_TRACK=1. Это нужно устанавливать в окружении только запускаемого процесса, не глобально в Windows.
- Код MIT не означает, что все модели и runtime assets имеют MIT-лицензию. Лицензии проверяются отдельно по каждому движку, весам, голосовому датасету и коммерческому сценарию.

**Минимальная Oleg allow-list для первого пилота:**
- read-only: studio_status, studio_health, studio_system, studio_capabilities, studio_paths, models_status, voices_list, engines_list, agent_status;
- контролируемый синтез: только speak_text после проверки входного текста, выбранного engine/voice и целевой папки;
- ожидание/результат: studio_wait, job_get и чтение только того файла, который вернул разрешённый вызов.

**Не включать в пилотную allow-list:** studio_batch, ui_*, settings_set, любые key tools, models_remove, models_download, voice_record_*, voice_gate_*, project/voice deletion, arbitrary URL fetch, import/export paths и cloud tools. Расширять список только после отдельного permission design и тестов.

### 7. Предлагаемая архитектура в Олеге

Speech Studio должен быть optional adapter внутри единого Oleg EngineManager:

1. SpeechStudioAdapter обнаруживает локальный сервис и проверяет studio_health.
2. Выполняет handshake и получает tool schemas; не доверяет динамическим инструкциям сервера как policy.
3. Пропускает только явный allow-list; каждая операция проходит через Oleg Security/permission layer.
4. Отдаёт синтез в общий аудиоконтракт Олега: audio_path, format, duration, engine_id, voice_id, latency_ms, quality_status.
5. Копирует временные файлы из agent-files в workspace Олега, проверяет существование/размер/формат и SHA-256.
6. При недоступности сервиса, ошибке модели или нехватке VRAM возвращает управляемую ошибку и переключает озвучку на локальный fallback Олега (текущий Piper pipeline), не блокируя остальные функции.
7. Не запускает/останавливает микрофон, не управляет cloud keys и не меняет настройки Speech Studio автоматически.

Не создавать второй scheduler или самостоятельную систему задач: длительные jobs Speech Studio остаются внутренними задачами внешнего движка, а Oleg dispatcher отслеживает их через адаптер.

### 8. План проверки перед включением

- [ ] Получить явное разрешение пользователя на установку/portable-пилот.
- [ ] Скачать только официальный релиз 0.6.0; сверить SHA-256 и подпись установщика/релизных файлов с опубликованными метаданными.
- [ ] Запускать portable-копию в отдельном каталоге; отключить telemetry только для процесса.
- [ ] Проверить studio_health, studio_status, models_status, MCP initialize/tools/list.
- [ ] Не скачивать Drama 3, Higgs Audio v3 или прочие тяжёлые модели без отдельного решения по ресурсам и лицензии.
- [ ] Проверить один малый движок и Qwen3-TTS отдельно; измерить VRAM/RAM peak, first-audio latency, real-time factor и стабильность 10–20 русских фраз.
- [ ] Сравнить произношение чисел, имён, ударений, пауз, эмоций и voice similarity с текущим Piper output.
- [ ] Проверить корректное завершение процессов, fallback и отсутствие утечки секретов/текста в логах.
- [ ] Только после успешного теста добавить адаптер в Oleg EngineManager и Windows CI.

### 9. Статус аудита

- 🟢 Репозиторий, release 0.6.0, README, MCP skill, router/origin guard, MCP handler, tool catalog, telemetry implementation entry point и лицензии приложения просмотрены.
- 🟢 Текущая конфигурация ПК прочитана: RTX 2060 4 GB / RAM 16 GB.
- 🟢 Ограничения loopback/Host/Origin, MCP annotations и микрофона зафиксированы.
- 🟡 Portable-пилот и проверка реального запуска не выполнены.
- 🟡 Сравнительный тест качества/скорости русской речи не выполнен.
- 🟡 SpeechStudioAdapter в код Олега не реализован.
- 🟡 Лицензии всех дополнительных моделей/голосовых датасетов не проверены.

**Итог:** Speech Studio — сильный кандидат на optional local voice backend, но текущая видеокарта ниже официального требования. Наиболее перспективный отдельный модельный кандидат — Qwen3-TTS (Apache-2.0, русский язык), однако его работа на RTX 2060 4 GB пока не подтверждена. Не объявлять интеграцию готовой до portable-пилота и E2E-проверок.

---

## EN — Audit result

### 1. Executive summary

Speech Studio is a promising local voice subsystem, not merely a TTS wrapper. It combines:

- Speech: synthesis, voice cloning/design, projects, dialogue, audiobook voicing and export;
- Listening: ASR, word timestamps, speaker diarization, subtitles and reference-based voicing checks;
- Live: voice conversations with an AI agent;
- MCP Streamable HTTP and an OpenAI-compatible Audio API.

**Decision:** approve it as an external voice backend candidate and an architectural reference. Do not make it a required Oleg dependency or install it on the primary machine without a separate hardware pilot. Oleg must retain its own EngineManager, permission gate, fallback and lifecycle. Speech Studio should be an optional adapter, not a second orchestrator.

### 2. Current PC compatibility

A read-only check of the connected PC on 2026-12-27 reported:

- GPU: NVIDIA GeForce RTX 2060, 4 GB VRAM;
- RAM: 16 GB;
- Speech Studio README lists an NVIDIA GPU with at least 8 GB VRAM as its system requirement.

The current machine is therefore below the stated requirement. This does not prove that the application cannot start at all: the project mentions CPU/Vulkan variants, but those are not a verified configuration for this machine. Stable Qwen3-TTS, Audio8 or other heavy-engine operation must not be promised without a dedicated test. The app was not found in the standard installation directories, Start Menu or running-process list; this does not rule out a portable copy in an arbitrary folder.

**Recommendation:** do not immediately download the full model set (the README estimates about 9 GB for the default set). Start with an isolated portable pilot, verify SHA-256/signatures, disable telemetry for that process, and test startup plus one small engine. Then measure VRAM/RAM, speed and Russian speech quality. Avoid running heavy engines concurrently with Oleg GPU workloads.

### 3. Architecture and capabilities

The repository describes a native Tauri 2 + Rust + C++/ONNX/GGUF application with no embedded Python runtime. Windows is the primary platform; Linux and macOS are labelled experimental in the README.

Release 0.6.0 notes confirm:
- Qwen3-TTS moved to audio.cpp with a CUDA performance build and voice-prompt cache;
- ONNX Runtime, audio.cpp and other components were updated;
- the model/engine catalogue is signed and verified through minisign; model downloads are checked against pinned SHA-256 values;
- Windows installer and portable ZIP are published, together with SHA256SUMS.txt and a .sig file for the installer.

These are good supply-chain practices, but source inspection is not an independent security audit or a binary execution test on the target PC.

### 4. Voice models to consider

| Engine | Strengths | License / limitations | Oleg decision |
|---|---|---|---|
| Qwen3-TTS 1.7B | Russian, streaming, voice cloning, VoiceDesign and instruction-based speech control; model family lists 10 languages | Official Qwen3-TTS repository/model cards state Apache-2.0; verify the exact weights and auxiliary components | **First candidate for comparative testing** |
| Supertonic 3 | Small and fast; Speech Studio's published benchmark lists about 1 GB VRAM | Verify Russian support and the exact weights' license separately | Low-resource fallback candidate only after Russian validation |
| Audio8 TTS | Speech Studio claims 23 languages, cloning and about 2 GB VRAM in its published benchmark | Model license not verified in this audit | Do not make it a commercial default before license review |
| Fish Audio Drama 3 | Expressive speech, multiple characters, performance-oriented generation | Fish Audio Community License v1.0 allows commercial use only under specified conditions below USD 500,000 annual revenue; hosted TTS/voice-cloning/inference services require a separate written license. Cloning a real person without consent is prohibited | Do not make it the product default; legal review required |
| Higgs Audio v3 | Cloning, emotion and sound elements | Research and Non-Commercial License; production/revenue-generating use requires a separate commercial license | Do not use as a commercial default |
| VoxCPM | Speech Studio's lib.rs contains a comment about an experimental native VoxCPM adapter, but it is not exposed in the production engine catalog | A source comment does not prove a ready or supported VoxCPM2 integration | Do not count it as an available Speech Studio engine |

Speech Studio publishes Qwen3-TTS figures of about 2.2 GB download and 3.1 GB VRAM on an RTX 4090 in one benchmark. This is not a guarantee for an RTX 2060 4 GB: free memory, CUDA runtime, display usage and other processes affect actual availability.

### 5. MCP/API integration surface

When the desktop window is open, Speech Studio serves MCP Streamable HTTP at:

- http://127.0.0.1:8797/mcp

It also exposes an OpenAI-compatible API on the same local service:

- POST /v1/audio/speech
- POST /v1/audio/transcriptions
- GET /v1/models

The MCP catalog includes read tools, synthesis, recognition, project operations, voice library, settings, model downloads, key management and UI controls. Audio results are returned as local paths under agent-files; the MCP skill says those files are kept for one day. Oleg must copy needed artifacts into its own managed storage and record provenance/hash.

### 6. Security — mandatory integration constraints

**Positive properties confirmed in source/docs:**
- the server binds to IPv4 loopback 127.0.0.1, not all network interfaces;
- middleware checks Host and Origin, including DNS-rebinding protection;
- CORS permits local origins;
- the MCP skill says an agent cannot independently start a normal Live microphone session or voice recording; the user starts recording from the window;
- key-status tools return whether/where a key is set, not the secret itself;
- an API key can be required for the OpenAI-compatible API;
- downloaded components are checked against pinned SHA-256 values and the remote catalogue is signed.

**Limitations that must not be ignored:**
- The MCP handler does not show a separate bearer-authentication check for /mcp; MCP is primarily protected by loopback binding and Host/Origin guard. Any process already able to connect to localhost on this machine may potentially call MCP tools. This is not an OS multi-user security boundary and does not replace Oleg's permission gate.
- tools/list returns readOnlyHint, destructiveHint, openWorldHint and idempotentHint. These are MCP annotations/client hints, not an authorization mechanism. The MCP handler resolves a tool and passes it to the shared executor; Oleg must not treat the hints as enforcement.
- The MCP catalog includes deletion, text replacement, settings changes, model downloads/removal, API-key management, URL downloads and UI automation. Do not expose the full catalog to an agent without filtering.
- Programmatic access to cloud tools and key management needs separate review. Do not rely solely on Speech Studio UI confirmations: the external application must enforce its own permissions and spending limits.
- Anonymous statistics are enabled by default through the first-run checkbox. Documentation says the report includes a random install ID, version, OS, UI language, GPU vendor/VRAM bucket, aggregate task/model/time metrics and a scrubbed failure reason; it says texts, recordings, voices and filenames are never sent. For an isolated pilot, set STUDIO_TELEMETRY=0 or DO_NOT_TRACK=1 in the child process environment. Do this for the launched process only, not globally in Windows.
- MIT application code does not mean every model/runtime asset is MIT-licensed. Check each engine, weight set, voice dataset and commercial use case separately.

**Minimum Oleg allow-list for the first pilot:**
- read-only: studio_status, studio_health, studio_system, studio_capabilities, studio_paths, models_status, voices_list, engines_list, agent_status;
- controlled synthesis: speak_text only after validating input text, selected engine/voice and output folder;
- waiting/results: studio_wait, job_get, and reading only the file returned by an approved call.

**Exclude from the pilot allow-list:** studio_batch, ui_*, settings_set, all key tools, models_remove, models_download, voice_record_*, voice_gate_*, project/voice deletion, arbitrary URL fetch, import/export paths and cloud tools. Expand only after a separate permission design and tests.

### 7. Proposed Oleg architecture

Speech Studio should be an optional adapter inside Oleg's single EngineManager:

1. SpeechStudioAdapter discovers the local service and checks studio_health.
2. It performs the handshake and reads tool schemas; server-provided instructions are never treated as policy.
3. It allows only an explicit allow-list; every operation passes through Oleg Security/permission layer.
4. It maps synthesis into Oleg's common audio contract: audio_path, format, duration, engine_id, voice_id, latency_ms, quality_status.
5. It copies temporary files from agent-files into Oleg's workspace, then checks existence, size, format and SHA-256.
6. If the service is unavailable, the model fails or VRAM is insufficient, it returns a controlled error and falls back to Oleg's local voice pipeline (current Piper pipeline), without blocking other capabilities.
7. It never starts/stops the microphone, manages cloud keys or changes Speech Studio settings automatically.

Do not create a second scheduler or task system: Speech Studio long-running jobs remain internal to the external engine, while Oleg's dispatcher tracks them through the adapter.

### 8. Validation plan before enabling

- [ ] Obtain explicit user approval for installation/portable pilot.
- [ ] Download only official release 0.6.0; verify SHA-256 and signatures against published release metadata.
- [ ] Run a portable copy in a separate directory; disable telemetry only for that process.
- [ ] Check studio_health, studio_status, models_status, MCP initialize/tools/list.
- [ ] Do not download Drama 3, Higgs Audio v3 or other heavy models without separate resource and license approval.
- [ ] Test one small engine and Qwen3-TTS separately; measure VRAM/RAM peak, first-audio latency, real-time factor and stability on 10–20 Russian phrases.
- [ ] Compare numbers, names, stress, pauses, emotion and voice similarity with current Piper output.
- [ ] Check process shutdown, fallback and that secrets/text do not leak into logs.
- [ ] Only after a successful test, add the adapter to Oleg's EngineManager and Windows CI.

### 9. Audit status

- 🟢 Repository, release 0.6.0, README, MCP skill, router/origin guard, MCP handler, tool catalog, telemetry implementation entry point and application license reviewed.
- 🟢 Current PC configuration read: RTX 2060 4 GB / RAM 16 GB.
- 🟢 Loopback/Host/Origin limits, MCP annotations and microphone restrictions recorded.
- 🟡 Portable pilot and real startup test not performed.
- 🟡 Comparative Russian speech quality/speed test not performed.
- 🟡 SpeechStudioAdapter not implemented in Oleg.
- 🟡 Licenses for all optional models/voice datasets not reviewed.

**Conclusion:** Speech Studio is a strong optional local voice backend candidate, but the current GPU is below its stated requirement. The most promising standalone model candidate is Qwen3-TTS (Apache-2.0, Russian language), but operation on an RTX 2060 4 GB remains unverified. Do not mark the integration complete before a portable pilot and end-to-end tests.

---

## Sources / Источники

- [Speech Studio repository and README](https://github.com/timoncool/speech-studio)
- [Speech Studio v0.6.0 release and assets](https://github.com/timoncool/speech-studio/releases/tag/v0.6.0)
- [Speech Studio MCP skill](https://github.com/timoncool/speech-studio/blob/main/docs/mcp-skill.md)
- [Speech Studio user guide](https://github.com/timoncool/speech-studio/blob/main/docs/USER-GUIDE.md)
- [Speech Studio origin/host guard](https://github.com/timoncool/speech-studio/blob/main/crates/speech-server/src/app/guard.rs)
- [Speech Studio MCP handler](https://github.com/timoncool/speech-studio/blob/main/crates/speech-server/src/mcp.rs)
- [Speech Studio MCP tool annotations](https://github.com/timoncool/speech-studio/blob/main/crates/speech-server/src/app/tools/catalog.rs)
- [Speech Studio telemetry integration](https://github.com/timoncool/speech-studio/blob/main/crates/speech-server/src/app/hub.rs)
- [Qwen3-TTS official repository](https://github.com/QwenLM/Qwen3-TTS)
- [Qwen3-TTS model card — VoiceDesign](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign)
- [Fish Audio Community License and explanation](https://fish.audio/ar/blog/fish-audio-drama-3/)
- [Higgs Audio v3 license notice](https://github.com/boson-ai/higgs-audio/blob/main/README.md)
