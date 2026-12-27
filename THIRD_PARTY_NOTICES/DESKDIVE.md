# DeskDive third-party notice / Уведомление о стороннем компоненте

## English

Oleg's Windows feature-candidate build downloads the DeskDive executable from the official upstream release:

- Project: https://github.com/lymvista/DeskDive
- Release: v0.5.2
- Asset: `deskdive-x86_64-pc-windows-msvc.zip`
- SHA-256: `87f4403df4c82e10c890abe1c32ebd64fa3e3fb4b57b97002eb52a923bbed8b1`
- License: MIT OR Apache-2.0 (see upstream `LICENSE-MIT` and `LICENSE-APACHE`)
- Upstream notice: https://github.com/lymvista/DeskDive/blob/main/NOTICE

The Windows CI build verifies the pinned archive SHA-256 before extraction and includes only the `deskdive.exe` runtime in the candidate package. DeskDive remains a separate process and is not modified by Oleg.

## Русский

Сборка Windows feature-candidate приложения Олег скачивает исполняемый файл DeskDive из официального upstream-релиза:

- Проект: https://github.com/lymvista/DeskDive
- Релиз: v0.5.2
- Архив: `deskdive-x86_64-pc-windows-msvc.zip`
- SHA-256: `87f4403df4c82e10c890abe1c32ebd64fa3e3fb4b57b97002eb52a923bbed8b1`
- Лицензия: MIT OR Apache-2.0 (см. upstream-файлы `LICENSE-MIT` и `LICENSE-APACHE`)
- Уведомление автора: https://github.com/lymvista/DeskDive/blob/main/NOTICE

Windows CI проверяет SHA-256 закреплённого архива до распаковки и включает в candidate-пакет только runtime-файл `deskdive.exe`. DeskDive остаётся отдельным процессом; исходный код компонента не изменяется.
