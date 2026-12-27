"""Regression tests for safe dependency edits in the agent task DAG."""

import pytest
from PySide6.QtCore import QCoreApplication

from app.core.database import Database
from app.core.event_bus import EventBus
from app.core.task_engine import TaskEngine


@pytest.fixture(scope="module")
def qt_app():
    return QCoreApplication.instance() or QCoreApplication([])


@pytest.fixture
def engine(tmp_path, qt_app):
    db = Database(tmp_path / "oleg.sqlite3")
    return TaskEngine(db, EventBus())


def test_adding_dependency_to_scheduled_task_blocks_it_until_parent_completes(engine):
    parent = engine.create_agent_task("Подготовить данные", idempotency_key="parent")
    child = engine.create_agent_task("Опубликовать отчёт", idempotency_key="child")
    engine.db.update_agent_task(child, "scheduled")

    engine.add_task_dependency(child, parent)

    assert engine.db.get_agent_task(child)["status"] == "waiting_dependency"
    assert engine.db.get_task_dependencies(child) == [parent]
    with pytest.raises(ValueError, match="зависимые задачи"):
        engine.start_agent_task(child)

    engine.start_agent_task(parent)
    engine.complete_agent_task(parent)
    assert engine.db.get_agent_task(child)["status"] == "scheduled"


@pytest.mark.parametrize("terminal_or_active_status", ["running", "completed", "cancelled", "failed"])
def test_dependency_cannot_be_added_after_task_execution_started(engine, terminal_or_active_status):
    parent = engine.create_agent_task("Исходная задача", idempotency_key="parent")
    child = engine.create_agent_task("Зависимая задача", idempotency_key="child")
    if terminal_or_active_status == "running":
        engine.start_agent_task(child)
    else:
        engine.db.update_agent_task(child, terminal_or_active_status)

    with pytest.raises(ValueError, match="только до начала выполнения"):
        engine.add_task_dependency(child, parent)

    assert engine.db.get_task_dependencies(child) == []


def test_dependency_can_be_added_to_waiting_dependency_task(engine):
    first = engine.create_agent_task("Первый этап", idempotency_key="first")
    second = engine.create_agent_task("Второй этап", dependencies=[first], idempotency_key="second")
    third = engine.create_agent_task("Третий этап", idempotency_key="third")

    engine.add_task_dependency(second, third)

    assert engine.db.get_agent_task(second)["status"] == "waiting_dependency"
    assert set(engine.db.get_task_dependencies(second)) == {first, third}


def test_duplicate_dependencies_are_idempotent(engine):
    parent = engine.create_agent_task("Подготовить данные", idempotency_key="parent")
    child = engine.create_agent_task(
        "Сформировать отчёт",
        dependencies=[parent, parent],
        idempotency_key="child",
    )

    assert engine.db.get_task_dependencies(child) == [parent]
    engine.add_task_dependency(child, parent)
    assert engine.db.get_task_dependencies(child) == [parent]


def test_legacy_naive_retry_timestamp_uses_local_timezone(engine):
    from datetime import datetime, timedelta

    task_id = engine.create_agent_task("Повторить обработку", idempotency_key="legacy-retry")
    future_local = (datetime.now().astimezone() + timedelta(days=1)).replace(tzinfo=None)
    engine.db.update_agent_task(task_id, "scheduled", next_retry_at=future_local.isoformat())

    with pytest.raises(ValueError, match="Повтор этой задачи разрешён после"):
        engine.start_agent_task(task_id)

    past_local = (datetime.now().astimezone() - timedelta(seconds=1)).replace(tzinfo=None)
    engine.db.update_agent_task(task_id, "scheduled", next_retry_at=past_local.isoformat())
    engine.start_agent_task(task_id)
    assert engine.db.get_agent_task(task_id)["status"] == "running"


def test_cancelled_task_cannot_be_added_as_a_dependency(engine):
    cancelled = engine.create_agent_task("Отменённая задача", idempotency_key="cancelled-parent")
    child = engine.create_agent_task("Зависимая задача", idempotency_key="child-of-cancelled")
    engine.cancel_agent_task(cancelled)

    with pytest.raises(ValueError, match="отменённой задачи"):
        engine.add_task_dependency(child, cancelled)

    assert engine.db.get_task_dependencies(child) == []
    assert engine.db.get_agent_task(child)["status"] == "created"


def test_create_task_rejects_cancelled_prerequisite_without_orphan(engine):
    cancelled = engine.create_agent_task("Отменённая задача", idempotency_key="cancelled-before-create")
    engine.cancel_agent_task(cancelled)
    before = len(engine.db.list_agent_tasks())

    with pytest.raises(ValueError, match="отменённой задачи"):
        engine.create_agent_task(
            "Невозможная зависимая задача",
            dependencies=[cancelled],
            idempotency_key="must-not-be-created",
        )

    assert len(engine.db.list_agent_tasks()) == before
    assert engine.db.get_agent_task_by_idempotency_key("must-not-be-created") is None

 

