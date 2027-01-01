from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from app.core.database import Database


class ToolReconciliationError(RuntimeError):
    """A journal entry cannot be reconciled safely."""


class ToolExecutionReconciliationStore:
    """Persist explicit human resolutions for ambiguous external tool operations.

    This API is intentionally not registered as an LLM tool. The desktop/API
    confirmation boundary must call it only after an authenticated user action.
    A retry resolution authorizes a *new* operation ID; it never replays the
    ambiguous operation ID.
    """

    def __init__(self, db: Database) -> None:
        self.db = db
        with self.db.connection() as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS tool_execution_reconciliations (
                    operation_id TEXT PRIMARY KEY,
                    tool_name TEXT NOT NULL,
                    resolution TEXT NOT NULL CHECK(
                        resolution IN ('confirmed_executed', 'confirmed_not_executed')
                    ),
                    confirmed_by TEXT NOT NULL,
                    evidence_note TEXT NOT NULL,
                    confirmation_reference TEXT NOT NULL DEFAULT '',
                    new_operation_id TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(operation_id) REFERENCES tool_execution_journal(operation_id)
                )"""
            )
            conn.execute(
                """CREATE UNIQUE INDEX IF NOT EXISTS idx_tool_reconciliation_new_operation
                   ON tool_execution_reconciliations(new_operation_id)
                   WHERE new_operation_id IS NOT NULL"""
            )

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def resolve(
        self,
        operation_id: str,
        *,
        tool_name: str,
        resolution: str,
        confirmed_by: str,
        evidence_note: str,
        confirmation_reference: str = "",
    ) -> dict[str, Any]:
        operation_id = str(operation_id).strip()
        tool_name = str(tool_name).strip()
        confirmed_by = str(confirmed_by).strip()
        evidence_note = str(evidence_note).strip()
        confirmation_reference = str(confirmation_reference).strip()
        if not operation_id or not tool_name:
            raise ValueError("operation_id and tool_name are required")
        if resolution not in {"confirmed_executed", "confirmed_not_executed"}:
            raise ValueError("Unsupported reconciliation resolution")
        if not confirmed_by or not evidence_note:
            raise ValueError("An authenticated confirmer and evidence note are required")

        now = self._now()
        new_operation_id = str(uuid4()) if resolution == "confirmed_not_executed" else None
        with self.db.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT tool_name, state FROM tool_execution_journal WHERE operation_id=?",
                (operation_id,),
            ).fetchone()
            if row is None:
                raise ToolReconciliationError("Operation does not exist in the durable journal")
            if row["tool_name"] != tool_name:
                raise ToolReconciliationError("Tool name does not match the journal entry")
            if row["state"] != "pending":
                raise ToolReconciliationError("Only ambiguous pending operations can be reconciled")
            existing = conn.execute(
                "SELECT resolution, new_operation_id FROM tool_execution_reconciliations WHERE operation_id=?",
                (operation_id,),
            ).fetchone()
            if existing is not None:
                raise ToolReconciliationError("Operation has already been reconciled")

            conn.execute(
                """INSERT INTO tool_execution_reconciliations(
                    operation_id, tool_name, resolution, confirmed_by, evidence_note,
                    confirmation_reference, new_operation_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (operation_id, tool_name, resolution, confirmed_by, evidence_note,
                 confirmation_reference, new_operation_id, now),
            )
            if resolution == "confirmed_executed":
                result = json.dumps(
                    {"success": True, "reconciled_by_user": True,
                     "reconciliation_operation_id": operation_id},
                    ensure_ascii=False,
                )
                cursor = conn.execute(
                    """UPDATE tool_execution_journal
                       SET state='completed', result_json=?, updated_at=?
                       WHERE operation_id=? AND state='pending'""",
                    (result, now, operation_id),
                )
                if cursor.rowcount != 1:
                    raise ToolReconciliationError("Journal state changed during reconciliation")
            conn.commit()

        return {
            "operation_id": operation_id,
            "resolution": resolution,
            "new_operation_id": new_operation_id,
            "retry_authorized": resolution == "confirmed_not_executed",
            "journal_completed": resolution == "confirmed_executed",
        }

    def list_unresolved(self, limit: int = 100) -> list[dict[str, Any]]:
        bounded = max(1, min(500, int(limit)))
        with self.db.connection() as conn:
            rows = conn.execute(
                """SELECT j.operation_id, j.tool_name, j.state, j.created_at, j.updated_at
                   FROM tool_execution_journal AS j
                   LEFT JOIN tool_execution_reconciliations AS r
                     ON r.operation_id=j.operation_id
                   WHERE j.state='pending' AND r.operation_id IS NULL
                   ORDER BY j.updated_at ASC LIMIT ?""",
                (bounded,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_resolution(self, operation_id: str) -> dict[str, Any] | None:
        with self.db.connection() as conn:
            row = conn.execute(
                """SELECT operation_id, tool_name, resolution, confirmed_by,
                          evidence_note, confirmation_reference, new_operation_id, created_at
                   FROM tool_execution_reconciliations WHERE operation_id=?""",
                (str(operation_id),),
            ).fetchone()
        return dict(row) if row is not None else None
