from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from .models import utc_now
from .workflow import StepDefinition, StepState, WorkflowPlan, WorkflowState


class WorkflowStore:
    """Durable workflow definitions and per-step checkpoints in SQLite."""

    def __init__(self, database: str | Path) -> None:
        self.database = str(database)
        Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS workflow_runs (
                workflow_id TEXT PRIMARY KEY, name TEXT NOT NULL, plan_json TEXT NOT NULL,
                state TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS workflow_steps (
                workflow_id TEXT NOT NULL, step_id TEXT NOT NULL, state TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0, output_json TEXT, error TEXT,
                updated_at TEXT NOT NULL, PRIMARY KEY(workflow_id, step_id),
                FOREIGN KEY(workflow_id) REFERENCES workflow_runs(workflow_id) ON DELETE CASCADE)""")

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA journal_mode=WAL")
        return db

    @staticmethod
    def _plan_data(plan: WorkflowPlan) -> str:
        return json.dumps({"name": plan.name, "steps": [
            {"step_id": s.step_id, "name": s.name, "depends_on": list(s.depends_on),
             "max_attempts": s.max_attempts, "retry_delay_seconds": s.retry_delay_seconds,
             "idempotency_key": s.idempotency_key, "requires_approval": s.requires_approval}
            for s in plan.steps]}, ensure_ascii=False)

    def create_or_load(self, plan: WorkflowPlan) -> None:
        now = utc_now().isoformat()
        with self._connect() as db:
            row = db.execute("SELECT plan_json FROM workflow_runs WHERE workflow_id=?", (plan.workflow_id,)).fetchone()
            serialized = self._plan_data(plan)
            if row:
                if row["plan_json"] != serialized:
                    raise ValueError("A workflow ID cannot be reused with a different plan")
                return
            db.execute("INSERT INTO workflow_runs VALUES (?,?,?,?,?,?)", (
                plan.workflow_id, plan.name, serialized, WorkflowState.PENDING.value, now, now))
            db.executemany("INSERT INTO workflow_steps VALUES (?,?,?,?,?,?,?)", [
                (plan.workflow_id, step.step_id, StepState.PENDING.value, 0, None, None, now)
                for step in plan.steps])

    def load_plan(self, workflow_id: str) -> WorkflowPlan:
        with self._connect() as db:
            row = db.execute("SELECT name,plan_json FROM workflow_runs WHERE workflow_id=?", (workflow_id,)).fetchone()
        if row is None:
            raise KeyError(workflow_id)
        data = json.loads(row["plan_json"])
        steps = tuple(StepDefinition(
            step_id=item["step_id"], name=item["name"], depends_on=tuple(item["depends_on"]),
            max_attempts=item["max_attempts"], retry_delay_seconds=item["retry_delay_seconds"],
            idempotency_key=item["idempotency_key"], requires_approval=item["requires_approval"]
        ) for item in data["steps"])
        return WorkflowPlan(workflow_id=workflow_id, name=row["name"], steps=steps)

    def set_workflow_state(self, workflow_id: str, state: WorkflowState) -> None:
        with self._connect() as db:
            cur = db.execute("UPDATE workflow_runs SET state=?,updated_at=? WHERE workflow_id=?",
                             (state.value, utc_now().isoformat(), workflow_id))
            if cur.rowcount != 1:
                raise KeyError(workflow_id)

    def step_attempts(self, workflow_id: str, step_id: str) -> int:
        with self._connect() as db:
            row = db.execute("SELECT attempts FROM workflow_steps WHERE workflow_id=? AND step_id=?",
                             (workflow_id, step_id)).fetchone()
        if row is None:
            raise KeyError((workflow_id, step_id))
        return int(row["attempts"])

    def start_step(self, workflow_id: str, step_id: str) -> int:
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            cur = db.execute("UPDATE workflow_steps SET state=?,attempts=attempts+1,error=NULL,updated_at=? WHERE workflow_id=? AND step_id=?",
                             (StepState.RUNNING.value, utc_now().isoformat(), workflow_id, step_id))
            if cur.rowcount != 1:
                raise KeyError((workflow_id, step_id))
            row = db.execute("SELECT attempts FROM workflow_steps WHERE workflow_id=? AND step_id=?",
                             (workflow_id, step_id)).fetchone()
        return int(row["attempts"])

    def complete_step(self, workflow_id: str, step_id: str, output: Any) -> None:
        payload = json.dumps(output, ensure_ascii=False)
        with self._connect() as db:
            cur = db.execute("UPDATE workflow_steps SET state=?,output_json=?,error=NULL,updated_at=? WHERE workflow_id=? AND step_id=?",
                             (StepState.COMPLETED.value, payload, utc_now().isoformat(), workflow_id, step_id))
            if cur.rowcount != 1:
                raise KeyError((workflow_id, step_id))

    def set_step_state(self, workflow_id: str, step_id: str, state: StepState, *, error: str | None = None) -> None:
        with self._connect() as db:
            cur = db.execute("UPDATE workflow_steps SET state=?,error=?,updated_at=? WHERE workflow_id=? AND step_id=?",
                             (state.value, error, utc_now().isoformat(), workflow_id, step_id))
            if cur.rowcount != 1:
                raise KeyError((workflow_id, step_id))

    def completed_outputs(self, workflow_id: str) -> dict[str, Any]:
        with self._connect() as db:
            rows = db.execute("SELECT step_id,output_json FROM workflow_steps WHERE workflow_id=? AND state=?",
                              (workflow_id, StepState.COMPLETED.value)).fetchall()
        return {row["step_id"]: json.loads(row["output_json"]) for row in rows}

    def workflow_state(self, workflow_id: str) -> WorkflowState:
        with self._connect() as db:
            row = db.execute("SELECT state FROM workflow_runs WHERE workflow_id=?", (workflow_id,)).fetchone()
        if row is None:
            raise KeyError(workflow_id)
        return WorkflowState(row["state"])

    def step_state(self, workflow_id: str, step_id: str) -> StepState:
        with self._connect() as db:
            row = db.execute("SELECT state FROM workflow_steps WHERE workflow_id=? AND step_id=?",
                             (workflow_id, step_id)).fetchone()
        if row is None:
            raise KeyError((workflow_id, step_id))
        return StepState(row["state"])
