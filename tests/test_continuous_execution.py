from __future__ import annotations

import json
import sqlite3
import threading
import time
from types import SimpleNamespace

from app.core.continuous_execution import ContinuousExecutionEngine, ContinuousExecutionError, _SessionLeaseStore
from app.core.database import Database


class FakeDatabase:
    def __init__(self):
        self.tasks = {}
        self.payloads = {}

    def get_agent_task_by_idempotency_key(self, key):
        return next((v for v in self.tasks.values() if v["idempotency_key"] == key), None)

    def create_agent_task(self, title, description="", priority="normal", idempotency_key=None, max_retries=0):
        existing = self.get_agent_task_by_idempotency_key(idempotency_key)
        if existing:
            return existing["id"]
        task_id = f"task-{len(self.tasks) + 1}"
        self.tasks[task_id] = {"id": task_id, "title": title, "description": description,
                               "status": "created", "priority": priority, "idempotency_key": idempotency_key}
        self.payloads[task_id] = {}
        return task_id

    def get_agent_task(self, task_id):
        return self.tasks.get(task_id)

    def get_agent_task_payload(self, task_id):
        return dict(self.payloads.get(task_id, {}))

    def merge_agent_task_payload(self, task_id, values):
        self.payloads[task_id].update(values)

    def save_agent_task_payload(self, task_id, key, value):
        self.payloads[task_id][key] = value

    def list_agent_tasks(self):
        return list(self.tasks.values())


class FakeTaskEngine:
    def __init__(self):
        self.db = FakeDatabase()

    def create_agent_task(self, **kwargs):
        return self.db.create_agent_task(**kwargs)

    def start_agent_task(self, task_id):
        self.db.tasks[task_id]["status"] = "running"

    def complete_agent_task(self, task_id):
        self.db.tasks[task_id]["status"] = "completed"

    def cancel_agent_task(self, task_id):
        self.db.tasks[task_id]["status"] = "cancelled"


class FakeDispatcher:
    def __init__(self, db):
        self.db = db
        self.results = {}

    def start(self):
        pass

    def enqueue(self, task_id):
        self.results[task_id] = {"task_id": task_id, "status": "completed"}

    def wait_for_task(self, task_id, timeout=0):
        return self.results.get(task_id, {"task_id": task_id, "status": "running"})

    def cancel(self, task_id):
        self.results[task_id] = {"task_id": task_id, "status": "cancelled"}
        return self.results[task_id]


class FakeOrchestrator:
    MAX_STEPS = 20

    def __init__(self, db):
        self.db = db
        self.dispatcher = FakeDispatcher(db)
        self.created = []

    def create_plan(self, title, goal, steps, priority="normal", plan_id=None):
        task_id = f"plan-{len(self.created) + 1}"
        self.created.append({"task_id": task_id, "title": title, "goal": goal, "steps": steps, "plan_id": plan_id})
        self.db.tasks[task_id] = {"id": task_id, "title": title, "status": "created", "idempotency_key": plan_id}
        self.db.payloads[task_id] = {}
        return task_id

    def inspect_plan(self, task_id):
        created = next((item for item in self.created if item["task_id"] == task_id), None)
        if created is None:
            raise ValueError("Plan not found")
        result = self.dispatcher.wait_for_task(task_id)
        status = result.get("status")
        return {
            "task_id": task_id,
            "status": status,
            "steps": [
                {"index": index, "tool": step["tool"], "status": "completed",
                 "result": {"success": True, "fake_result": "verified"}}
                for index, step in enumerate(created["steps"], start=1)
            ] if status == "completed" else [],
        }




