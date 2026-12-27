from datetime import datetime
from decimal import Decimal

from app.core.finance_voice import parse_finance_voice


def test_parse_russian_expense_with_amount_and_date():
    draft = parse_finance_voice("Потратил 850 рублей на продукты сегодня", datetime(2026, 12, 27, 9, 0))
    assert draft is not None
    assert draft.kind == "expense"
    assert draft.amount == Decimal("850")
    assert draft.category == "продукты"
    assert draft.occurred_at == "2026-12-27T12:00"


def test_parse_income_salary():
    draft = parse_finance_voice("Получил зарплату 75000 руб")
    assert draft is not None
    assert draft.kind == "income"
    assert draft.amount == Decimal("75000")
    assert draft.category == "зарплата"


def test_parse_decimal_comma_and_yesterday():
    draft = parse_finance_voice("Оплатил 1250,50 ₽ такси вчера", datetime(2026, 12, 27, 9, 0))
    assert draft is not None
    assert draft.amount == Decimal("1250.50")
    assert draft.category == "транспорт"
    assert draft.occurred_at == "2026-12-26T12:00"


def test_reject_ambiguous_or_incomplete_utterances():
    assert parse_finance_voice("850 рублей на продукты") is None
    assert parse_finance_voice("Потратил деньги на продукты") is None
    assert parse_finance_voice("Потратил 850 рублей") is None
    assert parse_finance_voice("Получил 500 и потратил 300 на продукты") is None


def test_reject_non_positive_amount():
    assert parse_finance_voice("Потратил 0 рублей на продукты") is None


def test_reject_multiple_numbers_even_with_currency():
    assert parse_finance_voice("\u041f\u043e\u0442\u0440\u0430\u0442\u0438\u043b 850 \u0440\u0443\u0431\u043b\u0435\u0439 \u043d\u0430 \u043f\u0440\u043e\u0434\u0443\u043a\u0442\u044b \u0434\u043b\u044f 2 \u0434\u0435\u0442\u0435\u0439") is None
    assert parse_finance_voice("\u041f\u043e\u0442\u0440\u0430\u0442\u0438\u043b 850 \u0440\u0443\u0431\u043b\u0435\u0439 \u043d\u0430 \u043f\u0440\u043e\u0434\u0443\u043a\u0442\u044b \u0438 200 \u0440\u0443\u0431\u043b\u0435\u0439 \u043d\u0430 \u0442\u0430\u043a\u0441\u0438") is None


def test_reject_multiple_categories_and_conflicting_dates():
    assert parse_finance_voice("\u041f\u043e\u0442\u0440\u0430\u0442\u0438\u043b 850 \u0440\u0443\u0431\u043b\u0435\u0439 \u043d\u0430 \u043f\u0440\u043e\u0434\u0443\u043a\u0442\u044b \u0432 \u043a\u0430\u0444\u0435") is None
    assert parse_finance_voice("\u041f\u043e\u0442\u0440\u0430\u0442\u0438\u043b 850 \u0440\u0443\u0431\u043b\u0435\u0439 \u043d\u0430 \u043f\u0440\u043e\u0434\u0443\u043a\u0442\u044b \u0432\u0447\u0435\u0440\u0430 \u0438 \u0441\u0435\u0433\u043e\u0434\u043d\u044f") is None


def test_category_aliases_match_stems_without_substring_false_positives():
    food = parse_finance_voice("\u041f\u043e\u0442\u0440\u0430\u0442\u0438\u043b 850 \u0440\u0443\u0431\u043b\u0435\u0439 \u043d\u0430 \u0435\u0434\u0443")
    assert food is not None
    assert food.category == "\u043f\u0440\u043e\u0434\u0443\u043a\u0442\u044b"
    assert parse_finance_voice("\u041f\u043e\u0442\u0440\u0430\u0442\u0438\u043b 850 \u0440\u0443\u0431\u043b\u0435\u0439 \u043d\u0430 \u043f\u043e\u0431\u0435\u0434\u0443") is None


def test_parse_amount_with_thousands_separator():
    draft = parse_finance_voice("\u041f\u043e\u0442\u0440\u0430\u0442\u0438\u043b 1 500 \u0440\u0443\u0431\u043b\u0435\u0439 \u043d\u0430 \u043f\u0440\u043e\u0434\u0443\u043a\u0442\u044b")
    assert draft is not None
    assert draft.amount == Decimal("1500")
    assert draft.category == "\u043f\u0440\u043e\u0434\u0443\u043a\u0442\u044b"

    draft_nbsp = parse_finance_voice("\u041f\u043e\u0442\u0440\u0430\u0442\u0438\u043b 12\u00a0500,50 \u0440\u0443\u0431 \u043d\u0430 \u043f\u0440\u043e\u0434\u0443\u043a\u0442\u044b")
    assert draft_nbsp is not None
    assert draft_nbsp.amount == Decimal("12500.50")
