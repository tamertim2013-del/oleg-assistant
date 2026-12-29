from __future__ import annotations

import math
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


class ModelCoordinationBusy(RuntimeError):
    """Raised when a shared model lease cannot be acquired before its deadline."""


class ModelCoordinationStore:
    """SQLite-backed leases shared by Oleg processes using the same Ollama endpoint.

    Leases are short-lived and must be renewed while a model request is active.
    Expired leases are pruned on every read/write, allowing recovery after a crash.
    """

    def __init__(self, database: str | Path) -> None:
        self.database = str(database)
        Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database, timeout=10)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA busy_timeout=10000")
        return db

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        db = self._connect()
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def _initialize(self) -> None:
        with self._connection() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS model_leases (
                    lease_id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    model TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    expires_at REAL NOT NULL
                )"""
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_model_leases_expiry ON model_leases(expires_at)"
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_model_leases_model ON model_leases(model)"
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS model_evictions (
                    model TEXT PRIMARY KEY,
                    lease_id TEXT NOT NULL UNIQUE,
                    owner_id TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    expires_at REAL NOT NULL
                )"""
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_model_evictions_expiry ON model_evictions(expires_at)"
            )

    @staticmethod
    def _validate(model: str, lease_id: str, owner_id: str, ttl_seconds: float) -> None:
        if not model.strip() or not lease_id.strip() or not owner_id.strip():
            raise ValueError("model, lease_id and owner_id must be non-empty")
        if not math.isfinite(ttl_seconds) or ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be a finite positive number")

    @staticmethod
    def _prune(db: sqlite3.Connection, now: float) -> None:
        db.execute("DELETE FROM model_leases WHERE expires_at <= ?", (now,))

    def acquire(
        self,
        model: str,
        lease_id: str,
        owner_id: str,
        ttl_seconds: float,
        wait_timeout_seconds: float = 30.0,
    ) -> None:
        self._validate(model, lease_id, owner_id, ttl_seconds)
        if not math.isfinite(wait_timeout_seconds) or wait_timeout_seconds < 0:
            raise ValueError("wait_timeout_seconds must be a finite non-negative number")
        deadline = time.monotonic() + wait_timeout_seconds
        while True:
            now = time.time()
            with self._connection() as db:
                db.execute("BEGIN IMMEDIATE")
                self._prune(db, now)
                db.execute("DELETE FROM model_evictions WHERE expires_at <= ?", (now,))
                eviction = db.execute(
                    "SELECT 1 FROM model_evictions WHERE model=?", (model,)
                ).fetchone()
                if eviction is None:
                    db.execute(
                        """INSERT INTO model_leases
                           (lease_id, owner_id, model, created_at, updated_at, expires_at)
                           VALUES (?, ?, ?, ?, ?, ?)
                           ON CONFLICT(lease_id) DO UPDATE SET
                             owner_id=excluded.owner_id,
                             model=excluded.model,
                             updated_at=excluded.updated_at,
                             expires_at=excluded.expires_at""",
                        (lease_id, owner_id, model, now, now, now + ttl_seconds),
                    )
                    return
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ModelCoordinationBusy(
                    f"Timed out waiting for model eviction to finish: {model}"
                )
            time.sleep(min(0.05, remaining))

    def renew(self, lease_id: str, owner_id: str, ttl_seconds: float) -> bool:
        if not lease_id.strip() or not owner_id.strip():
            raise ValueError("lease_id and owner_id must be non-empty")
        if not math.isfinite(ttl_seconds) or ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be a finite positive number")
        now = time.time()
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self._prune(db, now)
            cursor = db.execute(
                """UPDATE model_leases
                   SET updated_at=?, expires_at=?
                   WHERE lease_id=? AND owner_id=?""",
                (now, now + ttl_seconds, lease_id, owner_id),
            )
            return cursor.rowcount == 1

    def release(self, lease_id: str, owner_id: str) -> bool:
        if not lease_id.strip() or not owner_id.strip():
            raise ValueError("lease_id and owner_id must be non-empty")
        with self._connection() as db:
            cursor = db.execute(
                "DELETE FROM model_leases WHERE lease_id=? AND owner_id=?",
                (lease_id, owner_id),
            )
            return cursor.rowcount == 1


    def acquire_eviction(
        self, model: str, lease_id: str, owner_id: str, ttl_seconds: float
    ) -> bool:
        self._validate(model, lease_id, owner_id, ttl_seconds)
        now = time.time()
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self._prune(db, now)
            db.execute("DELETE FROM model_evictions WHERE expires_at <= ?", (now,))
            active = db.execute(
                "SELECT 1 FROM model_leases WHERE model=? LIMIT 1", (model,)
            ).fetchone()
            existing = db.execute(
                "SELECT 1 FROM model_evictions WHERE model=?", (model,)
            ).fetchone()
            if active is not None or existing is not None:
                return False
            db.execute(
                """INSERT INTO model_evictions
                   (model, lease_id, owner_id, created_at, updated_at, expires_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (model, lease_id, owner_id, now, now, now + ttl_seconds),
            )
            return True

    def renew_eviction(self, lease_id: str, owner_id: str, ttl_seconds: float) -> bool:
        if not lease_id.strip() or not owner_id.strip():
            raise ValueError("lease_id and owner_id must be non-empty")
        if not math.isfinite(ttl_seconds) or ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be a finite positive number")
        now = time.time()
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM model_evictions WHERE expires_at <= ?", (now,))
            cursor = db.execute(
                """UPDATE model_evictions
                   SET updated_at=?, expires_at=?
                   WHERE lease_id=? AND owner_id=?""",
                (now, now + ttl_seconds, lease_id, owner_id),
            )
            return cursor.rowcount == 1

    def release_eviction(self, lease_id: str, owner_id: str) -> bool:
        if not lease_id.strip() or not owner_id.strip():
            raise ValueError("lease_id and owner_id must be non-empty")
        with self._connection() as db:
            cursor = db.execute(
                "DELETE FROM model_evictions WHERE lease_id=? AND owner_id=?",
                (lease_id, owner_id),
            )
            return cursor.rowcount == 1

    def active_models(self) -> frozenset[str]:
        now = time.time()
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self._prune(db, now)
            rows = db.execute(
                "SELECT DISTINCT model FROM model_leases ORDER BY model"
            ).fetchall()
        return frozenset(str(row[0]) for row in rows)

    def active_count(self, model: str) -> int:
        if not model.strip():
            raise ValueError("model must be non-empty")
        now = time.time()
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self._prune(db, now)
            row = db.execute(
                "SELECT COUNT(*) FROM model_leases WHERE model=?", (model,)
            ).fetchone()
        return int(row[0]) if row else 0
