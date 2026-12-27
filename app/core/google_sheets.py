from __future__ import annotations

from typing import Any, Iterable
from urllib.parse import quote

SHEETS_API = "https://sheets.googleapis.com/v4/spreadsheets"
SPREADSHEET_TITLE = "Олег — Финансы"
SHEET_TITLE = "Операции"
SHEET_RANGE = quote(f"'{SHEET_TITLE}'!A:Z", safe="")
SHEET_START = quote(f"'{SHEET_TITLE}'!A1", safe="")


def build_finance_sheet_values(transactions: Iterable[dict[str, Any]]) -> list[list[str]]:
    rows = [["Дата", "Тип", "Сумма", "Валюта", "Категория", "Описание", "ID операции"]]
    for item in transactions:
        rows.append([
            str(item.get("occurred_at") or ""),
            "Доход" if item.get("kind") == "income" else "Расход",
            f"{int(item.get('amount_minor') or 0) / 100:.2f}",
            str(item.get("currency") or "RUB"),
            str(item.get("category") or ""),
            str(item.get("description") or ""),
            str(item.get("id") or ""),
        ])
    return rows


def sync_finance_transactions(credentials: Any, spreadsheet_id: str | None,
                              transactions: Iterable[dict[str, Any]], session_factory=None) -> tuple[str, str]:
    """Replace the Oleg finance sheet with the current local ledger snapshot."""
    if session_factory is None:
        from google.auth.transport.requests import AuthorizedSession
        session_factory = AuthorizedSession
    session = session_factory(credentials)
    if not spreadsheet_id:
        response = session.post(SHEETS_API, json={
            "properties": {"title": SPREADSHEET_TITLE},
            "sheets": [{"properties": {"title": SHEET_TITLE}}],
        }, timeout=30)
        response.raise_for_status()
        spreadsheet_id = str(response.json()["spreadsheetId"])
    clear_url = f"{SHEETS_API}/{spreadsheet_id}/values/{SHEET_RANGE}:clear"
    cleared = session.post(clear_url, json={}, timeout=30)
    cleared.raise_for_status()
    update_url = f"{SHEETS_API}/{spreadsheet_id}/values/{SHEET_START}?valueInputOption=RAW"
    updated = session.put(update_url, json={
        "majorDimension": "ROWS",
        "values": build_finance_sheet_values(transactions),
    }, timeout=60)
    updated.raise_for_status()
    return spreadsheet_id, f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/edit"
