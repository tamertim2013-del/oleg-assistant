import threading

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
    with pytest.raises(ValueError, match="неоднозначный шаг"):
        restarted_dispatcher.enqueue(ambiguous_task)
    assert len(tools.calls) == 1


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


def test_dispatcher_pauses_running_plan_at_safe_step_boundary(tmp_path):
    db, _tasks, tools, orchestrator = make_stack(tmp_path, blocking=True)
    task_id = make_plan(orchestrator, "Пауза активного плана", [
        {"tool": "calculate", "arguments": {"expression": "1+1"}},
        {"tool": "calculate", "arguments": {"expression": "2+2"}},
    ])
    dispatcher = orchestrator.dispatcher
    dispatcher.enqueue(task_id)

    assert tools.started.wait(3)
    requested = dispatcher.pause(task_id)
    assert requested["status"] == "pause_requested"
    tools.release.set()

    result = dispatcher.wait_for_task(task_id, timeout=5)
    assert result["status"] == "paused"
    assert result["completed_steps"] == 1
    assert len(tools.calls) == 1
    assert db.get_agent_task(task_id)["status"] == "waiting_resource"
    assert orchestrator.inspect_plan(task_id)["steps"][1]["status"] == "pending"

    resumed = dispatcher.run_and_wait(task_id, timeout=5)
    assert resumed["status"] == "completed"
    assert len(tools.calls) == 2


def test_dispatcher_pauses_queued_plan_without_running_it(tmp_path):
    db, _tasks, tools, orchestrator = make_stack(tmp_path)
    task_id = make_plan(orchestrator)
    db.save_agent_task_payload(task_id, "dispatcher_state", "queued")

    result = orchestrator.dispatcher.pause(task_id)

    assert result["status"] == "paused"
    assert db.get_agent_task_payload(task_id)["dispatcher_state"] == "paused"
    assert tools.calls == []


def test_dispatcher_admission_limit_can_follow_resource_budget(tmp_path):
    _db, _tasks, _tools, orchestrator = make_stack(tmp_path)
    dispatcher = orchestrator.dispatcher

    assert dispatcher.max_concurrent == 1
    assert dispatcher.max_worker_capacity == 4
    assert dispatcher.set_max_concurrent(3) == 3
    assert dispatcher.set_max_concurrent(99) == 4
    assert dispatcher.set_max_concurrent(0) == 1
    assert dispatcher.max_concurrent == 1
