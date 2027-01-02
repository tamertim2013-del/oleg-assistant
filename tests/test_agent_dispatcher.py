import threading
from datetime import datetime, timedelta, timezone

import pytest

from app.core.agent_dispatcher import AgentTaskDispatcher
from app.core.agent_orchestrator import AgentOrchestrator
from app.core.database import Database
from app.core.event_bus import EventBus
from app.core.task_engine import TaskEngine


class FakeToolRegistry:
    def __init__(self, blocking=False):
        self.calls = []
        self.started = threading.Event()
        self.release = threading.Event()
        self.blocking = blocking

    def definitions(self):
        return [{
            "type": "function",
            "function": {
                "name": "calculate",
                "parameters": {
                    "type": "object",
                    "properties": {"expression": {"type": "string"}},
                    "required": ["expression"],
                },
            },
        }]

    def execute(self, name, arguments, correlation_id="", call_index=0):
        self.calls.append((name, dict(arguments)))
        self.started.set()
        if self.blocking:
            assert self.release.wait(5), "test tool was not released"
        return {"success": True, "result": 42}


def make_stack(tmp_path, *, blocking=False):
    db = Database(tmp_path / "oleg.sqlite3")
    bus = EventBus()
    task_engine = TaskEngine(db, bus)
    tools = FakeToolRegistry(blocking=blocking)
    orchestrator = AgentOrchestrator(task_engine, tools, bus)
    return db, task_engine, tools, orchestrator


def make_plan(orchestrator, title="Проверка диспетчера", steps=None):
    return orchestrator.create_plan(
        title,
        "Проверить безопасную очередь",
        steps or [{"tool": "calculate", "arguments": {"expression": "6*7"}}],
    )


def test_dispatcher_runs_only_explicitly_queued_plans(tmp_path):
    db, _tasks, tools, orchestrator = make_stack(tmp_path)
    dispatcher = orchestrator.dispatcher
    manual_task = make_plan(orchestrator, "Только план")

    assert dispatcher.dispatch_once() == []
    assert db.get_agent_task(manual_task)["status"] == "created"
    assert db.get_agent_task_payload(manual_task).get("dispatcher_state") is None
    assert tools.calls == []

    result = dispatcher.run_and_wait(manual_task, timeout=5)

    assert result["status"] == "completed"
    assert db.get_agent_task(manual_task)["status"] == "completed"
    assert db.get_agent_task_payload(manual_task)["dispatcher_state"] == "completed"
    assert len(tools.calls) == 1


def test_dispatcher_resumes_durable_queued_task_but_not_running_task(tmp_path):
    db, _tasks, tools, orchestrator = make_stack(tmp_path)
    queued_task = make_plan(orchestrator, "Очередь после перезапуска")
    db.save_agent_task_payload(queued_task, "dispatcher_state", "queued")

    restarted_dispatcher = AgentTaskDispatcher(orchestrator)
    assert restarted_dispatcher.dispatch_once() == [queued_task]
    result = restarted_dispatcher.wait_for_task(queued_task, timeout=5)
    assert result["status"] == "completed"

    ambiguous_task = make_plan(orchestrator, "Не повторять неоднозначный шаг")
    db.update_agent_task(ambiguous_task, "running")
    db.save_task_checkpoint(ambiguous_task, "agent_plan_step_1", {
        "status": "running", "tool": "calculate", "attempt_id": "ambiguous",
    })
    db.update_agent_task(ambiguous_task, "waiting_resource")
    db.save_agent_task_payload(ambiguous_task, "dispatcher_state", "running")

    assert restarted_dispatcher.dispatch_once() == []
    assert db.get_agent_task(ambiguous_task)["status"] == "waiting_resource"
    assert db.get_agent_task_payload(ambiguous_task)["dispatcher_state"] == "interrupted"
    step = orchestrator._get_step_checkpoint(ambiguous_task, 1)
    assert step["status"] == "interrupted"
    assert "автоматический повтор запрещён" in step["message"]

    # Explicit user reconciliation is now reachable after recovery. Retrying
    # creates a fresh attempt and resumes only after that explicit decision.
    resolved = orchestrator.resolve_interrupted_step(ambiguous_task, 1, "retry")
    assert resolved["status"] == "resolved"
    assert orchestrator._get_step_checkpoint(ambiguous_task, 1)["status"] == "pending"
    resumed = restarted_dispatcher.run_and_wait(ambiguous_task, timeout=5)
    assert resumed["status"] == "completed"
    assert len(tools.calls) == 2


