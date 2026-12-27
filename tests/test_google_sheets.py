from app.core.google_sheets import (
    SHEET_RANGE,
    SHEET_START,
    SHEET_TITLE,
    SPREADSHEET_TITLE,
    build_finance_sheet_values,
    sync_finance_transactions,
)


class FakeResponse:
    def __init__(self, data=None):
        self.data = data or {}

    def raise_for_status(self):
        return None

    def json(self):
        return self.data


class FakeSession:
    def __init__(self, credentials):
        self.calls = []

    def post(self, url, json, timeout):
        self.calls.append(("POST", url, json, timeout))
        if url.endswith("/spreadsheets"):
            return FakeResponse({"spreadsheetId": "sheet-123"})
        return FakeResponse()

    def put(self, url, json, timeout):
        self.calls.append(("PUT", url, json, timeout))
        return FakeResponse()


def test_finance_sheet_values_include_all_operations_and_ids():
    rows = build_finance_sheet_values([{
        "id": "txn-1", "occurred_at": "2026-12-27T10:00:00+05:00",
        "kind": "income", "amount_minor": 12345, "currency": "RUB",
        "category": "Salary", "description": "December",
    }])
    assert rows[0] == ["Дата", "Тип", "Сумма", "Валюта", "Категория", "Описание", "ID операции"]
    assert rows[1] == ["2026-12-27T10:00:00+05:00", "Доход", "123.45", "RUB", "Salary", "December", "txn-1"]


def test_sync_creates_sheet_clears_and_replaces_snapshot():
    holder = {}

    def factory(credentials):
        holder["session"] = FakeSession(credentials)
        return holder["session"]

    spreadsheet_id, url = sync_finance_transactions(object(), None, [], factory)
    calls = holder["session"].calls
    assert spreadsheet_id == "sheet-123"
    assert url.endswith("/d/sheet-123/edit")
    assert calls[0][0] == "POST"
    assert calls[0][2]["properties"]["title"] == SPREADSHEET_TITLE
    assert calls[0][2]["sheets"][0]["properties"]["title"] == SHEET_TITLE
    assert calls[1][1].endswith(f"/values/{SHEET_RANGE}:clear")
    assert calls[2][0] == "PUT"
    assert calls[2][1].endswith(f"/values/{SHEET_START}?valueInputOption=RAW")
    assert calls[2][2]["values"] == [["Дата", "Тип", "Сумма", "Валюта", "Категория", "Описание", "ID операции"]]


def test_sync_reuses_existing_spreadsheet():
    holder = {}

    def factory(credentials):
        holder["session"] = FakeSession(credentials)
        return holder["session"]

    spreadsheet_id, _ = sync_finance_transactions(object(), "existing-id", [], factory)
    assert spreadsheet_id == "existing-id"
    assert all(not call[1].endswith("/spreadsheets") for call in holder["session"].calls)
