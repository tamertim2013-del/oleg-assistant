from __future__ import annotations
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from .models import Task, TaskStatus, utc_now

_ALLOWED_TRANSITIONS: dict[TaskStatus, set[TaskStatus]] = {
    TaskStatus.CREATED: {TaskStatus.SCHEDULED, TaskStatus.RUNNING, TaskStatus.CANCELLED},
    TaskStatus.SCHEDULED: {TaskStatus.RUNNING, TaskStatus.CANCELLED},
    TaskStatus.RUNNING: {TaskStatus.WAITING_APPROVAL, TaskStatus.WAITING_RESOURCE, TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED},
    TaskStatus.WAITING_APPROVAL: {TaskStatus.RUNNING, TaskStatus.CANCELLED},
    TaskStatus.WAITING_RESOURCE: {TaskStatus.RUNNING, TaskStatus.CANCELLED, TaskStatus.FAILED},
    TaskStatus.FAILED: {TaskStatus.SCHEDULED, TaskStatus.CANCELLED},
    TaskStatus.COMPLETED: set(), TaskStatus.CANCELLED: set(),
}

class TaskStore:
    """SQLite task persistence with explicit, transaction-safe lifecycle transitions."""
    def __init__(self, database: str | Path) -> None:
        self.database = str(database)
        Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def _initialize(self) -> None:
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS tasks (
                task_id TEXT PRIMARY KEY, title TEXT NOT NULL, status TEXT NOT NULL,
                payload_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                attempt INTEGER NOT NULL DEFAULT 0, last_error TEXT)""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)")

    def create(self, task: Task) -> Task:
        with self._connect() as db:
            db.execute("INSERT INTO tasks VALUES (?,?,?,?,?,?,?,?)", (
                task.task_id, task.title, task.status.value,
                json.dumps(task.payload, ensure_ascii=False), task.created_at.isoformat(),
                task.updated_at.isoformat(), task.attempt, task.last_error))
        return task

    def get(self, task_id: str) -> Task | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        return self._from_row(row) if row else None

    def list(self, status: TaskStatus | None = None, limit: int = 100) -> list[Task]:
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        with self._connect() as db:
            if status is None:
                rows = db.execute("SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
            else:
                rows = db.execute("SELECT * FROM tasks WHERE status=? ORDER BY created_at DESC LIMIT ?", (status.value, limit)).fetchall()
        return [self._from_row(row) for row in rows]

    def transition(self, task_id: str, new_status: TaskStatus, *, error: str | None = None, increment_attempt: bool = False) -> Task:
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
            if row is None:
                raise KeyError(task_id)
            current = TaskStatus(row["status"])
            if new_status not in _ALLOWED_TRANSITIONS[current]:
                raise ValueError(f"Invalid task transition: {current.value} -> {new_status.value}")
            db.execute("UPDATE tasks SET status=?,updated_at=?,last_error=?,attempt=attempt+? WHERE task_id=?", (
                new_status.value, utc_now().isoformat(), error, int(increment_attempt), task_id))
            updated = db.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        return self._from_row(updated)

    @staticmethod
    def _from_row(row: sqlite3.Row) -> Task:
        return Task(task_id=row["task_id"], title=row["title"], status=TaskStatus(row["status"]),
            payload=json.loads(row["payload_json"]), created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]), attempt=row["attempt"], last_error=row["last_error"])
