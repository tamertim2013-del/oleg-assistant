from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


class Database:
    """Локальное SQLite-хранилище Олега. Схема расширяется без удаления старых данных."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conversation_locks: dict[str, threading.Lock] = {}
        self._conversation_locks_guard = threading.Lock()
        self._init_schema()

    def conversation_lock(self, conversation_id: str) -> threading.Lock:
        """Return the process-wide lock shared by desktop and mobile chat paths."""
        key = str(conversation_id)
        with self._conversation_locks_guard:
            return self._conversation_locks.setdefault(key, threading.Lock())

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=20)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    @contextmanager
    def connection(self):
        conn = self.connect()
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connection() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL,
                    FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_messages_conversation
                    ON messages(conversation_id, created_at);
                CREATE TABLE IF NOT EXISTS clarification_sessions (
                    conversation_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL CHECK(status IN ('pending', 'resolved', 'cancelled', 'expired')),
                    original_goal TEXT NOT NULL,
                    question TEXT NOT NULL,
                    answer TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_clarification_sessions_status
                    ON clarification_sessions(status, updated_at);
                CREATE TABLE IF NOT EXISTS notes (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, content TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, due_at TEXT,
                    status TEXT NOT NULL DEFAULT 'scheduled', created_at TEXT NOT NULL,
                    completed_at TEXT
                );
                CREATE TABLE IF NOT EXISTS reminder_deliveries (
                    id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    delivered_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_reminder_deliveries_pending
                    ON reminder_deliveries(delivered_at, created_at);
                CREATE TABLE IF NOT EXISTS finance_transactions (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL CHECK(kind IN ('income', 'expense')),
                    amount_minor INTEGER NOT NULL CHECK(amount_minor > 0),
                    currency TEXT NOT NULL DEFAULT 'RUB',
                    category TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    occurred_at TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_finance_transactions_date
                    ON finance_transactions(occurred_at, kind);
                CREATE TABLE IF NOT EXISTS events (
                    id TEXT PRIMARY KEY, event_type TEXT NOT NULL, source TEXT NOT NULL,
                    payload TEXT NOT NULL, correlation_id TEXT NOT NULL,
                    occurred_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_events_occurred_at ON events(occurred_at);
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY, value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'general',
                    tags TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT 'explicit',
                    pinned INTEGER NOT NULL DEFAULT 0,
                    archived INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_memories_active
                    ON memories(archived, pinned, updated_at);
                CREATE TABLE IF NOT EXISTS agent_tasks (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'created',
                    priority TEXT NOT NULL DEFAULT 'normal',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    started_at TEXT,
                    completed_at TEXT,
                    correlation_id TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    retry_count INTEGER NOT NULL DEFAULT 0,
                    max_retries INTEGER NOT NULL DEFAULT 3,
                    next_retry_at TEXT,
                    error_message TEXT NOT NULL DEFAULT '',
                    payload_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE INDEX IF NOT EXISTS idx_agent_tasks_status
                    ON agent_tasks(status, priority, created_at);
                CREATE TABLE IF NOT EXISTS task_dependencies (
                    task_id TEXT NOT NULL,
                    depends_on_task_id TEXT NOT NULL,
                    PRIMARY KEY(task_id, depends_on_task_id),
                    FOREIGN KEY(task_id) REFERENCES agent_tasks(id) ON DELETE CASCADE,
                    FOREIGN KEY(depends_on_task_id) REFERENCES agent_tasks(id) ON DELETE CASCADE,
                    CHECK(task_id != depends_on_task_id)
                );
                CREATE TABLE IF NOT EXISTS task_checkpoints (
                    id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    checkpoint_key TEXT NOT NULL,
                    checkpoint_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(task_id, checkpoint_key),
                    FOREIGN KEY(task_id) REFERENCES agent_tasks(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS security_audit (
                    id TEXT PRIMARY KEY,
                    occurred_at TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    resource TEXT NOT NULL DEFAULT '',
                    risk_level TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    reason TEXT NOT NULL DEFAULT '',
                    correlation_id TEXT NOT NULL DEFAULT '',
                    details_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE INDEX IF NOT EXISTS idx_security_audit_occurred_at
                    ON security_audit(occurred_at);
                CREATE TABLE IF NOT EXISTS approval_requests (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    resolved_at TEXT,
                    tool_name TEXT NOT NULL,
                    arguments_hash TEXT NOT NULL,
                    arguments_preview_json TEXT NOT NULL DEFAULT '{}',
                    risk_level TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    requested_by TEXT NOT NULL DEFAULT 'agent',
                    reason TEXT NOT NULL DEFAULT '',
                    correlation_id TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_approval_requests_status
                    ON approval_requests(status, created_at);
                CREATE INDEX IF NOT EXISTS idx_approval_requests_hash
                    ON approval_requests(arguments_hash, status);
                CREATE TABLE IF NOT EXISTS memory_vectors (
                    memory_id TEXT PRIMARY KEY,
                    model TEXT,
                    dim INTEGER,
                    vector BLOB,
                    updated_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_memory_vectors_model
                    ON memory_vectors(model);
                CREATE TABLE IF NOT EXISTS rag_documents (
                    doc_id TEXT PRIMARY KEY,
                    path TEXT UNIQUE,
                    title TEXT,
                    sha256 TEXT,
                    chunk_count INTEGER,
                    indexed_at TEXT
                );
                CREATE TABLE IF NOT EXISTS rag_chunks (
                    chunk_id TEXT PRIMARY KEY,
                    doc_id TEXT,
                    ordinal INTEGER,
                    text TEXT,
                    vector BLOB,
                    model TEXT,
                    dim INTEGER
                );
                CREATE INDEX IF NOT EXISTS idx_rag_chunks_doc
                    ON rag_chunks(doc_id, ordinal);
                CREATE TABLE IF NOT EXISTS knowledge_nodes (
                    id TEXT PRIMARY KEY,
                    node_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    source_type TEXT NOT NULL DEFAULT 'manual',
                    source_id TEXT NOT NULL DEFAULT '',
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(source_type, source_id)
                );
                CREATE INDEX IF NOT EXISTS idx_knowledge_nodes_type
                    ON knowledge_nodes(node_type, updated_at);
                CREATE TABLE IF NOT EXISTS knowledge_edges (
                    id TEXT PRIMARY KEY,
                    source_id TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    relation_type TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    UNIQUE(source_id, target_id, relation_type),
                    FOREIGN KEY(source_id) REFERENCES knowledge_nodes(id) ON DELETE CASCADE,
                    FOREIGN KEY(target_id) REFERENCES knowledge_nodes(id) ON DELETE CASCADE,
                    CHECK(source_id != target_id)
                );
                CREATE INDEX IF NOT EXISTS idx_knowledge_edges_source
                    ON knowledge_edges(source_id);
                CREATE INDEX IF NOT EXISTS idx_knowledge_edges_target
                    ON knowledge_edges(target_id);
                CREATE TABLE IF NOT EXISTS knowledge_edge_suggestions (
                    id TEXT PRIMARY KEY, source_id TEXT NOT NULL, target_id TEXT NOT NULL,
                    relation_type TEXT NOT NULL, evidence_text TEXT NOT NULL,
                    evidence_source_type TEXT NOT NULL, evidence_source_id TEXT NOT NULL,
                    confidence REAL NOT NULL CHECK(confidence >= 0 AND confidence <= 1),
                    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','accepted','rejected')),
                    created_at TEXT NOT NULL, reviewed_at TEXT,
                    UNIQUE(source_id,target_id,relation_type,evidence_source_type,evidence_source_id),
                    FOREIGN KEY(source_id) REFERENCES knowledge_nodes(id) ON DELETE CASCADE,
                    FOREIGN KEY(target_id) REFERENCES knowledge_nodes(id) ON DELETE CASCADE,
                    CHECK(source_id != target_id)
                );
                CREATE INDEX IF NOT EXISTS idx_knowledge_suggestions_status
                    ON knowledge_edge_suggestions(status, confidence DESC, created_at);
            """)

    @staticmethod
    def now() -> str:
        return datetime.now(timezone.utc).isoformat()

    # ------------------------------------------------------------------
    # Диалоги и сообщения
    # ------------------------------------------------------------------
    def create_finance_transaction(
        self, kind: str, amount_minor: int, category: str,
        description: str = "", occurred_at: str | None = None,
        currency: str = "RUB",
    ) -> str:
        if kind not in {"income", "expense"}:
            raise ValueError("Transaction kind must be income or expense.")
        amount_minor = int(amount_minor)
        if amount_minor <= 0:
            raise ValueError("Amount must be greater than zero.")
        category = str(category or "").strip()
        if not category:
            raise ValueError("Category is required.")
        currency = str(currency or "RUB").strip().upper()
        if len(currency) != 3 or not currency.isalpha():
            raise ValueError("Currency must be a three-letter code.")
        transaction_id = str(uuid4())
        now = self.now()
        with self.connection() as conn:
            conn.execute(
                """INSERT INTO finance_transactions
                   (id,kind,amount_minor,currency,category,description,occurred_at,created_at)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (transaction_id, kind, amount_minor, currency, category,
                 str(description or "").strip(), occurred_at or now, now),
            )
        return transaction_id

    def list_finance_transactions(
        self, start_at: str | None = None, end_at: str | None = None,
        kind: str | None = None, limit: int = 500,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if start_at:
            clauses.append("occurred_at >= ?")
            params.append(start_at)
        if end_at:
            clauses.append("occurred_at < ?")
            params.append(end_at)
        if kind:
            if kind not in {"income", "expense"}:
                raise ValueError("Unknown transaction kind.")
            clauses.append("kind = ?")
            params.append(kind)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        params.append(max(1, min(int(limit), 5000)))
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM finance_transactions" + where
                + " ORDER BY occurred_at DESC, created_at DESC LIMIT ?", params,
            ).fetchall()
        return [dict(row) for row in rows]

    def get_finance_summary(
        self, start_at: str | None = None, end_at: str | None = None,
    ) -> dict[str, int]:
        clauses: list[str] = []
        params: list[Any] = []
        if start_at:
            clauses.append("occurred_at >= ?")
            params.append(start_at)
        if end_at:
            clauses.append("occurred_at < ?")
            params.append(end_at)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT kind, COALESCE(SUM(amount_minor),0) AS total "
                "FROM finance_transactions" + where + " GROUP BY kind", params,
            ).fetchall()
        totals = {row["kind"]: int(row["total"]) for row in rows}
        income = totals.get("income", 0)
        expense = totals.get("expense", 0)
        return {"income_minor": income, "expense_minor": expense, "balance_minor": income - expense}

    def delete_finance_transaction(self, transaction_id: str) -> None:
        with self.connection() as conn:
            conn.execute("DELETE FROM finance_transactions WHERE id=?", (transaction_id,))

    def create_conversation(self, title: str = "Новый диалог") -> str:
        conversation_id = str(uuid4())
        now = self.now()
        with self.connection() as conn:
            conn.execute("INSERT INTO conversations VALUES (?, ?, ?, ?)",
                         (conversation_id, title, now, now))
        return conversation_id

    def ensure_conversation(self) -> str:
        with self.connection() as conn:
            row = conn.execute("SELECT id FROM conversations ORDER BY updated_at DESC LIMIT 1").fetchone()
        return row["id"] if row else self.create_conversation()

    def list_conversations(self, limit: int = 20) -> list[dict[str, Any]]:
        """Return recent conversations for the desktop sidebar."""
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT id, title, created_at, updated_at FROM conversations "
                "ORDER BY updated_at DESC LIMIT ?",
                (max(1, min(int(limit), 100)),),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_all_conversation_ids(self) -> set[str]:
        """Return every conversation ID for safe source-projection reconciliation."""
        with self.connection() as conn:
            rows = conn.execute("SELECT id FROM conversations").fetchall()
        return {str(row["id"]) for row in rows}

    def title_conversation_from_first_message(self, conversation_id: str, message: str) -> None:
        """Set a useful title only while the conversation still has its default title."""
        title = " ".join((message or "").strip().split())
        if not title:
            return
        if len(title) > 44:
            title = title[:41].rstrip() + "…"
        with self.connection() as conn:
            conn.execute(
                "UPDATE conversations SET title=?, updated_at=? "
                "WHERE id=? AND title='Новый диалог'",
                (title, self.now(), conversation_id),
            )

    def add_message(self, conversation_id: str, role: str, content: str) -> None:
        now = self.now()
        with self.connection() as conn:
            conn.execute("INSERT INTO messages VALUES (?, ?, ?, ?, ?)",
                         (str(uuid4()), conversation_id, role, content, now))
            conn.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now, conversation_id))

    def get_messages(self, conversation_id: str, limit: int = 30) -> list[dict[str, str]]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT role, content FROM messages WHERE conversation_id=? ORDER BY created_at DESC, rowid DESC LIMIT ?",
                (conversation_id, limit),
            ).fetchall()
        return [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]

    def save_clarification_session(
        self, conversation_id: str, original_goal: str, question: str,
    ) -> None:
        if not conversation_id or not original_goal.strip() or not question.strip():
            raise ValueError("Для уточнения нужны ID диалога, исходная цель и вопрос.")
        now = self.now()
        with self.connection() as conn:
            exists = conn.execute(
                "SELECT 1 FROM conversations WHERE id=?", (conversation_id,),
            ).fetchone()
            if not exists:
                raise ValueError("Диалог для сохранения уточнения не найден.")
            conn.execute(
                """INSERT INTO clarification_sessions
                   (conversation_id,status,original_goal,question,answer,created_at,updated_at)
                   VALUES (?, 'pending', ?, ?, '', ?, ?)
                   ON CONFLICT(conversation_id) DO UPDATE SET
                   status='pending', original_goal=excluded.original_goal,
                   question=excluded.question, answer='', updated_at=excluded.updated_at""",
                (conversation_id, original_goal.strip(), question.strip(), now, now),
            )

    def get_clarification_session(self, conversation_id: str) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM clarification_sessions WHERE conversation_id=?",
                (conversation_id,),
            ).fetchone()
        return dict(row) if row else None

    def finish_clarification_session(
        self, conversation_id: str, status: str, answer: str = "",
    ) -> bool:
        if status not in {"resolved", "cancelled", "expired"}:
            raise ValueError("Недопустимый конечный статус уточнения.")
        with self.connection() as conn:
            cursor = conn.execute(
                """UPDATE clarification_sessions SET status=?, answer=?, updated_at=?
                   WHERE conversation_id=? AND status='pending'""",
                (status, str(answer or "").strip(), self.now(), conversation_id),
            )
            return cursor.rowcount == 1

    # ------------------------------------------------------------------
    # Заметки и напоминания (старые таблицы сохранены)
    # ------------------------------------------------------------------
    def create_note(self, title: str, content: str) -> None:
        now = self.now()
        with self.connection() as conn:
            conn.execute("INSERT INTO notes VALUES (?, ?, ?, ?, ?)",
                         (str(uuid4()), title, content, now, now))

    def update_note(self, note_id: str, title: str, content: str) -> None:
        with self.connection() as conn:
            conn.execute("UPDATE notes SET title=?,content=?,updated_at=? WHERE id=?", (title, content, self.now(), note_id))

    def delete_note(self, note_id: str) -> None:
        with self.connection() as conn:
            conn.execute("DELETE FROM notes WHERE id=?", (note_id,))

    def list_notes(self) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute("SELECT * FROM notes ORDER BY updated_at DESC").fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _normalize_task_due_at(value: str | None) -> str | None:
        """Store reminder instants in UTC so offsets never affect ordering or due checks."""
        if value is None or not str(value).strip():
            return None
        try:
            parsed = datetime.fromisoformat(str(value).strip())
        except ValueError as exc:
            raise ValueError("Дата напоминания должна быть корректной датой ISO 8601.") from exc
        # A timezone-naive value is interpreted in the machine's local timezone.
        return parsed.astimezone(timezone.utc).isoformat()

    def create_task(self, title: str, due_at: str | None) -> str:
        task_id = str(uuid4())
        normalized_due_at = self._normalize_task_due_at(due_at)
        with self.connection() as conn:
            conn.execute("INSERT INTO tasks (id,title,due_at,status,created_at) VALUES (?,?,?,'scheduled',?)",
                         (task_id, title, normalized_due_at, self.now()))
        return task_id

    def list_tasks(self) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM tasks ORDER BY CASE status WHEN 'scheduled' THEN 0 ELSE 1 END, created_at DESC"
            ).fetchall()
        tasks = [dict(row) for row in rows]
        def due_key(task: dict[str, Any]) -> tuple[int, datetime]:
            try:
                due_at = self._normalize_task_due_at(task.get("due_at"))
            except ValueError:
                # Preserve visibility of malformed legacy values without breaking the list.
                return (2, datetime.max.replace(tzinfo=timezone.utc))
            return (1, datetime.max.replace(tzinfo=timezone.utc)) if due_at is None else (
                0, datetime.fromisoformat(due_at)
            )
        return sorted(tasks, key=lambda task: (
            0 if task["status"] == "scheduled" else 1,
            *due_key(task),
            task["created_at"],
        ))

    def update_task(self, task_id: str, title: str, due_at: str | None) -> None:
        normalized_due_at = self._normalize_task_due_at(due_at)
        with self.connection() as conn:
            conn.execute("UPDATE tasks SET title=?, due_at=? WHERE id=?", (title, normalized_due_at, task_id))

    def delete_task(self, task_id: str) -> None:
        with self.connection() as conn:
            conn.execute("DELETE FROM tasks WHERE id=?", (task_id,))

    def get_due_tasks(self, now_iso: str) -> list[dict[str, Any]]:
        now = datetime.fromisoformat(self._normalize_task_due_at(now_iso) or self.now())
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM tasks WHERE status='scheduled' AND due_at IS NOT NULL",
            ).fetchall()
        due = []
        for row in rows:
            task = dict(row)
            try:
                due_at = self._normalize_task_due_at(task.get("due_at"))
            except ValueError:
                # A malformed legacy reminder stays visible but is never fired accidentally.
                continue
            if due_at and datetime.fromisoformat(due_at) <= now:
                due.append(task)
        return due

    def claim_due_reminders(self, now_iso: str) -> list[dict[str, Any]]:
        """Atomically complete due reminders and enqueue durable notification deliveries."""
        normalized_now = self._normalize_task_due_at(now_iso)
        now = datetime.fromisoformat(normalized_now or self.now())
        claimed: list[dict[str, Any]] = []
        with self.connection() as conn:
            # Lock before reading candidates: a deferred transaction would let
            # concurrent schedulers select the same due reminders before either
            # one upgrades its transaction to a writer.
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute(
                "SELECT * FROM tasks WHERE status='scheduled' AND due_at IS NOT NULL"
            ).fetchall()
            for row in rows:
                task = dict(row)
                try:
                    due_at = self._normalize_task_due_at(task.get("due_at"))
                except ValueError:
                    continue
                if not due_at or datetime.fromisoformat(due_at) > now:
                    continue
                event_id = str(uuid4())
                created_at = self.now()
                changed = conn.execute(
                    "UPDATE tasks SET status='completed', completed_at=? "
                    "WHERE id=? AND status='scheduled'",
                    (created_at, task["id"]),
                ).rowcount
                if not changed:
                    continue
                conn.execute(
                    "INSERT OR IGNORE INTO reminder_deliveries "
                    "(id, task_id, title, created_at, delivered_at) VALUES (?, ?, ?, ?, NULL)",
                    (event_id, task["id"], task["title"], created_at),
                )
                claimed.append({
                    "id": event_id, "task_id": task["id"], "title": task["title"],
                    "created_at": created_at, "delivered_at": None,
                })
        return claimed

    def list_pending_reminder_deliveries(self) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM reminder_deliveries WHERE delivered_at IS NULL "
                "ORDER BY created_at, id"
            ).fetchall()
        return [dict(row) for row in rows]

    def mark_reminder_delivery_delivered(self, event_id: str) -> None:
        with self.connection() as conn:
            conn.execute(
                "UPDATE reminder_deliveries SET delivered_at=? "
                "WHERE id=? AND delivered_at IS NULL",
                (self.now(), event_id),
            )

    def complete_task(self, task_id: str) -> None:
        with self.connection() as conn:
            conn.execute("UPDATE tasks SET status='completed', completed_at=? WHERE id=?",
                         (self.now(), task_id))

    # ------------------------------------------------------------------
    # Долговременная память
    # ------------------------------------------------------------------
    def create_memory(
        self, title: str, content: str, category: str = "general", tags: str = "",
        source: str = "explicit", pinned: bool = False,
    ) -> str:
        memory_id = str(uuid4())
        now = self.now()
        with self.connection() as conn:
            conn.execute(
                """INSERT INTO memories
                   (id,title,content,category,tags,source,pinned,archived,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,?,0,?,?)""",
                (memory_id, title, content, category, tags, source, int(pinned), now, now),
            )
        return memory_id

    def list_memories(self, include_archived: bool = False) -> list[dict[str, Any]]:
        where = "" if include_archived else "WHERE archived=0"
        with self.connection() as conn:
            rows = conn.execute(
                f"SELECT * FROM memories {where} ORDER BY pinned DESC, updated_at DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def update_memory(self, memory_id: str, title: str, content: str, category: str, tags: str) -> None:
        with self.connection() as conn:
            conn.execute(
                "UPDATE memories SET title=?,content=?,category=?,tags=?,updated_at=? WHERE id=?",
                (title, content, category, tags, self.now(), memory_id),
            )

    def set_memory_pinned(self, memory_id: str, pinned: bool) -> None:
        with self.connection() as conn:
            conn.execute("UPDATE memories SET pinned=?,updated_at=? WHERE id=?",
                         (int(pinned), self.now(), memory_id))

    def archive_memory(self, memory_id: str) -> None:
        with self.connection() as conn:
            conn.execute("UPDATE memories SET archived=1,updated_at=? WHERE id=?",
                         (self.now(), memory_id))

    def delete_memory(self, memory_id: str) -> None:
        with self.connection() as conn:
            conn.execute("DELETE FROM memories WHERE id=?", (memory_id,))

    # ------------------------------------------------------------------
    # Knowledge Graph: explicit, reversible project and memory relations
    # ------------------------------------------------------------------
    def upsert_knowledge_node(
        self, node_type: str, title: str, description: str = "",
        source_type: str = "manual", source_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        clean_title = str(title or "").strip()
        if not clean_title:
            raise ValueError("Knowledge node title is required")
        clean_type = str(node_type or "").strip().lower()
        if not clean_type:
            raise ValueError("Knowledge node type is required")
        clean_source = str(source_type or "manual").strip().lower()
        clean_source_id = str(source_id or uuid4())
        clean_metadata = dict(metadata or {})
        # A source that reappears after a temporary deletion/reconciliation gap
        # becomes current again. Staleness is projection state, not source data.
        clean_metadata.pop("projection_status", None)
        clean_metadata.pop("stale_since", None)
        encoded_metadata = json.dumps(clean_metadata, ensure_ascii=False, sort_keys=True)
        now = self.now()
        with self.connection() as conn:
            row = conn.execute(
                "SELECT id FROM knowledge_nodes WHERE source_type=? AND source_id=?",
                (clean_source, clean_source_id),
            ).fetchone()
            if row:
                node_id = str(row["id"])
                conn.execute(
                    """UPDATE knowledge_nodes
                       SET node_type=?,title=?,description=?,metadata_json=?,updated_at=?
                       WHERE id=?""",
                    (clean_type, clean_title, str(description or ""), encoded_metadata, now, node_id),
                )
            else:
                node_id = str(uuid4())
                conn.execute(
                    """INSERT INTO knowledge_nodes
                       (id,node_type,title,description,source_type,source_id,metadata_json,created_at,updated_at)
                       VALUES(?,?,?,?,?,?,?,?,?)""",
                    (node_id, clean_type, clean_title, str(description or ""), clean_source,
                     clean_source_id, encoded_metadata, now, now),
                )
        return node_id

    def list_knowledge_nodes(self) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM knowledge_nodes ORDER BY node_type,title COLLATE NOCASE"
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            try:
                item["metadata"] = json.loads(item.pop("metadata_json") or "{}")
            except (TypeError, ValueError):
                item["metadata"] = {}
            result.append(item)
        return result

    def mark_stale_knowledge_nodes(
        self, source_type: str, active_source_ids: set[str] | list[str],
    ) -> int:
        """Mark missing projected sources without deleting nodes or any user-authored edges."""
        clean_source = str(source_type or "").strip().lower()
        active = {str(value) for value in active_source_ids}
        if not clean_source:
            raise ValueError("A projected source type is required")
        marked = 0
        now = self.now()
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT id,source_id,metadata_json FROM knowledge_nodes WHERE source_type=?",
                (clean_source,),
            ).fetchall()
            for row in rows:
                if str(row["source_id"]) in active:
                    continue
                try:
                    metadata = json.loads(row["metadata_json"] or "{}")
                except (TypeError, ValueError):
                    metadata = {}
                if metadata.get("projection_status") == "stale":
                    continue
                metadata["projection_status"] = "stale"
                metadata["stale_since"] = now
                conn.execute(
                    "UPDATE knowledge_nodes SET metadata_json=?,updated_at=? WHERE id=?",
                    (json.dumps(metadata, ensure_ascii=False, sort_keys=True), now, row["id"]),
                )
                marked += 1
        return marked

    def create_knowledge_edge(
        self, source_id: str, target_id: str, relation_type: str,
        description: str = "",
    ) -> str:
        source = str(source_id or "").strip()
        target = str(target_id or "").strip()
        relation = str(relation_type or "").strip().lower()
        if not source or not target or not relation:
            raise ValueError("Source, target and relation type are required")
        if source == target:
            raise ValueError("A knowledge node cannot be linked to itself")
        edge_id = str(uuid4())
        with self.connection() as conn:
            conn.execute(
                """INSERT OR IGNORE INTO knowledge_edges
                   (id,source_id,target_id,relation_type,description,created_at)
                   VALUES(?,?,?,?,?,?)""",
                (edge_id, source, target, relation, str(description or ""), self.now()),
            )
            row = conn.execute(
                """SELECT id FROM knowledge_edges
                   WHERE source_id=? AND target_id=? AND relation_type=?""",
                (source, target, relation),
            ).fetchone()
        if not row:
            raise ValueError("Knowledge relation could not be created")
        return str(row["id"])

    def list_knowledge_edges(self) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM knowledge_edges ORDER BY created_at"
            ).fetchall()
        return [dict(row) for row in rows]

    def add_knowledge_edge_suggestion(
        self, source_id: str, target_id: str, relation_type: str, evidence_text: str,
        evidence_source_type: str, evidence_source_id: str, confidence: float,
    ) -> str:
        source, target = str(source_id or '').strip(), str(target_id or '').strip()
        relation = str(relation_type or '').strip().lower()
        evidence = str(evidence_text or '').strip()
        source_type, source_ref = str(evidence_source_type or '').strip().lower(), str(evidence_source_id or '').strip()
        score = float(confidence)
        if not source or not target or source == target or not relation:
            raise ValueError('Valid distinct graph nodes and a relation are required')
        if not evidence or not source_type or not source_ref or not 0 <= score <= 1:
            raise ValueError('Evidence provenance and a confidence score are required')
        suggestion_id = str(uuid4())
        with self.connection() as conn:
            conn.execute(
                """INSERT OR IGNORE INTO knowledge_edge_suggestions
                   (id,source_id,target_id,relation_type,evidence_text,evidence_source_type,
                    evidence_source_id,confidence,status,created_at)
                   VALUES(?,?,?,?,?,?,?,?, 'pending', ?)""",
                (suggestion_id,source,target,relation,evidence,source_type,source_ref,score,self.now()),
            )
            row = conn.execute(
                """SELECT id FROM knowledge_edge_suggestions
                   WHERE source_id=? AND target_id=? AND relation_type=?
                     AND evidence_source_type=? AND evidence_source_id=?""",
                (source,target,relation,source_type,source_ref),
            ).fetchone()
        if not row:
            raise ValueError('Could not store knowledge suggestion')
        return str(row['id'])

    def list_knowledge_edge_suggestions(self, status: str | None = 'pending') -> list[dict[str, Any]]:
        query = """SELECT s.*, a.title AS source_title, b.title AS target_title
                   FROM knowledge_edge_suggestions s
                   JOIN knowledge_nodes a ON a.id=s.source_id
                   JOIN knowledge_nodes b ON b.id=s.target_id"""
        params: tuple[Any, ...] = ()
        if status:
            query += ' WHERE s.status=?'; params = (status,)
        query += ' ORDER BY s.confidence DESC, s.created_at DESC'
        with self.connection() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def review_knowledge_edge_suggestion(self, suggestion_id: str, accept: bool) -> bool:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM knowledge_edge_suggestions WHERE id=? AND status='pending'",
                (str(suggestion_id),),
            ).fetchone()
            if not row: return False
            now = self.now()
            if accept:
                conn.execute(
                    """INSERT OR IGNORE INTO knowledge_edges
                       (id,source_id,target_id,relation_type,description,created_at)
                       VALUES(?,?,?,?,?,?)""",
                    (str(uuid4()),row['source_id'],row['target_id'],row['relation_type'],
                     f"Accepted evidence: {row['evidence_text']}",now),
                )
            conn.execute("UPDATE knowledge_edge_suggestions SET status=?,reviewed_at=? WHERE id=?",
                         ('accepted' if accept else 'rejected',now,str(suggestion_id)))
            return True

    def delete_knowledge_node(self, node_id: str) -> None:
        with self.connection() as conn:
            conn.execute("DELETE FROM knowledge_nodes WHERE id=?", (str(node_id),))

    def delete_knowledge_edge(self, edge_id: str) -> None:
        with self.connection() as conn:
            conn.execute("DELETE FROM knowledge_edges WHERE id=?", (str(edge_id),))

    # ------------------------------------------------------------------
    # Задачи агента: DAG, идемпотентность, чекпоинты и повторы
    # ------------------------------------------------------------------
    def create_agent_task(
        self, title: str, description: str = "", priority: str = "normal",
        idempotency_key: str | None = None, max_retries: int = 3,
        payload: dict[str, Any] | None = None,
        dependencies: list[str] | None = None,
    ) -> str:
        """Create an idempotent task and its initial dependency edges atomically.

        Only the caller that inserts the task may attach the supplied dependency
        set. A concurrent retry with the same idempotency key returns the winning
        task without mutating its graph.
        """
        key = idempotency_key or str(uuid4())
        now = self.now()
        task_id = str(uuid4())
        dependency_ids = list(dict.fromkeys(dependencies or []))
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.execute(
                """INSERT OR IGNORE INTO agent_tasks
                   (id,title,description,status,priority,created_at,updated_at,correlation_id,
                    idempotency_key,max_retries,payload_json)
                   VALUES(?,?,?,'created',?,?,?,?,?,?,?)""",
                (task_id, title, description, priority, now, now, str(uuid4()), key,
                 max(0, max_retries), json.dumps(payload or {}, ensure_ascii=False)),
            )
            if cursor.rowcount == 1:
                if task_id in dependency_ids:
                    raise ValueError("Задача не может зависеть от самой себя.")
                for dependency_id in dependency_ids:
                    dependency = conn.execute(
                        "SELECT status FROM agent_tasks WHERE id=?", (dependency_id,),
                    ).fetchone()
                    if not dependency:
                        raise ValueError(f"Зависимая задача не найдена: {dependency_id}")
                    if dependency["status"] == "cancelled":
                        raise ValueError("Нельзя создать задачу с зависимостью от отменённой задачи.")
                    conn.execute(
                        "INSERT INTO task_dependencies(task_id,depends_on_task_id) VALUES(?,?)",
                        (task_id, dependency_id),
                    )
                return task_id
            row = conn.execute(
                "SELECT id FROM agent_tasks WHERE idempotency_key=?", (key,),
            ).fetchone()
            if not row:
                raise RuntimeError("Не удалось создать или найти задачу по idempotency key.")
            return row["id"]

    def get_agent_task(self, task_id: str) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM agent_tasks WHERE id=?", (task_id,)).fetchone()
        return dict(row) if row else None

    def get_agent_task_payload(self, task_id: str) -> dict[str, Any]:
        task = self.get_agent_task(task_id)
        if not task:
            return {}
        try:
            payload = json.loads(task.get("payload_json") or "{}")
        except (TypeError, json.JSONDecodeError):
            return {}
        return payload if isinstance(payload, dict) else {}

    def save_agent_task_payload(self, task_id: str, key: str, value: Any) -> None:
        if not isinstance(key, str) or not key.strip():
            raise ValueError("Ключ payload не может быть пустым.")
        try:
            encoded_value = json.dumps(value, ensure_ascii=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("Payload должен быть JSON-совместимым.") from exc
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT payload_json FROM agent_tasks WHERE id=?", (task_id,)).fetchone()
            if not row:
                raise ValueError("Задача не найдена.")
            try:
                payload = json.loads(row["payload_json"] or "{}")
            except (TypeError, json.JSONDecodeError):
                payload = {}
            if not isinstance(payload, dict):
                payload = {}
            payload[key] = json.loads(encoded_value)
            conn.execute(
                "UPDATE agent_tasks SET payload_json=?,updated_at=? WHERE id=?",
                (json.dumps(payload, ensure_ascii=False), self.now(), task_id),
            )

    def merge_agent_task_payload(self, task_id: str, values: dict[str, Any]) -> None:
        if not isinstance(values, dict):
            raise ValueError("Payload должен быть объектом.")
        try:
            encoded_values = json.dumps(values, ensure_ascii=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("Payload должен быть JSON-совместимым.") from exc
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT payload_json FROM agent_tasks WHERE id=?", (task_id,),
            ).fetchone()
            if not row:
                raise ValueError("Задача не найдена.")
            try:
                payload = json.loads(row["payload_json"] or "{}")
            except (TypeError, json.JSONDecodeError):
                payload = {}
            if not isinstance(payload, dict):
                payload = {}
            payload.update(json.loads(encoded_values))
            conn.execute(
                "UPDATE agent_tasks SET payload_json=?,updated_at=? WHERE id=?",
                (json.dumps(payload, ensure_ascii=False), self.now(), task_id),
            )

    def get_agent_task_by_idempotency_key(self, key: str) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM agent_tasks WHERE idempotency_key=?", (key,)).fetchone()
        return dict(row) if row else None

    def list_agent_tasks(self) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """SELECT * FROM agent_tasks
                   ORDER BY CASE status
                     WHEN 'running' THEN 0 WHEN 'waiting_approval' THEN 1
                     WHEN 'waiting_resource' THEN 2 WHEN 'waiting_dependency' THEN 3
                     WHEN 'created' THEN 4 WHEN 'scheduled' THEN 5
                     WHEN 'failed' THEN 6 WHEN 'completed' THEN 7 ELSE 8 END,
                   CASE priority WHEN 'high' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END,
                   created_at DESC"""
            ).fetchall()
        return [dict(row) for row in rows]

    def edit_agent_task(self, task_id: str, title: str, description: str, priority: str) -> None:
        with self.connection() as conn:
            conn.execute("UPDATE agent_tasks SET title=?,description=?,priority=?,updated_at=? WHERE id=? AND status NOT IN ('running','completed')",
                         (title, description, priority, self.now(), task_id))

    def delete_agent_task(self, task_id: str) -> None:
        with self.connection() as conn:
            conn.execute("DELETE FROM agent_tasks WHERE id=? AND status NOT IN ('running','completed')", (task_id,))

    def add_task_dependency_guarded(self, task_id: str, depends_on_task_id: str) -> str:
        """Atomically add a DAG edge only while the dependent task is not running."""
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            task = conn.execute(
                "SELECT status FROM agent_tasks WHERE id=?", (task_id,),
            ).fetchone()
            if not task:
                return "missing_task"
            if task["status"] not in {"created", "scheduled", "waiting_dependency"}:
                return f"invalid_task_state:{task['status']}"
            dependency = conn.execute(
                "SELECT status FROM agent_tasks WHERE id=?", (depends_on_task_id,),
            ).fetchone()
            if not dependency:
                return "missing_dependency"
            if dependency["status"] == "cancelled":
                return "cancelled_dependency"
            if task_id == depends_on_task_id:
                return "cycle"

            cycle = conn.execute(
                """WITH RECURSIVE reachable(id) AS (
                       SELECT ?
                       UNION
                       SELECT d.depends_on_task_id
                       FROM task_dependencies d
                       JOIN reachable r ON d.task_id=r.id
                   )
                   SELECT 1 FROM reachable WHERE id=? LIMIT 1""",
                (depends_on_task_id, task_id),
            ).fetchone()
            if cycle:
                return "cycle"

            cursor = conn.execute(
                "INSERT OR IGNORE INTO task_dependencies(task_id,depends_on_task_id) VALUES(?,?)",
                (task_id, depends_on_task_id),
            )
            pending = conn.execute(
                """SELECT COUNT(*) AS pending
                   FROM task_dependencies d
                   LEFT JOIN agent_tasks t ON t.id=d.depends_on_task_id
                   WHERE d.task_id=? AND (t.id IS NULL OR t.status!='completed')""",
                (task_id,),
            ).fetchone()["pending"]
            next_status = task["status"]
            if pending and next_status in {"created", "scheduled"}:
                next_status = "waiting_dependency"
            elif not pending and next_status == "waiting_dependency":
                next_status = "scheduled"
            if next_status != task["status"]:
                conn.execute(
                    "UPDATE agent_tasks SET status=?, updated_at=? WHERE id=?",
                    (next_status, self.now(), task_id),
                )
            return "added" if cursor.rowcount == 1 else "exists"

    def add_task_dependency(self, task_id: str, depends_on_task_id: str) -> None:
        with self.connection() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO task_dependencies(task_id,depends_on_task_id) VALUES(?,?)",
                (task_id, depends_on_task_id),
            )

    def get_task_dependencies(self, task_id: str) -> list[str]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT depends_on_task_id FROM task_dependencies WHERE task_id=?",
                (task_id,),
            ).fetchall()
        return [row["depends_on_task_id"] for row in rows]

    def start_agent_task_if_dependencies_completed(self, task_id: str) -> str:
        """Atomically validate prerequisites and claim a task for execution.

        BEGIN IMMEDIATE serializes this decision with prerequisite state changes,
        so a task cannot pass a stale dependency check and start after a
        prerequisite has been cancelled or otherwise left incomplete.
        Returns "running", "blocked_dependency", "missing", or "invalid_state:<status>".
        """
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            task = conn.execute(
                "SELECT status FROM agent_tasks WHERE id=?", (task_id,),
            ).fetchone()
            if not task:
                return "missing"
            status = task["status"]
            runnable_statuses = {
                "created", "scheduled", "waiting_dependency",
                "waiting_resource", "waiting_approval", "failed",
            }
            if status not in runnable_statuses:
                return f"invalid_state:{status}"

            pending = conn.execute(
                """SELECT COUNT(*) AS pending
                   FROM task_dependencies d
                   LEFT JOIN agent_tasks t ON t.id=d.depends_on_task_id
                   WHERE d.task_id=? AND (t.id IS NULL OR t.status!='completed')""",
                (task_id,),
            ).fetchone()["pending"]
            if pending:
                if status in {"created", "scheduled", "waiting_dependency"}:
                    conn.execute(
                        "UPDATE agent_tasks SET status='waiting_dependency', updated_at=? WHERE id=?",
                        (self.now(), task_id),
                    )
                return "blocked_dependency"

            now = self.now()
            cursor = conn.execute(
                """UPDATE agent_tasks
                   SET status='running', started_at=COALESCE(started_at,?), updated_at=?
                   WHERE id=? AND status=?""",
                (now, now, task_id, status),
            )
            return "running" if cursor.rowcount == 1 else "invalid_state:changed"

    def dependencies_completed(self, task_id: str) -> bool:
        with self.connection() as conn:
            row = conn.execute(
                """SELECT COUNT(*) AS pending FROM task_dependencies d
                   JOIN agent_tasks t ON t.id=d.depends_on_task_id
                   WHERE d.task_id=? AND t.status!='completed'""",
                (task_id,),
            ).fetchone()
        return row["pending"] == 0

    def complete_agent_task_and_unlock_dependents(self, task_id: str) -> tuple[str, list[str]]:
        """Atomically complete a running task and release every now-ready dependent.

        The completion and dependent scheduling share one IMMEDIATE transaction,
        so a crash cannot leave eligible dependents stranded in waiting_dependency.
        Returns (missing|invalid_state:<status>|completed, unlocked_task_ids).
        """
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            task = conn.execute(
                "SELECT status FROM agent_tasks WHERE id=?", (task_id,),
            ).fetchone()
            if not task:
                return "missing", []
            if task["status"] != "running":
                return f"invalid_state:{task['status']}", []

            now = self.now()
            cursor = conn.execute(
                """UPDATE agent_tasks
                   SET status='completed', completed_at=?, updated_at=?, next_retry_at=NULL
                   WHERE id=? AND status='running'""",
                (now, now, task_id),
            )
            if cursor.rowcount != 1:
                return "invalid_state:changed", []

            candidates = conn.execute(
                """SELECT DISTINCT t.id
                   FROM agent_tasks t
                   JOIN task_dependencies d ON d.task_id=t.id
                   WHERE d.depends_on_task_id=? AND t.status='waiting_dependency'""",
                (task_id,),
            ).fetchall()
            unlocked: list[str] = []
            for candidate in candidates:
                dependent_id = candidate["id"]
                pending = conn.execute(
                    """SELECT COUNT(*) AS pending
                       FROM task_dependencies d
                       LEFT JOIN agent_tasks prerequisite
                         ON prerequisite.id=d.depends_on_task_id
                       WHERE d.task_id=?
                         AND (prerequisite.id IS NULL OR prerequisite.status!='completed')""",
                    (dependent_id,),
                ).fetchone()["pending"]
                if pending == 0:
                    released = conn.execute(
                        """UPDATE agent_tasks SET status='scheduled', updated_at=?
                           WHERE id=? AND status='waiting_dependency'""",
                        (now, dependent_id),
                    )
                    if released.rowcount == 1:
                        unlocked.append(dependent_id)
            return "completed", unlocked

    def cancel_agent_task_if_unreferenced(self, task_id: str) -> str:
        """Atomically cancel a task only when no active dependent references it."""
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            task = conn.execute(
                "SELECT status FROM agent_tasks WHERE id=?", (task_id,),
            ).fetchone()
            if not task:
                return "missing"
            allowed = {
                "created", "scheduled", "running", "waiting_resource",
                "waiting_approval", "waiting_dependency", "failed",
            }
            if task["status"] not in allowed:
                return f"invalid_state:{task['status']}"
            dependents = conn.execute(
                """SELECT 1 FROM task_dependencies d
                   JOIN agent_tasks t ON t.id=d.task_id
                   WHERE d.depends_on_task_id=?
                     AND t.status NOT IN ('completed','cancelled')
                   LIMIT 1""",
                (task_id,),
            ).fetchone()
            if dependents:
                return "has_active_dependents"
            now = self.now()
            cursor = conn.execute(
                """UPDATE agent_tasks
                   SET status='cancelled', updated_at=?, next_retry_at=NULL
                   WHERE id=? AND status=?""",
                (now, task_id, task["status"]),
            )
            return "cancelled" if cursor.rowcount == 1 else "invalid_state:changed"

    def fail_running_agent_task(
        self, task_id: str, status: str, error_message: str,
        next_retry_at: str | None = None,
    ) -> bool:
        """Persist a failure/retry transition only if the task is still running.

        The status check, retry counter increment and transition are one write
        transaction so a stale worker cannot overwrite cancellation/completion.
        """
        if status not in {"failed", "scheduled"}:
            raise ValueError("Failure status must be failed or scheduled.")
        now = self.now()
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.execute(
                """UPDATE agent_tasks
                   SET status=?, updated_at=?, error_message=?, next_retry_at=?,
                       retry_count=retry_count+1
                   WHERE id=? AND status='running'""",
                (status, now, error_message, next_retry_at, task_id),
            )
            return cursor.rowcount == 1

    def update_agent_task(
        self, task_id: str, status: str, *, error_message: str | None = None,
        next_retry_at: str | None = None, increment_retry: bool = False,
    ) -> None:
        now = self.now()
        with self.connection() as conn:
            assignments = ["status=?", "updated_at=?"]
            values: list[Any] = [status, now]
            if status == "running":
                assignments.append("started_at=COALESCE(started_at,?)")
                values.append(now)
            if status == "completed":
                assignments.append("completed_at=?")
                values.append(now)
            if error_message is not None:
                assignments.append("error_message=?")
                values.append(error_message)
            if next_retry_at is not None or status != "scheduled":
                assignments.append("next_retry_at=?")
                values.append(next_retry_at)
            if increment_retry:
                assignments.append("retry_count=retry_count+1")
            values.append(task_id)
            conn.execute(f"UPDATE agent_tasks SET {', '.join(assignments)} WHERE id=?", values)

    def save_task_checkpoint(self, task_id: str, key: str, data: dict[str, Any]) -> None:
        with self.connection() as conn:
            conn.execute(
                """INSERT INTO task_checkpoints(id,task_id,checkpoint_key,checkpoint_json,created_at)
                   VALUES(?,?,?,?,?)
                   ON CONFLICT(task_id,checkpoint_key) DO UPDATE SET
                     checkpoint_json=excluded.checkpoint_json, created_at=excluded.created_at""",
                (str(uuid4()), task_id, key, json.dumps(data, ensure_ascii=False), self.now()),
            )

    def get_task_checkpoints(self, task_id: str) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT checkpoint_key,checkpoint_json,created_at FROM task_checkpoints WHERE task_id=? ORDER BY created_at",
                (task_id,),
            ).fetchall()
        return [
            {"key": row["checkpoint_key"], "data": json.loads(row["checkpoint_json"]),
             "created_at": row["created_at"]}
            for row in rows
        ]

    def recover_interrupted_agent_tasks(self) -> list[str]:
        """Переводит прерванные задачи в scheduled, блокируя повторный запуск до сверки."""
        note = "Приложение было закрыто во время выполнения; проверьте внешние эффекты перед возобновлением."
        recovered: list[str] = []
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute(
                "SELECT id,payload_json FROM agent_tasks WHERE status='running'"
            ).fetchall()
            for row in rows:
                try:
                    payload = json.loads(row["payload_json"] or "{}")
                except (TypeError, json.JSONDecodeError):
                    payload = {}
                if not isinstance(payload, dict):
                    payload = {}
                payload["recovery_required"] = True
                payload["recovery_event_id"] = f"agent-task-recovered:{row['id']}:{uuid4()}"
                payload["recovery_event_pending"] = True
                cursor = conn.execute(
                    """UPDATE agent_tasks
                       SET status='scheduled',updated_at=?,error_message=?,payload_json=?
                       WHERE id=? AND status='running'""",
                    (self.now(), note, json.dumps(payload, ensure_ascii=False), row["id"]),
                )
                if cursor.rowcount == 1:
                    recovered.append(row["id"])
        return recovered

    def list_pending_agent_task_recoveries(self) -> list[str]:
        """Return pending recovery notices, repairing legacy rows without persisted event IDs."""
        pending: list[str] = []
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute(
                "SELECT id,payload_json FROM agent_tasks WHERE status='scheduled'"
            ).fetchall()
            for row in rows:
                try:
                    payload = json.loads(row["payload_json"] or "{}")
                except (TypeError, json.JSONDecodeError):
                    payload = {}
                if not isinstance(payload, dict) or not payload.get("recovery_required"):
                    continue
                if not payload.get("recovery_event_pending", True):
                    continue
                # Older interrupted-task records predate durable event IDs. Persist a
                # fresh ID once so delivery acknowledgement can match it after restart.
                if not payload.get("recovery_event_id"):
                    payload["recovery_event_id"] = f"agent-task-recovered:{uuid4()}"
                    payload["recovery_event_pending"] = True
                    conn.execute(
                        "UPDATE agent_tasks SET payload_json=?,updated_at=? WHERE id=? AND status='scheduled'",
                        (json.dumps(payload, ensure_ascii=False), self.now(), row["id"]),
                    )
                pending.append(row["id"])
        return pending

    def mark_agent_task_recovery_event_delivered(self, task_id: str, event_id: str) -> bool:
        """Mark a recovery notification delivered only if its persisted event ID still matches."""
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT status,payload_json FROM agent_tasks WHERE id=?", (task_id,),
            ).fetchone()
            if not row or row["status"] != "scheduled":
                return False
            try:
                payload = json.loads(row["payload_json"] or "{}")
            except (TypeError, json.JSONDecodeError):
                payload = {}
            if (not isinstance(payload, dict) or not payload.get("recovery_required")
                    or payload.get("recovery_event_id") != event_id):
                return False
            payload["recovery_event_pending"] = False
            cursor = conn.execute(
                "UPDATE agent_tasks SET payload_json=?,updated_at=? WHERE id=? AND status='scheduled'",
                (json.dumps(payload, ensure_ascii=False), self.now(), task_id),
            )
            return cursor.rowcount == 1

    def acknowledge_agent_task_recovery(self, task_id: str) -> bool:
        """Снимает блокировку только после явной сверки возможных внешних эффектов."""
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT status,payload_json FROM agent_tasks WHERE id=?", (task_id,),
            ).fetchone()
            if not row or row["status"] != "scheduled":
                return False
            try:
                payload = json.loads(row["payload_json"] or "{}")
            except (TypeError, json.JSONDecodeError):
                payload = {}
            if not isinstance(payload, dict) or not payload.get("recovery_required"):
                return False
            payload.pop("recovery_required", None)
            payload.pop("recovery_event_id", None)
            payload.pop("recovery_event_pending", None)
            now = self.now()
            payload["recovery_acknowledged_at"] = now
            payload["recovery_acknowledgement"] = "operator_confirmed_external_effects_review"
            cursor = conn.execute(
                "UPDATE agent_tasks SET payload_json=?,updated_at=? WHERE id=? AND status='scheduled'",
                (json.dumps(payload, ensure_ascii=False), now, task_id),
            )
            return cursor.rowcount == 1

    # ------------------------------------------------------------------
    # События и настройки
    # ------------------------------------------------------------------
    def save_event(self, event: Any) -> None:
        with self.connection() as conn:
            conn.execute("INSERT OR IGNORE INTO events VALUES (?, ?, ?, ?, ?, ?)",
                         (event.event_id, event.event_type, event.source,
                          json.dumps(event.payload, ensure_ascii=False),
                          event.correlation_id, event.occurred_at))

    def list_events(self, limit: int = 200) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM events ORDER BY occurred_at DESC LIMIT ?", (limit,)
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            try:
                item["payload"] = json.loads(item["payload"])
            except json.JSONDecodeError:
                item["payload"] = {}
            result.append(item)
        return result

    def get_setting(self, key: str, default: str = "") -> str:
        with self.connection() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self.connection() as conn:
            conn.execute(
                "INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    # ------------------------------------------------------------------
    # Безопасность: аудит и запросы подтверждения
    # ------------------------------------------------------------------
    def add_security_audit(
        self, *, actor: str, action: str, resource: str = "", risk_level: str = "safe",
        decision: str = "allowed", reason: str = "", correlation_id: str = "",
        details: dict[str, Any] | None = None,
    ) -> str:
        audit_id = str(uuid4())
        with self.connection() as conn:
            conn.execute(
                """INSERT INTO security_audit
                   (id,occurred_at,actor,action,resource,risk_level,decision,reason,correlation_id,details_json)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (audit_id, self.now(), actor, action, resource, risk_level, decision, reason,
                 correlation_id, json.dumps(details or {}, ensure_ascii=False)),
            )
        return audit_id

    def list_security_audit(self, limit: int = 200) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM security_audit ORDER BY occurred_at DESC LIMIT ?", (max(1, min(limit, 1000)),)
            ).fetchall()
        items: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            try:
                item["details"] = json.loads(item.pop("details_json"))
            except (json.JSONDecodeError, TypeError):
                item["details"] = {}
            items.append(item)
        return items

    def get_or_create_pending_approval_request(
        self, *, request_id: str, created_at: str, expires_at: str, tool_name: str,
        arguments_hash: str, arguments_preview: dict[str, Any], risk_level: str,
        requested_by: str = "agent", reason: str = "", correlation_id: str = "",
    ) -> dict[str, Any]:
        """Atomically reuse a pending approval or create exactly one for this scope."""
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """UPDATE approval_requests SET status='expired',resolved_at=?
                   WHERE arguments_hash=? AND tool_name=? AND correlation_id=?
                     AND status='pending' AND expires_at<=?""",
                (created_at, arguments_hash, tool_name, correlation_id, created_at),
            )
            row = conn.execute(
                """SELECT * FROM approval_requests
                   WHERE arguments_hash=? AND tool_name=? AND correlation_id=? AND status='pending'
                   ORDER BY created_at DESC LIMIT 1""",
                (arguments_hash, tool_name, correlation_id),
            ).fetchone()
            if row is None:
                conn.execute(
                    """INSERT INTO approval_requests
                       (id,created_at,expires_at,tool_name,arguments_hash,arguments_preview_json,
                        risk_level,status,requested_by,reason,correlation_id)
                       VALUES(?,?,?,?,?,?,?,'pending',?,?,?)""",
                    (request_id, created_at, expires_at, tool_name, arguments_hash,
                     json.dumps(arguments_preview, ensure_ascii=False), risk_level, requested_by,
                     reason, correlation_id),
                )
                row = conn.execute("SELECT * FROM approval_requests WHERE id=?", (request_id,)).fetchone()
        item = dict(row)
        try:
            item["arguments_preview"] = json.loads(item.pop("arguments_preview_json"))
        except (json.JSONDecodeError, TypeError):
            item["arguments_preview"] = {}
        return item

    def consume_approved_approval_request(
        self, *, arguments_hash: str, tool_name: str, correlation_id: str, now: str,
    ) -> dict[str, Any] | None:
        """Consume every duplicate approved grant in one scope as one authorization."""
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute(
                """SELECT * FROM approval_requests
                   WHERE arguments_hash=? AND tool_name=? AND correlation_id=? AND status='approved'
                   ORDER BY created_at DESC""",
                (arguments_hash, tool_name, correlation_id),
            ).fetchall()
            valid = []
            for row in rows:
                try:
                    is_valid = datetime.fromisoformat(row["expires_at"]) > datetime.fromisoformat(now)
                except (TypeError, ValueError):
                    is_valid = False
                conn.execute(
                    """UPDATE approval_requests SET status=?,resolved_at=?
                       WHERE id=? AND status='approved'""",
                    ("consumed" if is_valid else "expired", now, row["id"]),
                )
                if is_valid:
                    valid.append(row)
        if not valid:
            return None
        item = dict(valid[0])
        try:
            item["arguments_preview"] = json.loads(item.pop("arguments_preview_json"))
        except (json.JSONDecodeError, TypeError):
            item["arguments_preview"] = {}
        return item

    def create_approval_request(
        self, *, request_id: str, created_at: str, expires_at: str, tool_name: str,
        arguments_hash: str, arguments_preview: dict[str, Any], risk_level: str,
        requested_by: str = "agent", reason: str = "", correlation_id: str = "",
    ) -> None:
        with self.connection() as conn:
            conn.execute(
                """INSERT INTO approval_requests
                   (id,created_at,expires_at,tool_name,arguments_hash,arguments_preview_json,
                    risk_level,status,requested_by,reason,correlation_id)
                   VALUES(?,?,?,?,?,?,?,'pending',?,?,?)""",
                (request_id, created_at, expires_at, tool_name, arguments_hash,
                 json.dumps(arguments_preview, ensure_ascii=False), risk_level, requested_by,
                 reason, correlation_id),
            )

    def get_approval_request(self, request_id: str) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM approval_requests WHERE id=?", (request_id,)).fetchone()
        if not row:
            return None
        item = dict(row)
        try:
            item["arguments_preview"] = json.loads(item.pop("arguments_preview_json"))
        except (json.JSONDecodeError, TypeError):
            item["arguments_preview"] = {}
        return item

    def find_approval_by_hash(
        self, arguments_hash: str, statuses: tuple[str, ...], tool_name: str | None = None,
        correlation_id: str | None = None,
    ) -> dict[str, Any] | None:
        if not statuses:
            return None
        placeholders = ",".join("?" for _ in statuses)
        query = f"SELECT * FROM approval_requests WHERE arguments_hash=? AND status IN ({placeholders})"
        params: tuple[Any, ...] = (arguments_hash, *statuses)
        if tool_name is not None:
            query += " AND tool_name=?"
            params += (tool_name,)
        if correlation_id is not None:
            query += " AND correlation_id=?"
            params += (correlation_id,)
        query += " ORDER BY created_at DESC LIMIT 1"
        with self.connection() as conn:
            row = conn.execute(query, params).fetchone()
        if not row:
            return None
        item = dict(row)
        try:
            item["arguments_preview"] = json.loads(item.pop("arguments_preview_json"))
        except (json.JSONDecodeError, TypeError):
            item["arguments_preview"] = {}
        return item

    def list_approval_requests(self, status: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        with self.connection() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM approval_requests WHERE status=? ORDER BY created_at DESC LIMIT ?",
                    (status, max(1, min(limit, 500))),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM approval_requests ORDER BY created_at DESC LIMIT ?",
                    (max(1, min(limit, 500)),),
                ).fetchall()
        items: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            try:
                item["arguments_preview"] = json.loads(item.pop("arguments_preview_json"))
            except (json.JSONDecodeError, TypeError):
                item["arguments_preview"] = {}
            items.append(item)
        return items

    def resolve_approval_request(
        self, request_id: str, status: str, expected_status: str = "pending",
    ) -> bool:
        if status not in {"approved", "rejected", "expired", "consumed"}:
            raise ValueError("Недопустимый статус подтверждения.")
        if expected_status not in {"pending", "approved"}:
            raise ValueError("Недопустимый исходный статус подтверждения.")
        with self.connection() as conn:
            now = self.now()
            if status == "approved":
                cursor = conn.execute(
                    """UPDATE approval_requests SET status='approved',resolved_at=?
                       WHERE id=? AND status=? AND expires_at>?""",
                    (now, request_id, expected_status, now),
                )
                if cursor.rowcount == 0:
                    # Expiry and approval race at the DB boundary: expiration wins.
                    conn.execute(
                        """UPDATE approval_requests SET status='expired',resolved_at=?
                           WHERE id=? AND status=? AND expires_at<=?""",
                        (now, request_id, expected_status, now),
                    )
                return cursor.rowcount == 1
            cursor = conn.execute(
                "UPDATE approval_requests SET status=?,resolved_at=? WHERE id=? AND status=?",
                (status, now, request_id, expected_status),
            )
            return cursor.rowcount == 1

    # ------------------------------------------------------------------
    # Векторная память и база знаний (аддитивное расширение)
    # ------------------------------------------------------------------
    def get_memory(self, memory_id: str) -> dict[str, Any] | None:
        """Возвращает одну запись памяти по идентификатору, включая архивные."""
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM memories WHERE id=?", (memory_id,)).fetchone()
        return dict(row) if row else None

    def upsert_memory_vector(self, memory_id: str, model: str, dim: int, vector: bytes) -> None:
        """Сохраняет или обновляет вектор записи памяти."""
        with self.connection() as conn:
            conn.execute(
                """INSERT INTO memory_vectors(memory_id,model,dim,vector,updated_at)
                   VALUES(?,?,?,?,?)
                   ON CONFLICT(memory_id) DO UPDATE SET
                     model=excluded.model, dim=excluded.dim,
                     vector=excluded.vector, updated_at=excluded.updated_at""",
                (memory_id, model, int(dim), bytes(vector), self.now()),
            )

    def list_memory_vectors(self) -> list[dict[str, Any]]:
        """Возвращает все сохранённые векторы памяти."""
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT memory_id, model, dim, vector, updated_at FROM memory_vectors"
            ).fetchall()
        return [dict(row) for row in rows]

    def delete_memory_vector(self, memory_id: str) -> None:
        """Удаляет вектор одной записи памяти."""
        with self.connection() as conn:
            conn.execute("DELETE FROM memory_vectors WHERE memory_id=?", (memory_id,))

    def delete_memory_vectors_except(self, memory_ids: list[str]) -> int:
        """Удаляет векторы записей, отсутствующих в списке; возвращает число удалённых."""
        keep = {str(item) for item in memory_ids}
        with self.connection() as conn:
            rows = conn.execute("SELECT memory_id FROM memory_vectors").fetchall()
            stale = [row["memory_id"] for row in rows if row["memory_id"] not in keep]
            for memory_id in stale:
                conn.execute("DELETE FROM memory_vectors WHERE memory_id=?", (memory_id,))
        return len(stale)

    def save_rag_document(
        self, *, doc_id: str, path: str, title: str, sha256: str, indexed_at: str,
        chunks: list[dict[str, Any]],
    ) -> None:
        """Атомарно сохраняет документ базы знаний и заменяет все его фрагменты."""
        with self.connection() as conn:
            stale = conn.execute(
                "SELECT doc_id FROM rag_documents WHERE path=? OR doc_id=?", (path, doc_id),
            ).fetchall()
            for row in stale:
                conn.execute("DELETE FROM rag_chunks WHERE doc_id=?", (row["doc_id"],))
                conn.execute("DELETE FROM rag_documents WHERE doc_id=?", (row["doc_id"],))
            conn.execute(
                """INSERT INTO rag_documents(doc_id,path,title,sha256,chunk_count,indexed_at)
                   VALUES(?,?,?,?,?,?)""",
                (doc_id, path, title, sha256, len(chunks), indexed_at),
            )
            conn.executemany(
                """INSERT INTO rag_chunks(chunk_id,doc_id,ordinal,text,vector,model,dim)
                   VALUES(?,?,?,?,?,?,?)""",
                [
                    (chunk["chunk_id"], doc_id, int(chunk["ordinal"]), chunk["text"],
                     bytes(chunk["vector"]), chunk["model"], int(chunk["dim"]))
                    for chunk in chunks
                ],
            )

    def get_rag_document(self, doc_id: str) -> dict[str, Any] | None:
        """Возвращает документ базы знаний по идентификатору."""
        with self.connection() as conn:
            row = conn.execute(
                "SELECT doc_id,path,title,sha256,chunk_count,indexed_at "
                "FROM rag_documents WHERE doc_id=?", (doc_id,),
            ).fetchone()
        return dict(row) if row else None

    def get_rag_document_by_path(self, path: str) -> dict[str, Any] | None:
        """Возвращает документ базы знаний по абсолютному пути файла."""
        with self.connection() as conn:
            row = conn.execute(
                "SELECT doc_id,path,title,sha256,chunk_count,indexed_at "
                "FROM rag_documents WHERE path=?", (path,),
            ).fetchone()
        return dict(row) if row else None

    def list_rag_documents(self) -> list[dict[str, Any]]:
        """Возвращает все проиндексированные документы, новые первыми."""
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT doc_id,path,title,sha256,chunk_count,indexed_at FROM rag_documents "
                "ORDER BY indexed_at DESC, path"
            ).fetchall()
        return [dict(row) for row in rows]

    def list_rag_chunks(self, doc_id: str | None = None) -> list[dict[str, Any]]:
        """Возвращает фрагменты документов (все или одного документа)."""
        query = "SELECT chunk_id,doc_id,ordinal,text,vector,model,dim FROM rag_chunks"
        params: tuple[Any, ...] = ()
        if doc_id is not None:
            query += " WHERE doc_id=?"
            params = (doc_id,)
        query += " ORDER BY doc_id, ordinal"
        with self.connection() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def delete_rag_document(self, doc_id: str) -> bool:
        """Удаляет документ и его фрагменты; False — документ не найден."""
        with self.connection() as conn:
            conn.execute("DELETE FROM rag_chunks WHERE doc_id=?", (doc_id,))
            cursor = conn.execute("DELETE FROM rag_documents WHERE doc_id=?", (doc_id,))
            return cursor.rowcount == 1
