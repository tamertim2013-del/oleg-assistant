from __future__ import annotations

import asyncio
import math
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .resource_manager import (
    ResourceBudget,
    ResourceLease,
    ResourceManager,
    ResourceRequest,
    ResourceRequestTooLarge,
    ResourceWaitTimeout,
)


class SharedResourceStore:
    """SQLite-backed global RAM/VRAM/CPU reservations for cooperating Oleg processes."""

    _FIELDS = ("ram_mb", "vram_mb", "cpu_slots")

    def __init__(self, database: str | Path) -> None:
        self.database = str(database)
        Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database, timeout=10)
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
            db.execute("PRAGMA journal_mode=WAL")
            db.execute(
                """CREATE TABLE IF NOT EXISTS shared_resource_budget (
                    singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
                    ram_mb INTEGER NOT NULL,
                    vram_mb INTEGER NOT NULL,
                    cpu_slots INTEGER NOT NULL,
                    updated_at REAL NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS shared_resource_reservations (
                    lease_id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    ram_mb INTEGER NOT NULL,
                    vram_mb INTEGER NOT NULL,
                    cpu_slots INTEGER NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    expires_at REAL NOT NULL
                )"""
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_shared_resource_expiry "
                "ON shared_resource_reservations(expires_at)"
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS shared_resource_waiters (
                    ticket INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_id TEXT NOT NULL,
                    ram_mb INTEGER NOT NULL,
                    vram_mb INTEGER NOT NULL,
                    cpu_slots INTEGER NOT NULL,
                    priority INTEGER NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL
                )"""
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_shared_resource_waiters_order "
                "ON shared_resource_waiters(priority DESC, ticket ASC)"
            )

    @staticmethod
    def _validate_request(request: ResourceRequest) -> None:
        if request.ram_mb < 0 or request.vram_mb < 0 or request.cpu_slots < 1:
            raise ValueError("Invalid resource request")

    def initialize_budget_if_missing(self, budget: ResourceBudget) -> None:
        now = time.time()
        with self._connection() as db:
            db.execute(
                """INSERT OR IGNORE INTO shared_resource_budget
                   (singleton, ram_mb, vram_mb, cpu_slots, updated_at)
                   VALUES (1, ?, ?, ?, ?)""",
                (budget.ram_mb, budget.vram_mb, budget.cpu_slots, now),
            )

    def update_budget(self, budget: ResourceBudget) -> None:
        now = time.time()
        with self._connection() as db:
            db.execute(
                """INSERT INTO shared_resource_budget
                   (singleton, ram_mb, vram_mb, cpu_slots, updated_at)
                   VALUES (1, ?, ?, ?, ?)
                   ON CONFLICT(singleton) DO UPDATE SET
                     ram_mb=excluded.ram_mb,
                     vram_mb=excluded.vram_mb,
                     cpu_slots=excluded.cpu_slots,
                     updated_at=excluded.updated_at""",
                (budget.ram_mb, budget.vram_mb, budget.cpu_slots, now),
            )

    @staticmethod
    def _prune(db: sqlite3.Connection, now: float) -> None:
        db.execute(
            "DELETE FROM shared_resource_reservations WHERE expires_at <= ?", (now,)
        )
        db.execute("DELETE FROM shared_resource_waiters WHERE expires_at <= ?", (now,))

    def snapshot(self) -> dict[str, int]:
        now = time.time()
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self._prune(db, now)
            budget = db.execute(
                "SELECT ram_mb, vram_mb, cpu_slots FROM shared_resource_budget "
                "WHERE singleton=1"
            ).fetchone()
            if budget is None:
                raise RuntimeError("Shared resource budget has not been initialized")
            used = db.execute(
                """SELECT COALESCE(SUM(ram_mb), 0),
                          COALESCE(SUM(vram_mb), 0),
                          COALESCE(SUM(cpu_slots), 0)
                   FROM shared_resource_reservations"""
            ).fetchone()
        return {
            key: int(total) - int(reserved)
            for key, total, reserved in zip(self._FIELDS, budget, used, strict=True)
        }

    def enqueue(
        self,
        request: ResourceRequest,
        owner_id: str,
        priority: int,
        waiter_ttl_seconds: float,
    ) -> int:
        self._validate_request(request)
        if not owner_id.strip():
            raise ValueError("owner_id must be non-empty")
        if not isinstance(priority, int):
            raise TypeError("priority must be an integer")
        if not math.isfinite(waiter_ttl_seconds) or waiter_ttl_seconds <= 0:
            raise ValueError("waiter_ttl_seconds must be finite and positive")
        now = time.time()
        with self._connection() as db:
            cursor = db.execute(
                """INSERT INTO shared_resource_waiters
                   (owner_id, ram_mb, vram_mb, cpu_slots, priority, created_at, expires_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    owner_id,
                    request.ram_mb,
                    request.vram_mb,
                    request.cpu_slots,
                    priority,
                    now,
                    now + waiter_ttl_seconds,
                ),
            )
            return int(cursor.lastrowid)

    def try_acquire(self, ticket: int, owner_id: str, ttl_seconds: float) -> str | None:
        if ticket < 1 or not owner_id.strip():
            raise ValueError("ticket and owner_id must be valid")
        if not math.isfinite(ttl_seconds) or ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be finite and positive")
        now = time.time()
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self._prune(db, now)
            waiter = db.execute(
                """SELECT ram_mb, vram_mb, cpu_slots
                   FROM shared_resource_waiters WHERE ticket=? AND owner_id=?""",
                (ticket, owner_id),
            ).fetchone()
            if waiter is None:
                return None
            budget = db.execute(
                "SELECT ram_mb, vram_mb, cpu_slots FROM shared_resource_budget "
                "WHERE singleton=1"
            ).fetchone()
            if budget is None:
                raise RuntimeError("Shared resource budget has not been initialized")
            if any(int(need) > int(total) for need, total in zip(waiter, budget, strict=True)):
                db.execute(
                    "DELETE FROM shared_resource_waiters WHERE ticket=?", (ticket,)
                )
                raise ResourceRequestTooLarge(
                    "Requested resources exceed the shared hardware budget"
                )
            first = db.execute(
                "SELECT ticket FROM shared_resource_waiters "
                "ORDER BY priority DESC, ticket ASC LIMIT 1"
            ).fetchone()
            if first is None or int(first[0]) != ticket:
                return None
            used = db.execute(
                """SELECT COALESCE(SUM(ram_mb), 0),
                          COALESCE(SUM(vram_mb), 0),
                          COALESCE(SUM(cpu_slots), 0)
                   FROM shared_resource_reservations"""
            ).fetchone()
            if any(
                int(total) - int(reserved) < int(need)
                for total, reserved, need in zip(budget, used, waiter, strict=True)
            ):
                return None
            lease_id = str(uuid4())
            db.execute(
                """INSERT INTO shared_resource_reservations
                   (lease_id, owner_id, ram_mb, vram_mb, cpu_slots,
                    created_at, updated_at, expires_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (lease_id, owner_id, *waiter, now, now, now + ttl_seconds),
            )
            db.execute("DELETE FROM shared_resource_waiters WHERE ticket=?", (ticket,))
            return lease_id

    def cancel_waiter(self, ticket: int, owner_id: str) -> bool:
        with self._connection() as db:
            cursor = db.execute(
                "DELETE FROM shared_resource_waiters WHERE ticket=? AND owner_id=?",
                (ticket, owner_id),
            )
            return cursor.rowcount == 1

    def renew(self, lease_id: str, owner_id: str, ttl_seconds: float) -> bool:
        if not lease_id.strip() or not owner_id.strip():
            raise ValueError("lease_id and owner_id must be non-empty")
        if not math.isfinite(ttl_seconds) or ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be finite and positive")
        now = time.time()
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self._prune(db, now)
            cursor = db.execute(
                """UPDATE shared_resource_reservations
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
                "DELETE FROM shared_resource_reservations "
                "WHERE lease_id=? AND owner_id=?",
                (lease_id, owner_id),
            )
            return cursor.rowcount == 1