def test_dispatcher_recovery_can_mark_ambiguous_side_effect_completed(tmp_path):
    db, _tasks, tools, orchestrator = make_stack(tmp_path)
    task_id = make_plan(orchestrator, "Сверка уже выполненного действия")
    db.update_agent_task(task_id, "running")
    db.save_task_checkpoint(task_id, "agent_plan_step_1", {
        "status": "running", "tool": "calculate", "attempt_id": "uncertain",
    })
    db.update_agent_task(task_id, "waiting_resource")
    db.save_agent_task_payload(task_id, "dispatcher_state", "running")

    dispatcher = AgentTaskDispatcher(orchestrator)
    assert dispatcher.dispatch_once() == []
    assert orchestrator._get_step_checkpoint(task_id, 1)["status"] == "interrupted"

    resolved = orchestrator.resolve_interrupted_step(task_id, 1, "mark_completed")
    assert resolved["resolution"] == "mark_completed"
    result = dispatcher.run_and_wait(task_id, timeout=5)

    assert result["status"] == "completed"
    assert tools.calls == []


def test_dispatcher_cancels_at_safe_step_boundary(tmp_path):
    db, _tasks, tools, orchestrator = make_stack(tmp_path, blocking=True)
    task_id = make_plan(orchestrator, "Отмена между шагами", [
        {"tool": "calculate", "arguments": {"expression": "1+1"}},
        {"tool": "calculate", "arguments": {"expression": "2+2"}},
    ])
    dispatcher = orchestrator.dispatcher
    dispatcher.enqueue(task_id)

    assert tools.started.wait(3)
    assert dispatcher.cancel(task_id)["status"] == "cancellation_requested"
    tools.release.set()

    result = dispatcher.wait_for_task(task_id, timeout=5)

    assert result["status"] == "cancelled"
    assert db.get_agent_task(task_id)["status"] == "cancelled"
    assert len(tools.calls) == 1
    steps = orchestrator.inspect_plan(task_id)["steps"]
    assert steps[0]["status"] == "completed"
    assert steps[1]["status"] == "pending"


def test_dispatcher_cancels_after_inflight_final_step_completes(tmp_path):
    db, _tasks, tools, orchestrator = make_stack(tmp_path, blocking=True)
    task_id = make_plan(orchestrator, "Отмена во время последнего действия")
    dispatcher = orchestrator.dispatcher
    dispatcher.enqueue(task_id)

    assert tools.started.wait(3)
    assert dispatcher.cancel(task_id)["status"] == "cancellation_requested"
    tools.release.set()

    result = dispatcher.wait_for_task(task_id, timeout=5)

    assert result["status"] == "cancelled"
    assert result["completed_step"] == 1
    assert db.get_agent_task(task_id)["status"] == "cancelled"
    assert orchestrator.inspect_plan(task_id)["steps"][0]["status"] == "completed"
    assert len(tools.calls) == 1


def test_dispatcher_can_cancel_queued_task_before_start(tmp_path):
    db, tasks, _tools, orchestrator = make_stack(tmp_path)
    task_id = make_plan(orchestrator)
    db.save_agent_task_payload(task_id, "dispatcher_state", "queued")

    result = orchestrator.dispatcher.cancel(task_id)

    assert result["status"] == "cancelled"
    assert db.get_agent_task(task_id)["status"] == "cancelled"
    assert db.get_agent_task_payload(task_id)["dispatcher_state"] == "cancelled"


