# Протокол автоматических проверок — Oleg 2.1.0

Среда: Linux container; Python 3.x текущей среды. Это не Windows 11 и не целевая среда Python 3.12.

Проверки:
- Регрессионный набор до изменений: 102 теста прошли.
- Новые тесты: каталог навыков, порядок Content Factory, обязательное подтверждение публикации, блокировка URL с опасными схемами/учётными данными, отсутствие yt-dlp и базовые проверки Figma Engine/REST клиента/allow-list.
- Финальный запуск `python -m pytest -q`: **112 passed**.
- Проверен loopback health endpoint Figma bridge на временном порту.
- `python -m compileall -q app tests`.
- `node --check app/webui/app.js` — если Node.js доступен в среде.
- `node --check app/skills/figma/plugin/code.js` — если Node.js доступен в среде.
- `unzip -t` итогового ZIP.

Не проверено: запуск GUI, микрофон/GigaAM, Ollama, Windows UI Automation, Playwright Chromium на Windows, реальное сопряжение dev-плагина с Figma, вызовы Plugin API внутри Figma, Figma REST API с пользовательским токеном, сборка PyInstaller и установка Inno Setup. Для этого нужен Windows 11 x64.
