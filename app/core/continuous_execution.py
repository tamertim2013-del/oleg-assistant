from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable
from uuid import NAMESPACE_URL, uuid4, uuid5


PlanNext = Callable[[dict[str, Any]], dict[str, Any] | None]


class ContinuousExecutionError(RuntimeError):
    """A continuous session violates its durable execution contract."""

class ContinuousExecutionBlocked(ContinuousExecutionError):
    """The goal cannot progress without a user decision or new capability."""


class _SessionLeaseStore:
    """SQLite-backed exclusive lease preventing multiple Oleg processes driving one session."""

    def __init__(self, database_path: str, ttl_seconds: float) -> None:
        self.database_path = str(database_path)
        self.ttl_seconds = max(15.0, float(ttl_seconds))
        from pathlib import Path
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.database_path, timeout=10) as db:
            db.execute("PRAGMA busy_timeout=10000")
            db.execute(
                """CREATE TABLE IF NOT EXISTS continuous_session_leases (
                    session_id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    expires_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                )"""
            )
            db.commit()

    def acquire(self, session_id: str, owner_id: str) -> bool:
        now = time.time()
        with sqlite3.connect(self.database_path, timeout=10) as db:
            db.execute("PRAGMA busy_timeout=10000")
            db.execute("BEGIN IMMEDIATE")
            cursor = db.execute(
                """INSERT INTO continuous_session_leases(session_id, owner_id, expires_at, updated_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(session_id) DO UPDATE SET
                     owner_id=excluded.owner_id,
                     expires_at=excluded.expires_at,
                     updated_at=excluded.updated_at
                   WHERE continuous_session_leases.expires_at <= ?
                      OR continuous_session_leases.owner_id = ?""",
                (session_id, owner_id, now + self.ttl_seconds, now, now, owner_id),
            )
            return cursor.rowcount == 1

    def renew(self, session_id: str, owner_id: str) -> bool:
        now = time.time()
        with sqlite3.connect(self.database_path, timeout=10) as db:
            db.execute("PRAGMA busy_timeout=10000")
            cursor = db.execute(
                """UPDATE continuous_session_leases SET expires_at=?, updated_at=?
                   WHERE session_id=? AND owner_id=? AND expires_at > ?""",
                (now + self.ttl_seconds, now, session_id, owner_id, now),
            )
            return cursor.rowcount == 1

    def is_owner(self, session_id: str, owner_id: str) -> bool:
        now = time.time()
        with sqlite3.connect(self.database_path, timeout=10) as db:
            db.execute("PRAGMA busy_timeout=10000")
            row = db.execute(
                """SELECT 1 FROM continuous_session_leases
                   WHERE session_id=? AND owner_id=? AND expires_at > ?""",
                (session_id, owner_id, now),
            ).fetchone()
            return row is not None

    def release(self, session_id: str, owner_id: str) -> None:
        with sqlite3.connect(self.database_path, timeout=10) as db:
            db.execute("PRAGMA busy_timeout=10000")
            db.execute(
                "DELETE FROM continuous_session_leases WHERE session_id=? AND owner_id=?",
                (session_id, owner_id),
            )
            db.commit()

    def save_session_payload_if_owner(
        self, session_id: str, owner_id: str, task_database_path: str,
        task_id: str, payload_key: str, value: dict[str, Any], updated_at: str,
    ) -> None:
        """Atomically fence a session payload write against lease replacement.

        The lease database is held under BEGIN IMMEDIATE for the entire attached
        database update, so another process cannot acquire/replace this lease
        between owner validation and the task payload mutation.
        """
        encoded_value = json.dumps(value, ensure_ascii=False)
        with sqlite3.connect(self.database_path, timeout=20) as db:
            db.execute("PRAGMA busy_timeout=20000")
            db.execute("ATTACH DATABASE ? AS task_store", (str(task_database_path),))
            db.execute("BEGIN IMMEDIATE")
            now = time.time()
            owner = db.execute(
                """SELECT 1 FROM continuous_session_leases
                   WHERE session_id=? AND owner_id=? AND expires_at > ?""",
                (session_id, owner_id, now),
            ).fetchone()
            if owner is None:
                raise ContinuousExecutionError(
                    "Изменение автономной сессии остановлено: блокировка потеряна или истекла."
                )
            row = db.execute(
                "SELECT payload_json FROM task_store.agent_tasks WHERE id=?", (task_id,),
            ).fetchone()
            if row is None:
                raise ContinuousExecutionError("Задача автономной сессии не найдена.")
            try:
                payload = json.loads(row[0] or "{}")
            except (TypeError, json.JSONDecodeError):
                payload = {}
            if not isinstance(payload, dict):
                payload = {}
            payload[payload_key] = json.loads(encoded_value)
            cursor = db.execute(
                "UPDATE task_store.agent_tasks SET payload_json=?,updated_at=? WHERE id=?",
                (json.dumps(payload, ensure_ascii=False), updated_at, task_id),
            )
            if cursor.rowcount != 1:
                raise ContinuousExecutionError("Не удалось сохранить состояние автономной сессии.")
            db.commit()


