from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any
from uuid import uuid4, uuid5, NAMESPACE_URL


class DelegationError(RuntimeError):
    """A delegated action violates the local Oleg contract."""


class IdempotencyConflict(DelegationError):
    """An idempotency key was reused for a different request."""


class DelegationRisk(str, Enum):
    READ_ONLY = "read_only"
    REVERSIBLE = "reversible"
    EXTERNALLY_VISIBLE = "externally_visible"
    DESTRUCTIVE = "destructive"


CAPABILITY_PATTERN = re.compile(r"^[a-z][a-z0-9_.-]{1,127}$")
MAX_REQUEST_BYTES = 256 * 1024

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "validated": frozenset({"policy_denied", "approval_pending", "policy_allowed"}),
    "policy_allowed": frozenset({"dispatching", "failed", "expired"}),
    "approval_pending": frozenset({"approved", "rejected", "expired"}),
    "approved": frozenset({"dispatching", "rejected", "expired"}),
    "dispatching": frozenset({"acknowledged", "failed", "outcome_unknown"}),
    "acknowledged": frozenset({"verified", "failed", "outcome_unknown"}),
    "outcome_unknown": frozenset({"reconciled", "verified", "failed"}),
    "policy_denied": frozenset(),
    "rejected": frozenset(),
    "expired": frozenset(),
    "verified": frozenset(),
    "reconciled": frozenset(),
    "failed": frozenset(),
}


def _canonical_json(value: Any) -> bytes:
    try:
        encoded = json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise DelegationError("Delegation request must contain finite JSON values only.") from exc
    if len(encoded) > MAX_REQUEST_BYTES:
        raise DelegationError("Delegation request exceeds the configured size limit.")
    return encoded


@dataclass(frozen=True, slots=True)
class DelegationRequest:
    request_id: str
    idempotency_key: str
    correlation_id: str
    capability: str
    target: dict[str, Any]
    arguments: dict[str, Any]
    risk: DelegationRisk
    deadline: str
    schema_version: int = 1

    def __post_init__(self) -> None:
        for name, value in (
            ("request_id", self.request_id),
            ("idempotency_key", self.idempotency_key),
            ("correlation_id", self.correlation_id),
        ):
            if not isinstance(value, str) or not value or len(value) > 128:
                raise DelegationError(f"{name} must contain 1..128 characters.")
        if not isinstance(self.capability, str) or not CAPABILITY_PATTERN.fullmatch(self.capability):
            raise DelegationError("Capability name is invalid.")
        if not isinstance(self.target, dict) or not self.target:
            raise DelegationError("Delegation target must be a non-empty JSON object.")
        if not isinstance(self.arguments, dict):
            raise DelegationError("Delegation arguments must be a JSON object.")
        if self.schema_version != 1:
            raise DelegationError("Unsupported delegation schema version.")
        if not isinstance(self.risk, DelegationRisk):
            raise DelegationError("Delegation risk class is invalid.")
        try:
            deadline = datetime.fromisoformat(self.deadline.replace("Z", "+00:00"))
        except (AttributeError, TypeError, ValueError) as exc:
            raise DelegationError("Deadline must be an RFC3339 timestamp.") from exc
        if deadline.tzinfo is None or deadline.utcoffset() is None:
            raise DelegationError("Deadline must include an explicit timezone offset.")
        _canonical_json(self.fingerprint_payload())

    def fingerprint_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "capability": self.capability,
            "target": self.target,
            "arguments": self.arguments,
            "risk": self.risk.value,
        }

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(_canonical_json(self.fingerprint_payload())).hexdigest()

    @property
    def target_fingerprint(self) -> str:
        return hashlib.sha256(_canonical_json(self.target)).hexdigest()


@dataclass(frozen=True, slots=True)
class DelegationPolicyProof:
    """Exact-scope result emitted after Oleg's local capability policy evaluation."""

    request_fingerprint: str
    capability: str
    decision: str
    policy_id: str


@dataclass(frozen=True, slots=True)
class DelegationApprovalProof:
    """Evidence that an exact delegation approval was atomically consumed."""

    approval_id: str
    idempotency_key: str
    request_fingerprint: str
    consumed_at: str


