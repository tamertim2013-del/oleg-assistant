# Олег — локальный ИИ-ассистент

**Текущая рабочая ветка:** dev/4.2.0-dev6-bald-hologram
**Версия исходников:** 4.2.0-dev5
**Платформа основного приложения:** Windows 11 x64

Олег — локальный desktop-ассистент на Python/PySide6 с HTML/CSS/JavaScript workspace, локальными моделями Ollama, голосовым вводом, памятью, задачами, безопасными инструментами и автоматизацией Windows.

## Что находится в репозитории

- app/core/ — Agent Runtime, планирование, инструменты, безопасность, память, база данных, voice и desktop/browser automation.
- app/ui/ — PySide6 host, QWebEngine и QWebChannel bridge.
- app/webui/ — основной интерфейс HTML/CSS/JavaScript.
- app/skills/ — каталог навыков и Figma Engine.
- tests/ — unit и regression tests.
- docs/ — архитектура, интеграции, Figma и технические материалы.
- README_RU.md, CONCEPT_STATUS_RU.md, TEST_REPORT_RU.md — актуальные русскоязычные инструкции и статус.

## Интерфейс и голос

- Основное рабочее пространство выполнено в тёмной HUD-эстетике с тонкой технической сеткой, стеклянными панелями и бирюзовыми акцентами; визуальные ориентиры — Altron и JARVIS, без копирования их брендинга.
- На главном экране и в полноэкранном голосовом режиме используется объёмная процедурная голографическая голова из точек и линий.
- Аватар поддерживает мягкое вращение, мерцание, моргание и движение губ во время голосового ответа.
- Озвучивание ответов имеет отдельный переключатель и не включается автоматически.

## Технологии

- Python 3.12 x64, PySide6, Qt WebEngine, QWebChannel.
- Ollama для локальных LLM.
- SQLite для локальных данных.
- GigaAM v4 primary STT, Whisper Small fallback.
- Piper TTS (по отдельному переключателю).
- Playwright с приоритетом установленного Microsoft Edge и Chromium fallback.
- Windows UI Automation для поддерживаемых GUI-сценариев.

## Запуск и сборка на Windows

1. Установи Python 3.12 x64 и Ollama.
2. Запусти build_windows.bat из корня проекта.
3. Portable one-folder сборка: dist_dev6/Олег/Олег.exe вместе со всеми соседними файлами.
4. Windows installer: installer/Oleg_Setup_4.2.0-dev5_x64_20261225.exe.

Не переносить один EXE без папки _internal. Ollama и языковые модели не входят в установщик.

## Проверки релиза 4.2.0-dev5

- pytest: 170 passed, 2 skipped.
- Python compileall, Node syntax check и pip check: успешно.
- Microsoft Edge UI smoke test: домашний и голосовой canvas отрисованы; анимация работает; JavaScript page errors отсутствуют.
- Desktop 1440×960 и mobile 390×844 проверены; горизонтального overflow нет.

Подробности: RELEASE_NOTES_4_2_0-dev5_RU.md, TEST_REPORT_RU.md, CONCEPT_STATUS_RU.md и RELEASE_MANIFEST_4_2_0-dev5_RU.md.

## Безопасность

Не коммитить пользовательские SQLite-базы, токены, пароли, профили браузера, локальные модели, .venv, build/dist и персональные данные. Веб-страницы и содержимое внешних файлов считать недоверенными данными. Опасные действия должны оставаться за confirmation gates.

## Исторические материалы

Документы комплекта 2.1.0, которые были в репозитории до переноса исходников, сохранены в docs/archive/ и не считаются описанием текущего состояния приложения.
