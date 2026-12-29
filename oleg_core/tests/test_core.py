import pytest
from oleg_core import ActionRisk, Event, EventBus, PolicyEngine, PolicyRequest, Task, TaskStatus, TaskStore, ToolSpec

@pytest.mark.asyncio
async def test_event_bus_routes_typed_and_wildcard_events():
    bus = EventBus()
    typed = bus.subscribe("task.created")
    wildcard = bus.subscribe()
    event = Event("task.created", "test", {"id": 7})
    assert await bus.publish(event) == 2
    assert await typed.__anext__() == event
    assert await wildcard.__anext__() == event
    await typed.close()
    await wildcard.close()
    await bus.close()

@pytest.mark.asyncio
async def test_event_bus_close_stops_subscribers():
    bus = EventBus()
    sub = bus.subscribe()
    await bus.close()
    with pytest.raises(StopAsyncIteration):
        await sub.__anext__()
    with pytest.raises(RuntimeError):
        bus.subscribe()

def test_task_store_persists_and_transitions(tmp_path):
    store = TaskStore(tmp_path / "tasks.sqlite3")
    task = store.create(Task(title="Build stage one", payload={"lang": "ru"}))
    assert store.get(task.task_id).payload == {"lang": "ru"}
    running = store.transition(task.task_id, TaskStatus.RUNNING, increment_attempt=True)
    assert running.status is TaskStatus.RUNNING and running.attempt == 1
    done = store.transition(task.task_id, TaskStatus.COMPLETED)
    assert done.status is TaskStatus.COMPLETED
    with pytest.raises(ValueError):
        store.transition(task.task_id, TaskStatus.RUNNING)

def test_task_store_rejects_unknown_task_and_invalid_limit(tmp_path):
    store = TaskStore(tmp_path / "tasks.sqlite3")
    with pytest.raises(KeyError):
        store.transition("missing", TaskStatus.RUNNING)
    with pytest.raises(ValueError):
        store.list(limit=0)

def test_policy_requires_capability_and_approval_for_external_actions():
    engine = PolicyEngine()
    tool = ToolSpec("send_mail", "Send email", "mail.send", ActionRisk.EXTERNAL)
    denied = engine.evaluate(PolicyRequest(tool, frozenset({"mail.read"})))
    assert not denied.allowed and not denied.requires_approval
    approval = engine.evaluate(PolicyRequest(tool, frozenset({"mail.send"})))
    assert not approval.allowed and approval.requires_approval
    allowed = engine.evaluate(PolicyRequest(tool, frozenset({"mail.send"}), approval_granted=True))
    assert allowed.allowed and not allowed.requires_approval

def test_policy_requires_approval_for_writes_outside_workspace():
    tool = ToolSpec("write_file", "Write file", "fs.write", ActionRisk.WRITE)
    verdict = PolicyEngine().evaluate(PolicyRequest(tool, frozenset({"fs.write"}), workspace_only=False))
    assert not verdict.allowed and verdict.requires_approval