def test_lost_session_lease_blocks_durable_session_write(tmp_path):
    task_engine = FakeTaskEngine()
    orchestrator = FakeOrchestrator(task_engine.db)
    engine = ContinuousExecutionEngine(
        task_engine, orchestrator, lambda _snapshot: None,
        autostart=False, lease_database_path=str(tmp_path / "coordination.sqlite3"),
    )
    session_id = engine.start_session("Fence stale owner", idempotency_key="fence-stale-owner")
    stale_token = "stale-transition"
    replacement_token = "replacement-transition"
    assert engine._lease_store.acquire(session_id, stale_token) is True
    engine._lease_store.release(session_id, stale_token)
    assert engine._lease_store.acquire(session_id, replacement_token) is True

    engine._lease_context.session_id = session_id
    engine._lease_context.owner_id = stale_token
    original = engine._get_session(session_id)
    changed = dict(original)
    changed["state"] = "completed"
    try:
        engine._save_session(session_id, changed)
        raise AssertionError("A stale lease owner must not write session state.")
    except ContinuousExecutionError as exc:
        assert "блокировка потеряна" in str(exc)

    assert engine._get_session(session_id)["state"] == "queued"
    engine._lease_store.release(session_id, replacement_token)



def test_only_one_process_can_drive_a_session_at_a_time(tmp_path):
    task_engine = FakeTaskEngine()
    first_orchestrator = FakeOrchestrator(task_engine.db)
    second_orchestrator = FakeOrchestrator(task_engine.db)
    entered = threading.Event()
    release = threading.Event()
    second_planner_calls = []

    first = ContinuousExecutionEngine(
        task_engine, first_orchestrator,
        lambda _snapshot: {
            "title": "Owned package", "goal": "Run once", "steps": [{"tool": "write_file"}],
            "acceptance_criteria": [{"id": "C1", "description": "Package is completed"}],
        },
        autostart=False, lease_database_path=str(tmp_path / "coordination.sqlite3"),
    )
    second = ContinuousExecutionEngine(
        task_engine, second_orchestrator,
        lambda _snapshot: second_planner_calls.append(True),
        autostart=False, lease_database_path=str(tmp_path / "coordination.sqlite3"),
    )
    session_id = first.start_session("Single owner test", idempotency_key="single-owner-session")
    original_tick = first._tick_unlocked

    def slow_tick(target):
        entered.set()
        assert release.wait(5)
        return original_tick(target)

    first._tick_unlocked = slow_tick
    worker = threading.Thread(target=lambda: first.tick(session_id))
    worker.start()
    assert entered.wait(5)

    competing = second.tick(session_id)
    assert competing["session_id"] == session_id
    assert second_planner_calls == []
    assert second_orchestrator.created == []

    release.set()
    worker.join(5)
    assert not worker.is_alive()
    assert len(first_orchestrator.created) == 0  # first tick only persists the planned package
    assert second_planner_calls == []


def test_one_engine_cannot_run_two_transitions_for_same_session_concurrently(tmp_path):
    task_engine = FakeTaskEngine()
    orchestrator = FakeOrchestrator(task_engine.db)
    entered = threading.Event()
    release = threading.Event()
    planner_calls = []

    engine = ContinuousExecutionEngine(
        task_engine, orchestrator,
        lambda _snapshot: planner_calls.append(True) or {
            "title": "Single transition", "goal": "Plan exactly once",
            "steps": [{"tool": "write_file"}],
            "acceptance_criteria": [{"id": "C1", "description": "One plan is persisted"}],
        },
        autostart=False, lease_database_path=str(tmp_path / "coordination.sqlite3"),
    )
    session_id = engine.start_session("Same-process lease test", idempotency_key="same-process-lease")
    original_tick = engine._tick_unlocked

    def slow_tick(target):
        entered.set()
        assert release.wait(5)
        return original_tick(target)

    engine._tick_unlocked = slow_tick
    worker = threading.Thread(target=lambda: engine.tick(session_id))
    worker.start()
    assert entered.wait(5)

    competing = engine.tick(session_id)
    assert competing["session_id"] == session_id
    assert planner_calls == []

    release.set()
    worker.join(5)
    assert not worker.is_alive()
    assert len(planner_calls) == 1
    assert engine.inspect_session(session_id)["pending_plan"]["title"] == "Single transition"