class ContinuousExecutionEngine:
    """Unbounded-lifetime supervisor for a stream of bounded, verified agent plans.

    A session has no duration deadline. It advances one durable plan at a time,
    persisting planner output before dispatch so a process restart can recover
    the exact pending plan without asking the model to invent it again.
    """

    SESSION_KEY = "continuous_session_v1"
    ACTIVE_STATES = frozenset({"queued", "running", "waiting_resource"})
    TERMINAL_STATES = frozenset({"completed", "failed", "cancelled"})

    def __init__(
        self,
        task_engine: Any,
        orchestrator: Any,
        plan_next: PlanNext,
        *,
        poll_interval: float = 1.0,
        autostart: bool = True,
        lease_database_path: str | None = None,
        session_lease_ttl_seconds: float = 120.0,
    ) -> None:
        if not callable(plan_next):
            raise TypeError("plan_next must be callable")
        self.task_engine = task_engine
        self.db = getattr(task_engine, "db", getattr(orchestrator, "db", None))
        if self.db is None:
            raise ValueError("ContinuousExecutionEngine requires a database-backed task engine.")
        self.orchestrator = orchestrator
        self.dispatcher = orchestrator.dispatcher
        self.plan_next = plan_next
        self.poll_interval = max(0.1, float(poll_interval))
        self.autostart = bool(autostart)
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.RLock()
        self._driving: set[str] = set()
        self._lease_store = (
            _SessionLeaseStore(lease_database_path, session_lease_ttl_seconds)
            if lease_database_path else None
        )
        self._lease_owner_id = str(uuid4())
        self._lease_context = threading.local()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def start(self) -> None:
        """Start the supervisor; persisted active sessions are discovered automatically."""
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self.dispatcher.start()
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._run, name="oleg-continuous-execution", daemon=True,
            )
            self._thread.start()
            self._wake.set()

    def stop(self, timeout: float = 5.0) -> bool:
        """Stop only the supervisor loop; do not cancel durable work or its child plans."""
        self._stop.set()
        self._wake.set()
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(max(0.0, float(timeout)))
        return not (thread and thread.is_alive())

    def start_session(
        self,
        goal: str,
        *,
        title: str = "Непрерывная автономная задача",
        priority: str = "normal",
        idempotency_key: str | None = None,
    ) -> str:
        goal = str(goal).strip()
        title = str(title).strip()
        if not goal or len(goal) > 12000:
            raise ValueError("Цель должна содержать от 1 до 12000 символов.")
        if not title or len(title) > 200:
            raise ValueError("Название должно содержать от 1 до 200 символов.")
        if priority not in {"low", "normal", "high"}:
            raise ValueError("Недопустимый приоритет.")
        session_key = idempotency_key or f"continuous-session:{uuid4()}"
        task_id = self.task_engine.create_agent_task(
            title=title, description=goal, priority=priority,
            idempotency_key=session_key, max_retries=0,
        )
        payload = self.db.get_agent_task_payload(task_id)
        existing = payload.get(self.SESSION_KEY)
        if existing is None:
            payload[self.SESSION_KEY] = {
                "schema_version": 1,
                "state": "queued",
                "goal": goal,
                "title": title,
                "priority": priority,
                "plan_sequence": 0,
                "pending_plan": None,
                "active_plan_id": None,
                "active_plan_fingerprint": None,
                "completed_plans": [],
                "blocked_plans": [],
                "created_at": self._now(),
                "updated_at": self._now(),
                "last_error": None,
                "planner_retry_count": 0,
                "planner_retry_at": None,
                "acceptance_criteria": [],
                "completion_verification": None,
            }
            self.db.merge_agent_task_payload(task_id, payload)
        elif existing.get("goal") != goal:
            raise ContinuousExecutionError("Idempotency key is already bound to another session goal.")
        if self.autostart:
            self.start()
        self._wake.set()
        return task_id

    def pause_session(self, session_id: str) -> dict[str, Any]:
        return self._with_session_lease(session_id, lambda: self._pause_session_unlocked(session_id))

    def _pause_session_unlocked(self, session_id: str) -> dict[str, Any]:
        session = self._get_session(session_id)
        if session["state"] in self.TERMINAL_STATES:
            raise ContinuousExecutionError("Завершённую сессию нельзя приостановить.")
        active_id = session.get("active_plan_id")
        session["state"] = "pause_requested" if active_id else "paused"
        session["pause_requested_at"] = self._now()
        session["updated_at"] = self._now()
        self._save_session(session_id, session)
        if active_id:
            self._assert_current_lease(session_id)
            child_pause = self.dispatcher.pause(active_id)
            session["pause_phase"] = child_pause.get("status", "pause_requested")
            self._save_session(session_id, session)
        else:
            session["pause_phase"] = "paused"
            self._save_session(session_id, session)
        self._wake.set()
        return self.inspect_session(session_id)

    def resume_session(self, session_id: str) -> dict[str, Any]:
        return self._with_session_lease(session_id, lambda: self._resume_session_unlocked(session_id))

    def _resume_session_unlocked(self, session_id: str) -> dict[str, Any]:
        session = self._get_session(session_id)
        if session["state"] in self.TERMINAL_STATES:
            raise ContinuousExecutionError("Завершённую сессию нельзя возобновить.")
        active_id = session.get("active_plan_id")
        if active_id:
            child_payload = self.db.get_agent_task_payload(active_id)
            if child_payload.get("recovery_required"):
                raise ContinuousExecutionError(
                    "Дочерний план требует сверки внешних действий и явного подтверждения восстановления."
                )
        session["state"] = "queued"
        session["pause_phase"] = None
        session["pause_requested_at"] = None
        session["last_error"] = None
        session["planner_retry_at"] = None
        session["updated_at"] = self._now()
        self._save_session(session_id, session)
        if self.autostart:
            self.start()
        self._wake.set()
        return self.inspect_session(session_id)

    def cancel_session(self, session_id: str) -> dict[str, Any]:
        return self._with_session_lease(session_id, lambda: self._cancel_session_unlocked(session_id))

    def _cancel_session_unlocked(self, session_id: str) -> dict[str, Any]:
        session = self._get_session(session_id)
        if session["state"] in self.TERMINAL_STATES:
            return self.inspect_session(session_id)
        session["state"] = "cancel_requested"
        session["updated_at"] = self._now()
        self._save_session(session_id, session)
        active_id = session.get("active_plan_id")
        if active_id:
            self._assert_current_lease(session_id)
            self.dispatcher.cancel(active_id)
        self._wake.set()
        return self.inspect_session(session_id)

    def inspect_session(self, session_id: str) -> dict[str, Any]:
        task = self.db.get_agent_task(session_id)
        if not task:
            raise ValueError("Сессия не найдена.")
        session = self._get_session(session_id)
        return {
            "session_id": session_id,
            "task_status": task["status"],
            **session,
        }

    def tick(self, session_id: str) -> dict[str, Any]:
        """Advance one transition only while this process owns the session lease."""
        if self._lease_store is None:
            return self._tick_unlocked(session_id)
        try:
            return self._with_session_lease(
                session_id, lambda: self._tick_unlocked(session_id), busy_returns_snapshot=True,
            )
        except sqlite3.Error as exc:
            raise ContinuousExecutionError(
                f"Не удалось подтвердить владение автономной сессией в общей базе блокировок: {exc}"
            ) from exc

    def _tick_unlocked(self, session_id: str) -> dict[str, Any]:
        """Advance one durable state transition; caller must own the session lease."""
        session = self._get_session(session_id)
        state = session["state"]
        if state in self.TERMINAL_STATES or state in {"paused", "blocked"}:
            return self.inspect_session(session_id)

        active_id = session.get("active_plan_id")
        if state == "cancel_requested":
            if active_id:
                result = self.dispatcher.wait_for_task(active_id, timeout=0)
                if result.get("status") in {"running", "queued", "cancellation_requested"}:
                    self.dispatcher.cancel(active_id)
                    return self.inspect_session(session_id)
            self._finalize(session_id, session, "cancelled")
            return self.inspect_session(session_id)

        if active_id:
            child_payload = self.db.get_agent_task_payload(active_id)
            if child_payload.get("recovery_required"):
                session["state"] = "blocked"
                session["last_error"] = (
                    "Дочерний план прерван во время работы; требуется сверка возможных внешних эффектов."
                )
                session["updated_at"] = self._now()
                self._save_session(session_id, session)
                return self.inspect_session(session_id)
            result = self.dispatcher.wait_for_task(active_id, timeout=0)
            child_state = str(result.get("status", "unknown"))
            if child_state in {"running", "queued", "not_queued"}:
                return self.inspect_session(session_id)
            if child_state == "paused":
                if state == "pause_requested":
                    session["state"] = "paused"
                    session["pause_phase"] = "paused"
                    session["updated_at"] = self._now()
                    self._save_session(session_id, session)
                    return self.inspect_session(session_id)
                # A graceful application shutdown pauses the child at a safe
                # checkpoint. Re-queue it after restart/resume; never replay an
                # ambiguous running/interrupted step (checked above).
                self._assert_current_lease(session_id)
                self.dispatcher.enqueue(active_id)
                return self.inspect_session(session_id)
            child_task = self.db.get_agent_task(active_id) or {}
            record = {
                "task_id": active_id,
                "title": child_task.get("title", ""),
                "goal": str(child_task.get("description", ""))[:600],
                "status": child_state,
                "fingerprint": session.get("active_plan_fingerprint"),
                "result": result,
                "finished_at": self._now(),
            }
            if child_state == "completed":
                session["completed_plans"].append(record)
            else:
                session["blocked_plans"].append(record)
            session["active_plan_id"] = None
            session["active_plan_fingerprint"] = None
            session["updated_at"] = self._now()
            if state == "pause_requested":
                session["state"] = "paused"
            else:
                session["state"] = "running"
            self._save_session(session_id, session)
            return self.inspect_session(session_id)

        if state == "pause_requested":
            session["state"] = "paused"
            session["pause_phase"] = "paused"
            session["updated_at"] = self._now()
            self._save_session(session_id, session)
            return self.inspect_session(session_id)

        pending = session.get("pending_plan")
        if pending is None:
            retry_at = session.get("planner_retry_at")
            if state == "waiting_resource" and retry_at:
                try:
                    retry_timestamp = datetime.fromisoformat(str(retry_at)).timestamp()
                except ValueError:
                    retry_timestamp = 0.0
                if retry_timestamp > time.time():
                    return self.inspect_session(session_id)
            snapshot = dict(session)
            try:
                pending = self.plan_next(snapshot)
            except ContinuousExecutionBlocked as exc:
                # Missing capabilities or user input are durable blockers, not outages.
                session["state"] = "blocked"
                session["last_error"] = str(exc)
                session["planner_retry_at"] = None
                session["updated_at"] = self._now()
                self._save_session(session_id, session)
                return self.inspect_session(session_id)
            except Exception as exc:
                # A local model or provider can be temporarily unavailable during a
                # long unattended run. Preserve the session and retry with bounded
                # exponential backoff instead of converting a transient outage into
                # a permanent blocker.
                failures = int(session.get("planner_retry_count") or 0) + 1
                delay = min(5.0 * (2 ** min(failures - 1, 6)), 300.0)
                session["state"] = "waiting_resource"
                session["planner_retry_count"] = failures
                session["planner_retry_at"] = datetime.fromtimestamp(
                    time.time() + delay, timezone.utc,
                ).isoformat()
                session["last_error"] = f"Планировщик временно недоступен; повтор через {int(delay)} с: {exc}"
                session["updated_at"] = self._now()
                self._save_session(session_id, session)
                return self.inspect_session(session_id)
            if pending is None:
                session["state"] = "blocked"
                session["last_error"] = (
                    "Планировщик не предоставил проверяемое подтверждение завершения цели. "
                    "Сессия не будет отмечена выполненной без критериев и доказательств."
                )
                session["updated_at"] = self._now()
                self._save_session(session_id, session)
                return self.inspect_session(session_id)
            if not isinstance(pending, dict):
                session["state"] = "blocked"
                session["last_error"] = "Планировщик вернул некорректный объект следующего шага."
                session["updated_at"] = self._now()
                self._save_session(session_id, session)
                return self.inspect_session(session_id)
            if pending.get("session_complete") is True:
                try:
                    verification = self._verify_completion(session, pending)
                except ContinuousExecutionBlocked as exc:
                    session["state"] = "blocked"
                    session["last_error"] = str(exc)
                    session["completion_verification"] = {
                        "verified": False, "checked_at": self._now(), "reason": str(exc),
                    }
                    session["updated_at"] = self._now()
                    self._save_session(session_id, session)
                    return self.inspect_session(session_id)
                session["completion_verification"] = verification
                session["last_error"] = None
                self._finalize(session_id, session, "completed")
                return self.inspect_session(session_id)
            self._validate_plan(pending)
            criteria = pending.get("acceptance_criteria")
            if not session.get("acceptance_criteria"):
                session["acceptance_criteria"] = self._validate_acceptance_criteria(criteria)
            elif criteria is not None:
                normalized = self._validate_acceptance_criteria(criteria)
                if normalized != session["acceptance_criteria"]:
                    raise ContinuousExecutionBlocked(
                        "Планировщик изменил критерии приёмки уже выполняемой сессии."
                    )
            fingerprint = self._plan_fingerprint(pending)
            completed_fingerprints = {
                item.get("fingerprint")
                for item in session.get("completed_plans", [])
                if item.get("fingerprint")
            }
            if fingerprint in completed_fingerprints:
                session["state"] = "blocked"
                session["last_error"] = (
                    "Планировщик повторил уже выполненный пакет. Сессия остановлена, "
                    "чтобы не расходовать ресурсы на повтор одной и той же работы."
                )
                session["updated_at"] = self._now()
                self._save_session(session_id, session)
                return self.inspect_session(session_id)
            session["plan_sequence"] += 1
            session["pending_plan"] = pending
            session["planner_retry_count"] = 0
            session["planner_retry_at"] = None
            session["state"] = "running"
            session["updated_at"] = self._now()
            self._save_session(session_id, session)
            # Yield after persisting planner output; the next supervisor tick materializes it.
            return self.inspect_session(session_id)

        sequence = session["plan_sequence"]
        plan_id = str(uuid5(NAMESPACE_URL, f"oleg-continuous-plan:{session_id}:{sequence}"))
        pending = session["pending_plan"]
        self._assert_current_lease(session_id)
        child_id = self.orchestrator.create_plan(
            title=pending["title"],
            goal=pending["goal"],
            steps=pending["steps"],
            priority=pending.get("priority", session["priority"]),
            plan_id=plan_id,
        )
        session["active_plan_id"] = child_id
        session["active_plan_fingerprint"] = self._plan_fingerprint(pending)
        session["pending_plan"] = None
        session["state"] = "running"
        session["updated_at"] = self._now()
        self._save_session(session_id, session)
        self._assert_current_lease(session_id)
        self.dispatcher.enqueue(child_id)
        return self.inspect_session(session_id)

    def _with_session_lease(
        self, session_id: str, operation: Callable[[], dict[str, Any]], *,
        busy_returns_snapshot: bool = False,
    ) -> dict[str, Any]:
        if self._lease_store is None:
            return operation()
        # Each transition needs a distinct token, even inside one process.
        # A stable process owner ID would let two threads from the same engine
        # renew/release each other's lease and mutate the session concurrently.
        lease_token = str(uuid4())
        if not self._lease_store.acquire(session_id, lease_token):
            if busy_returns_snapshot:
                return self.inspect_session(session_id)
            raise ContinuousExecutionError(
                "Этой автономной сессией уже управляет другой переход Олега. "
                "Изменение состояния отклонено; повторите действие после освобождения блокировки."
            )
        self._lease_context.session_id = session_id
        self._lease_context.owner_id = lease_token
        heartbeat_stop = threading.Event()
        lease_lost = threading.Event()

        def heartbeat() -> None:
            interval = max(2.0, self._lease_store.ttl_seconds / 4)
            while not heartbeat_stop.wait(interval):
                try:
                    if not self._lease_store.renew(session_id, lease_token):
                        lease_lost.set()
                        return
                except sqlite3.Error:
                    # Retry once on transient local SQLite contention; never steal another owner's lease.
                    if heartbeat_stop.wait(1.0):
                        return
                    try:
                        if not self._lease_store.renew(session_id, lease_token):
                            lease_lost.set()
                            return
                    except sqlite3.Error:
                        lease_lost.set()
                        return

        heartbeat_thread = threading.Thread(
            target=heartbeat, name="oleg-session-lease-heartbeat", daemon=True,
        )
        heartbeat_thread.start()
        try:
            result = operation()
            if lease_lost.is_set():
                raise ContinuousExecutionError(
                    "Блокировка автономной сессии потеряна во время перехода; дальнейшее выполнение остановлено."
                )
            return result
        finally:
            heartbeat_stop.set()
            heartbeat_thread.join(timeout=2.0)
            self._lease_context.session_id = None
            self._lease_context.owner_id = None
            self._lease_store.release(session_id, lease_token)

    def _assert_current_lease(self, session_id: str) -> None:
        """Fail closed before durable writes or dispatch when this transition lost ownership."""
        if self._lease_store is None:
            return
        context_session = getattr(self._lease_context, "session_id", None)
        owner_id = getattr(self._lease_context, "owner_id", None)
        if context_session != session_id or not owner_id:
            raise ContinuousExecutionError(
                "Изменение автономной сессии отклонено: отсутствует токен владения блокировкой."
            )
        try:
            owned = self._lease_store.is_owner(session_id, owner_id)
        except sqlite3.Error as exc:
            raise ContinuousExecutionError(
                f"Не удалось подтвердить владение автономной сессией перед действием: {exc}"
            ) from exc
        if not owned:
            raise ContinuousExecutionError(
                "Изменение автономной сессии остановлено: блокировка потеряна или истекла."
            )

    def _run(self) -> None:
        while not self._stop.is_set():
            found = False
            for task in self.db.list_agent_tasks():
                payload = self.db.get_agent_task_payload(task["id"])
                session = payload.get(self.SESSION_KEY)
                if not isinstance(session, dict) or session.get("state") not in self.ACTIVE_STATES | {"pause_requested", "cancel_requested"}:
                    continue
                found = True
                try:
                    self.tick(task["id"])
                except Exception as exc:
                    def mark_blocked() -> dict[str, Any]:
                        current = self._get_session(task["id"])
                        current["state"] = "blocked"
                        current["last_error"] = str(exc)
                        current["updated_at"] = self._now()
                        self._save_session(task["id"], current)
                        return self.inspect_session(task["id"])

                    try:
                        self._with_session_lease(
                            task["id"], mark_blocked, busy_returns_snapshot=True,
                        )
                    except Exception:
                        # If ownership cannot be reacquired, leave durable state untouched.
                        # The next supervisor tick can recover after the lease/database returns.
                        continue
            self._wake.wait(self.poll_interval if found else max(self.poll_interval, 2.0))
            self._wake.clear()

    @staticmethod
    def _plan_fingerprint(plan: dict[str, Any]) -> str:
        """Stable identity for a bounded package, independent of JSON key order."""
        canonical = json.dumps(plan, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _validate_plan(self, plan: Any) -> None:
        if not isinstance(plan, dict):
            raise ContinuousExecutionError("Планировщик должен вернуть объект плана или None.")
        title = plan.get("title")
        goal = plan.get("goal")
        steps = plan.get("steps")
        if not isinstance(title, str) or not title.strip():
            raise ContinuousExecutionError("У плана отсутствует название.")
        if not isinstance(goal, str) or not goal.strip():
            raise ContinuousExecutionError("У плана отсутствует цель.")
        if not isinstance(steps, list) or not steps:
            raise ContinuousExecutionError("План должен содержать хотя бы один исполняемый шаг.")
        if len(steps) > self.orchestrator.MAX_STEPS:
            raise ContinuousExecutionError("План превышает лимит шагов одного дочернего плана.")

    @staticmethod
    def _validate_acceptance_criteria(criteria: Any) -> list[dict[str, str]]:
        if not isinstance(criteria, list) or not 1 <= len(criteria) <= 12:
            raise ContinuousExecutionBlocked(
                "Для автономной сессии не определены проверяемые критерии приёмки (от 1 до 12)."
            )
        normalized: list[dict[str, str]] = []
        seen: set[str] = set()
        for item in criteria:
            if not isinstance(item, dict):
                raise ContinuousExecutionBlocked("Критерии приёмки имеют неверный формат.")
            criterion_id = str(item.get("id") or "").strip()
            description = str(item.get("description") or "").strip()
            if (not criterion_id or len(criterion_id) > 48 or not description
                    or len(description) > 500 or criterion_id in seen):
                raise ContinuousExecutionBlocked("Критерии приёмки содержат пустые или повторяющиеся поля.")
            seen.add(criterion_id)
            normalized.append({"id": criterion_id, "description": description})
        return normalized

    def _verify_completion(self, session: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
        criteria = session.get("acceptance_criteria")
        if not isinstance(criteria, list) or not criteria:
            raise ContinuousExecutionBlocked(
                "Нельзя завершить сессию: отсутствует сохранённый контракт критериев приёмки."
            )
        candidate_criteria = candidate.get("acceptance_criteria")
        if candidate_criteria is not None:
            normalized = self._validate_acceptance_criteria(candidate_criteria)
            if normalized != criteria:
                raise ContinuousExecutionBlocked(
                    "Планировщик изменил критерии в итоговом отчёте о завершении."
                )
        evidence = candidate.get("completion_evidence")
        if not isinstance(evidence, list):
            raise ContinuousExecutionBlocked("Планировщик не приложил доказательства выполнения критериев.")
        completed = {
            str(item.get("task_id")): item for item in session.get("completed_plans", [])
            if isinstance(item, dict) and item.get("status") == "completed"
        }
        criterion_ids = {item["id"] for item in criteria}
        by_criterion: dict[str, dict[str, str]] = {}
        for item in evidence:
            if not isinstance(item, dict):
                continue
            criterion_id = str(item.get("criterion_id") or "").strip()
            task_id = str(item.get("plan_task_id") or "").strip()
            summary = str(item.get("evidence") or "").strip()
            if criterion_id in by_criterion or criterion_id not in criterion_ids:
                continue
            record = completed.get(task_id)
            result = record.get("result") if record else None
            step_indexes = item.get("step_indexes")
            if (not record or not isinstance(result, dict) or result.get("status") != "completed"
                    or not summary or not isinstance(step_indexes, list) or not step_indexes):
                continue
            try:
                inspected = self.orchestrator.inspect_plan(task_id)
            except Exception:
                continue
            if not isinstance(inspected, dict):
                continue
            inspected_steps = inspected.get("steps")
            if inspected.get("status") != "completed" or not isinstance(inspected_steps, list) or not inspected_steps:
                continue
            if any(not isinstance(step, dict) or step.get("status") != "completed" for step in inspected_steps):
                continue
            steps_by_index = {
                step.get("index"): step for step in inspected_steps
                if isinstance(step, dict) and isinstance(step.get("index"), int)
            }
            selected_steps: list[dict[str, Any]] = []
            valid_indexes = True
            seen_indexes: set[int] = set()
            for raw_index in step_indexes:
                if isinstance(raw_index, bool) or not isinstance(raw_index, int) or raw_index in seen_indexes:
                    valid_indexes = False
                    break
                seen_indexes.add(raw_index)
                step = steps_by_index.get(raw_index)
                step_result = step.get("result") if step else None
                if (not step or step.get("status") != "completed"
                        or not isinstance(step_result, dict)
                        or (step_result.get("success") is not True
                            and step_result.get("reconciled_by_user") is not True)):
                    valid_indexes = False
                    break
                selected_steps.append({
                    "index": raw_index,
                    "tool": str(step.get("tool") or ""),
                    "result": json.dumps(step_result, ensure_ascii=False, default=str)[:2000],
                })
            if not valid_indexes:
                continue
            by_criterion[criterion_id] = {
                "criterion_id": criterion_id, "plan_task_id": task_id,
                "evidence": summary[:1000], "verified_steps": selected_steps,
            }
        missing = [item["id"] for item in criteria if item["id"] not in by_criterion]
        if missing:
            raise ContinuousExecutionBlocked(
                "Завершение отклонено: нет подтверждённых результатов для критериев "
                + ", ".join(missing) + ". Олег должен продолжить работу или запросить проверку."
            )
        return {
            "verified": True, "checked_at": self._now(), "criteria_count": len(criteria),
            "evidence": [by_criterion[item["id"]] for item in criteria],
        }

    def _get_session(self, session_id: str) -> dict[str, Any]:
        task = self.db.get_agent_task(session_id)
        if not task:
            raise ValueError("Сессия не найдена.")
        session = self.db.get_agent_task_payload(session_id).get(self.SESSION_KEY)
        if not isinstance(session, dict) or session.get("schema_version") != 1:
            raise ContinuousExecutionError("У задачи отсутствует корректное состояние автономной сессии.")
        return session

    def _save_session(self, session_id: str, session: dict[str, Any]) -> None:
        self._assert_current_lease(session_id)
        session["updated_at"] = self._now()
        owner_id = getattr(self._lease_context, "owner_id", None)
        task_database_path = getattr(self.db, "db_path", None)
        if self._lease_store is not None and owner_id and task_database_path is not None:
            self._lease_store.save_session_payload_if_owner(
                session_id, owner_id, str(task_database_path), session_id,
                self.SESSION_KEY, session, session["updated_at"],
            )
            return
        self.db.save_agent_task_payload(session_id, self.SESSION_KEY, session)

    def _finalize(self, session_id: str, session: dict[str, Any], state: str) -> None:
        session["state"] = state
        session["active_plan_id"] = None if state in {"completed", "cancelled"} else session.get("active_plan_id")
        session["finished_at"] = self._now() if state in self.TERMINAL_STATES else None
        self._save_session(session_id, session)
        task = self.db.get_agent_task(session_id)
        if task and task["status"] == "created":
            if state == "cancelled":
                self.task_engine.cancel_agent_task(session_id)
            elif state in {"completed", "failed"}:
                self.task_engine.start_agent_task(session_id)
                if state == "completed":
                    self.task_engine.complete_agent_task(session_id)
                else:
                    self.task_engine.fail_agent_task(session_id, session.get("last_error") or "Сессия завершилась ошибкой.")
