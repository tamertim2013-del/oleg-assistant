from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


HEADERS = ("\u0414\u0430\u0442\u0430", "\u0422\u0438\u043f", "\u0421\u0443\u043c\u043c\u0430", "\u0412\u0430\u043b\u044e\u0442\u0430", "\u041a\u0430\u0442\u0435\u0433\u043e\u0440\u0438\u044f", "\u041e\u043f\u0438\u0441\u0430\u043d\u0438\u0435")


def export_finance_xlsx(transactions: Iterable[dict[str, Any]], destination: Path) -> Path:
    """Write finance transactions to a formatted Excel workbook."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "\u041e\u043f\u0435\u0440\u0430\u0446\u0438\u0438"
    sheet.append(HEADERS)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="263445")
        cell.alignment = Alignment(horizontal="center")
    for item in transactions:
        raw_date = str(item.get("occurred_at") or "")
        try:
            date_value = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
            if date_value.tzinfo:
                date_value = date_value.replace(tzinfo=None)
        except ValueError:
            date_value = raw_date
        amount = int(item.get("amount_minor") or 0) / 100
        sheet.append((
            date_value,
            "\u0414\u043e\u0445\u043e\u0434" if item.get("kind") == "income" else "\u0420\u0430\u0441\u0445\u043e\u0434",
            amount,
            str(item.get("currency") or "RUB"),
            str(item.get("category") or ""),
            str(item.get("description") or ""),
        ))
        row = sheet.max_row
        sheet.cell(row, 1).number_format = "dd.mm.yyyy hh:mm"
        sheet.cell(row, 3).number_format = '#,##0.00'
    widths = (22, 14, 16, 12, 24, 48)
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    sheet.sheet_view.showGridLines = False
    workbook.save(destination)
    return destination