def test_prerequisite_cannot_be_cancelled_while_active_dependents_are_waiting(engine):
    prerequisite = engine.create_agent_task("Подготовить исходные данные", idempotency_key="prerequisite")
    dependent = engine.create_agent_task(
        "Сформировать итоговый отчёт",
        dependencies=[prerequisite],
        idempotency_key="dependent",
    )

    with pytest.raises(ValueError, match="сначала завершите или отмените зависимые задачи"):
        engine.cancel_agent_task(prerequisite)

    assert engine.db.get_agent_task(prerequisite)["status"] == "created"
    assert engine.db.get_agent_task(dependent)["status"] == "waiting_dependency"

    engine.cancel_agent_task(dependent)
    engine.cancel_agent_task(prerequisite)
    assert engine.db.get_agent_task(prerequisite)["status"] == "cancelled"


def test_crash_recovery_requires_explicit_ack_and_preserves_dag_and_checkpoint(engine):
    prerequisite = engine.create_agent_task("Отправить отчёт", idempotency_key="crash-prerequisite")
    dependent = engine.create_agent_task(
        "Проверить отправленный отчёт",
        dependencies=[prerequisite],
        idempotency_key="crash-dependent",
    )
    engine.start_agent_task(prerequisite)
    engine.save_checkpoint(prerequisite, "before_external_send", {"message_id": "draft-42"})

    recovered = engine.db.recover_interrupted_agent_tasks()

    assert recovered == [prerequisite]
    task = engine.db.get_agent_task(prerequisite)
    assert task["status"] == "scheduled"
    assert engine.db.get_agent_task_payload(prerequisite)["recovery_required"] is True
    assert engine.db.get_task_dependencies(dependent) == [prerequisite]
    assert engine.db.get_task_checkpoints(prerequisite)[0]["data"] == {
        "message_id": "draft-42"
    }
    assert engine.db.get_agent_task(dependent)["status"] == "waiting_dependency"

    with pytest.raises(ValueError, match="явно подтвердите безопасное возобновление"):
        engine.start_agent_task(prerequisite)

    engine.acknowledge_recovered_agent_task(prerequisite)
    acknowledged_payload = engine.db.get_agent_task_payload(prerequisite)
    assert "recovery_required" not in acknowledged_payload
    assert acknowledged_payload["recovery_acknowledged_at"]
    assert acknowledged_payload["recovery_acknowledgement"] == "operator_confirmed_external_effects_review"
    engine.start_agent_task(prerequisite)
    assert engine.db.get_agent_task(prerequisite)["status"] == "running"


def test_recovery_acknowledgement_is_required_only_for_interrupted_tasks(engine):
    task_id = engine.create_agent_task("Обычная задача", idempotency_key="normal-task")

    with pytest.raises(ValueError, match="нет ожидающего подтверждения"):
        engine.acknowledge_recovered_agent_task(task_id)

    engine.start_agent_task(task_id)
    assert engine.db.get_agent_task(task_id)["status"] == "running"


@pytest.mark.parametrize(
    "preserved_status",
    ["created", "scheduled", "waiting_dependency", "waiting_resource",
     "waiting_approval", "failed", "completed", "cancelled"],
)
def test_crash_recovery_does_not_rewrite_non_running_task_states(engine, preserved_status):
    task_id = engine.create_agent_task(
        f"Сохранить статус {preserved_status}",
        idempotency_key=f"preserve-{preserved_status}",
    )
    engine.db.update_agent_task(task_id, preserved_status)
    before = engine.db.get_agent_task(task_id)

    recovered = engine.db.recover_interrupted_agent_tasks()

    after = engine.db.get_agent_task(task_id)
    assert recovered == []
    assert after["status"] == preserved_status
    assert after["payload_json"] == before["payload_json"]
    assert after["error_message"] == before["error_message"]


def test_crash_recovery_is_idempotent_and_keeps_retry_schedule_and_dag(engine):
    prerequisite = engine.create_agent_task(
        "Выполнить внешний шаг", idempotency_key="recovery-idempotent-parent",
    )
    dependent = engine.create_agent_task(
        "Продолжить после внешнего шага",
        dependencies=[prerequisite],
        idempotency_key="recovery-idempotent-child",
    )
    engine.start_agent_task(prerequisite)
    retry_at = "2099-01-01T00:00:00+00:00"
    engine.db.update_agent_task(prerequisite, "running", next_retry_at=retry_at)

    first_recovery = engine.db.recover_interrupted_agent_tasks()
    recovered_task = engine.db.get_agent_task(prerequisite)
    second_recovery = engine.db.recover_interrupted_agent_tasks()

    assert first_recovery == [prerequisite]
    assert second_recovery == []
    assert recovered_task["status"] == "scheduled"
    assert recovered_task["next_retry_at"] == retry_at
    assert engine.db.get_agent_task_payload(prerequisite)["recovery_required"] is True
    assert engine.db.get_task_dependencies(dependent) == [prerequisite]
    assert engine.db.get_agent_task(dependent)["status"] == "waiting_dependency"



