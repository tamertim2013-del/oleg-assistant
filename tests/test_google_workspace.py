from __future__ import annotations

import pytest

from app.core.google_workspace import (
    GoogleWorkspaceError, create_calendar_event, create_gmail_draft,
    list_calendar_events, search_gmail_messages,
)


class Response:
    def __init__(self, data=None):
        self.data = data or {}

    def raise_for_status(self):
        return None

    def json(self):
        return self.data


class Session:
    def __init__(self, credentials):
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append(("GET", url, params, timeout))
        if url.endswith("/events"):
            return Response({"items": [{
                "id": "evt-1", "summary": "Планёрка",
                "start": {"dateTime": "2026-12-29T10:00:00+05:00"},
                "end": {"dateTime": "2026-12-29T10:30:00+05:00"},
                "htmlLink": "https://calendar.google.com/event",
            }]})
        if url.endswith("/messages"):
            return Response({"messages": [{"id": "msg-1", "threadId": "thread-1"}]})
        return Response({"id": "msg-1", "threadId": "thread-1", "snippet": "Hello",
                         "payload": {"headers": [
                             {"name": "From", "value": "a@example.com"},
                             {"name": "Subject", "value": "Hello"},
                         ]}})

    def post(self, url, json=None, timeout=None):
        self.calls.append(("POST", url, json, timeout))
        if url.endswith("/drafts"):
            return Response({"id": "draft-1", "message": {"id": "msg-2"}})
        return Response({"id": "evt-2", "summary": json["summary"],
                         "htmlLink": "https://calendar.google.com/event/evt-2"})


def factory(holder):
    def make(credentials):
        holder["session"] = Session(credentials)
        return holder["session"]
    return make


def test_list_calendar_events_uses_bounded_timezone_aware_window():
    holder = {}
    events = list_calendar_events(
        object(), "2026-12-29T00:00:00+05:00", "2026-12-30T00:00:00+05:00",
        session_factory=factory(holder))
    assert events[0]["id"] == "evt-1"
    assert holder["session"].calls[0][2]["maxResults"] == 30


def test_calendar_rejects_naive_or_reversed_datetimes():
    with pytest.raises(GoogleWorkspaceError, match="часовой пояс"):
        list_calendar_events(object(), "2026-12-29T10:00:00", "2026-12-29T11:00:00")
    with pytest.raises(GoogleWorkspaceError, match="позже"):
        create_calendar_event(object(), "Test", "2026-12-29T11:00:00Z", "2026-12-29T10:00:00Z")


def test_create_calendar_event_validates_attendees_and_posts_event():
    holder = {}
    result = create_calendar_event(
        object(), "Планёрка", "2026-12-29T10:00:00+05:00", "2026-12-29T10:30:00+05:00",
        attendees=["person@example.com"], session_factory=factory(holder))
    assert result["id"] == "evt-2"
    assert holder["session"].calls[0][2]["attendees"] == [{"email": "person@example.com"}]


def test_gmail_search_returns_only_message_metadata():
    holder = {}
    result = search_gmail_messages(object(), "from:example.com", session_factory=factory(holder))
    assert result[0]["subject"] == "Hello"
    assert result[0]["snippet"] == "Hello"
    assert len(holder["session"].calls) == 2


def test_create_gmail_draft_never_sends_message():
    holder = {}
    result = create_gmail_draft(
        object(), "person@example.com", "Тест", "Текст письма", session_factory=factory(holder))
    assert result == {"draft_id": "draft-1", "message_id": "msg-2", "status": "draft"}
    method, url, payload, _ = holder["session"].calls[0]
    assert method == "POST" and url.endswith("/drafts")
    assert "raw" in payload["message"]


def test_google_workspace_requires_credentials():
    with pytest.raises(GoogleWorkspaceError, match="не подключён"):
        list_calendar_events(None, "2026-12-29T00:00:00Z", "2026-12-30T00:00:00Z")


def test_calendar_rejects_string_attendees_and_invalid_calendar_id():
    with pytest.raises(GoogleWorkspaceError, match="списком"):
        create_calendar_event(
            object(), "Test", "2026-12-29T10:00:00Z", "2026-12-29T11:00:00Z",
            attendees="person@example.com",
        )
    with pytest.raises(GoogleWorkspaceError, match="calendar_id"):
        list_calendar_events(
            object(), "2026-12-29T00:00:00Z", "2026-12-30T00:00:00Z",
            calendar_id="bad\ncalendar",
        )


def test_workspace_oauth_is_separate_and_requires_all_granted_scopes(tmp_path):
    import json
    from app.core.google_workspace import GoogleWorkspaceAuth, GOOGLE_WORKSPACE_SCOPES

    auth = GoogleWorkspaceAuth(tmp_path)
    assert auth.status()["connected"] is False
    auth.token_file.write_text(json.dumps({"scopes": ["https://www.googleapis.com/auth/spreadsheets"]}), encoding="utf-8")
    assert auth.status()["reconnect_required"] is True
    with pytest.raises(GoogleWorkspaceError, match="не содержит разрешения"):
        auth.credentials()
    assert len(GOOGLE_WORKSPACE_SCOPES) == 3


def test_workspace_oauth_finds_existing_desktop_client_json_from_sheets_config(tmp_path):
    import json
    from app.core.google_workspace import GoogleWorkspaceAuth

    client_file = tmp_path / "oauth-client.json"
    client_file.write_text("{}", encoding="utf-8")
    (tmp_path / "google_sheets_config.json").write_text(
        json.dumps({"client_file": str(client_file)}), encoding="utf-8")
    auth = GoogleWorkspaceAuth(tmp_path)
    assert auth._client_file() == client_file


@pytest.mark.parametrize("address", [
    "personexample.com",
    "person@localhost",
    "person @example.com",
    "person@example.com\\nBcc:other@example.com",
    "@example.com",
    "person@.com",
])
def test_calendar_and_gmail_reject_malformed_email_addresses_before_api_call(address):
    holder = {}
    with pytest.raises(GoogleWorkspaceError, match="Некорректный адрес участника"):
        create_calendar_event(
            object(), "Планёрка", "2026-12-29T10:00:00Z", "2026-12-29T11:00:00Z",
            attendees=[address], session_factory=factory(holder),
        )
    assert "session" not in holder

    with pytest.raises(GoogleWorkspaceError, match="корректный адрес"):
        create_gmail_draft(
            object(), address, "Тест", "Текст письма", session_factory=factory(holder),
        )
    assert "session" not in holder
