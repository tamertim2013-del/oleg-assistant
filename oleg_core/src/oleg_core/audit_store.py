from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from .models import utc_now


@dataclass(frozen=True, slots=True)
class AuditRecord:
    audit_id: str
    tool_name: str
    status: str
    details: dict[str, Any]
    correlation_id: str
    created_at: str


class AuditStore:
    """Append-only tool audit trail. Callers must redact secrets before recording details."""

    def __init__(self, database: str | Path) -> None:
        self.database = str(database)
        Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS tool_audit (
                audit_id TEXT PRIMARY KEY, tool_name TEXT NOT NULL, status TEXT NOT NULL,
                details_json TEXT NOT NULL, correlation_id TEXT NOT NULL, created_at TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_tool_audit_created ON tool_audit(created_at)")

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        return db

    def record(self, tool_name: str, status: str, details: dict[str, Any], correlation_id: str) -> str:
        audit_id = str(uuid4())
        with self._connect() as db:
            db.execute("INSERT INTO tool_audit VALUES (?,?,?,?,?,?)", (
                audit_id, tool_name, status, json.dumps(details, ensure_ascii=False, default=str),
                correlation_id, utc_now().isoformat()))
        return audit_id

    def list_recent(self, limit: int = 100) -> list[AuditRecord]:
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        with self._connect() as db:
            rows = db.execute("SELECT * FROM tool_audit ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [AuditRecord(row["audit_id"], row["tool_name"], row["status"],
                            json.loads(row["details_json"]), row["correlation_id"], row["created_at"])
                for row in rows]
