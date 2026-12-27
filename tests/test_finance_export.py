from openpyxl import load_workbook

from app.core.finance_export import export_finance_xlsx


def test_finance_xlsx_export_contains_rows_and_formats(tmp_path):
    target = tmp_path / "finance.xlsx"
    export_finance_xlsx([
        {"occurred_at": "2026-12-01T10:30:00+05:00", "kind": "income",
         "amount_minor": 125050, "currency": "RUB", "category": "\u0417\u0430\u0440\u043f\u043b\u0430\u0442\u0430",
         "description": "\u0414\u0435\u043a\u0430\u0431\u0440\u044c"},
        {"occurred_at": "2026-12-02T12:00:00+05:00", "kind": "expense",
         "amount_minor": 25025, "currency": "RUB", "category": "\u041f\u0440\u043e\u0434\u0443\u043a\u0442\u044b",
         "description": ""},
    ], target)

    workbook = load_workbook(target, data_only=True)
    sheet = workbook["\u041e\u043f\u0435\u0440\u0430\u0446\u0438\u0438"]
    assert sheet.max_row == 3
    assert sheet["B2"].value == "\u0414\u043e\u0445\u043e\u0434"
    assert sheet["C2"].value == 1250.5
    assert sheet["E3"].value == "\u041f\u0440\u043e\u0434\u0443\u043a\u0442\u044b"
    assert sheet.freeze_panes == "A2"
    assert sheet.auto_filter.ref == "A1:F3"