def test_session_lease_is_released_after_transition(tmp_path):
    task_engine = FakeTaskEngine()
    orchestrator = FakeOrchestrator(task_engine.db)
    lease_path = str(tmp_path / "coordination.sqlite3")
    first = ContinuousExecutionEngine(
        task_engine, orchestrator,
        lambda _snapshot: {
            "title": "Package", "goal": "Run", "steps": [{"tool": "write_file"}],
            "acceptance_criteria": [{"id": "C1", "description": "Package completes"}],
        },
        autostart=False, lease_database_path=lease_path,
    )
    second = ContinuousExecutionEngine(
        task_engine, orchestrator, lambda _snapshot: None,
        autostart=False, lease_database_path=lease_path,
    )
    session_id = first.start_session("Lease release test", idempotency_key="lease-release")
    first.tick(session_id)
    # A second owner can take over only after the first transition has released its lease.
    acquired = second._lease_store.acquire(session_id, second._lease_owner_id)
    assert acquired is True
    second._lease_store.release(session_id, second._lease_owner_id)

def test_session_runs_without_a_duration_limit_until_planner_finishes():
    task_engine = FakeTaskEngine()
    orchestrator = FakeOrchestrator(task_engine.db)
    remaining = iter([
        {"title": "Part 1", "goal": "Build part 1", "steps": [{"tool": "write_file"}],
         "acceptance_criteria": [{"id": "C1", "description": "All three parts are complete"}]},
        {"title": "Part 2", "goal": "Build part 2", "steps": [{"tool": "write_file"}], "acceptance_criteria": [{"id": "C1", "description": "All three parts are complete"}]},
        {"title": "Part 3", "goal": "Build part 3", "steps": [{"tool": "write_file"}], "acceptance_criteria": [{"id": "C1", "description": "All three parts are complete"}]},
        {"session_complete": True,
         "completion_evidence": [{"criterion_id": "C1", "plan_task_id": "plan-3", "step_indexes": [1],
                                  "evidence": "Part 3 completed; all package records are complete"}]},
    ])
    engine = ContinuousExecutionEngine(task_engine, orchestrator, lambda _snapshot: next(remaining), poll_interval=0.1, autostart=False)
    session_id = engine.start_session("Build a large project", idempotency_key="session-unbounded")

    for _ in range(12):
        engine.tick(session_id)
        if engine.inspect_session(session_id)["state"] == "completed":
            break

    result = engine.inspect_session(session_id)
    assert result["state"] == "completed"
    assert len(result["completed_plans"]) == 3
    assert task_engine.db.tasks[session_id]["status"] == "completed"



def test_completion_is_blocked_without_evidence_for_every_acceptance_criterion():
    task_engine = FakeTaskEngine()
    orchestrator = FakeOrchestrator(task_engine.db)
    calls = iter([
        {"title": "Package", "goal": "Make progress", "steps": [{"tool": "write_file"}],
         "acceptance_criteria": [
             {"id": "C1", "description": "Artifact exists"},
             {"id": "C2", "description": "Artifact is validated"},
         ]},
        {"session_complete": True,
         "completion_evidence": [{"criterion_id": "C1", "plan_task_id": "plan-1", "step_indexes": [1],
                                  "evidence": "Artifact was written"}]},
    ])
    engine = ContinuousExecutionEngine(task_engine, orchestrator, lambda _snapshot: next(calls), autostart=False)
    session_id = engine.start_session("Create and validate an artifact", idempotency_key="session-evidence-gate")
    engine.tick(session_id)
    engine.tick(session_id)
    engine.tick(session_id)
    result = engine.tick(session_id)
    assert result["state"] == "blocked"
    assert result["completion_verification"]["verified"] is False
    assert "C2" in result["last_error"]
    assert task_engine.db.tasks[session_id]["status"] != "completed"



def test_completion_is_blocked_when_planner_cites_a_nonexistent_step():
    task_engine = FakeTaskEngine()
    orchestrator = FakeOrchestrator(task_engine.db)
    calls = iter([
        {"title": "Package", "goal": "Make progress", "steps": [{"tool": "write_file"}],
         "acceptance_criteria": [{"id": "C1", "description": "Artifact exists"}]},
        {"session_complete": True,
         "completion_evidence": [{"criterion_id": "C1", "plan_task_id": "plan-1",
                                  "step_indexes": [99], "evidence": "Artifact exists"}]},
    ])
    engine = ContinuousExecutionEngine(task_engine, orchestrator, lambda _snapshot: next(calls), autostart=False)
    session_id = engine.start_session("Require real step evidence", idempotency_key="session-step-evidence")
    engine.tick(session_id)
    engine.tick(session_id)
    engine.tick(session_id)
    result = engine.tick(session_id)
    assert result["state"] == "blocked"
    assert result["completion_verification"]["verified"] is False
    assert "C1" in result["last_error"]