class CoordinatedResourceLease:
    """Releases both local and shared reservations exactly once."""

    def __init__(
        self,
        manager: CoordinatedResourceManager,
        local_lease: ResourceLease,
        shared_lease_id: str,
        heartbeat: asyncio.Task[None],
    ) -> None:
        self._manager = manager
        self._local_lease = local_lease
        self._shared_lease_id = shared_lease_id
        self._heartbeat = heartbeat
        self._released = False
        self._lock = asyncio.Lock()

    async def release(self) -> None:
        async with self._lock:
            if self._released:
                return
            self._heartbeat.cancel()
            try:
                await self._heartbeat
            except asyncio.CancelledError:
                pass
            try:
                await self._local_lease.release()
            finally:
                await asyncio.to_thread(
                    self._manager.store.release,
                    self._shared_lease_id,
                    self._manager.owner_id,
                )
                self._released = True

    @property
    def request(self) -> ResourceRequest:
        return self._local_lease.request

    async def __aenter__(self) -> CoordinatedResourceLease:
        return self

    async def __aexit__(self, exc_type: object, exc: object, traceback: object) -> None:
        await self.release()


class CoordinatedResourceManager:
    """Drop-in resource manager that reserves capacity across cooperating processes."""

    def __init__(
        self,
        local_manager: ResourceManager,
        store: SharedResourceStore,
        *,
        lease_ttl_seconds: float = 120.0,
    ) -> None:
        if not math.isfinite(lease_ttl_seconds) or lease_ttl_seconds <= 0:
            raise ValueError("lease_ttl_seconds must be finite and positive")
        self.local_manager = local_manager
        self.store = store
        # Very short leases are vulnerable to ordinary event-loop/thread-pool scheduling
        # jitter: a healthy heartbeat can be delayed past expiry on loaded Windows runners.
        # Keep a one-second safety floor and renew at one quarter of the effective TTL.
        self.lease_ttl_seconds = max(float(lease_ttl_seconds), 1.0)
        self.owner_id = str(uuid4())
        self.store.initialize_budget_if_missing(local_manager.budget)

    @property
    def budget(self) -> ResourceBudget:
        return self.local_manager.budget

    def snapshot(self) -> dict[str, int]:
        return self.store.snapshot()

    async def update_budget(self, budget: ResourceBudget) -> None:
        await self.local_manager.update_budget(budget)
        await asyncio.to_thread(self.store.update_budget, budget)

    async def _renew(
        self, lease_id: str, parent: asyncio.Task[object] | None
    ) -> None:
        failures = 0
        while True:
            await asyncio.sleep(max(0.005, self.lease_ttl_seconds / 4))
            try:
                renewed = await asyncio.to_thread(
                    self.store.renew,
                    lease_id,
                    self.owner_id,
                    self.lease_ttl_seconds,
                )
            except Exception:  # noqa: BLE001 - bounded retries, then fail closed
                failures += 1
                if failures < 2:
                    continue
                if parent is not None:
                    parent.cancel()
                return
            if not renewed:
                if parent is not None:
                    parent.cancel()
                return
            failures = 0

    async def acquire(
        self,
        request: ResourceRequest,
        *,
        timeout_seconds: float | None = None,
        priority: int = 0,
    ) -> CoordinatedResourceLease:
        if timeout_seconds is not None and (
            not math.isfinite(timeout_seconds) or timeout_seconds <= 0
        ):
            raise ValueError("timeout_seconds must be finite and positive")
        if not isinstance(priority, int):
            raise TypeError("priority must be an integer")
        waiter_ttl = max(60.0, (timeout_seconds or 3600.0) + 60.0)
        enqueue_task = asyncio.create_task(
            asyncio.to_thread(
                self.store.enqueue, request, self.owner_id, priority, waiter_ttl
            )
        )
        try:
            ticket = await asyncio.shield(enqueue_task)
        except asyncio.CancelledError:
            ticket = await enqueue_task
            await asyncio.to_thread(self.store.cancel_waiter, ticket, self.owner_id)
            raise
        deadline = None if timeout_seconds is None else time.monotonic() + timeout_seconds
        shared_lease_id: str | None = None
        try:
            while shared_lease_id is None:
                acquire_task = asyncio.create_task(
                    asyncio.to_thread(
                        self.store.try_acquire,
                        ticket,
                        self.owner_id,
                        self.lease_ttl_seconds,
                    )
                )
                try:
                    shared_lease_id = await asyncio.shield(acquire_task)
                except asyncio.CancelledError:
                    acquired_during_cancel = await acquire_task
                    if acquired_during_cancel is not None:
                        await asyncio.to_thread(
                            self.store.release, acquired_during_cancel, self.owner_id
                        )
                    else:
                        await asyncio.to_thread(
                            self.store.cancel_waiter, ticket, self.owner_id
                        )
                    raise
                if shared_lease_id is not None:
                    break
                if deadline is not None and time.monotonic() >= deadline:
                    raise ResourceWaitTimeout("Timed out waiting for shared hardware resources")
                await asyncio.sleep(0.05)
        except BaseException:
            await asyncio.to_thread(self.store.cancel_waiter, ticket, self.owner_id)
            raise

        parent = asyncio.current_task()
        heartbeat = asyncio.create_task(self._renew(shared_lease_id, parent))
        try:
            remaining = None if deadline is None else deadline - time.monotonic()
            if remaining is not None and remaining <= 0:
                raise ResourceWaitTimeout("Timed out waiting for local hardware resources")
            local_lease = await self.local_manager.acquire(
                request,
                timeout_seconds=remaining,
                priority=priority,
            )
        except BaseException:
            heartbeat.cancel()
            try:
                await heartbeat
            except asyncio.CancelledError:
                pass
            await asyncio.to_thread(
                self.store.release, shared_lease_id, self.owner_id
            )
            raise

        return CoordinatedResourceLease(self, local_lease, shared_lease_id, heartbeat)