def test_dispatcher_can_resume_a_safe_paused_plan(tmp_path):
    db, _tasks, tools, orchestrator = make_stack(tmp_path)
    task_id = make_plan(orchestrator, "План с лимитом", [
        {"tool": "calculate", "arguments": {"expression": "1+1"}},
        {"tool": "calculate", "arguments": {"expression": "2+2"}},
    ])

    first = orchestrator.dispatcher.run_and_wait(task_id, max_steps=1, timeout=5)
    assert first["status"] == "paused"
    assert db.get_agent_task(task_id)["status"] == "waiting_resource"
    assert db.get_agent_task_payload(task_id)["dispatcher_state"] == "paused"

    second = orchestrator.dispatcher.run_and_wait(task_id, timeout=5)
    assert second["status"] == "completed"
    assert len(tools.calls) == 2


def test_dispatcher_shutdown_pauses_at_safe_boundary(tmp_path):
    db, _tasks, tools, orchestrator = make_stack(tmp_path, blocking=True)
    task_id = make_plan(orchestrator, "Пауза при закрытии", [
        {"tool": "calculate", "arguments": {"expression": "1+1"}},
        {"tool": "calculate", "arguments": {"expression": "2+2"}},
    ])
    dispatcher = orchestrator.dispatcher
    dispatcher.enqueue(task_id)

    assert tools.started.wait(3)
    assert dispatcher.stop(timeout=0.1) is False
    tools.release.set()

    result = dispatcher.wait_for_task(task_id, timeout=5)
    assert result["status"] == "paused"
    assert db.get_agent_task(task_id)["status"] == "waiting_resource"
    assert len(tools.calls) == 1
    assert dispatcher.stop(timeout=1) is True


def test_dispatcher_recovers_stale_running_marker_when_no_step_started(tmp_path):
    db, _tasks, tools, orchestrator = make_stack(tmp_path)
    task_id = make_plan(orchestrator, "Безопасное восстановление очереди")
    db.update_agent_task(task_id, "waiting_resource")
    db.save_agent_task_payload(task_id, "dispatcher_state", "running")

    result = orchestrator.dispatcher.run_and_wait(task_id, timeout=5)

    assert result["status"] == "completed"
    assert db.get_agent_task(task_id)["status"] == "completed"
    assert len(tools.calls) == 1


def test_dispatcher_can_cancel_a_manual_plan_before_it_is_queued(tmp_path):
    db, _tasks, _tools, orchestrator = make_stack(tmp_path)
    task_id = make_plan(orchestrator, "Отменить не запущенный план")

    result = orchestrator.dispatcher.cancel(task_id)

    assert result["status"] == "cancelled"
    assert db.get_agent_task(task_id)["status"] == "cancelled"
    assert db.get_agent_task_payload(task_id)["dispatcher_state"] == "cancelled"


def test_dispatcher_can_restart_after_stop_with_a_fresh_executor(tmp_path):
    db, _tasks, tools, orchestrator = make_stack(tmp_path)
    dispatcher = orchestrator.dispatcher
    dispatcher.start()
    dispatcher.stop(timeout=1)
    dispatcher.start()

    task_id = make_plan(orchestrator, "Повторный запуск диспетчера")
    result = dispatcher.run_and_wait(task_id, timeout=5)

    assert result["status"] == "completed"
    assert db.get_agent_task(task_id)["status"] == "completed"
    assert len(tools.calls) == 1
    dispatcher.stop(timeout=1)


def test_dispatcher_stop_is_idempotent_and_does_not_dispatch_queued_work(tmp_path):
    db, _tasks, tools, orchestrator = make_stack(tmp_path)
    dispatcher = orchestrator.dispatcher
    dispatcher.stop(timeout=1)
    dispatcher.stop(timeout=1)
    task_id = make_plan(orchestrator, "Ожидает запуска")
    result = dispatcher.enqueue(task_id)

    assert result["status"] == "queued"
    assert db.get_agent_task_payload(task_id)["dispatcher_state"] == "queued"
    assert tools.calls == []
    dispatcher.start()
    completed = dispatcher.run_and_wait(task_id, timeout=5)
    assert completed["status"] == "completed"
    dispatcher.stop(timeout=1)


