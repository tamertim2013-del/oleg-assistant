# Evening release candidate acceptance plan / Вечерний план приёмки Release Candidate

## RU — без перезаписи текущей рабочей копии

План рассчитан на Windows 11 и Python 3.12. Используй отдельный Git worktree, чтобы не менять текущий DEV29 и локальные OAuth/модельные данные.

### 1. Получить ветку
В PowerShell из каталога существующего репозитория:

```powershell
git fetch origin feat/dev29-release-completion
git worktree add D:\OpenAI\oleg_release_candidate FETCH_HEAD
Set-Location D:\OpenAI\oleg_release_candidate
```

Если каталог уже существует, не удаляй его автоматически — выбери новый путь.

### 2. Подготовить окружение и выполнить проверки

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev,voice,automation,build]"
.\.venv\Scripts\python.exe -m compileall -q app tests
.\.venv\Scripts\python.exe -m pytest -q
node --check app/webui/app.js
```

Тесты должны быть запущены до сборки. Сохрани полный вывод, включая итоговое число passed/failed/skipped.

### 3. Сборка и preflight

```powershell
.\.venv\Scripts\python.exe -m PyInstaller oleg.spec --noconfirm --clean
.\scripts\preflight_release_candidate.ps1 -OlegExePath "D:\OpenAI\oleg_release_candidate\dist\Олег\Олег.exe"
```

Preflight read-only: не устанавливает RHVoice, не меняет OAuth, не читает содержимое токенов.

### 4. Ручная приёмка
- Запуск EXE, чат с Ollama, корректное завершение приложения.
- Голосовой ввод GigaAM v4 и Whisper fallback; переключатель TTS; RHVoice SAPI5 и Piper fallback; Stop во время озвучивания.
- Финансовая запись голосом, экспорт XLSX и Google Sheets sync.
- Явное подключение Google Workspace; чтение календаря и заголовков Gmail; создание черновика и события только после approval.
- Figma bridge status, чтение документа, создание frame/text/rectangle только после approval.
- Photoshop status, новый документ, текстовый слой, PSD save внутри workspace; попытка перезаписи и выхода из workspace должна блокироваться.
- list_skills; отключение Photoshop должно блокировать его инструменты; повторное включение восстанавливает доступ.
- Браузер: публичные сайты работают; прямой localhost разрешён; приватные LAN IP и публичные redirect на localhost блокируются.
- Напоминания с часовым поясом, DAG зависимостей, отмена/восстановление Agent Core.
- Desktop Agent и Video Agent: только безопасные сценарии, опасные действия — через approval.
- Android Companion: открыть `android/` в Android Studio, собрать APK, запустить на телефоне в той же доверенной LAN; в Олеге открыть Безопасность → Android Companion, запустить шлюз, вручную перенести HTTPS URL, SHA-256 fingerprint и одноразовый код; проверить pair, список диалогов, историю, отправку/повтор сообщения, отзыв токена, системный голосовой ввод и опциональную озвучку ответа. Не открывать порт в публичный интернет. QR, потоковое аудио, push и offline sync пока вне приёмки.

### 5. Release gate
Не переводить PR #21 в Ready и не сливать его до:
- успешного локального pytest/compileall;
- успешной чистой сборки;
- проверки Windows voice, Photoshop COM и Figma plugin;
- проверки OAuth с реальным аккаунтом;
- ручной приёмки сценариев выше;
- просмотра итогового отчёта и SHA256 артефакта.

## EN — acceptance outline

Use a separate Git worktree to protect the current DEV29 checkout and local credentials. Fetch feat/dev29-release-completion, create D:\OpenAI\oleg_release_candidate, install Python 3.12 extras, run compileall/pytest/Node syntax check, build with oleg.spec, then run the read-only preflight script.

Manual acceptance covers chat, voice, finance/Sheets, explicit Gmail/Calendar OAuth, approval-gated drafts/events, Figma and Photoshop mutations, skill enable/disable, browser network boundaries, reminders/DAG, Desktop Agent and Video Agent. Android Companion is a separate acceptance stream: build `android/` in Android Studio, start the app on a phone in the same trusted LAN, then start the gateway from Oleg → Security → Android Companion and enter its HTTPS URL, SHA-256 fingerprint and one-time code. Verify pairing, conversation list/history, message send/retry, system speech input, optional reply TTS and token revocation. Never expose the port to the public internet. QR, streamed audio, push and offline sync remain out of scope.

PR #21 must remain Draft until local tests, clean build, real OAuth, Windows engine acceptance and user review all pass.
