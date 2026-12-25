# Олег 3.x — план интеграции

## Принцип готовности

Функция считается готовой, когда она доступна через интерфейс/Agent Runtime, имеет проверяемый результат, обработку ошибок, тесты и проверку на целевой Windows-системе там, где это необходимо.

## Этапы

1. **Основа агента:** контракты движков/агентов, direct vs tool mode, единые traces/correlation IDs, диагностика и маршрутизация по сложности.
2. **Память и знания:** эпизодическая память, RAG по разрешённым папкам, hybrid retrieval, цитирование источников.
3. **Проактивность:** persisted scheduler (once/interval/cron), состояние между запусками, monitor operative, quiet hours, уведомления и pause/resume.
4. **Голос:** GigaAM primary + Whisper fallback, vocabulary hints, endpointing/VAD, тестовый набор фраз и метрики WER/latency; wake-word — только opt-in.
5. **Computer Engine:** надёжные Windows/browser сценарии, проверка результата, восстановление после ошибок, безопасные разрешения.
6. **Figma Engine:** Plugin API как основной путь, REST для чтения, Windows automation fallback, visual QA, assets/components/Auto Layout.
7. **Content Factory:** yt-dlp → AutoClip → текст/метаданные → Postiz draft; публикация только после подтверждения.
8. **Остальные интеграции:** ComfyUI, мониторинг, почта/календарь/мессенджеры — по мере подключения аккаунтов и сервисов.
9. **Стабилизация:** тесты нагрузки, миграции, резервное копирование/восстановление, PyInstaller/installer, проверка на Windows 11.

## Статус этой сборки

Этап 1 расширен в версии 3.1.0-dev1:
- добавлены версионированные контракты движков (`EngineManifest`, `EngineHealth`, `EngineState`);
- добавлен `EngineManager` с регистрацией, запуском/остановкой, health snapshot и изоляцией ошибок;
- менеджер подключён к жизненному циклу главного окна; пока нет зарегистрированных внешних движков, Python-only режим не меняется;
- описан межъязыковой JSON-контракт и правила безопасности в `docs/architecture/ENGINE_CONTRACT_RU.md`;
- добавлены тесты контрактов и жизненного цикла.

Ранее добавленные inference trace events и локальная latency analytics сохранены. Начаты улучшения этапа 4: Whisper hotwords и VAD parameters. Полноценный scheduler, RAG, streaming UI, always-on wake word, полная Figma автоматизация и production Content Factory пока не реализованы.
