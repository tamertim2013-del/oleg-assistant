import pytest

from app.core.database import Database
from app.core.tool_execution_reconciliation import (
    ToolExecutionReconciliationStore,
    ToolReconciliationError,
)
from app.core.external_idempotency import (
    ProviderIdempotencyCapability,
    build_provider_idempotency_header,
    stable_external_idempotency_key,
)


def _pending(db, operation_id="op-1", tool_name="create_note"):
    with db.connection() as conn:
        conn.execute(
            """INSERT INTO tool_execution_journal(
                operation_id, tool_name, state, result_json, created_at, updated_at
            ) VALUES (?, ?, 'pending', NULL, '2027-01-01T00:00:00+00:00',
                      '2027-01-01T00:00:00+00:00')""",
            (operation_id, tool_name),
        )


def test_confirmed_executed_completes_journal_and_keeps_audit(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    _pending(db)
    store = ToolExecutionReconciliationStore(db)

    result = store.resolve(
        "op-1", tool_name="create_note", resolution="confirmed_executed",
        confirmed_by="user:local", evidence_note="Пользователь проверил созданную заметку.",
    )

    assert result["journal_completed"] is True
    assert result["retry_authorized"] is False
    with db.connection() as conn:
        row = conn.execute(
            "SELECT state, result_json FROM tool_execution_journal WHERE operation_id='op-1'"
        ).fetchone()
    assert row["state"] == "completed"
    assert '"reconciled_by_user": true' in row["result_json"]
    assert store.get_resolution("op-1")["confirmed_by"] == "user:local"
    assert store.list_unresolved() == []


def test_confirmed_not_executed_authorizes_new_id_not_replay(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    _pending(db)
    store = ToolExecutionReconciliationStore(db)

    result = store.resolve(
        "op-1", tool_name="create_note", resolution="confirmed_not_executed",
        confirmed_by="user:local", evidence_note="Проверено: заметка не создана.",
    )

    assert result["retry_authorized"] is True
    assert result["new_operation_id"]
    assert result["new_operation_id"] != "op-1"
    with db.connection() as conn:
        row = conn.execute(
            "SELECT state FROM tool_execution_journal WHERE operation_id='op-1'"
        ).fetchone()
    assert row["state"] == "pending"
    assert store.list_unresolved() == []


def test_reconciliation_requires_pending_operation_and_matching_tool(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    _pending(db)
    store = ToolExecutionReconciliationStore(db)
    with pytest.raises(ToolReconciliationError, match="Tool name"):
        store.resolve(
            "op-1", tool_name="delete_file", resolution="confirmed_executed",
            confirmed_by="user:local", evidence_note="Checked.",
        )
    store.resolve(
        "op-1", tool_name="create_note", resolution="confirmed_not_executed",
        confirmed_by="user:local", evidence_note="Checked not executed.",
    )
    with pytest.raises(ToolReconciliationError, match="already been reconciled"):
        store.resolve(
            "op-1", tool_name="create_note", resolution="confirmed_not_executed",
            confirmed_by="user:local", evidence_note="Checked not executed again.",
        )


def test_reconciliation_rejects_missing_confirmation_evidence(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    _pending(db)
    store = ToolExecutionReconciliationStore(db)
    with pytest.raises(ValueError, match="confirmer and evidence"):
        store.resolve(
            "op-1", tool_name="create_note", resolution="confirmed_executed",
            confirmed_by="", evidence_note="",
        )


def test_provider_idempotency_is_opt_in_and_deterministic():
    caps = {
        "example-payments": ProviderIdempotencyCapability(
            provider="example-payments", header_name="Idempotency-Key", max_key_length=128
        )
    }
    first = build_provider_idempotency_header(
        "example-payments", "operation-123", capabilities=caps
    )
    second = build_provider_idempotency_header(
        "example-payments", "operation-123", capabilities=caps
    )
    assert first == second
    assert first[0] == "Idempotency-Key"
    assert build_provider_idempotency_header(
        "unknown-provider", "operation-123", capabilities=caps
    ) is None


def test_external_key_is_namespaced_and_does_not_expose_operation_id():
    key = stable_external_idempotency_key("sensitive-operation-id")
    assert key.startswith("oleg_")
    assert "sensitive-operation-id" not in key
    assert key == stable_external_idempotency_key("sensitive-operation-id")