class DelegationApprovalGate:
    """Bridge exact delegation fingerprints to Oleg's existing SQLite approval queue."""

    TOOL_NAME = "openclaw_delegate"

    def __init__(self, database: Any, ttl: timedelta = timedelta(minutes=5)) -> None:
        if ttl.total_seconds() <= 0 or ttl > timedelta(hours=1):
            raise ValueError("Delegation approval TTL must be between zero and one hour.")
        self._db = database
        self._ttl = ttl

    def request(self, request: DelegationRequest) -> tuple[str, bool]:
        now = datetime.now(timezone.utc)
        approval_id = str(uuid5(
            NAMESPACE_URL,
            f"oleg-openclaw-delegation:{request.idempotency_key}:{request.fingerprint}",
        ))
        existing = self._db.get_approval_request(approval_id)
        if existing is not None:
            if (
                existing.get("tool_name") != self.TOOL_NAME
                or existing.get("arguments_hash") != request.fingerprint
            ):
                raise IdempotencyConflict("Deterministic approval ID is bound to another request.")
            return approval_id, False
        created = self._db.create_delegation_approval_request(
            request_id=approval_id,
            created_at=now.isoformat(),
            expires_at=(now + self._ttl).isoformat(),
            arguments_hash=request.fingerprint,
            arguments_preview={
                "capability": request.capability,
                "target_fingerprint": request.target_fingerprint,
                "request_fingerprint": request.fingerprint,
                "risk": request.risk.value,
            },
            risk_level="dangerous" if request.risk in {
                DelegationRisk.EXTERNALLY_VISIBLE, DelegationRisk.DESTRUCTIVE,
            } else "sensitive",
            reason="Делегированное действие требует подтверждения точного отпечатка запроса.",
            correlation_id=request.correlation_id,
        )
        return approval_id, created

    def get_request(self, approval_id: str) -> dict[str, Any] | None:
        return self._db.get_approval_request(approval_id)

    def consume(
        self, request: DelegationRequest, approval_id: str,
        now: datetime | None = None,
    ) -> DelegationApprovalProof:
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None or current.utcoffset() is None:
            raise ValueError("Approval consumption time must be timezone-aware.")
        approval = self._db.get_approval_request(approval_id)
        if (
            approval is None
            or approval.get("tool_name") != self.TOOL_NAME
            or approval.get("arguments_hash") != request.fingerprint
        ):
            raise DelegationError("No approved request matches this exact delegation.")
        if approval.get("status") == "consumed":
            raise DelegationError("Delegation approval was already consumed.")
        if approval.get("status") != "approved":
            raise DelegationError("No approved request matches this exact delegation.")
        try:
            expires_at = datetime.fromisoformat(approval["expires_at"].replace("Z", "+00:00"))
        except (AttributeError, TypeError, ValueError) as exc:
            raise DelegationError("Delegation approval expiry is invalid.") from exc
        if expires_at.tzinfo is None or expires_at.utcoffset() is None or expires_at <= current:
            raise DelegationError("Delegation approval has expired.")
        consumed = self._db.consume_approval_request(
            approval_id, tool_name=self.TOOL_NAME,
            arguments_hash=request.fingerprint, now=current.isoformat(),
        )
        if not consumed:
            raise DelegationError("Delegation approval was already consumed or changed concurrently.")
        return DelegationApprovalProof(
            approval_id=approval_id,
            idempotency_key=request.idempotency_key,
            request_fingerprint=request.fingerprint,
            consumed_at=current.isoformat(),
        )


def approval_matches(
    *,
    status: str,
    approved_fingerprint: str,
    request_fingerprint: str,
    expires_at: str,
    now: datetime | None = None,
) -> bool:
    """Check exact-payload approval freshness; caller must atomically consume it."""
    if status != "approved" or not approved_fingerprint or approved_fingerprint != request_fingerprint:
        return False
    try:
        expiry = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError):
        return False
    if expiry.tzinfo is None or expiry.utcoffset() is None:
        return False
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("Approval comparison time must be timezone-aware.")
    return expiry > current


@dataclass(frozen=True, slots=True)
class DelegationPreparation:
    idempotency_key: str
    state: str
    created: bool
    approval_id: str = ""


