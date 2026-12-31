from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any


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

    def get(self, idempotency_key: str) -> dict[str, Any] | None:
        with self._db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM openclaw_delegations WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
        return dict(row) if row is not None else None
