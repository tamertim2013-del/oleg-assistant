# Разбор OpenJarvis и решения для Олега 3.0

Дата проверки: 19.12.2026  
Исследуемый проект: https://github.com/open-jarvis/OpenJarvis  
Лицензия репозитория: Apache-2.0 (проверять лицензию каждого стороннего компонента отдельно).

## Что в OpenJarvis действительно полезно

1. **Разделение движка и агента.** Модель/движок отвечает за inference, агент — за стратегию выполнения запроса. Это позволяет менять Ollama/llama.cpp и простого агента/оркестратор независимо.
2. **Несколько режимов агента.** Простой прямой ответ не должен запускать цикл инструментов. Для задач нужны orchestrator/ReAct, а для длительных процессов — persistent operative.
3. **Память с извлечением контекста.** Сначала найти релевантные сведения, затем добавлять их к запросу; не тащить всю историю в каждый prompt.
4. **Event/trace-first архитектура.** Связывать шаги одной задачи correlation ID: маршрутизация, inference, инструменты, память, итог. По следам измерять задержку и надёжность.
5. **Проактивные Operative и Monitor Operative.** Запуск по расписанию, сохранение состояния между запусками, фиксация изменений, сжатие наблюдений и повторное извлечение контекста.
6. **Измерение производительности.** Отдельно считать latency (p50/p95) и throughput, а не субъективно объявлять модель быстрой.
7. **Реестр расширений.** Компоненты и навыки регистрируются по контракту, а не пришиваются напрямую к одному сценарию.

## Что перенесено в Олега в этой итерации

- Для Whisper Small добавлены vocabulary hints (hotwords) с именем «Олег» и названиями Figma/Ollama/OpenJarvis/yt-dlp/AutoClip/Postiz. Это улучшает подсказку декодеру для имён собственных. GigaAM остаётся основным распознавателем; hotwords применяются только к Whisper fallback, поскольку текущий ONNX API GigaAM в проекте их не предоставляет.
- В Whisper fallback явно настроен VAD с коротким порогом тишины; существующий VAD записи/автоостановки микрофона сохранён.
- Прямой inference теперь пишет в локальный журнал события начала/окончания и длительность запроса с correlation ID.
- Добавлен `TraceAnalytics`: сводка по числу измерений, средней/медианной/p95 задержке и задержке по моделям. Данные читаются из локальной SQLite; внешняя телеметрия не включена.
- Добавлены тесты для новой аналитики и сохранены существующие тесты проекта.

## Что намеренно НЕ копируется

- Весь OpenJarvis целиком: у Олега уже есть собственный PySide6/HTML UI, Windows Control, Figma Engine и security/approval слой.
- Сторонние агенты, инструменты и навыки без ревизии исходников, зависимостей, лицензии и разрешений.
- Автоматическая отправка сообщений, публикация контента, ввод паролей или необратимые действия без подтверждения.
- Always-on микрофон по умолчанию. Для постоянного прослушивания нужен отдельный opt-in режим с видимым индикатором, локальным wake-word и явной кнопкой отключения. Текущая настройка остаётся push-to-talk/voice session; TTS по-прежнему выключен.

## Важное ограничение голосового качества

Нельзя гарантировать «чёткое распознавание» одним параметром. Результат зависит от микрофона, шума, языка, модели, VAD, горячих слов и задержки CPU. Поэтому следующий шаг — локальный набор тестовых фраз пользователя (без отправки аудио наружу) и измерение WER/latency отдельно для GigaAM и Whisper. До такого теста мы не заявляем, что качество стало лучше на конкретном ПК.

## Следующие этапы OpenJarvis-inspired архитектуры

- InferenceEngine contract + health-check и fallback между Ollama/другими локальными движками.
- Agent modes: direct / tool-orchestrator / persistent operative.
- Полноценный scheduler для агентских запусков: once/interval/cron, pause/resume, persisted state, run history.
- Trace viewer и аналитика tool success/failure, p50/p95 по этапам, стоимость/ресурсы.
- Проактивные уведомления с настройками частоты и quiet hours; никакой самовольной отправки/публикации.
- Опциональный wake-word канал, включаемый пользователем отдельно.

## Ссылки на изученные материалы

- https://github.com/open-jarvis/OpenJarvis
- https://github.com/open-jarvis/OpenJarvis/blob/main/docs/architecture/overview.md
- https://github.com/open-jarvis/OpenJarvis/blob/main/docs/architecture/design-principles.md
- https://github.com/open-jarvis/OpenJarvis/blob/main/docs/user-guide/agents.md
- https://github.com/open-jarvis/OpenJarvis/blob/main/docs/user-guide/scheduled-monitor.md
- https://github.com/open-jarvis/OpenJarvis/blob/main/docs/user-guide/scheduler.md
- https://github.com/open-jarvis/OpenJarvis/blob/main/docs/user-guide/chat-simple.md
- https://github.com/open-jarvis/OpenJarvis/blob/main/docs/user-guide/benchmarks.md
