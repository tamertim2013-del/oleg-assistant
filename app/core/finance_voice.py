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
_NUMBER_PATTERN = r"(?:\d{1,3}(?:[ \u00a0]\d{3})+|\d+)(?:[.,]\d{1,2})?"
_AMOUNT = re.compile(rf"(?<!\w)({_NUMBER_PATTERN})\s*(?:\u20bd|\u0440\u0443\u0431(?:\u043b\u0435\u0439|\u043b\u044f|\u043b\u044c)?\.?|\u0440\.?)(?!\w)", re.I)
_AMOUNT_BARE = re.compile(rf"(?<!\w)({_NUMBER_PATTERN})(?!\w)")
_CATEGORY_ALIASES = {
    "продукты": ("продукт", "магазин", "супермаркет", "еда", r"ед"),
    "транспорт": ("такси", "бензин", "топливо", "проезд", "метро", "автобус"),
    "жильё": ("аренд", "квартир", "коммунал", "жкх"),
    "кафе": ("кафе", "ресторан", "кофе", "обед", "ужин"),
    "здоровье": ("аптек", "лекарств", "врач", "клиник"),
    "зарплата": ("зарплат", "аванс"),
    "перевод": ("перевод", "вернул долг", "возврат"),
}


def _matches_category_alias(text: str, alias: str) -> bool:
    lowered_alias = alias.lower()
    start = 0
    while True:
        index = text.find(lowered_alias, start)
        if index < 0:
            return False
        before = text[index - 1] if index else ''
        after_index = index + len(lowered_alias)
        after = text[after_index] if after_index < len(text) else ''
        before_is_word = bool(before) and (before.isalnum() or before == '_')
        after_is_word = bool(after) and (after.isalnum() or after == '_')
        if not before_is_word and (' ' not in lowered_alias or not after_is_word):
            return True
        start = index + 1


def parse_finance_voice(text: str, now: Optional[datetime] = None) -> Optional[FinanceVoiceDraft]:
    """Parse a conservative Russian income/expense utterance; return None if ambiguous."""
    raw = " ".join(str(text or "").strip().split())
    if not raw:
        return None
    expense = bool(_KIND_EXPENSE.search(raw))
    income = bool(_KIND_INCOME.search(raw))
    if expense == income:
        return None

    # Currency-marked amounts do not make additional numbers harmless.
    # Reject "850 rubles for 2 children" rather than drafting the wrong entry.
    amount_candidates = list(_AMOUNT_BARE.finditer(raw))
    if len(amount_candidates) != 1:
        return None
    amount_match = _AMOUNT.search(raw) or amount_candidates[0]
    try:
        amount = Decimal(amount_match.group(1).replace(" ", "").replace("\u00a0", "").replace(",", "."))
    except InvalidOperation:
        return None
    if not amount.is_finite() or amount <= 0 or amount > Decimal("1000000000"):
        return None

    lowered = raw.lower()
    matched_categories = [
        label
        for label, aliases in _CATEGORY_ALIASES.items()
        if any(_matches_category_alias(lowered, alias) for alias in aliases)
    ]
    if len(matched_categories) != 1:
        return None
    category = matched_categories[0]

    has_yesterday = bool(re.search(r"\b\u0432\u0447\u0435\u0440\u0430\b", lowered))
    has_today = bool(re.search(r"\b\u0441\u0435\u0433\u043e\u0434\u043d\u044f\b", lowered))
    if has_yesterday and has_today:
        return None

    date = None
    if has_yesterday:
        date = ((now or datetime.now()).replace(hour=12, minute=0, second=0, microsecond=0))
        from datetime import timedelta
        date -= timedelta(days=1)
    elif has_today:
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