def test_dispatcher_rejects_restart_until_old_poll_thread_exits(tmp_path):
    db, _tasks, tools, orchestrator = make_stack(tmp_path)
    dispatcher = AgentTaskDispatcher(orchestrator, poll_interval=0.1)
    entered = threading.Event()
    release = threading.Event()
    original_dispatch_once = dispatcher.dispatch_once

    def blocked_dispatch_once():
        entered.set()
        release.wait(3)
        return []

    dispatcher.dispatch_once = blocked_dispatch_once
    dispatcher.start()
    assert entered.wait(2)
    assert dispatcher.stop(timeout=0.01) is False

    with pytest.raises(RuntimeError, match="still stopping"):
        dispatcher.start()

    release.set()
    dispatcher._thread.join(2)
    dispatcher.dispatch_once = original_dispatch_once
    dispatcher.start()
    task_id = make_plan(orchestrator, "Перезапуск после завершения poller")
    result = dispatcher.run_and_wait(task_id, timeout=5)

    assert result["status"] == "completed"
    assert len(tools.calls) == 1
    assert dispatcher.stop(timeout=1) is True



def test_completion_wins_lock_before_late_cancel_request(tmp_path):
    from concurrent.futures import Future

    db, tasks, _tools, orchestrator = make_stack(tmp_path)
    task_id = make_plan(orchestrator, "Завершение перед поздней отменой")
    tasks.start_agent_task(task_id)

    dispatcher = orchestrator.dispatcher
    future = Future()
    assert future.set_running_or_notify_cancel()
    cancel_event = threading.Event()
    with dispatcher._lock:
        dispatcher._futures[task_id] = future
        dispatcher._cancel_events[task_id] = cancel_event

        cancel_started = threading.Event()
        cancel_result = {}

        def request_cancel():
            cancel_started.set()
            cancel_result.update(dispatcher.cancel(task_id))

        worker = threading.Thread(target=request_cancel)
        worker.start()
        assert cancel_started.wait(2)

        # The cancel thread is blocked on the same lock. Completion therefore
        # commits first and the later cancellation must be rejected.
        assert dispatcher.complete_if_not_cancelled(task_id, cancel_event) is True

    worker.join(2)
    assert not worker.is_alive()
    assert cancel_result["status"] == "not_cancellable"
    assert db.get_agent_task(task_id)["status"] == "completed"
    assert not cancel_event.is_set()
    future.set_result({"status": "completed", "task_id": task_id})
    with dispatcher._lock:
        dispatcher._futures.pop(task_id, None)
        dispatcher._cancel_events.pop(task_id, None)
    dispatcher.stop()



def test_dispatcher_boundary_error_preserves_completed_checkpoint_for_safe_resume(tmp_path, monkeypatch):
    db, _tasks, tools, orchestrator = make_stack(tmp_path)
    task_id = make_plan(orchestrator, "Ошибка после сохранения результата")
    original_emit = orchestrator._emit

    def fail_after_checkpoint(event_type, current_task_id, payload, priority="normal"):
        if event_type == "agent_plan.step_completed":
            raise RuntimeError("event transport unavailable after checkpoint")
        return original_emit(event_type, current_task_id, payload, priority)

    monkeypatch.setattr(orchestrator, "_emit", fail_after_checkpoint)
    result = orchestrator.dispatcher.run_and_wait(task_id, timeout=5)

    assert result["status"] == "interrupted"
    assert db.get_agent_task(task_id)["status"] == "waiting_resource"
    checkpoint = orchestrator._get_step_checkpoint(task_id, 1)
    assert checkpoint["status"] == "completed"
    assert len(tools.calls) == 1
    assert db.get_agent_task_payload(task_id)["dispatcher_state"] == "interrupted"



def test_dispatcher_reconciles_checkpoints_without_holding_dispatch_lock(tmp_path, monkeypatch):
    db, _tasks, _tools, orchestrator = make_stack(tmp_path)
    dispatcher = orchestrator.dispatcher
    task_id = make_plan(orchestrator, "Проверка порядка блокировок")
    db.update_agent_task(task_id, "running")
    db.save_task_checkpoint(task_id, "agent_plan_step_1", {
        "status": "running", "tool": "calculate", "attempt_id": "lock-order",
    })
    db.update_agent_task(task_id, "waiting_resource")
    db.save_agent_task_payload(task_id, "dispatcher_state", "queued")

    original = orchestrator.mark_ambiguous_steps_interrupted
    observed = []

    def assert_dispatch_lock_released(current_task_id):
        observed.append(not dispatcher._lock._is_owned())
        return original(current_task_id)

    monkeypatch.setattr(orchestrator, "mark_ambiguous_steps_interrupted", assert_dispatch_lock_released)
    assert dispatcher.dispatch_once() == []
    assert observed == [True]
    assert db.get_agent_task_payload(task_id)["dispatcher_state"] == "interrupted"