class DelegationCoordinator:
    """Coordinates policy, approval and durable state; deliberately does not dispatch."""

    def __init__(
        self, database: Any, *,
        ledger: DelegationLedger | None = None,
        approval_gate: DelegationApprovalGate | None = None,
    ) -> None:
        self.ledger = ledger or DelegationLedger(database)
        self.approval_gate = approval_gate or DelegationApprovalGate(database)

    @staticmethod
    def _deadline(request: DelegationRequest, now: datetime) -> datetime:
        deadline = datetime.fromisoformat(request.deadline.replace("Z", "+00:00"))
        if deadline.tzinfo is None or deadline.utcoffset() is None:
            raise DelegationError("Delegation deadline must include a timezone.")
        if deadline <= now:
            raise DelegationError("Delegation request deadline has expired.")
        return deadline

    def prepare(
        self, request: DelegationRequest, *,
        policy_proof: DelegationPolicyProof | None = None,
        now: datetime | None = None,
    ) -> DelegationPreparation:
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None or current.utcoffset() is None:
            raise ValueError("Coordinator time must be timezone-aware.")
        self._deadline(request, current)
        row, created = self.ledger.reserve(request)
        if not created and row["state"] != "validated":
            # Never reopen, re-approve or re-dispatch an existing idempotency key.
            approval_id = ""
            if row["state"] == "approval_pending":
                existing_id, _ = self.approval_gate.request(request)
                existing = self.approval_gate.get_request(existing_id)
                if existing is not None and existing.get("status") in {"pending", "approved"}:
                    approval_id = existing_id
            return DelegationPreparation(
                request.idempotency_key, row["state"], False, approval_id,
            )

        if request.risk == DelegationRisk.READ_ONLY:
            if (
                policy_proof is None
                or policy_proof.request_fingerprint != request.fingerprint
                or policy_proof.capability != request.capability
                or policy_proof.decision != "allowed"
                or not policy_proof.policy_id
            ):
                denied = self.ledger.transition(
                    request.idempotency_key, "policy_denied",
                    expected_state="validated",
                    error_code="local_policy_not_allowed",
                )
                return DelegationPreparation(
                    request.idempotency_key, denied["state"], True,
                )
            try:
                allowed = self.ledger.allow_by_policy(request.idempotency_key, policy_proof)
                state = allowed["state"]
            except DelegationError:
                latest = self.ledger.get(request.idempotency_key)
                if latest is None or latest["state"] not in {"policy_allowed", "dispatching"}:
                    raise
                state = latest["state"]
            return DelegationPreparation(
                request.idempotency_key, state, created,
            )

        approval_id, _approval_created = self.approval_gate.request(request)
        try:
            pending = self.ledger.transition(
                request.idempotency_key, "approval_pending",
                expected_state="validated",
            )
            state = pending["state"]
        except DelegationError:
            latest = self.ledger.get(request.idempotency_key)
            if latest is None or latest["state"] not in {"approval_pending", "approved"}:
                raise
            state = latest["state"]
        return DelegationPreparation(
            request.idempotency_key, state, created, approval_id,
        )

    def approve(self, request: DelegationRequest, approval_id: str) -> dict[str, Any]:
        proof = self.approval_gate.consume(request, approval_id)
        return self.ledger.approve(request.idempotency_key, proof)

    def begin_dispatch(
        self, request: DelegationRequest, *, now: datetime | None = None,
    ) -> dict[str, Any]:
        current = now or datetime.now(timezone.utc)
        self._deadline(request, current)
        row = self.ledger.get(request.idempotency_key)
        if row is None or row["request_fingerprint"] != request.fingerprint:
            raise DelegationError("Dispatch request does not match its durable reservation.")
        if row["state"] not in {"approved", "policy_allowed"}:
            raise DelegationError("Delegation is not authorized for dispatch.")
        return self.ledger.transition(
            request.idempotency_key, "dispatching",
            expected_state=row["state"],
        )

    def mark_outcome_unknown(self, idempotency_key: str) -> dict[str, Any]:
        """Record ambiguous transport outcome; caller must reconcile, never retry blindly."""
        row = self.ledger.get(idempotency_key)
        if row is None or row["state"] not in {"dispatching", "acknowledged"}:
            raise DelegationError("Only an in-flight delegation can have an unknown outcome.")
        return self.ledger.transition(
            idempotency_key, "outcome_unknown", expected_state=row["state"],
            error_code="transport_outcome_unknown",
        )