def test_completion_is_blocked_when_step_result_has_no_success_proof():
    task_engine = FakeTaskEngine()
    orchestrator = FakeOrchestrator(task_engine.db)
    calls = iter([
        {"title": "Package", "goal": "Make progress", "steps": [{"tool": "write_file"}],
         "acceptance_criteria": [{"id": "C1", "description": "Artifact exists"}]},
        {"session_complete": True,
         "completion_evidence": [{"criterion_id": "C1", "plan_task_id": "plan-1",
                                  "step_indexes": [1], "evidence": "Artifact exists"}]},
    ])
    orchestrator.inspect_plan = lambda _task_id: {
        "status": "completed",
        "steps": [{"index": 1, "tool": "write_file", "status": "completed",
                   "result": {"message": "no success flag"}}],
    }
    engine = ContinuousExecutionEngine(task_engine, orchestrator, lambda _snapshot: next(calls), autostart=False)
    session_id = engine.start_session("Require explicit step success", idempotency_key="session-no-success-proof")
    engine.tick(session_id)
    engine.tick(session_id)
    engine.tick(session_id)
    result = engine.tick(session_id)
    assert result["state"] == "blocked"
    assert result["completion_verification"]["verified"] is False
    assert "C1" in result["last_error"]


def test_planner_none_is_not_treated_as_successful_completion():
    task_engine = FakeTaskEngine()
    orchestrator = FakeOrchestrator(task_engine.db)
    engine = ContinuousExecutionEngine(task_engine, orchestrator, lambda _snapshot: None, autostart=False)
    session_id = engine.start_session("A goal without proof", idempotency_key="session-no-proof")
    result = engine.tick(session_id)
    assert result["state"] == "blocked"
    assert task_engine.db.tasks[session_id]["status"] != "completed"

def test_session_persists_pending_plan_before_dispatch_for_restart_recovery():
    task_engine = FakeTaskEngine()
    orchestrator = FakeOrchestrator(task_engine.db)
    engine = ContinuousExecutionEngine(
        task_engine, orchestrator,
        lambda _snapshot: {"title": "Persisted", "goal": "Continue safely", "steps": [{"tool": "write_file"}], "acceptance_criteria": [{"id": "C1", "description": "The requested work package is completed"}]},
        autostart=False,
    )
    session_id = engine.start_session("Long-running goal", idempotency_key="session-restart")

    engine.tick(session_id)  # persist planner output
    pending = engine.inspect_session(session_id)
    assert pending["pending_plan"]["title"] == "Persisted"
    assert pending["active_plan_id"] is None

    engine.tick(session_id)  # materialize and enqueue deterministic child plan
    active = engine.inspect_session(session_id)
    assert active["active_plan_id"] == "plan-1"
    assert active["pending_plan"] is None
    assert orchestrator.created[0]["plan_id"]


def test_pause_and_resume_are_durable_session_controls():
    task_engine = FakeTaskEngine()
    orchestrator = FakeOrchestrator(task_engine.db)
    engine = ContinuousExecutionEngine(
        task_engine, orchestrator,
        lambda _snapshot: {"title": "One", "goal": "One unit", "steps": [{"tool": "write_file"}], "acceptance_criteria": [{"id": "C1", "description": "The requested work package is completed"}]},
        autostart=False,
    )
    session_id = engine.start_session("Goal", idempotency_key="session-pause")
    engine.pause_session(session_id)
    assert engine.inspect_session(session_id)["state"] == "paused"
    engine.resume_session(session_id)
    assert engine.inspect_session(session_id)["state"] == "queued"


