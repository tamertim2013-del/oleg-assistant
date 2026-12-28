# Google Workspace integration foundation / Основа интеграции Google Workspace

## RU

В этой ветке добавлен изолированный REST-адаптер app/core/google_workspace.py для Google Calendar и Gmail.

Реализовано:
- Чтение событий календаря в ограниченном временном окне с обязательным timezone offset.
- Создание событий календаря с проверкой интервала и адресов участников.
- Поиск писем Gmail и чтение только заголовков/сниппетов.
- Создание черновиков Gmail. Отправка писем намеренно не реализована: отправка остаётся отдельным действием с отдельным подтверждением пользователя.
- Обработка ошибок OAuth/API и ограничение размеров запросов.

Для подключения нужны Desktop OAuth Client JSON, включённые Gmail API и Google Calendar API и согласие пользователя на scopes:
- https://www.googleapis.com/auth/calendar.events
- https://www.googleapis.com/auth/gmail.readonly
- https://www.googleapis.com/auth/gmail.compose

Текущий Sheets OAuth-поток запрашивает только Sheets scope и не даёт разрешения Gmail/Calendar. Не переиспользовать такой токен как будто он имеет новые scopes. Требуется отдельный OAuth connect-flow и отдельный токен в %LOCALAPPDATA%\\OlegAssistant; wiring в UI/ToolRegistry остаётся следующим этапом.

## EN

This branch adds an isolated REST adapter at app/core/google_workspace.py for Google Calendar and Gmail.

Implemented:
- List calendar events in a bounded time window; timezone offsets are mandatory.
- Create calendar events with interval and attendee validation.
- Search Gmail messages and retrieve headers/snippets only.
- Create Gmail drafts. Sending is intentionally not implemented; sending must remain a separate user-confirmed action.
- OAuth/API error handling and bounded request sizes.

Connection requires a Desktop OAuth Client JSON, enabled Gmail API and Google Calendar API, and user consent for:
- https://www.googleapis.com/auth/calendar.events
- https://www.googleapis.com/auth/gmail.readonly
- https://www.googleapis.com/auth/gmail.compose

The existing Sheets OAuth flow requests only the Sheets scope and must not be treated as granting Gmail/Calendar access. A separate OAuth connect flow and separate token under %LOCALAPPDATA%\\OlegAssistant are still required; UI/ToolRegistry wiring is the next step.

## Verification status / Статус проверки

- Regression tests are added but have not been executed.
- Live Google API access and OAuth consent have not been tested.
