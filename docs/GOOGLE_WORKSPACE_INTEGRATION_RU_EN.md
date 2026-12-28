# Google Workspace integration / Интеграция Google Workspace

## RU

В ветке feat/dev29-release-completion подготовлен и подключён к Agent Core отдельный адаптер Gmail/Calendar.

### Доступные инструменты Олега
- google_workspace_status — проверить состояние отдельного OAuth-подключения.
- google_workspace_connect — открыть OAuth consent flow; требует одноразового подтверждения в Олеге.
- google_calendar_list_events — читать события в ограниченном временном окне.
- google_calendar_create_event — создавать события; требует одноразового подтверждения.
- gmail_search_messages — искать письма и читать только заголовки/сниппеты.
- gmail_create_draft — создавать черновики; требует одноразового подтверждения. Отправки нет.

### Подключение
1. Сначала подключить Google Sheets через раздел «Финансы», чтобы Олег сохранил путь к Desktop OAuth Client JSON в локальной конфигурации.
2. Включить Gmail API и Google Calendar API в том же Google Cloud project.
3. Попросить Олега подключить Google Workspace. Он запросит отдельные scopes и откроет окно согласия Google.
4. OAuth-токен сохраняется отдельно в %LOCALAPPDATA%\\OlegAssistant\\google_workspace_token.json. Sheets-only token не переиспользуется.
5. Если путь к OAuth Client JSON не сохранён, можно задать переменную окружения OLEG_GOOGLE_OAUTH_CLIENT_FILE. Секреты и содержимое JSON не передавать в чат или GitHub.

Запрошенные scopes:
- https://www.googleapis.com/auth/calendar.events
- https://www.googleapis.com/auth/gmail.readonly
- https://www.googleapis.com/auth/gmail.compose

### Ограничения
- Отправка писем не реализована.
- Чтение тел писем и вложений не реализовано.
- OAuth и живые API-вызовы ещё не проверены на ПК.
- Тесты адаптера и ToolRegistry добавлены, но не запускались из-за недоступности runner и отсутствия локального запуска.

## EN

The feat/dev29-release-completion branch adds a Gmail/Calendar adapter wired into Agent Core.

Available tools:
- google_workspace_status — inspect the separate OAuth connection.
- google_workspace_connect — launch OAuth consent; requires one-time approval in Oleg.
- google_calendar_list_events — read events in a bounded time window.
- google_calendar_create_event — create events; requires one-time approval.
- gmail_search_messages — search messages and read headers/snippets only.
- gmail_create_draft — create drafts; requires one-time approval. Sending is not implemented.

Setup:
1. Connect Google Sheets from Finance first so Oleg has the Desktop OAuth Client JSON path in local config.
2. Enable Gmail API and Google Calendar API in the same Google Cloud project.
3. Ask Oleg to connect Google Workspace. It requests a separate grant and opens Google's consent flow.
4. The token is stored separately at %LOCALAPPDATA%\\OlegAssistant\\google_workspace_token.json. A Sheets-only token is never reused.
5. If the OAuth client path is not stored, set OLEG_GOOGLE_OAUTH_CLIENT_FILE. Never share OAuth JSON contents in chat or GitHub.

Requested scopes:
- https://www.googleapis.com/auth/calendar.events
- https://www.googleapis.com/auth/gmail.readonly
- https://www.googleapis.com/auth/gmail.compose

Limitations:
- Sending email, message-body retrieval and attachments are not implemented.
- OAuth and live API calls have not been tested on the target PC.
- Adapter and ToolRegistry tests are added but have not been executed because hosted runners are unavailable and no local run has been performed.
