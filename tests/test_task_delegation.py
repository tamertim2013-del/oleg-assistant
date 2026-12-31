from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.core.database import Database
from app.core.task_delegation import (
    DelegationError,
    DelegationLedger,
    DelegationRequest,
    DelegationRisk,
    IdempotencyConflict,
    approval_matches,
)


def make_request(**overrides):
    values = {
        "request_id": "request-1",
        "idempotency_key": "intent-1",
        "correlation_id": "corr-1",
        "capability": "openclaw.local.draft.create",
        "target": {"kind": "workspace_project", "id": "project-42"},
        "arguments": {"title": "Draft title", "body": "Draft body"},
        "risk": DelegationRisk.REVERSIBLE,
        "deadline": "2030-01-01T00:00:00+00:00",
    }
    values.update(overrides)
    return DelegationRequest(**values)


def test_fingerprint_is_canonical_and_bound_to_target_payload_and_risk():
    first = make_request(arguments={"body": "Draft body", "title": "Draft title"})
    reordered = make_request(arguments={"title": "Draft title", "body": "Draft body"})
    changed_target = make_request(target={"kind": "workspace_project", "id": "other"})
    changed_payload = make_request(arguments={"title": "Draft title", "body": "Changed"})
    changed_risk = make_request(risk=DelegationRisk.EXTERNALLY_VISIBLE)

    assert first.fingerprint == reordered.fingerprint
    assert first.fingerprint != changed_target.fingerprint
    assert first.fingerprint != changed_payload.fingerprint
    assert first.fingerprint != changed_risk.fingerprint


def test_request_rejects_invalid_deadline_schema_and_non_finite_json():
    with pytest.raises(DelegationError, match="timezone"):
        make_request(deadline="2030-01-01T00:00:00")
    with pytest.raises(DelegationError, match="schema"):
        make_request(schema_version=2)
    with pytest.raises(DelegationError, match="finite JSON"):
        make_request(arguments={"amount": float("nan")})


def test_approval_is_bound_to_exact_payload_and_expiry():
    now = datetime(2030, 1, 1, tzinfo=timezone.utc)
    future = (now + timedelta(minutes=2)).isoformat()
    past = (now - timedelta(seconds=1)).isoformat()
    fingerprint = make_request().fingerprint

    assert approval_matches(
        status="approved", approved_fingerprint=fingerprint,
        request_fingerprint=fingerprint, expires_at=future, now=now,
    )
    assert not approval_matches(
        status="approved", approved_fingerprint=fingerprint,
        request_fingerprint="tampered", expires_at=future, now=now,
    )
    assert not approval_matches(
        status="approved", approved_fingerprint=fingerprint,
        request_fingerprint=fingerprint, expires_at=past, now=now,
    )
    assert not approval_matches(
        status="pending", approved_fingerprint=fingerprint,
        request_fingerprint=fingerprint, expires_at=future, now=now,
    )
    assert not approval_matches(
        status="approved", approved_fingerprint=fingerprint,
        request_fingerprint=fingerprint, expires_at="invalid", now=now,
    )


def test_ledger_reserves_once_and_rejects_idempotency_collision(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    ledger = DelegationLedger(db)
    request = make_request()

    first, created = ledger.reserve(request)
    replay, replay_created = ledger.reserve(make_request(request_id="request-retry"))

    assert created is True
    assert replay_created is False
    assert replay["request_fingerprint"] == first["request_fingerprint"]
    assert replay["state"] == "validated"

    with pytest.raises(IdempotencyConflict):
        ledger.reserve(make_request(arguments={"title": "different payload"}))


def test_ledger_state_machine_blocks_dispatch_without_approval_and_blind_retry(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    ledger = DelegationLedger(db)
    request = make_request()
    ledger.reserve(request)

    with pytest.raises(DelegationError, match="Invalid delegation transition"):
        ledger.transition(request.idempotency_key, "dispatching")

    ledger.transition(request.idempotency_key, "approval_pending")
    ledger.transition(request.idempotency_key, "approved")
    ledger.transition(request.idempotency_key, "dispatching")
    unknown = ledger.transition(request.idempotency_key, "outcome_unknown")

    assert unknown["state"] == "outcome_unknown"
    with pytest.raises(DelegationError, match="Invalid delegation transition"):
        ledger.transition(request.idempotency_key, "dispatching")

    reconciled = ledger.transition(
        request.idempotency_key, "reconciled", result_ref="result:verified-42",
    )
    assert reconciled["state"] == "reconciled"
    assert reconciled["result_ref"] == "result:verified-42"


def test_ledger_does_not_persist_raw_arguments(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    ledger = DelegationLedger(db)
    request = make_request(arguments={"private_note": "sensitive-value"})
    ledger.reserve(request)

    row = ledger.get(request.idempotency_key)
    assert row is not None
    assert "sensitive-value" not in repr(row)
    assert "private_note" not in repr(row)
    assert row["request_fingerprint"] == request.fingerprint
