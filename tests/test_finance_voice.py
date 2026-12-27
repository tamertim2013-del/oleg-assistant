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
    assert parse_finance_voice("???????? 850 ?????? ?? ???????? ??? 2 ?????") is None
    assert parse_finance_voice("???????? 850 ?????? ?? ???????? ? 200 ?????? ?? ?????") is None


def test_reject_multiple_categories_and_conflicting_dates():
    assert parse_finance_voice("???????? 850 ?????? ?? ???????? ? ????") is None
    assert parse_finance_voice("???????? 850 ?????? ?? ???????? ????? ? ???????") is None
