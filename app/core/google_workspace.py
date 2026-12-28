from __future__ import annotations

import base64
import re
from email.message import EmailMessage
from datetime import datetime
from typing import Any, Iterable
from urllib.parse import quote

CALENDAR_API = "https://www.googleapis.com/calendar/v3"
GMAIL_API = "https://gmail.googleapis.com/gmail/v1"
GOOGLE_WORKSPACE_SCOPES = (
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
)
_EMAIL = re.compile(r"^[^\\s@<>]+@[^\\s@<>]+\\.[^\\s@<>]+$")


class GoogleWorkspaceError(RuntimeError):
    """A recoverable Google Calendar or Gmail API error."""


def _session(credentials: Any, session_factory=None):
    if credentials is None:
        raise GoogleWorkspaceError("Google Workspace не подключён. Сначала выполните OAuth-подключение.")
    if session_factory is None:
        try:
            from google.auth.transport.requests import AuthorizedSession
        except ImportError as exc:
            raise GoogleWorkspaceError("Не установлен пакет google-auth.") from exc
        session_factory = AuthorizedSession
    return session_factory(credentials)


def _raise_response(response, operation: str) -> None:
    try:
        response.raise_for_status()
    except Exception as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status == 401:
            raise GoogleWorkspaceError("Google OAuth-токен недействителен или отозван. Переподключите аккаунт.") from exc
        if status == 403:
            raise GoogleWorkspaceError("Google запретил операцию. Проверьте разрешения OAuth и включение API.") from exc
        if status == 404:
            raise GoogleWorkspaceError("Запрошенный объект Google не найден или недоступен.") from exc
        if status == 429:
            raise GoogleWorkspaceError("Google ограничил частоту запросов. Повторите позже.") from exc
        raise GoogleWorkspaceError(f"Ошибка Google при операции «{operation}»: {exc}") from exc


