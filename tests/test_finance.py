from app.core.database import Database


def test_finance_transactions_crud_and_summary(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    income_id = db.create_finance_transaction(
        "income", 125050, "????????", "???????? ??????",
        "2026-12-01T10:00:00+05:00",
    )
    expense_id = db.create_finance_transaction(
        "expense", 25025, "????????", "???????",
        "2026-12-02T12:00:00+05:00",
    )
    assert income_id and expense_id
    assert db.get_finance_summary() == {
        "income_minor": 125050, "expense_minor": 25025, "balance_minor": 100025,
    }
    assert len(db.list_finance_transactions(kind="income")) == 1
    assert len(db.list_finance_transactions(start_at="2026-12-02", end_at="2026-12-03")) == 1
    db.delete_finance_transaction(expense_id)
    assert db.get_finance_summary()["balance_minor"] == 125050
    assert [row["id"] for row in db.list_finance_transactions()] == [income_id]


def test_finance_validation_and_additive_migration(tmp_path):
    path = tmp_path / "oleg.sqlite3"
    db = Database(path)
    db.create_note("Existing note", "Must remain")
    for args in (("transfer", 100, "Other"), ("income", 0, "Salary")):
        try:
            db.create_finance_transaction(*args)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid finance input must be rejected")
    upgraded = Database(path)
    assert upgraded.list_notes()[0]["title"] == "Existing note"
    assert upgraded.list_finance_transactions() == []
    assert upgraded.get_finance_summary() == {
        "income_minor": 0, "expense_minor": 0, "balance_minor": 0,
    }
