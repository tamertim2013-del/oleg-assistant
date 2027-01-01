from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from app.core.database import Database
from app.core.security import SecurityManager
from app.core.tool_execution_reconciliation import ToolExecutionReconciliationStore


class ToolExecutionRecoveryError(RuntimeError):
    """Raised when an ambiguous tool operation cannot be recovered safely."""


class ToolExecutionRecoveryController:
    """Two-step, user-approved reconciliation boundary for the UI.

    This controller is intentionally not registered as a model-callable tool.
    The UI first requests approval, the user approves through Security Center,
    and only then can the exact request be atomically applied.
    """

    TOOL_NAME = "tool_execution_reconciliation"

    def __init__(self, db: Database, security: SecurityManager) -> None:
        self.db = db
        self.security = security
        self.reconciliation_store = ToolExecutionReconciliationStore(db)
        with self.db.connection() as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS tool_recovery_requests (
                    approval_id TEXT PRIMARY KEY,
                    operation_id TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    resolution TEXT NOT NULL,
                    evidence_note TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )"""
            )

    @staticmethod
    def _canonical_hash(arguments: dict[str, Any]) -> str:
        canonical = json.dumps(arguments, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def request_resolution(
        self,
        *,
        operation_id: str,
        tool_name: str,
        resolution: str,
        evidence_note: str,
        correlation_id: str = "",
    ) -> dict[str, Any]:
        args = {
            "operation_id": str(operation_id).strip(),
            "tool_name": str(tool_name).strip(),
            "resolution": str(resolution).strip(),
            "evidence_note": str(evidence_note).strip(),
        }
        if not all(args.values()):
            raise ValueError("Все поля разрешения операции обязательны.")
        if args["resolution"] not in {"confirmed_executed", "confirmed_not_executed"}:
            raise ValueError("Недопустимый вариант разрешения операции.")
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT tool_name, state FROM tool_execution_journal WHERE operation_id=?",
                (args["operation_id"],),
            ).fetchone()
        if row is None or row["tool_name"] != args["tool_name"] or row["state"] != "pending":
            raise ToolExecutionRecoveryError("Операция отсутствует, уже завершена или не совпадает с инструментом.")

        args_hash = self.security._arguments_hash(args)
        existing = self.db.find_approval_by_hash(
            args_hash, ("pending", "approved"), self.TOOL_NAME
        )
        if existing is not None:
            try:
                still_valid = datetime.fromisoformat(existing["expires_at"]) > self.security._utc_now()
            except (TypeError, ValueError):
                still_valid = False
            if still_valid:
                return {
                    "status": "approval_required" if existing["status"] == "pending" else "approved",
                    "approval_id": existing["id"],
                    "message": "Ожидается подтверждение пользователя." if existing["status"] == "pending"
                               else "Подтверждение пользователя получено; можно применить разрешение.",
                    "operation_id": args["operation_id"],
                    "resolution": args["resolution"],
                }
        decision = self.security.authorize_tool(self.TOOL_NAME, args, correlation_id)
        if decision.approval_id:
            with self.db.connection() as conn:
                conn.execute(
                    """INSERT OR IGNORE INTO tool_recovery_requests(
                        approval_id, operation_id, tool_name, resolution, evidence_note, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)""",
                    (decision.approval_id, args["operation_id"], args["tool_name"],
                     args["resolution"], args["evidence_note"], datetime.now(timezone.utc).isoformat()),
                )
        return {
            "status": decision.status,
            "approval_id": decision.approval_id,
            "message": decision.reason,
            "operation_id": args["operation_id"],
            "resolution": args["resolution"],
        }

    def apply_approved_request(self, approval_id: str) -> dict[str, Any]:
        """Apply the exact durable request bound to a one-time approved receipt."""
        with self.db.connection() as conn:
            row = conn.execute(
                """SELECT operation_id, tool_name, resolution, evidence_note
                   FROM tool_recovery_requests WHERE approval_id=?""",
                (str(approval_id),),
            ).fetchone()
        if row is None:
            raise ToolExecutionRecoveryError("Не найдено сохранённое разрешение операции.")
        return self.apply_approved_resolution(
            approval_id=str(approval_id),
            operation_id=row["operation_id"],
            tool_name=row["tool_name"],
            resolution=row["resolution"],
            evidence_note=row["evidence_note"],
        )

    def apply_approved_resolution(
        self,
        *,
        approval_id: str,
        operation_id: str,
        tool_name: str,
        resolution: str,
        evidence_note: str,
    ) -> dict[str, Any]:
        args = {
            "operation_id": str(operation_id).strip(),
            "tool_name": str(tool_name).strip(),
            "resolution": str(resolution).strip(),
            "evidence_note": str(evidence_note).strip(),
        }
        if not all(args.values()) or args["resolution"] not in {
            "confirmed_executed", "confirmed_not_executed"
        }:
            raise ValueError("Некорректные данные разрешения операции.")
        expected_hash = self._canonical_hash(args)
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        new_operation_id = str(uuid4()) if args["resolution"] == "confirmed_not_executed" else None

        try:
            with self.db.connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                approval = conn.execute(
                    "SELECT * FROM approval_requests WHERE id=?", (str(approval_id),)
                ).fetchone()
                if (
                    approval is None
                    or approval["tool_name"] != self.TOOL_NAME
                    or approval["arguments_hash"] != expected_hash
                    or approval["status"] != "approved"
                ):
                    raise ToolExecutionRecoveryError("Нет действительного подтверждения именно для этой операции.")
                try:
                    if datetime.fromisoformat(approval["expires_at"]) <= now_dt:
                        raise ToolExecutionRecoveryError("Подтверждение операции истекло.")
                except (TypeError, ValueError) as exc:
                    raise ToolExecutionRecoveryError("Некорректный срок подтверждения.") from exc

                journal = conn.execute(
                    "SELECT tool_name, state FROM tool_execution_journal WHERE operation_id=?",
                    (args["operation_id"],),
                ).fetchone()
                if (
                    journal is None
                    or journal["tool_name"] != args["tool_name"]
                    or journal["state"] != "pending"
                ):
                    raise ToolExecutionRecoveryError("Запись журнала изменилась; разрешение отменено.")

                consumed = conn.execute(
                    """UPDATE approval_requests SET status='consumed', resolved_at=?
                       WHERE id=? AND tool_name=? AND arguments_hash=? AND status='approved'""",
                    (now, str(approval_id), self.TOOL_NAME, expected_hash),
                )
                if consumed.rowcount != 1:
                    raise ToolExecutionRecoveryError("Подтверждение уже использовано или изменено.")

                conn.execute(
                    """INSERT INTO tool_execution_reconciliations(
                        operation_id, tool_name, resolution, confirmed_by, evidence_note,
                        confirmation_reference, new_operation_id, created_at
                    ) VALUES (?, ?, ?, 'user', ?, ?, ?, ?)""",
                    (args["operation_id"], args["tool_name"], args["resolution"],
                     args["evidence_note"], str(approval_id), new_operation_id, now),
                )
                journal_completed = args["resolution"] == "confirmed_executed"
                if journal_completed:
                    result_json = json.dumps(
                        {"success": True, "reconciled_by_user": True,
                         "reconciliation_operation_id": args["operation_id"]},
                        ensure_ascii=False,
                    )
                    changed = conn.execute(
                        """UPDATE tool_execution_journal
                           SET state='completed', result_json=?, updated_at=?
                           WHERE operation_id=? AND state='pending'""",
                        (result_json, now, args["operation_id"]),
                    )
                    if changed.rowcount != 1:
                        raise ToolExecutionRecoveryError("Не удалось атомарно завершить запись журнала.")
                conn.commit()
        except sqlite3.IntegrityError as exc:
            raise ToolExecutionRecoveryError("Разрешение уже существует или нарушает целостность журнала.") from exc

        self.security.record_audit(
            "tool_execution_reconciliation", args["operation_id"], "dangerous", "approved",
            "Пользователь подтвердил сверку неоднозначной операции.",
            approval["correlation_id"] or "",
            {"resolution": args["resolution"], "approval_id": str(approval_id)},
            actor="user",
        )
        return {
            "operation_id": args["operation_id"],
            "resolution": args["resolution"],
            "journal_completed": journal_completed,
            "retry_authorized": not journal_completed,
            "new_operation_id": new_operation_id,
        }