def test_gracefully_paused_child_plan_is_requeued_after_restart():
    task_engine = FakeTaskEngine()
    orchestrator = FakeOrchestrator(task_engine.db)

    class PausingDispatcher(FakeDispatcher):
        def __init__(self, db):
            super().__init__(db)
            self.enqueue_count = 0

        def enqueue(self, task_id):
            self.enqueue_count += 1
            status = "paused" if self.enqueue_count == 1 else "completed"
            self.results[task_id] = {"task_id": task_id, "status": status}

    orchestrator.dispatcher = PausingDispatcher(task_engine.db)
    engine = ContinuousExecutionEngine(
        task_engine, orchestrator,
        lambda _snapshot: {
            "title": "Recover", "goal": "Resume safely", "steps": [{"tool": "write_file"}],
            "acceptance_criteria": [{"id": "C1", "description": "The resumed plan is completed"}],
        } if not orchestrator.created else {
            "session_complete": True,
            "completion_evidence": [{"criterion_id": "C1", "plan_task_id": "plan-1", "step_indexes": [1],
                                     "evidence": "The resumed plan completed"}],
        },
        autostart=False,
    )
    session_id = engine.start_session("Recover a paused session", idempotency_key="session-safe-resume")
    engine.tick(session_id)  # persist pending plan
    engine.tick(session_id)  # enqueue child; fake worker pauses
    assert engine.inspect_session(session_id)["active_plan_id"] == "plan-1"
    engine.tick(session_id)  # safe requeue after restart
    assert orchestrator.dispatcher.enqueue_count == 2
    engine.tick(session_id)  # record child completion
    engine.tick(session_id)  # planner reports goal complete
    assert engine.inspect_session(session_id)["state"] == "completed"


def test_pause_session_requests_cooperative_pause_of_active_child():
    task_engine = FakeTaskEngine()
    orchestrator = FakeOrchestrator(task_engine.db)

    class PauseAwareDispatcher(FakeDispatcher):
        def __init__(self, db):
            super().__init__(db)
            self.pause_calls = []

        def pause(self, task_id):
            self.pause_calls.append(task_id)
            self.results[task_id] = {"task_id": task_id, "status": "paused"}
            return self.results[task_id]

    orchestrator.dispatcher = PauseAwareDispatcher(task_engine.db)
    engine = ContinuousExecutionEngine(
        task_engine, orchestrator,
        lambda _snapshot: {"title": "One", "goal": "One unit", "steps": [{"tool": "write_file"}], "acceptance_criteria": [{"id": "C1", "description": "The requested work package is completed"}]},
        autostart=False,
    )
    session_id = engine.start_session("Goal", idempotency_key="session-pause-child")
    engine.tick(session_id)
    engine.tick(session_id)
    before = engine.inspect_session(session_id)
    assert before["active_plan_id"] == "plan-1"

    result = engine.pause_session(session_id)

    assert result["state"] == "pause_requested"
    assert result["pause_phase"] == "paused"
    assert orchestrator.dispatcher.pause_calls == ["plan-1"]
    engine.tick(session_id)
    assert engine.inspect_session(session_id)["state"] == "paused"



def test_new_supervisor_instance_recovers_persisted_pending_plan():
    task_engine = FakeTaskEngine()
    orchestrator = FakeOrchestrator(task_engine.db)
    planner = lambda _snapshot: {
        "title": "Restart-safe package",
        "goal": "Continue from durable plan",
        "steps": [{"tool": "write_file"}],
        "acceptance_criteria": [{"id": "C1", "description": "The requested work package is completed"}],
    }
    first = ContinuousExecutionEngine(
        task_engine, orchestrator, planner, autostart=False,
    )
    session_id = first.start_session(
        "Survive process restart", idempotency_key="session-new-supervisor",
    )
    first.tick(session_id)  # persist planner output; simulate process exit

    restarted = ContinuousExecutionEngine(
        task_engine, orchestrator, planner, autostart=False,
    )
    restarted.tick(session_id)
    recovered = restarted.inspect_session(session_id)

    assert recovered["active_plan_id"] == "plan-1"
    assert recovered["pending_plan"] is None
    assert orchestrator.created[0]["plan_id"]


