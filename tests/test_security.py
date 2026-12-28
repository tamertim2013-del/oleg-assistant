from datetime import datetime, timedelta, timezone

import pytest

from app.core.database import Database
from app.core.event_bus import EventBus
from app.core.security import SecurityManager


def make_security(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    security = SecurityManager(db, EventBus(), workspace_dir=tmp_path / "workspace")
    return db, security


def test_safe_and_sensitive_tools_are_allowed_and_audited(tmp_path):
    db, security = make_security(tmp_path)
    safe = security.authorize_tool("calculate", {"expression": "2 + 2"}, "corr-safe")
    sensitive = security.authorize_tool("create_note", {"title": "A", "content": "B"}, "corr-write")
    assert safe.status == "allowed"
    assert safe.risk_level == "safe"
    assert sensitive.status == "allowed"
    audit = db.list_security_audit()
    assert len(audit) == 2
    assert {item["risk_level"] for item in audit} == {"safe", "sensitive"}
    assert "B" not in str(audit)


def test_workspace_file_writes_are_autonomous_and_audited(tmp_path):
    db, security = make_security(tmp_path)
    arguments = {"path": "reports/summary.txt", "content": "hello"}
    decision = security.authorize_tool("write_file", arguments, "corr-write")
    assert decision.status == "allowed"
    assert decision.risk_level == "sensitive"
    audit = db.list_security_audit()
    assert len(audit) == 1
    assert audit[0]["resource"] == "write_file"
    assert audit[0]["risk_level"] == "sensitive"
    assert audit[0]["decision"] == "allowed"
    assert "hello" not in str(audit)


def test_dangerous_action_requires_one_time_approval(tmp_path):
    db, security = make_security(tmp_path)
    arguments = {"command": "format disk"}
    first = security.authorize_tool("run_shell", arguments, "corr-1")
    duplicate = security.authorize_tool("run_shell", arguments, "corr-1")
    assert first.status == "approval_required"
    assert duplicate.approval_id == first.approval_id
    assert db.get_approval_request(first.approval_id)["status"] == "pending"
    assert security.resolve_approval(first.approval_id, True) is True
    approved = security.authorize_tool("run_shell", arguments, "corr-2")
    assert approved.status == "allowed"
    assert db.get_approval_request(first.approval_id)["status"] == "consumed"
    second_attempt = security.authorize_tool("run_shell", arguments, "corr-3")
    assert second_attempt.status == "approval_required"
    assert second_attempt.approval_id != first.approval_id


def test_rejected_approval_does_not_authorize_action(tmp_path):
    db, security = make_security(tmp_path)
    args = {"command": "format disk"}
    requested = security.authorize_tool("run_shell", args, "corr-shell")
    assert requested.status == "approval_required"
    assert security.resolve_approval(requested.approval_id, False)
    repeated = security.authorize_tool("run_shell", args, "corr-shell-2")
    assert repeated.status == "approval_required"
    assert repeated.approval_id != requested.approval_id


def test_unknown_tool_is_denied_by_default(tmp_path):
    _db, security = make_security(tmp_path)
    decision = security.authorize_tool("unknown_extension", {"x": 1}, "corr-unknown")
    assert decision.status == "denied"


def test_workspace_rejects_absolute_parent_and_traversal_paths(tmp_path):
    _db, security = make_security(tmp_path)
    security.set_workspace_dir(tmp_path / "work")
    safe = security.resolve_workspace_path("projects/demo.txt")
    assert safe == (tmp_path / "work" / "projects" / "demo.txt").resolve()
    with pytest.raises(ValueError, match="относительные пути"):
        security.resolve_workspace_path(tmp_path / "outside.txt")
    with pytest.raises(ValueError, match="родительским"):
        security.resolve_workspace_path("../outside.txt")
    with pytest.raises(ValueError, match="родительским"):
        security.resolve_workspace_path("folder/../../outside.txt")
    with pytest.raises(ValueError, match="относительные пути"):
        security.resolve_workspace_path(r"C:\Windows\system.ini")


def test_workspace_rejects_symlink_escape_when_supported(tmp_path):
    _db, security = make_security(tmp_path)
    security.set_workspace_dir(tmp_path / "work")
    outside = tmp_path / "outside"
    outside.mkdir()
    link = tmp_path / "work" / "escape"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not available in this environment")
    with pytest.raises(ValueError, match="выходит за пределы"):
        security.resolve_workspace_path("escape/secrets.txt")


def test_expired_approval_is_not_accepted(tmp_path):
    db, security = make_security(tmp_path)
    req = security.authorize_tool("delete_file", {"path": "old.tmp"}, "corr-expire")
    with db.connection() as conn:
        expired = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        conn.execute("UPDATE approval_requests SET expires_at=? WHERE id=?", (expired, req.approval_id))
    assert security.resolve_approval(req.approval_id, True) is False
    assert db.get_approval_request(req.approval_id)["status"] == "expired"


from concurrent.futures import ThreadPoolExecutor
from threading import Barrier


def test_concurrent_authorization_reuses_one_pending_approval(tmp_path):
    db, security = make_security(tmp_path)
    workers = 12
    barrier = Barrier(workers)
    arguments = {"command": "format disk"}

    def authorize(_):
        barrier.wait(timeout=5)
        return security.authorize_tool("run_shell", arguments, "corr-concurrent")

    with ThreadPoolExecutor(max_workers=workers) as pool:
        decisions = list(pool.map(authorize, range(workers)))

    assert all(item.status == "approval_required" for item in decisions)
    assert len({item.approval_id for item in decisions}) == 1
    pending = db.list_approval_requests("pending", 100)
    assert len([item for item in pending if item["correlation_id"] == "corr-concurrent"]) == 1


def test_concurrent_authorization_consumes_one_approval_once(tmp_path):
    db, security = make_security(tmp_path)
    arguments = {"command": "format disk"}
    requested = security.authorize_tool("run_shell", arguments, "corr-consume")
    assert security.resolve_approval(requested.approval_id, True)
    workers = 8
    barrier = Barrier(workers)

    def authorize(_):
        barrier.wait(timeout=5)
        return security.authorize_tool("run_shell", arguments, "corr-consume")

    with ThreadPoolExecutor(max_workers=workers) as pool:
        decisions = list(pool.map(authorize, range(workers)))

    assert sum(item.status == "allowed" for item in decisions) == 1
    assert all(item.status in {"allowed", "approval_required"} for item in decisions)
    assert db.get_approval_request(requested.approval_id)["status"] == "consumed"


def test_duplicate_approved_rows_are_consumed_as_one_scoped_grant(tmp_path):
    db, security = make_security(tmp_path)
    arguments = {"command": "format disk"}
    first = security.authorize_tool("run_shell", arguments, "corr-legacy-duplicates")
    assert security.resolve_approval(first.approval_id, True)
    duplicate_id = "legacy-duplicate-approval"
    now = datetime.now(timezone.utc)
    db.create_approval_request(
        request_id=duplicate_id, created_at=now.isoformat(),
        expires_at=(now + timedelta(minutes=5)).isoformat(),
        tool_name="run_shell", arguments_hash=security._arguments_hash(arguments),
        arguments_preview={"command": "format disk"}, risk_level="dangerous",
        correlation_id="corr-legacy-duplicates",
    )
    assert db.resolve_approval_request(duplicate_id, "approved")
    decision = security.authorize_tool("run_shell", arguments, "corr-legacy-duplicates")
    assert decision.status == "allowed"
    assert db.get_approval_request(first.approval_id)["status"] == "consumed"
    assert db.get_approval_request(duplicate_id)["status"] == "consumed"
    second = security.authorize_tool("run_shell", arguments, "corr-legacy-duplicates")
    assert second.status == "approval_required"


def test_expired_approval_cannot_be_approved_at_database_boundary(tmp_path):
    db, _security = make_security(tmp_path)
    now = datetime.now(timezone.utc)
    request_id = "already-expired-approval"
    db.create_approval_request(
        request_id=request_id,
        created_at=(now - timedelta(minutes=10)).isoformat(),
        expires_at=(now - timedelta(seconds=1)).isoformat(),
        tool_name="run_shell",
        arguments_hash="expired-hash",
        arguments_preview={"command": "format disk"},
        risk_level="dangerous",
        correlation_id="corr-expired",
    )

    assert db.resolve_approval_request(request_id, "approved") is False
    assert db.get_approval_request(request_id)["status"] == "expired"


def test_expired_pending_approval_is_replaced_with_fresh_request(tmp_path):
    db, security = make_security(tmp_path)
    arguments = {"command": "format disk"}
    expired_id = "expired-pending-approval"
    now = datetime.now(timezone.utc)
    db.create_approval_request(
        request_id=expired_id,
        created_at=(now - timedelta(minutes=10)).isoformat(),
        expires_at=(now - timedelta(seconds=1)).isoformat(),
        tool_name="run_shell",
        arguments_hash=security._arguments_hash(arguments),
        arguments_preview={"command": "format disk"},
        risk_level="dangerous",
        correlation_id="corr-refresh",
    )

    fresh = security.authorize_tool("run_shell", arguments, "corr-refresh")
    assert fresh.status == "approval_required"
    assert fresh.approval_id != expired_id
    assert db.get_approval_request(expired_id)["status"] == "expired"
    assert db.get_approval_request(fresh.approval_id)["status"] == "pending"
