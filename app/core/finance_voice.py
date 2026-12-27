from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Optional


@dataclass(frozen=True)
class FinanceVoiceDraft:
    kind: str
    amount: Decimal
    category: str
    description: str
    occurred_at: Optional[str] = None


_KIND_EXPENSE = re.compile(r"\b(?:потратил(?:а)?|оплатил(?:а)?|купил(?:а)?|расход|покупка|заплатил(?:а)?)\b", re.I)
_KIND_INCOME = re.compile(r"\b(?:получил(?:а)?|заработал(?:а)?|поступил(?:о)?|доход|зарплата|выручка)\b", re.I)
_AMOUNT = re.compile(r"(?<!\w)(\d+(?:[.,]\d{1,2})?)\s*(?:₽|руб(?:лей|ля|ль)?\.?|р\.?)(?!\w)", re.I)
_AMOUNT_BARE = re.compile(r"(?<!\w)(\d+(?:[.,]\d{1,2})?)(?!\w)")
_CATEGORY_ALIASES = {
    "продукты": ("продукт", "магазин", "супермаркет", "еда"),
    "транспорт": ("такси", "бензин", "топливо", "проезд", "метро", "автобус"),
    "жильё": ("аренд", "квартир", "коммунал", "жкх"),
    "кафе": ("кафе", "ресторан", "кофе", "обед", "ужин"),
    "здоровье": ("аптек", "лекарств", "врач", "клиник"),
    "зарплата": ("зарплат", "аванс"),
    "перевод": ("перевод", "вернул долг", "возврат"),
}


def parse_finance_voice(text: str, now: Optional[datetime] = None) -> Optional[FinanceVoiceDraft]:
    """Parse a conservative Russian income/expense utterance; return None if ambiguous."""
    raw = " ".join(str(text or "").strip().split())
    if not raw:
        return None
    expense = bool(_KIND_EXPENSE.search(raw))
    income = bool(_KIND_INCOME.search(raw))
    if expense == income:
        return None

    amount_match = _AMOUNT.search(raw)
    if amount_match is None:
        candidates = list(_AMOUNT_BARE.finditer(raw))
        if len(candidates) != 1:
            return None
        amount_match = candidates[0]
    try:
        amount = Decimal(amount_match.group(1).replace(",", "."))
    except InvalidOperation:
        return None
    if not amount.is_finite() or amount <= 0 or amount > Decimal("1000000000"):
        return None

    lowered = raw.lower()
    category = ""
    for label, aliases in _CATEGORY_ALIASES.items():
        if any(alias in lowered for alias in aliases):
            category = label
            break
    if not category:
        return None

    date = None
    if re.search(r"\bвчера\b", lowered):
        date = ((now or datetime.now()).replace(hour=12, minute=0, second=0, microsecond=0))
        from datetime import timedelta
        date -= timedelta(days=1)
    elif re.search(r"\bсегодня\b", lowered):
        date = (now or datetime.now()).replace(hour=12, minute=0, second=0, microsecond=0)
    occurred_at = date.isoformat(timespec="minutes") if date else None

    description = raw
    description = _AMOUNT.sub("", description, count=1) if _AMOUNT.search(description) else description
    description = _AMOUNT_BARE.sub("", description, count=1) if not _AMOUNT.search(raw) else description
    description = re.sub(r"\b(?:потратил(?:а)?|оплатил(?:а)?|купил(?:а)?|расход|покупка|заплатил(?:а)?|получил(?:а)?|заработал(?:а)?|поступил(?:о)?|доход|зарплата|выручка|сегодня|вчера)\b", "", description, flags=re.I)
    description = re.sub(r"\s+", " ", description).strip(" ,.;:-")
    return FinanceVoiceDraft(
        kind="expense" if expense else "income",
        amount=amount,
        category=category,
        description=description,
        occurred_at=occurred_at,
    )