def _aware_iso(value: str, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise GoogleWorkspaceError(f"Поле {field} должно содержать дату и время ISO 8601.")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise GoogleWorkspaceError(f"Некорректная дата в поле {field}; используйте ISO 8601.") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise GoogleWorkspaceError(f"В поле {field} обязательно укажите часовой пояс или UTC offset.")
    return parsed.isoformat()


def _calendar_events_url(calendar_id: str) -> str:
    if (not isinstance(calendar_id, str) or not calendar_id or len(calendar_id) > 256
            or any(ord(char) < 32 for char in calendar_id)):
        raise GoogleWorkspaceError("Некорректный calendar_id.")
    return f"{CALENDAR_API}/calendars/{quote(calendar_id, safe='')}/events"


def list_calendar_events(credentials: Any, time_min: str, time_max: str, *,
                         calendar_id: str = "primary", limit: int = 30,
                         session_factory=None) -> list[dict[str, Any]]:
    start, end = _aware_iso(time_min, "time_min"), _aware_iso(time_max, "time_max")
    if datetime.fromisoformat(start) >= datetime.fromisoformat(end):
        raise GoogleWorkspaceError("time_max должен быть позже time_min.")
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 100:
        raise GoogleWorkspaceError("limit должен быть целым числом от 1 до 100.")
    url = _calendar_events_url(calendar_id)
    response = _session(credentials, session_factory).get(
        url, params={"timeMin": start, "timeMax": end, "maxResults": limit,
                     "singleEvents": "true", "orderBy": "startTime"}, timeout=30)
    _raise_response(response, "чтение календаря")
    items = response.json().get("items", [])
    return [{
        "id": item.get("id", ""), "summary": item.get("summary", ""),
        "description": item.get("description", ""),
        "start": (item.get("start") or {}).get("dateTime") or (item.get("start") or {}).get("date"),
        "end": (item.get("end") or {}).get("dateTime") or (item.get("end") or {}).get("date"),
        "html_link": item.get("htmlLink", ""), "status": item.get("status", ""),
    } for item in items[:limit] if isinstance(item, dict)]


def create_calendar_event(credentials: Any, summary: str, start: str, end: str, *,
                          description: str = "", attendees: Iterable[str] = (),
                          calendar_id: str = "primary", session_factory=None) -> dict[str, Any]:
    title = str(summary or "").strip()
    if not title or len(title) > 200:
        raise GoogleWorkspaceError("Название события должно содержать от 1 до 200 символов.")
    start_iso, end_iso = _aware_iso(start, "start"), _aware_iso(end, "end")
    if datetime.fromisoformat(end_iso) <= datetime.fromisoformat(start_iso):
        raise GoogleWorkspaceError("Окончание события должно быть позже начала.")
    if not isinstance(description, str) or len(description) > 8000:
        raise GoogleWorkspaceError("Описание события должно быть строкой до 8000 символов.")
    if isinstance(attendees, (str, bytes)):
        raise GoogleWorkspaceError("attendees должен быть списком email-адресов, а не строкой.")
    attendee_rows = []
    for address in attendees:
        if not isinstance(address, str) or not _EMAIL.fullmatch(address.strip()):
            raise GoogleWorkspaceError(f"Некорректный адрес участника: {address!r}")
        attendee_rows.append({"email": address.strip()})
    payload = {"summary": title, "description": description,
               "start": {"dateTime": start_iso}, "end": {"dateTime": end_iso},
               "attendees": attendee_rows}
    url = _calendar_events_url(calendar_id)
    response = _session(credentials, session_factory).post(url, json=payload, timeout=30)
    _raise_response(response, "создание события календаря")
    item = response.json()
    return {"id": item.get("id", ""), "summary": item.get("summary", title),
            "html_link": item.get("htmlLink", ""), "status": item.get("status", "confirmed")}


def search_gmail_messages(credentials: Any, query: str = "", *, limit: int = 20,
                          session_factory=None) -> list[dict[str, Any]]:
    if not isinstance(query, str) or len(query) > 500:
        raise GoogleWorkspaceError("Поисковый запрос Gmail должен быть строкой до 500 символов.")
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 50:
        raise GoogleWorkspaceError("limit должен быть целым числом от 1 до 50.")
    session = _session(credentials, session_factory)
    response = session.get(f"{GMAIL_API}/users/me/messages",
                           params={"q": query, "maxResults": limit}, timeout=30)
    _raise_response(response, "поиск писем")
    messages = response.json().get("messages", [])
    results = []
    for message in messages[:limit]:
        message_id = str(message.get("id", ""))
        if not message_id:
            continue
        detail = session.get(
            f"{GMAIL_API}/users/me/messages/{quote(message_id, safe='')}",
            params={"format": "metadata", "metadataHeaders": ["From", "To", "Subject", "Date"]},
            timeout=30)
        _raise_response(detail, "чтение заголовков письма")
        payload = detail.json()
        headers = {str(h.get("name", "")).lower(): str(h.get("value", ""))
                   for h in (payload.get("payload") or {}).get("headers", [])}
        results.append({"id": message_id, "thread_id": payload.get("threadId", message.get("threadId", "")),
                        "snippet": payload.get("snippet", ""), "from": headers.get("from", ""),
                        "to": headers.get("to", ""), "subject": headers.get("subject", ""),
                        "date": headers.get("date", "")})
    return results


def create_gmail_draft(credentials: Any, to: str, subject: str, body: str, *,
                       session_factory=None) -> dict[str, str]:
    recipient, title = str(to or "").strip(), str(subject or "").strip()
    if not _EMAIL.fullmatch(recipient):
        raise GoogleWorkspaceError("Укажите корректный адрес получателя.")
    if not title or len(title) > 200:
        raise GoogleWorkspaceError("Тема письма должна содержать от 1 до 200 символов.")
    if not isinstance(body, str) or not body.strip() or len(body) > 100_000:
        raise GoogleWorkspaceError("Текст письма должен содержать от 1 до 100000 символов.")
    message = EmailMessage()
    message["To"], message["Subject"] = recipient, title
    message.set_content(body)
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii").rstrip("=")
    response = _session(credentials, session_factory).post(
        f"{GMAIL_API}/users/me/drafts", json={"message": {"raw": raw}}, timeout=30)
    _raise_response(response, "создание черновика Gmail")
    result = response.json()
    return {"draft_id": str(result.get("id", "")),
            "message_id": str((result.get("message") or {}).get("id", "")), "status": "draft"}


class GoogleWorkspaceAuth:
    """Separate OAuth grant for Gmail and Calendar; never reuses a Sheets-only token."""

    def __init__(self, data_dir):
        from pathlib import Path
        self.data_dir = Path(data_dir)
        self.config_file = self.data_dir / "google_sheets_config.json"
        self.token_file = self.data_dir / "google_workspace_token.json"

    def _client_file(self):
        import json
        import os
        from pathlib import Path

        configured = os.environ.get("OLEG_GOOGLE_OAUTH_CLIENT_FILE", "").strip()
        if not configured and self.config_file.is_file():
            try:
                configured = str(json.loads(self.config_file.read_text(encoding="utf-8")).get("client_file", ""))
            except (OSError, ValueError, TypeError):
                configured = ""
        path = Path(configured).expanduser() if configured else None
        if path is None or not path.is_file():
            raise GoogleWorkspaceError(
                "Не найден OAuth Client JSON. Сначала подключите Google Sheets в разделе «Финансы» "
                "или задайте OLEG_GOOGLE_OAUTH_CLIENT_FILE."
            )
        return path

    def status(self) -> dict[str, Any]:
        import json
        if not self.token_file.is_file():
            return {"connected": False, "reason": "OAuth ещё не выполнен."}
        try:
            token_data = json.loads(self.token_file.read_text(encoding="utf-8"))
            granted = set(token_data.get("scopes") or [])
            missing = sorted(set(GOOGLE_WORKSPACE_SCOPES) - granted)
            if missing:
                return {"connected": False, "reason": "Токену не хватает разрешений Gmail/Calendar.",
                        "reconnect_required": True}
            from google.oauth2.credentials import Credentials
            credentials = Credentials.from_authorized_user_file(str(self.token_file), list(GOOGLE_WORKSPACE_SCOPES))
            refreshable = bool(credentials.expired and credentials.refresh_token)
            return {"connected": bool(credentials.valid or refreshable), "expired": bool(credentials.expired),
                    "reconnect_required": False}
        except Exception:
            return {"connected": False, "reason": "Не удалось прочитать OAuth-токен.",
                    "reconnect_required": True}

    def connect(self) -> dict[str, Any]:
        import os
        from google_auth_oauthlib.flow import InstalledAppFlow
        self.data_dir.mkdir(parents=True, exist_ok=True)
        client_file = self._client_file()
        flow = InstalledAppFlow.from_client_secrets_file(str(client_file), list(GOOGLE_WORKSPACE_SCOPES))
        credentials = flow.run_local_server(port=0, open_browser=True)
        required = set(GOOGLE_WORKSPACE_SCOPES)
        granted = set(getattr(credentials, "granted_scopes", None) or getattr(credentials, "scopes", None) or [])
        if not required.issubset(granted):
            raise GoogleWorkspaceError("Google не подтвердил полный набор разрешений. Повторите подключение и подтвердите все запрошенные scopes.")
        temporary = self.token_file.with_suffix(".tmp")
        temporary.write_text(credentials.to_json(), encoding="utf-8")
        if os.name != "nt":
            try:
                temporary.chmod(0o600)
            except OSError:
                pass
        os.replace(temporary, self.token_file)
        return {"connected": True, "token_file": str(self.token_file), "scopes": sorted(required)}

    def credentials(self):
        import json
        if not self.token_file.is_file():
            raise GoogleWorkspaceError("Google Workspace не подключён. Выполните google_workspace_connect.")
        try:
            token_data = json.loads(self.token_file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise GoogleWorkspaceError("OAuth-токен Google Workspace повреждён; переподключите аккаунт.") from exc
        granted = set(token_data.get("scopes") or [])
        if not set(GOOGLE_WORKSPACE_SCOPES).issubset(granted):
            raise GoogleWorkspaceError(
                "Текущий OAuth-токен не содержит разрешения Gmail/Calendar. Выполните google_workspace_connect."
            )
        try:
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
            credentials = Credentials.from_authorized_user_file(
                str(self.token_file), list(GOOGLE_WORKSPACE_SCOPES))
            if credentials.expired and credentials.refresh_token:
                credentials.refresh(Request())
                temporary = self.token_file.with_suffix(".tmp")
                temporary.write_text(credentials.to_json(), encoding="utf-8")
                if os.name != "nt":
                    try:
                        temporary.chmod(0o600)
                    except OSError:
                        pass
                temporary.replace(self.token_file)
            if not credentials.valid:
                raise GoogleWorkspaceError("OAuth-токен Google Workspace недействителен; переподключите аккаунт.")
            return credentials
        except GoogleWorkspaceError:
            raise
        except Exception as exc:
            raise GoogleWorkspaceError(f"Не удалось обновить OAuth-токен Google Workspace: {exc}") from exc
