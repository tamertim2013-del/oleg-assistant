import pytest

from app.core.database import Database
from app.core.event_bus import EventBus
from app.core.security import SecurityManager
from app.core.tool_execution_recovery import (
    ToolExecutionRecoveryController,
    ToolExecutionRecoveryError,
)


def _setup(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    bus = EventBus()
    security = SecurityManager(db, bus, workspace_dir=tmp_path / "workspace")
    controller = ToolExecutionRecoveryController(db, security)
    with db.connection() as conn:
        conn.execute(
            """INSERT INTO tool_execution_journal(
                operation_id, tool_name, state, result_json, created_at, updated_at
            ) VALUES ('op-recovery', 'create_note', 'pending', NULL,
                      '2027-01-01T00:00:00+00:00', '2027-01-01T00:00:00+00:00')"""
        )
    return db, security, controller


def _request(controller):
    return controller.request_resolution(
        operation_id="op-recovery",
        tool_name="create_note",
        resolution="confirmed_executed",
        evidence_note="Пользователь проверил, что заметка действительно создана.",
        correlation_id="recovery-test",
    )


def test_recovery_requires_security_center_approval_and_consumes_it_atomically(tmp_path):
    db, security, controller = _setup(tmp_path)
    request = _request(controller)
    assert request["status"] == "approval_required"
    assert request["approval_id"]

    assert security.resolve_approval(request["approval_id"], True) is True
    result = controller.apply_approved_resolution(
        approval_id=request["approval_id"],
        operation_id="op-recovery",
        tool_name="create_note",
        resolution="confirmed_executed",
        evidence_note="Пользователь проверил, что заметка действительно создана.",
    )
    assert result["journal_completed"] is True
    assert result["retry_authorized"] is False

    approval = db.get_approval_request(request["approval_id"])
    assert approval["status"] == "consumed"
    with db.connection() as conn:
        journal = conn.execute(
            "SELECT state, result_json FROM tool_execution_journal WHERE operation_id='op-recovery'"
        ).fetchone()
        reconciliation = conn.execute(
            "SELECT confirmed_by, confirmation_reference FROM tool_execution_reconciliations WHERE operation_id='op-recovery'"
        ).fetchone()
    assert journal["state"] == "completed"
    assert '"reconciled_by_user": true' in journal["result_json"]
    assert reconciliation["confirmed_by"] == "user"
    assert reconciliation["confirmation_reference"] == request["approval_id"]


def test_repeated_recovery_request_preserves_approved_receipt(tmp_path):
    _, security, controller = _setup(tmp_path)
    first = _request(controller)
    assert security.resolve_approval(first["approval_id"], True) is True
    second = _request(controller)
    assert second["status"] == "approved"
    assert second["approval_id"] == first["approval_id"]


def test_approved_recovery_can_be_applied_after_controller_restart(tmp_path):
    db, security, controller = _setup(tmp_path)
    request = _request(controller)
    assert security.resolve_approval(request["approval_id"], True) is True

    restarted = ToolExecutionRecoveryController(db, security)
    result = restarted.apply_approved_request(request["approval_id"])
    assert result["journal_completed"] is True
    with db.connection() as conn:
        row = conn.execute(
            "SELECT state FROM tool_execution_journal WHERE operation_id='op-recovery'"
        ).fetchone()
    assert row["state"] == "completed"


def test_recovery_rejects_approval_for_changed_arguments_and_replay(tmp_path):
    db, security, controller = _setup(tmp_path)
    request = _request(controller)
    assert security.resolve_approval(request["approval_id"], True) is True

    with pytest.raises(ToolExecutionRecoveryError, match="действительного подтверждения"):
        controller.apply_approved_resolution(
            approval_id=request["approval_id"],
            operation_id="op-recovery",
            tool_name="create_note",
            resolution="confirmed_not_executed",
            evidence_note="Changed after approval.",
        )

    result = controller.apply_approved_resolution(
        approval_id=request["approval_id"],
        operation_id="op-recovery",
        tool_name="create_note",
        resolution="confirmed_executed",
        evidence_note="Пользователь проверил, что заметка действительно создана.",
    )
    assert result["journal_completed"] is True
    with pytest.raises(ToolExecutionRecoveryError, match="действительного подтверждения"):
        controller.apply_approved_resolution(
            approval_id=request["approval_id"],
            operation_id="op-recovery",
            tool_name="create_note",
            resolution="confirmed_executed",
            evidence_note="Пользователь проверил, что заметка действительно создана.",
        )


def test_recovery_request_rejects_non_pending_operation(tmp_path):
    db, security, controller = _setup(tmp_path)
    with db.connection() as conn:
        conn.execute(
            "UPDATE tool_execution_journal SET state='completed' WHERE operation_id='op-recovery'"
        )
    with pytest.raises(ToolExecutionRecoveryError, match="отсутствует, уже завершена"):
        _request(controller)