def test_recovery_blocks_ambiguous_interrupted_child_without_replay():
    task_engine = FakeTaskEngine()
    orchestrator = FakeOrchestrator(task_engine.db)
    engine = ContinuousExecutionEngine(
        task_engine, orchestrator,
        lambda _snapshot: {
            "title": "External operation",
            "goal": "Perform one external operation",
            "steps": [{"tool": "send_message"}],
            "acceptance_criteria": [{"id": "C1", "description": "The requested work package is completed"}],
        },
        autostart=False,
    )
    session_id = engine.start_session(
        "Do not duplicate external effects", idempotency_key="session-ambiguous-recovery",
    )
    engine.tick(session_id)
    engine.tick(session_id)
    active_id = engine.inspect_session(session_id)["active_plan_id"]
    # Simulate a child that was still executing when the process stopped.
    orchestrator.dispatcher.results[active_id] = {
        "task_id": active_id, "status": "running",
    }
    task_engine.db.payloads[active_id]["recovery_required"] = True

    result = engine.tick(session_id)

    assert result["state"] == "blocked"
    assert result["active_plan_id"] == active_id
    assert orchestrator.dispatcher.results[active_id]["status"] == "running"
    assert "сверк" in result["last_error"]


def test_temporary_planner_outage_is_durably_retried_with_backoff():
    task_engine = FakeTaskEngine()
    orchestrator = FakeOrchestrator(task_engine.db)
    attempts = []

    def flaky_planner(_snapshot):
        attempts.append(len(attempts) + 1)
        if len(attempts) == 1:
            raise ConnectionError("Ollama is temporarily unavailable")
        return {
            "title": "Recovered package",
            "goal": "Continue after local model returns",
            "steps": [{"tool": "write_file"}],
            "acceptance_criteria": [{"id": "C1", "description": "The requested work package is completed"}],
        }

    engine = ContinuousExecutionEngine(
        task_engine, orchestrator, flaky_planner, autostart=False,
    )
    session_id = engine.start_session(
        "Continue through temporary Ollama outages",
        idempotency_key="session-planner-retry",
    )

    waiting = engine.tick(session_id)
    assert waiting["state"] == "waiting_resource"
    assert waiting["planner_retry_count"] == 1
    assert waiting["planner_retry_at"]
    assert "Ollama is temporarily unavailable" in waiting["last_error"]

    restarted = ContinuousExecutionEngine(
        task_engine, orchestrator, flaky_planner, autostart=False,
    )
    restarted.tick(session_id)
    assert len(attempts) == 1  # retry deadline survives supervisor recreation

    session = restarted._get_session(session_id)
    session["planner_retry_at"] = "2000-01-01T00:00:00+00:00"
    restarted._save_session(session_id, session)
    recovered = restarted.tick(session_id)

    assert len(attempts) == 2
    assert recovered["state"] == "running"
    assert recovered["planner_retry_count"] == 0
    assert recovered["planner_retry_at"] is None
    assert recovered["pending_plan"]["title"] == "Recovered package"


def test_planner_reports_capability_blocker_without_retrying_forever():
    from app.core.continuous_execution import ContinuousExecutionBlocked

    task_engine = FakeTaskEngine()
    orchestrator = FakeOrchestrator(task_engine.db)
    attempts = []

    def blocked_planner(_snapshot):
        attempts.append(1)
        raise ContinuousExecutionBlocked("Не найден безопасный инструмент для продолжения.")

    engine = ContinuousExecutionEngine(
        task_engine, orchestrator, blocked_planner, autostart=False,
    )
    session_id = engine.start_session(
        "Continue only when a required capability exists",
        idempotency_key="session-capability-blocked",
    )

    result = engine.tick(session_id)

    assert result["state"] == "blocked"
    assert result["planner_retry_at"] is None
    assert "Не найден безопасный инструмент" in result["last_error"]
    engine.tick(session_id)
    assert len(attempts) == 1