def test_scheduler_is_inactive_until_explicit_start_and_can_stop_idempotently(engine):
    assert not engine._timer.isActive()

    engine.start()
    assert engine._timer.isActive()

    engine.start()
    assert engine._timer.isActive()

    engine.stop()
    assert not engine._timer.isActive()

    engine.stop()
    assert not engine._timer.isActive()


def test_recovery_events_are_delivered_after_subscribers_connect(engine):
    task_id = engine.create_agent_task("Восстановить задачу", idempotency_key="deferred-recovery-event")
    engine.db.update_agent_task(task_id, "running")

    received = []
    engine.event_bus.subscribe("agent_task.recovered", received.append)

    # Recreate the engine to simulate startup recovery before the host attaches handlers.
    engine.stop()
    recovered_engine = TaskEngine(engine.db, engine.event_bus)
    assert received == []
    assert engine.db.get_agent_task(task_id)["status"] == "scheduled"

    recovered_engine.start()
    recovered_engine.stop()

    assert len(received) == 1
    assert received[0].payload["task_id"] == task_id



def test_recovery_start_can_retry_after_subscriber_failure(engine):
    task_id = engine.create_agent_task("Восстановить после сбоя обработчика", idempotency_key="recovery-handler-retry")
    engine.db.update_agent_task(task_id, "running")
    recovered_engine = TaskEngine(engine.db, engine.event_bus)
    attempts = {"count": 0}

    def flaky_handler(event):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise RuntimeError("temporary recovery notification failure")

    recovered_engine.event_bus.subscribe("agent_task.recovered", flaky_handler)

    with pytest.raises(RuntimeError, match="temporary recovery notification failure"):
        recovered_engine.start()

    assert not recovered_engine._timer.isActive()
    recovered_engine.start()
    recovered_engine.stop()

    assert attempts["count"] == 2
    assert recovered_engine.db.get_agent_task(task_id)["status"] == "scheduled"

def test_recovery_batch_retry_does_not_redeliver_prior_successful_events(engine):
    db = engine.db
    bus = engine.event_bus
    task_ids = [
        db.create_agent_task("Восстановить первую задачу", idempotency_key="recovery-batch-first"),
        db.create_agent_task("Восстановить вторую задачу", idempotency_key="recovery-batch-second"),
    ]
    for task_id in task_ids:
        db.update_agent_task(task_id, "running")

    recovered_engine = TaskEngine(db, bus)
    recovery_order = list(recovered_engine._recovered_task_ids)
    assert len(recovery_order) == 2
    attempts = {task_id: 0 for task_id in recovery_order}
    delivered = []

    def flaky_handler(event):
        task_id = event.payload["task_id"]
        attempts[task_id] += 1
        if task_id == recovery_order[1] and attempts[task_id] == 1:
            raise RuntimeError("temporary second recovery notification failure")
        delivered.append(task_id)

    bus.subscribe("agent_task.recovered", flaky_handler)
    with pytest.raises(RuntimeError, match="temporary second recovery notification failure"):
        recovered_engine.start()

    assert delivered == [recovery_order[0]]
    assert attempts[recovery_order[0]] == 1
    assert not recovered_engine._timer.isActive()

    recovered_engine.start()
    recovered_engine.stop()

    assert delivered == recovery_order
    assert attempts[recovery_order[0]] == 1
    assert attempts[recovery_order[1]] == 2

def test_recovery_event_id_is_unique_for_each_crash_cycle(engine):
    task_id = engine.create_agent_task("Повторное восстановление", idempotency_key="recovery-event-cycle")

    engine.start_agent_task(task_id)
    assert engine.db.recover_interrupted_agent_tasks() == [task_id]
    first_event_id = engine.db.get_agent_task_payload(task_id)["recovery_event_id"]
    assert first_event_id

    engine.acknowledge_recovered_agent_task(task_id)
    engine.start_agent_task(task_id)
    assert engine.db.recover_interrupted_agent_tasks() == [task_id]
    second_event_id = engine.db.get_agent_task_payload(task_id)["recovery_event_id"]

    assert second_event_id
    assert second_event_id != first_event_id

def test_pending_recovery_notification_survives_restart_before_first_delivery(engine):
    task_id = engine.create_agent_task("Восстановить уведомление после сбоя", idempotency_key="pending-recovery-event")
    engine.db.update_agent_task(task_id, "running")

    first_engine = TaskEngine(engine.db, EventBus())
    first_event_id = engine.db.get_agent_task_payload(task_id)["recovery_event_id"]
    assert first_engine._recovered_task_ids == [task_id]

    received = []
    second_bus = EventBus()
    second_bus.subscribe("agent_task.recovered", received.append)
    second_engine = TaskEngine(engine.db, second_bus)
    assert second_engine._recovered_task_ids == [task_id]
    assert engine.db.get_agent_task_payload(task_id)["recovery_event_id"] == first_event_id

    second_engine.start()
    second_engine.stop()

    assert len(received) == 1
    assert received[0].event_id == first_event_id
    assert engine.db.list_pending_agent_task_recoveries() == []
