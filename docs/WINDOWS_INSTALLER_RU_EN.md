# Windows Installer / Установщик Windows

## Delivery contract / Контракт поставки

The Windows MVP release produces two user-facing artifacts from the same frozen PyInstaller folder:
- `Олег.exe` inside the portable `dist/Олег` application folder.
- `Oleg-Setup-<version>-x64.exe`, a per-user Inno Setup installer.

Windows MVP-релиз формирует два артефакта из одной зафиксированной папки PyInstaller:
- `Олег.exe` внутри переносимой папки приложения `dist/Олег`.
- `Oleg-Setup-<версия>-x64.exe` — установщик Inno Setup для текущего пользователя.

## Installation behavior / Поведение установки

- Requires 64-bit Windows 10 22H2 (build 19045) or later.
- Installs under `%LOCALAPPDATA%\Programs\Oleg Assistant`; administrator rights are not required.
- Installs the complete PyInstaller one-folder payload, not the executable alone.
- Creates Start Menu shortcut and offers an optional Desktop shortcut.
- Supports in-place upgrades through a stable Inno Setup AppId.
- Uninstall removes the application installation only. User data under `%LOCALAPPDATA%\OlegAssistant` is intentionally preserved.
- Setup logging is enabled; the build script emits a SHA256 sidecar.

- Требуется 64-разрядная Windows 10 22H2 (сборка 19045) или новее.
- Установка выполняется в `%LOCALAPPDATA%\Programs\Oleg Assistant` без обязательных прав администратора.
- Устанавливается весь payload PyInstaller one-folder, а не один EXE.
- Создаётся ярлык в меню «Пуск»; ярлык на рабочем столе предлагается отдельно.
- Обновление выполняется поверх предыдущей установки с постоянным AppId.
- Удаление приложения не удаляет пользовательские данные из `%LOCALAPPDATA%\OlegAssistant`.
- Включено логирование установщика; скрипт сборки создаёт SHA256-файл.

## Dependency policy / Политика зависимостей

Python and application libraries are shipped in the frozen application folder. The installer does not install a system Python, does not silently download Ollama or models, and does not invoke paid/cloud AI services. Ollama and model provisioning remain an explicit first-run/dependency-manager operation, with detection of existing installations and clear user choice. Large model weights are not embedded in the setup executable.

Python и библиотеки приложения поставляются внутри собранной папки. Установщик не ставит системный Python, не загружает незаметно Ollama или модели и не вызывает платные/cloud AI-сервисы. Обнаружение Ollama и установка моделей выполняются отдельно через первичную настройку/менеджер зависимостей с явным выбором пользователя. Большие веса моделей не включаются в setup.exe.

## Release acceptance / Приёмка релиза

Before calling the installer production-ready, CI or a clean Windows VM must verify:
1. Fresh per-user installation and first launch.
2. Upgrade from the previous supported installer without losing tasks, memory, knowledge, settings or local credentials.
3. Uninstall removes binaries and shortcuts but preserves user data.
4. Missing Ollama is reported with a clear optional setup path; existing Ollama is detected.
5. The generated installer and its SHA256 match the exact release commit.
6. Offline installation succeeds for the packaged application payload; external model downloads are not part of this test.

До признания установщика готовым к релизу CI или чистая Windows VM должны проверить:
1. Чистую установку для пользователя и первый запуск.
2. Обновление с предыдущего поддерживаемого установщика без потери задач, памяти, знаний, настроек и локальных учётных данных.
3. Удаление бинарных файлов и ярлыков с сохранением пользовательских данных.
4. Понятное сообщение при отсутствии Ollama и обнаружение уже установленной Ollama.
5. Соответствие установщика и SHA256 точному release commit.
6. Offline-установку упакованного приложения; загрузка внешних моделей в этот тест не входит.

A successful CI compile is packaging evidence, not clean-machine installation acceptance.