class DelegationLedger:
    """SQLite-backed idempotency and dispatch-state ledger.

    Stores fingerprints and bounded metadata only, never raw request arguments,
    credentials, Gateway tokens or unredacted execution output.
    """

    def __init__(self, database: Any) -> None:
        self._db = database
        with self._db.connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS openclaw_delegations (
                    idempotency_key TEXT PRIMARY KEY,
                    request_id TEXT NOT NULL,
                    correlation_id TEXT NOT NULL,
                    request_fingerprint TEXT NOT NULL,
                    capability TEXT NOT NULL,
                    target_fingerprint TEXT NOT NULL,
                    risk TEXT NOT NULL,
                    state TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    result_ref TEXT NOT NULL DEFAULT '',
                    error_code TEXT NOT NULL DEFAULT ''
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_openclaw_delegations_state "
                "ON openclaw_delegations(state, updated_at)"
            )

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def reserve(self, request: DelegationRequest) -> tuple[dict[str, Any], bool]:
        """Create a validated reservation or return an existing identical request."""
        now = self._now()
        with self._db.connection() as conn:
            # INSERT-first makes reservation race-safe across independent SQLite
            # connections/processes. The primary key arbitrates concurrent callers;
            # the winner's fingerprint is checked below before any dispatch decision.
            cursor = conn.execute(
                """
                INSERT INTO openclaw_delegations (
                    idempotency_key, request_id, correlation_id, request_fingerprint,
                    capability, target_fingerprint, risk, state, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'validated', ?, ?)
                ON CONFLICT(idempotency_key) DO NOTHING
                """,
                (
                    request.idempotency_key, request.request_id, request.correlation_id,
                    request.fingerprint, request.capability, request.target_fingerprint,
                    request.risk.value, now, now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM openclaw_delegations WHERE idempotency_key=?",
                (request.idempotency_key,),
            ).fetchone()
            if row is None:
                raise DelegationError("Delegation reservation could not be read after insert.")
            existing = dict(row)
            if existing["request_fingerprint"] != request.fingerprint:
                raise IdempotencyConflict(
                    "Idempotency key is already bound to a different request fingerprint."
                )
            return existing, cursor.rowcount == 1

    def transition(
        self,
        idempotency_key: str,
        target_state: str,
        *,
        result_ref: str = "",
        error_code: str = "",
        expected_state: str | None = None,
        approval_proof: DelegationApprovalProof | None = None,
        policy_proof: DelegationPolicyProof | None = None,
    ) -> dict[str, Any]:
        if len(result_ref) > 256 or len(error_code) > 96:
            raise DelegationError("Delegation result metadata exceeds its limit.")
        now = self._now()
        with self._db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM openclaw_delegations WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if row is None:
                raise DelegationError("Delegation reservation was not found.")
            current = dict(row)
            source_state = current["state"]
            if expected_state is not None and source_state != expected_state:
                raise DelegationError("Delegation state changed concurrently.")
            if target_state == "approved" and (
                approval_proof is None
                or approval_proof.idempotency_key != idempotency_key
                or approval_proof.request_fingerprint != current["request_fingerprint"]
                or not approval_proof.approval_id
            ):
                raise DelegationError("Use approve() with a consumed exact-scope approval proof.")
            if target_state == "policy_allowed" and (
                policy_proof is None
                or policy_proof.request_fingerprint != current["request_fingerprint"]
                or not policy_proof.capability == current["capability"]
                or policy_proof.decision != "allowed"
                or not policy_proof.policy_id
                or current["risk"] != DelegationRisk.READ_ONLY.value
            ):
                raise DelegationError("Use allow_by_policy() with a matching read-only policy proof.")
            if target_state not in ALLOWED_TRANSITIONS.get(source_state, frozenset()):
                raise DelegationError(f"Invalid delegation transition: {source_state} -> {target_state}.")
            cursor = conn.execute(
                """
                UPDATE openclaw_delegations
                   SET state=?, updated_at=?, result_ref=?, error_code=?
                 WHERE idempotency_key=? AND state=?
                """,
                (target_state, now, result_ref, error_code, idempotency_key, source_state),
            )
            if cursor.rowcount != 1:
                raise DelegationError("Delegation state changed concurrently.")
            updated = conn.execute(
                "SELECT * FROM openclaw_delegations WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            return dict(updated)

    def allow_by_policy(
        self, idempotency_key: str, proof: DelegationPolicyProof,
    ) -> dict[str, Any]:
        """Allow a read-only delegation only after an exact local policy decision."""
        if not isinstance(proof, DelegationPolicyProof):
            raise DelegationError("A local policy proof is required.")
        return self.transition(
            idempotency_key, "policy_allowed", expected_state="validated",
            policy_proof=proof,
        )

    def approve(
        self, idempotency_key: str, proof: DelegationApprovalProof,
    ) -> dict[str, Any]:
        """Advance to approved only with a consumed proof bound to this reservation."""
        if not isinstance(proof, DelegationApprovalProof):
            raise DelegationError("A consumed delegation approval proof is required.")
        current = self.get(idempotency_key)
        if current is None:
            raise DelegationError("Delegation reservation was not found.")
        if (
            proof.idempotency_key != idempotency_key
            or proof.request_fingerprint != current["request_fingerprint"]
            or not proof.approval_id
        ):
            raise DelegationError("Approval proof does not match this delegation request.")
        return self.transition(
            idempotency_key, "approved", expected_state="approval_pending",
            approval_proof=proof,
        )

    def get(self, idempotency_key: str) -> dict[str, Any] | None:
        with self._db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM openclaw_delegations WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
        return dict(row) if row is not None else None