def test_dispatcher_recovery_checkpoint_write_failure_fails_closed(tmp_path, monkeypatch):
    db, _tasks, _tools, orchestrator = make_stack(tmp_path)
    task_id = make_plan(orchestrator, "Сбой записи контрольной точки")
    db.update_agent_task(task_id, "running")
    db.save_task_checkpoint(task_id, "agent_plan_step_1", {
        "status": "running", "tool": "calculate", "attempt_id": "db-write-failure",
    })
    db.update_agent_task(task_id, "waiting_resource")
    db.save_agent_task_payload(task_id, "dispatcher_state", "queued")

    def fail_checkpoint_write(*_args, **_kwargs):
        raise RuntimeError("sqlite checkpoint write failed")

    monkeypatch.setattr(db, "save_task_checkpoint", fail_checkpoint_write)
    dispatcher = AgentTaskDispatcher(orchestrator)

    assert dispatcher.dispatch_once() == []
    assert db.get_agent_task(task_id)["status"] == "waiting_resource"
    assert db.get_agent_task_payload(task_id)["dispatcher_state"] == "interrupted"
    assert _tools.calls == []


def test_dispatcher_recovery_event_failure_keeps_quarantine(tmp_path, monkeypatch):
    db, _tasks, tools, orchestrator = make_stack(tmp_path)
    task_id = make_plan(orchestrator, "Сбой события восстановления")
    db.update_agent_task(task_id, "running")
    db.save_task_checkpoint(task_id, "agent_plan_step_1", {
        "status": "running", "tool": "calculate", "attempt_id": "event-failure",
    })
    db.update_agent_task(task_id, "waiting_resource")
    db.save_agent_task_payload(task_id, "dispatcher_state", "queued")

    original_emit = orchestrator._emit

    def fail_recovery_event(event_type, current_task_id, payload, priority="normal"):
        if event_type == "agent_plan.step_interrupted":
            raise RuntimeError("event transport unavailable")
        return original_emit(event_type, current_task_id, payload, priority)

    monkeypatch.setattr(orchestrator, "_emit", fail_recovery_event)
    dispatcher = AgentTaskDispatcher(orchestrator)

    assert dispatcher.dispatch_once() == []
    assert db.get_agent_task_payload(task_id)["dispatcher_state"] == "interrupted"
    assert orchestrator._get_step_checkpoint(task_id, 1)["status"] == "interrupted"
    assert tools.calls == []


def test_dispatcher_result_metadata_failure_does_not_rewrite_completed_task(tmp_path, monkeypatch):
    db, _tasks, tools, orchestrator = make_stack(tmp_path)
    task_id = make_plan(orchestrator, "Сбой сохранения метаданных результата")
    dispatcher = orchestrator.dispatcher
    original_save = dispatcher._save_payload

    def fail_dispatcher_payload(current_task_id, payload):
        if payload.get("dispatcher_state") == "completed":
            raise RuntimeError("sqlite dispatcher payload write failed")
        return original_save(current_task_id, payload)

    monkeypatch.setattr(dispatcher, "_save_payload", fail_dispatcher_payload)
    result = dispatcher.run_and_wait(task_id, timeout=5)

    assert result["status"] == "completed"
    assert "dispatcher_persistence_error" in result
    assert db.get_agent_task(task_id)["status"] == "completed"
    assert len(tools.calls) == 1