def test_session_blocks_an_identical_package_after_it_was_completed():
    task_engine = FakeTaskEngine()
    orchestrator = FakeOrchestrator(task_engine.db)
    repeated = {
        "title": "Same package",
        "goal": "Perform the same bounded work",
        "steps": [{"tool": "write_file", "arguments": {"path": "result.txt"}}],
        "acceptance_criteria": [{"id": "C1", "description": "The requested work package is completed"}],
    }
    engine = ContinuousExecutionEngine(
        task_engine, orchestrator, lambda _snapshot: repeated,
        autostart=False,
    )
    session_id = engine.start_session(
        "Do not repeat completed work",
        idempotency_key="session-repeat-guard",
    )

    engine.tick(session_id)  # persist the first package
    engine.tick(session_id)  # create and enqueue the child
    engine.tick(session_id)  # record successful completion
    result = engine.tick(session_id)  # planner returns the same package again

    assert result["state"] == "blocked"
    assert len(result["completed_plans"]) == 1
    assert len(orchestrator.created) == 1
    assert "повторил уже выполненный пакет" in result["last_error"]

def test_atomic_session_payload_write_rejects_replaced_lease(tmp_path):
    task_database_path = tmp_path / "tasks.sqlite3"
    with sqlite3.connect(task_database_path) as db:
        db.execute(
            "CREATE TABLE agent_tasks (id TEXT PRIMARY KEY, payload_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        db.execute(
            "INSERT INTO agent_tasks(id,payload_json,updated_at) VALUES(?,?,?)",
            ("session-1", json.dumps({"continuous_session_v1": {"state": "queued"}}), "before"),
        )

    task_engine = FakeTaskEngine()
    engine = ContinuousExecutionEngine(
        task_engine, FakeOrchestrator(task_engine.db), lambda _snapshot: None,
        autostart=False, lease_database_path=str(tmp_path / "coordination.sqlite3"),
    )
    stale_owner = "stale-owner"
    replacement_owner = "replacement-owner"
    assert engine._lease_store.acquire("session-1", stale_owner)
    engine._lease_store.release("session-1", stale_owner)
    assert engine._lease_store.acquire("session-1", replacement_owner)

    try:
        engine._lease_store.save_session_payload_if_owner(
            "session-1", stale_owner, str(task_database_path), "session-1",
            "continuous_session_v1", {"state": "completed"}, "after",
        )
        raise AssertionError("A replaced lease owner must not persist a task payload.")
    except ContinuousExecutionError as exc:
        assert "блокировка потеряна" in str(exc)

    with sqlite3.connect(task_database_path) as db:
        row = db.execute("SELECT payload_json,updated_at FROM agent_tasks WHERE id=?", ("session-1",)).fetchone()
    assert json.loads(row[0])["continuous_session_v1"]["state"] == "queued"
    assert row[1] == "before"
    engine._lease_store.release("session-1", replacement_owner)



def test_atomic_session_payload_write_with_production_wal_database(tmp_path):
    task_database_path = tmp_path / "oleg.sqlite3"
    database = Database(task_database_path)
    task_id = database.create_agent_task(
        "WAL lease fencing", "Verify production SQLite integration",
        idempotency_key="wal-lease-fencing", max_retries=0,
    )
    database.save_agent_task_payload(task_id, "continuous_session_v1", {"state": "queued"})

    # Database.connect() configures WAL; verify this test exercises that production mode.
    with database.connect() as db:
        journal_mode = db.execute("PRAGMA journal_mode").fetchone()[0]
    assert str(journal_mode).lower() == "wal"

    lease_store = _SessionLeaseStore(str(tmp_path / "coordination.sqlite3"), ttl_seconds=30)
    stale_owner = "stale-owner"
    replacement_owner = "replacement-owner"
    assert lease_store.acquire(task_id, stale_owner)
    lease_store.release(task_id, stale_owner)
    assert lease_store.acquire(task_id, replacement_owner)
    lease_store.save_session_payload_if_owner(
        task_id, replacement_owner, str(database.db_path), task_id,
        "continuous_session_v1", {"state": "running"}, "current",
    )

    try:
        lease_store.save_session_payload_if_owner(
            task_id, stale_owner, str(database.db_path), task_id,
            "continuous_session_v1", {"state": "completed"}, "after",
        )
        raise AssertionError("A replaced lease owner must not persist a WAL task payload.")
    except ContinuousExecutionError as exc:
        assert "блокировка потеряна" in str(exc)

    saved = database.get_agent_task_payload(task_id)["continuous_session_v1"]
    assert saved == {"state": "running"}
    lease_store.release(task_id, replacement_owner)
