from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from .coding_agent import CodingSession, CodingSessionState
from .model_runtime import ChatMessage


class CodingSessionStore:
    """Durable SQLite snapshots for resumable coding sessions."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS coding_sessions (
                    session_id TEXT PRIMARY KEY,
                    task TEXT NOT NULL,
                    capabilities_json TEXT NOT NULL,
                    workspace_only INTEGER NOT NULL,
                    state TEXT NOT NULL,
                    messages_json TEXT NOT NULL,
                    steps INTEGER NOT NULL,
                    pending_tool TEXT,
                    pending_arguments_json TEXT,
                    last_result_json TEXT,
                    final_text TEXT,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def save(self, session: CodingSession) -> None:
        messages = [{"role": item.role, "content": item.content} for item in session.messages]
        with self._connect() as db:
            db.execute("""
                INSERT INTO coding_sessions (
                    session_id, task, capabilities_json, workspace_only, state, messages_json,
                    steps, pending_tool, pending_arguments_json, last_result_json, final_text, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(session_id) DO UPDATE SET
                    task=excluded.task, capabilities_json=excluded.capabilities_json,
                    workspace_only=excluded.workspace_only, state=excluded.state,
                    messages_json=excluded.messages_json, steps=excluded.steps,
                    pending_tool=excluded.pending_tool,
                    pending_arguments_json=excluded.pending_arguments_json,
                    last_result_json=excluded.last_result_json, final_text=excluded.final_text,
                    updated_at=CURRENT_TIMESTAMP
            """, (
                session.session_id, session.task, json.dumps(sorted(session.capabilities)),
                int(session.workspace_only), session.state.value,
                json.dumps(messages, ensure_ascii=False), session.steps, session.pending_tool,
                json.dumps(session.pending_arguments, ensure_ascii=False) if session.pending_arguments is not None else None,
                json.dumps(session.last_result, ensure_ascii=False, default=str) if session.last_result is not None else None,
                session.final_text,
            ))

    def load(self, session_id: str) -> CodingSession | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM coding_sessions WHERE session_id=?", (session_id,)).fetchone()
        if row is None:
            return None
        session = CodingSession(
            task=row["task"],
            capabilities=frozenset(json.loads(row["capabilities_json"])),
            workspace_only=bool(row["workspace_only"]),
            session_id=row["session_id"],
            state=CodingSessionState(row["state"]),
            messages=[ChatMessage(**item) for item in json.loads(row["messages_json"])],
            steps=row["steps"],
            pending_tool=row["pending_tool"],
            pending_arguments=json.loads(row["pending_arguments_json"]) if row["pending_arguments_json"] else None,
            last_result=json.loads(row["last_result_json"]) if row["last_result_json"] else None,
            final_text=row["final_text"],
        )
        return session

    def list_recent(self, *, limit: int = 50) -> list[dict[str, Any]]:
        if not 1 <= limit <= 200:
            raise ValueError("limit must be 1..200")
        with self._connect() as db:
            rows = db.execute(
                "SELECT session_id, task, state, steps, updated_at FROM coding_sessions "
                "ORDER BY updated_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(row) for row in rows]