def test_dispatcher_returns_interrupted_when_task_state_lookup_fails(tmp_path, monkeypatch):
    db, tasks, tools, orchestrator = make_stack(tmp_path)
    task_id = make_plan(orchestrator, "Сбой чтения статуса задачи")
    tasks.start_agent_task(task_id)

    def fail_execution(*_args, **_kwargs):
        raise RuntimeError("execution boundary failed")

    monkeypatch.setattr(orchestrator, "execute_plan", fail_execution)
    original_get_task = db.get_agent_task
    first_read = {"pending": True}

    def fail_first_task_read(current_task_id):
        if first_read["pending"]:
            first_read["pending"] = False
            raise RuntimeError("sqlite task read failed")
        return original_get_task(current_task_id)

    monkeypatch.setattr(db, "get_agent_task", fail_first_task_read)
    result = orchestrator.dispatcher._execute(
        task_id, None, threading.Event(), threading.Event(),
    )

    assert result["status"] == "interrupted"
    assert result["task_state_lookup_error"] == "sqlite task read failed"
    assert db.get_agent_task_payload(task_id)["dispatcher_state"] == "interrupted"
    assert db.get_agent_task(task_id)["status"] == "running"
    assert tools.calls == []



def test_cancel_without_future_is_serialized_against_concurrent_dispatch(tmp_path, monkeypatch):
    db, _tasks, tools, orchestrator = make_stack(tmp_path, blocking=True)
    task_id = make_plan(orchestrator, "Отмена одновременно с постановкой в очередь")
    db.save_agent_task_payload(task_id, "dispatcher_state", "queued")
    dispatcher = orchestrator.dispatcher

    original_get_task = db.get_agent_task
    read_entered = threading.Event()
    release_read = threading.Event()
    first_read = {"pending": True}

    def pause_cancel_state_read(current_task_id):
        if current_task_id == task_id and first_read["pending"]:
            first_read["pending"] = False
            read_entered.set()
            assert release_read.wait(3)
        return original_get_task(current_task_id)

    monkeypatch.setattr(db, "get_agent_task", pause_cancel_state_read)
    cancel_result = {}
    cancel_thread = threading.Thread(
        target=lambda: cancel_result.update(dispatcher.cancel(task_id)),
    )
    cancel_thread.start()
    assert read_entered.wait(2)

    dispatch_attempting = threading.Event()
    dispatch_result = {}

    def run_dispatch():
        dispatch_attempting.set()
        dispatch_result["started"] = dispatcher.dispatch_once()

    dispatch_thread = threading.Thread(target=run_dispatch)
    dispatch_thread.start()
    assert dispatch_attempting.wait(2)
    threading.Event().wait(0.05)
    release_read.set()

    cancel_thread.join(2)
    dispatch_thread.join(2)
    tools.release.set()

    assert not cancel_thread.is_alive()
    assert not dispatch_thread.is_alive()
    assert cancel_result["status"] == "cancelled"
    assert dispatch_result["started"] == []
    assert db.get_agent_task(task_id)["status"] == "cancelled"
    assert tools.calls == []
    dispatcher.stop(timeout=1)



def test_dispatcher_releases_scheduled_retry_only_after_backoff_deadline(tmp_path):
    class FailOnceTools(FakeToolRegistry):
        def execute(self, name, arguments, correlation_id="", call_index=0):
            self.calls.append((name, dict(arguments)))
            if len(self.calls) == 1:
                return {"success": False, "message": "temporary tool failure"}
            return {"success": True, "result": 42}

    db = Database(tmp_path / "retry.sqlite3")
    bus = EventBus()
    task_engine = TaskEngine(db, bus)
    tools = FailOnceTools()
    orchestrator = AgentOrchestrator(task_engine, tools, bus)
    task_id = make_plan(orchestrator, "Повтор после backoff")
    dispatcher = orchestrator.dispatcher

    first = dispatcher.run_and_wait(task_id, timeout=5)
    assert first["status"] == "failed"
    task = db.get_agent_task(task_id)
    assert task["status"] == "scheduled"
    payload = db.get_agent_task_payload(task_id)
    assert payload["dispatcher_state"] == "retry_wait"
    assert len(tools.calls) == 1

    # A manual enqueue and the polling loop must both respect the backoff.
    assert dispatcher.enqueue(task_id)["status"] == "retry_wait"
    assert dispatcher.dispatch_once() == []
    assert len(tools.calls) == 1

    due_at = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    db.update_agent_task(task_id, "scheduled", next_retry_at=due_at)
    started = dispatcher.dispatch_once()
    assert started == [task_id]

    result = dispatcher.wait_for_task(task_id, timeout=5)
    assert result["status"] == "completed"
    assert db.get_agent_task(task_id)["status"] == "completed"
    assert db.get_agent_task_payload(task_id)["dispatcher_state"] == "completed"
    assert len(tools.calls) == 2
    dispatcher.stop(timeout=1)



