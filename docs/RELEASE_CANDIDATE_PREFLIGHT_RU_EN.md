# Release candidate preflight / Предварительная проверка Release Candidate

## RU

Скрипт scripts/preflight_release_candidate.ps1 выполняет только read-only диагностику перед вечерней установкой и приёмкой. Он не меняет конфигурацию, не запускает установщики и не читает содержимое OAuth-токенов.

Из корня репозитория запустить PowerShell:
```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\preflight_release_candidate.ps1
```

Если нужно проверить конкретный EXE:
```powershell
.\scripts\preflight_release_candidate.ps1 -OlegExePath "D:\OpenAI\oleg_dev29\dist\Олег\Олег.exe"
```

Скрипт проверяет Python 3.12, локальную SQLite БД, Piper fallback, наличие OAuth-конфигурации и отдельного Google Workspace token без чтения секретов, RHVoice SAPI5, Ollama, Node.js, FFmpeg, локальный Figma bridge, ADB/Android и доступность Photoshop executable.

Отсутствие Android/Photoshop или Figma bridge отмечается как WARN, а не как успешная интеграция. Скрипт не подтверждает E2E-работу этих компонентов.

## EN

scripts/preflight_release_candidate.ps1 performs read-only diagnostics before installation and acceptance. It does not change configuration, launch installers, or read OAuth token contents.

Run from the repository root in PowerShell:
```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\preflight_release_candidate.ps1
```

To check a specific executable:
```powershell
.\scripts\preflight_release_candidate.ps1 -OlegExePath "D:\OpenAI\oleg_dev29\dist\Олег\Олег.exe"
```

It checks Python 3.12, the local SQLite database, Piper fallback, OAuth config/token presence without reading secrets, RHVoice SAPI5, Ollama, Node.js, FFmpeg, local Figma bridge, ADB/Android and Photoshop COM registration and automation availability.

Missing Android/Photoshop or a stopped Figma bridge is reported as WARN, not as successful integration. The script does not prove E2E readiness.
