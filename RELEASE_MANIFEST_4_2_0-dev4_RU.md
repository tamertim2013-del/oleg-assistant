# Олег 4.2.0-dev4 — манифест релиза

## Артефакты

- Portable EXE: dist_dev4/Олег/Олег.exe
- Размер EXE: 13,547,820 байт
- SHA-256 EXE: 74F859FDC04E70673C83858F50135A94E4A2571FF10BD1E8CF40D33B50C21BF4
- Windows x64 installer: installer/Oleg_Setup_4.2.0-dev4_x64_20261225.exe
- Размер установщика: 277,317,354 байт
- SHA-256 установщика: BC7168DB34279ECC71A4B03D3A765F9E7CA8F36E1EA58EB1700C6C30DF58C9C3

## Проверки

- Полный pytest: **165 passed, 2 skipped**.
- Python compileall: успешно.
- JavaScript node --check: успешно.
- pip check: No broken requirements found.
- Git diff --check: без ошибок содержимого; Git может показывать предупреждения о нормализации CRLF.
- Portable EXE запущен на Windows 11; главное окно отвечает.
- Установщик проверен установкой в изолированную временную папку; приложение запустилось и отвечало.
- SHA-256 установленного EXE совпал с portable EXE.
- Playwright BrowserSession проверен с отдельным persistent-профилем Microsoft Edge; Chromium Playwright — fallback.
- Реальная Ollama qwen3.5:4b: проверен план по каталогу из 47 инструментов и tool_call calculate.

## Состав и зависимости

- Архив содержит исходники, тесты, документацию, portable-приложение и установщик.
- Ollama и модели не входят в комплект. Олег подключается к уже установленному локальному Ollama; в текущей среде проверена qwen3.5:4b.
- Пользовательские базы, browser-profile, секреты и модели не включены в релизный архив.
- Для Windows без Microsoft Edge можно установить Chromium Playwright через install_automation.bat.

## Запуск

1. Для обычной установки запусти файл из папки installer.
2. Для portable-режима запусти dist_dev4/Олег/Олег.exe.
3. Перед использованием локальных моделей проверь, что Ollama запущена и нужная модель доступна.