def test_dispatcher_preserves_scheduled_retry_when_retry_event_delivery_fails(tmp_path, monkeypatch):
    class AlwaysFailOnceTools(FakeToolRegistry):
        def execute(self, name, arguments, correlation_id="", call_index=0):
            self.calls.append((name, dict(arguments)))
            return {"success": False, "message": "temporary tool failure"}

    db = Database(tmp_path / "retry-event.sqlite3")
    bus = EventBus()
    task_engine = TaskEngine(db, bus)
    tools = AlwaysFailOnceTools()
    orchestrator = AgentOrchestrator(task_engine, tools, bus)
    task_id = make_plan(orchestrator, "Сбой доставки события повтора")
    original_publish = bus.publish

    def fail_retry_event(event):
        if event.event_type == "agent_task.retry_scheduled":
            raise RuntimeError("event transport unavailable")
        return original_publish(event)

    monkeypatch.setattr(bus, "publish", fail_retry_event)
    result = orchestrator.dispatcher.run_and_wait(task_id, timeout=5)

    assert result["status"] == "failed"
    task = db.get_agent_task(task_id)
    assert task["status"] == "scheduled"
    assert task["next_retry_at"]
    payload = db.get_agent_task_payload(task_id)
    assert payload["dispatcher_state"] == "retry_wait"
    checkpoint = orchestrator._get_step_checkpoint(task_id, 1)
    assert checkpoint["status"] == "failed"
    assert len(tools.calls) == 1
    orchestrator.dispatcher.stop(timeout=1)


def test_dispatcher_recovers_retry_wait_after_transient_state_lookup_failure(tmp_path):
    db, _tasks, tools, orchestrator = make_stack(tmp_path)
    task_id = make_plan(orchestrator, "Восстановление сохранённого повтора")
    due_at = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    db.update_agent_task(task_id, "scheduled", next_retry_at=due_at)
    db.save_task_checkpoint(task_id, "agent_plan_step_1", {
        "status": "failed", "tool": "calculate", "attempt_id": "failed-attempt",
    })
    db.save_agent_task_payload(task_id, "dispatcher_state", "interrupted")

    started = orchestrator.dispatcher.dispatch_once()
    assert started == [task_id]
    result = orchestrator.dispatcher.wait_for_task(task_id, timeout=5)

    assert result["status"] == "completed"
    assert db.get_agent_task(task_id)["status"] == "completed"
    assert db.get_agent_task_payload(task_id)["dispatcher_state"] == "completed"
    assert len(tools.calls) == 1
    orchestrator.dispatcher.stop(timeout=1)


def test_dispatcher_recovers_crash_after_running_marker_before_task_start(tmp_path):
    db, _tasks, tools, orchestrator = make_stack(tmp_path)
    task_id = make_plan(orchestrator, "Сбой до старта Task Engine")

    # Simulate process death after Dispatcher persisted its marker but before
    # TaskEngine.start_agent_task changed the durable task status to running.
    assert db.get_agent_task(task_id)["status"] == "created"
    db.save_agent_task_payload(task_id, "dispatcher_state", "running")

    restarted_dispatcher = AgentTaskDispatcher(orchestrator)
    started = restarted_dispatcher.dispatch_once()
    assert started == [task_id]

    result = restarted_dispatcher.wait_for_task(task_id, timeout=5)
    assert result["status"] == "completed"
    assert db.get_agent_task(task_id)["status"] == "completed"
    assert db.get_agent_task_payload(task_id)["dispatcher_state"] == "completed"
    assert len(tools.calls) == 1
    restarted_dispatcher.stop(timeout=1)
