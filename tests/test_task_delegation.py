from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest

from app.core.database import Database
from app.core.task_delegation import (
    DelegationApprovalGate,
    DelegationCoordinator,
    DelegationError,
    DelegationLedger,
    DelegationPolicyProof,
    DelegationPreparation,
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
    gate = DelegationApprovalGate(db)
    approval_id, created = gate.request(request)
    assert created is True
    assert db.resolve_approval_request(approval_id, "approved") is True
    proof = gate.consume(request, approval_id)
    ledger.approve(request.idempotency_key, proof)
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



def test_concurrent_reservations_are_idempotent_across_connections(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    ledger = DelegationLedger(db)
    request = make_request()

    def reserve_once(index):
        # Distinct request IDs are allowed on a replay; the canonical payload,
        # capability, target and risk remain identical.
        return ledger.reserve(make_request(request_id=f"request-{index}"))

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(reserve_once, range(24)))

    rows = [row for row, _created in results]
    created_count = sum(1 for _row, created in results if created)
    assert created_count == 1
    assert {row["request_fingerprint"] for row in rows} == {request.fingerprint}
    assert {row["state"] for row in rows} == {"validated"}
    assert ledger.get(request.idempotency_key) is not None


def test_policy_allowed_path_is_distinct_from_user_approval(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    ledger = DelegationLedger(db)
    request = make_request(risk=DelegationRisk.READ_ONLY)
    ledger.reserve(request)

    with pytest.raises(DelegationError, match="read-only policy proof"):
        ledger.transition(request.idempotency_key, "policy_allowed")
    proof = DelegationPolicyProof(
        request_fingerprint=request.fingerprint,
        capability=request.capability,
        decision="allowed",
        policy_id="local-policy-v1",
    )
    allowed = ledger.allow_by_policy(request.idempotency_key, proof)
    assert allowed["state"] == "policy_allowed"
    dispatched = ledger.transition(
        request.idempotency_key, "dispatching", expected_state="policy_allowed",
    )
    assert dispatched["state"] == "dispatching"


def test_delegation_approval_is_exact_scope_expiring_and_one_time(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    gate = DelegationApprovalGate(db)
    request = make_request()
    approval_id, created = gate.request(request)
    assert created is True

    replay_id, replay_created = gate.request(make_request(request_id="retry"))
    assert replay_id == approval_id
    assert replay_created is False

    changed = make_request(arguments={"title": "different payload"})
    assert db.resolve_approval_request(approval_id, "approved") is True
    with pytest.raises(DelegationError, match="exact delegation"):
        gate.consume(changed, approval_id)

    proof = gate.consume(request, approval_id)
    assert proof.idempotency_key == request.idempotency_key
    assert proof.request_fingerprint == request.fingerprint
    with pytest.raises(DelegationError, match="No approved request matches this exact delegation"):
        gate.consume(request, approval_id)


def test_ledger_cannot_mark_approval_without_consumed_proof(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    ledger = DelegationLedger(db)
    request = make_request()
    ledger.reserve(request)
    ledger.transition(request.idempotency_key, "approval_pending")

    with pytest.raises(DelegationError, match="consumed exact-scope"):
        ledger.transition(request.idempotency_key, "approved")


def test_expired_delegation_approval_cannot_be_consumed(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    gate = DelegationApprovalGate(db)
    request = make_request()
    approval_id, _created = gate.request(request)
    assert db.resolve_approval_request(approval_id, "approved") is True
    with pytest.raises(DelegationError, match="expired"):
        gate.consume(
            request, approval_id,
            now=datetime.now(timezone.utc) + timedelta(hours=2),
        )



def test_concurrent_approval_consumption_succeeds_exactly_once(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    gate = DelegationApprovalGate(db)
    request = make_request()
    approval_id, _created = gate.request(request)
    assert db.resolve_approval_request(approval_id, "approved") is True

    def consume_once(_index):
        try:
            return gate.consume(request, approval_id)
        except DelegationError:
            return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(consume_once, range(16)))

    proofs = [proof for proof in results if proof is not None]
    assert len(proofs) == 1
    assert proofs[0].approval_id == approval_id



def test_coordinator_requires_policy_proof_before_read_only_dispatch(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    coordinator = DelegationCoordinator(db)
    request = make_request(risk=DelegationRisk.READ_ONLY)

    denied = coordinator.prepare(request)
    assert denied.state == "policy_denied"
    with pytest.raises(DelegationError, match="not authorized"):
        coordinator.begin_dispatch(request)

    allowed_request = make_request(
        request_id="read-allowed",
        idempotency_key="read-allowed-key",
        risk=DelegationRisk.READ_ONLY,
    )
    proof = DelegationPolicyProof(
        request_fingerprint=allowed_request.fingerprint,
        capability=allowed_request.capability,
        decision="allowed",
        policy_id="core-policy-v1",
    )
    prepared = coordinator.prepare(allowed_request, policy_proof=proof)
    assert prepared.state == "policy_allowed"
    dispatching = coordinator.begin_dispatch(allowed_request)
    assert dispatching["state"] == "dispatching"


def test_coordinator_approval_flow_and_ambiguous_outcome_never_retries(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    coordinator = DelegationCoordinator(db)
    request = make_request(risk=DelegationRisk.EXTERNALLY_VISIBLE)

    prepared = coordinator.prepare(request)
    assert prepared.state == "approval_pending"
    assert prepared.approval_id
    with pytest.raises(DelegationError, match="not authorized"):
        coordinator.begin_dispatch(request)

    assert db.resolve_approval_request(prepared.approval_id, "approved") is True
    approved = coordinator.approve(request, prepared.approval_id)
    assert approved["state"] == "approved"

    dispatching = coordinator.begin_dispatch(request)
    assert dispatching["state"] == "dispatching"
    unknown = coordinator.mark_outcome_unknown(request.idempotency_key)
    assert unknown["state"] == "outcome_unknown"
    with pytest.raises(DelegationError, match="not authorized"):
        coordinator.begin_dispatch(request)


def test_coordinator_replay_does_not_reopen_or_reapprove_reservation(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    coordinator = DelegationCoordinator(db)
    request = make_request(risk=DelegationRisk.EXTERNALLY_VISIBLE)

    first = coordinator.prepare(request)
    second = coordinator.prepare(make_request(
        request_id="second-attempt", risk=DelegationRisk.EXTERNALLY_VISIBLE,
    ))
    assert first.approval_id
    assert second.created is False
    assert second.state == "approval_pending"
    assert second.approval_id == first.approval_id
    assert db.get_approval_request(first.approval_id)["status"] == "pending"


def test_coordinator_rejects_expired_deadline_before_reserving(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    coordinator = DelegationCoordinator(db)
    request = make_request(deadline=(datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat())

    with pytest.raises(DelegationError, match="deadline has expired"):
        coordinator.prepare(request)
    assert coordinator.ledger.get(request.idempotency_key) is None



def test_approval_gate_uses_deterministic_id_for_concurrent_retries(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    gate = DelegationApprovalGate(db)
    request = make_request(risk=DelegationRisk.EXTERNALLY_VISIBLE)

    def create_once(_index):
        return gate.request(request)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(create_once, range(16)))

    assert len({approval_id for approval_id, _created in results}) == 1
    assert sum(1 for _approval_id, created in results if created) == 1
    approval_id = results[0][0]
    assert db.get_approval_request(approval_id)["status"] == "pending"
