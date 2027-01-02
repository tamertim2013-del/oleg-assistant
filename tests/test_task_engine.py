"""Unit tests for task logic. A tiny QtCore stub is used only when PySide6 is absent."""

import json
import sys
import types

import pytest

try:
    from PySide6.QtCore import QCoreApplication
except ModuleNotFoundError:  # allow core logic tests in minimal CI containers
    class _BoundSignal:
        def connect(self, _callback):
            return None

        def emit(self, *_args):
            return None

    class _SignalDescriptor:
        def __set_name__(self, _owner, name):
            self.name = f"__signal_{name}"

        def __get__(self, instance, _owner):
            if instance is None:
                return self
            signal = getattr(instance, self.name, None)
            if signal is None:
                signal = _BoundSignal()
                setattr(instance, self.name, signal)
            return signal

    class _QObject:
        def __init__(self, *_args, **_kwargs):
            pass

    class _Timer:
        def __init__(self, *_args, **_kwargs):
            self.timeout = _BoundSignal()

        def setInterval(self, _interval):
            pass

        def start(self):
            pass

    qtcore = types.ModuleType("PySide6.QtCore")
    qtcore.QObject = _QObject
    qtcore.QTimer = _Timer
    qtcore.Signal = lambda *_args, **_kwargs: _SignalDescriptor()
    pyside = types.ModuleType("PySide6")
    pyside.QtCore = qtcore
    sys.modules.setdefault("PySide6", pyside)
    sys.modules.setdefault("PySide6.QtCore", qtcore)

    class QCoreApplication:
        @staticmethod
        def instance():
            return None

        def __init__(self, _args):
            pass

from app.core.database import Database
from app.core.event_bus import EventBus
from app.core.task_engine import TaskEngine


@pytest.fixture(scope="module")
def qt_app():
    return QCoreApplication.instance() or QCoreApplication([])


def test_dag_dependency_and_checkpoint(tmp_path, qt_app):
    db = Database(tmp_path / "oleg.sqlite3")
    engine = TaskEngine(db, EventBus())

    parent = engine.create_agent_task("Подготовить текст", idempotency_key="parent")
    child = engine.create_agent_task("Опубликовать пост", dependencies=[parent], idempotency_key="child")

    assert db.get_agent_task(child)["status"] == "waiting_dependency"
    with pytest.raises(ValueError, match="зависимые задачи"):
        engine.start_agent_task(child)

    engine.start_agent_task(parent)
    engine.save_checkpoint(parent, "draft", {"text": "Черновик"})
    assert db.get_task_checkpoints(parent)[0]["data"] == {"text": "Черновик"}
    engine.complete_agent_task(parent)

    assert db.get_agent_task(child)["status"] == "scheduled"
    engine.start_agent_task(child)
    engine.complete_agent_task(child)
    assert db.get_agent_task(child)["status"] == "completed"


def test_idempotency_and_cycle_protection(tmp_path, qt_app):
    db = Database(tmp_path / "oleg.sqlite3")
    engine = TaskEngine(db, EventBus())

    first = engine.create_agent_task("Сделать резервную копию", idempotency_key="backup-once")
    second = engine.create_agent_task("Сделать резервную копию", idempotency_key="backup-once")
    assert first == second
    assert len(db.list_agent_tasks()) == 1

    dependent = engine.create_agent_task("Проверить резервную копию", dependencies=[first], idempotency_key="verify-backup")
    with pytest.raises(ValueError, match="цикл"):
        engine.add_task_dependency(first, dependent)


def test_failed_task_uses_retry_backoff(tmp_path, qt_app):
    from datetime import datetime, timedelta, timezone

    db = Database(tmp_path / "oleg.sqlite3")
    engine = TaskEngine(db, EventBus())
    task_id = engine.create_agent_task("Обработать файл", idempotency_key="retry-task", max_retries=2)
    engine.start_agent_task(task_id)
    engine.fail_agent_task(task_id, "Временная ошибка")

    task = db.get_agent_task(task_id)
    assert task["status"] == "scheduled"
    assert task["retry_count"] == 1
    assert task["next_retry_at"] is not None
    with pytest.raises(ValueError, match="Повтор этой задачи разрешён после"):
        engine.start_agent_task(task_id)

    past = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    db.update_agent_task(task_id, "scheduled", next_retry_at=past)
    engine.start_agent_task(task_id)
    assert db.get_agent_task(task_id)["status"] == "running"

def test_reminder_storage_normalizes_timezone_offsets_to_utc(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")

    db.create_task("Напомнить о встрече", "2026-12-27T21:00:00+05:00")

    reminder = db.list_tasks()[0]
    assert reminder["due_at"] == "2026-12-27T16:00:00+00:00"


def test_due_reminders_compare_instants_not_iso_string_offsets(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    with db.connection() as conn:
        conn.execute(
            "INSERT INTO tasks (id,title,due_at,status,created_at) "
            "VALUES ('legacy-offset','Legacy reminder','2026-12-27T21:00:00+05:00','scheduled',?)",
            (db.now(),),
        )

    due = db.get_due_tasks("2026-12-27T16:00:00+00:00")

    assert [task["id"] for task in due] == ["legacy-offset"]


def test_reminder_update_normalizes_timezone_and_rejects_invalid_dates(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    reminder_id = db.create_task("Напоминание", "2026-12-27T09:00:00+03:00")

    db.update_task(reminder_id, "Обновлённое напоминание", "2026-12-27T21:00:00+05:00")
    assert db.list_tasks()[0]["due_at"] == "2026-12-27T16:00:00+00:00"

    with pytest.raises(ValueError, match="ISO 8601"):
        db.update_task(reminder_id, "Некорректная дата", "завтра вечером")


def test_malformed_legacy_reminder_remains_visible_but_is_not_fired(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    with db.connection() as conn:
        conn.execute(
            "INSERT INTO tasks (id,title,due_at,status,created_at) "
            "VALUES ('legacy-invalid','Legacy reminder','завтра вечером','scheduled',?)",
            (db.now(),),
        )

    reminders = db.list_tasks()
    due = db.get_due_tasks("2026-12-27T23:59:00+00:00")

    assert len(reminders) == 1
    assert reminders[0]["due_at"] == "завтра вечером"
    assert due == []


def test_due_reminder_outbox_recovers_after_restart(tmp_path, qt_app):
    from datetime import datetime, timedelta, timezone

    db = Database(tmp_path / "oleg.sqlite3")
    reminder_id = db.create_task(
        "Позвонить клиенту",
        (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
    )

    # Simulate the process stopping after the atomic claim but before event dispatch.
    claimed = db.claim_due_reminders(datetime.now(timezone.utc).isoformat())
    assert len(claimed) == 1
    assert claimed[0]["task_id"] == reminder_id
    assert db.list_tasks()[0]["status"] == "completed"

    received = []
    bus = EventBus()
    bus.subscribe("task.reminder_due", received.append)
    engine = TaskEngine(db, bus)
    engine.check_due_tasks()

    assert len(received) == 1
    assert received[0].event_id == claimed[0]["id"]
    assert received[0].payload["title"] == "Позвонить клиенту"
    assert db.list_pending_reminder_deliveries() == []


def test_reminder_outbox_retries_when_event_subscriber_fails(tmp_path, qt_app):
    from datetime import datetime, timedelta, timezone

    db = Database(tmp_path / "oleg.sqlite3")
    db.create_task(
        "Проверить оплату",
        (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
    )
    attempts = {"count": 0}
    bus = EventBus()

    def flaky_handler(event):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise RuntimeError("temporary UI delivery failure")

    bus.subscribe("task.reminder_due", flaky_handler)
    engine = TaskEngine(db, bus)

    with pytest.raises(RuntimeError, match="temporary UI delivery failure"):
        engine.check_due_tasks()
    assert len(db.list_pending_reminder_deliveries()) == 1

    engine.check_due_tasks()

    assert attempts["count"] == 2
    assert db.list_pending_reminder_deliveries() == []


def test_reminder_scheduler_starts_only_after_delivery_subscribers_are_ready(tmp_path, qt_app):
    from datetime import datetime, timedelta, timezone

    db = Database(tmp_path / "oleg.sqlite3")
    reminder_id = db.create_task(
        "Напомнить после запуска",
        (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
    )
    bus = EventBus()
    received = []
    engine = TaskEngine(db, bus)

    # Constructing the engine must not consume a due reminder before the host
    # has connected its UI/event subscribers.
    assert db.list_tasks()[0]["id"] == reminder_id
    assert db.list_tasks()[0]["status"] == "scheduled"

    bus.subscribe("task.reminder_due", received.append)
    engine.start()

    assert len(received) == 1
    assert received[0].payload["task_id"] == reminder_id
    assert db.list_pending_reminder_deliveries() == []



def test_recovery_events_are_delivered_after_subscribers_connect(tmp_path, qt_app):
    db = Database(tmp_path / "oleg.sqlite3")
    task_id = db.create_agent_task("Восстановить задачу", idempotency_key="deferred-recovery-event")
    db.update_agent_task(task_id, "running")

    bus = EventBus()
    engine = TaskEngine(db, bus)
    received = []
    bus.subscribe("agent_task.recovered", received.append)

    assert received == []
    assert db.get_agent_task(task_id)["status"] == "scheduled"

    engine.start()
    engine.stop()

    assert len(received) == 1
    assert received[0].payload["task_id"] == task_id



def test_recovery_start_can_retry_after_subscriber_failure(tmp_path, qt_app):
    db = Database(tmp_path / "oleg.sqlite3")
    task_id = db.create_agent_task("Восстановить после сбоя обработчика", idempotency_key="recovery-handler-retry")
    db.update_agent_task(task_id, "running")

    bus = EventBus()
    engine = TaskEngine(db, bus)
    attempts = {"count": 0}

    def flaky_handler(event):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise RuntimeError("temporary recovery notification failure")

    bus.subscribe("agent_task.recovered", flaky_handler)

    with pytest.raises(RuntimeError, match="temporary recovery notification failure"):
        engine.start()

    assert not engine._timer.isActive()
    engine.start()
    engine.stop()

    assert attempts["count"] == 2
    assert db.get_agent_task(task_id)["status"] == "scheduled"

def test_recovery_batch_retry_does_not_redeliver_prior_successful_events(tmp_path, qt_app):
    db = Database(tmp_path / "oleg.sqlite3")
    bus = EventBus()
    engine = TaskEngine(db, bus)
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

def test_crash_recovery_requires_explicit_ack_and_preserves_checkpoint(tmp_path, qt_app):
    db = Database(tmp_path / "oleg.sqlite3")
    engine = TaskEngine(db, EventBus())
    task_id = engine.create_agent_task("Отправить отчёт", idempotency_key="crash-recovery-ack")
    engine.start_agent_task(task_id)
    engine.save_checkpoint(task_id, "before_external_send", {"message_id": "draft-42"})

    recovered = db.recover_interrupted_agent_tasks()

    assert recovered == [task_id]
    assert db.get_agent_task(task_id)["status"] == "scheduled"
    assert db.get_agent_task_payload(task_id)["recovery_required"] is True
    assert db.get_task_checkpoints(task_id)[0]["data"] == {"message_id": "draft-42"}

    with pytest.raises(ValueError, match="явно подтвердите безопасное возобновление"):
        engine.start_agent_task(task_id)

    engine.acknowledge_recovered_agent_task(task_id)
    acknowledged_payload = db.get_agent_task_payload(task_id)
    assert "recovery_required" not in acknowledged_payload
    assert acknowledged_payload["recovery_acknowledged_at"]
    assert acknowledged_payload["recovery_acknowledgement"] == "operator_confirmed_external_effects_review"

    engine.start_agent_task(task_id)
    assert db.get_agent_task(task_id)["status"] == "running"


def test_recovery_acknowledgement_is_required_only_for_interrupted_tasks(tmp_path, qt_app):
    db = Database(tmp_path / "oleg.sqlite3")
    engine = TaskEngine(db, EventBus())
    task_id = engine.create_agent_task("Обычная задача", idempotency_key="normal-task-recovery-ack")

    with pytest.raises(ValueError, match="нет ожидающего подтверждения"):
        engine.acknowledge_recovered_agent_task(task_id)

    engine.start_agent_task(task_id)
    assert db.get_agent_task(task_id)["status"] == "running"

def test_recovery_event_id_is_stable_per_cycle_but_unique_after_a_later_crash(tmp_path, qt_app):
    db = Database(tmp_path / "oleg.sqlite3")
    engine = TaskEngine(db, EventBus())
    task_id = engine.create_agent_task("Повторное восстановление", idempotency_key="recovery-event-cycle")

    engine.start_agent_task(task_id)
    assert db.recover_interrupted_agent_tasks() == [task_id]
    first_event_id = db.get_agent_task_payload(task_id)["recovery_event_id"]
    assert first_event_id

    engine.acknowledge_recovered_agent_task(task_id)
    engine.start_agent_task(task_id)
    assert db.recover_interrupted_agent_tasks() == [task_id]
    second_event_id = db.get_agent_task_payload(task_id)["recovery_event_id"]

    assert second_event_id
    assert second_event_id != first_event_id

def test_pending_recovery_notification_survives_restart_before_first_delivery(tmp_path, qt_app):
    db = Database(tmp_path / "oleg.sqlite3")
    task_id = db.create_agent_task("Восстановить уведомление после сбоя", idempotency_key="pending-recovery-event")
    db.update_agent_task(task_id, "running")

    first_engine = TaskEngine(db, EventBus())
    first_event_id = db.get_agent_task_payload(task_id)["recovery_event_id"]
    assert first_engine._recovered_task_ids == [task_id]

    received = []
    second_bus = EventBus()
    second_bus.subscribe("agent_task.recovered", received.append)
    second_engine = TaskEngine(db, second_bus)
    assert second_engine._recovered_task_ids == [task_id]
    assert db.get_agent_task_payload(task_id)["recovery_event_id"] == first_event_id

    second_engine.start()
    second_engine.stop()

    assert len(received) == 1
    assert received[0].event_id == first_event_id
    assert db.list_pending_agent_task_recoveries() == []

def test_legacy_recovery_notice_gets_persisted_event_id_and_acknowledges(tmp_path, qt_app):
    db = Database(tmp_path / "oleg.sqlite3")
    task_id = db.create_agent_task("Legacy recovery notice", idempotency_key="legacy-recovery-event-id")
    db.update_agent_task(task_id, "running")
    assert db.recover_interrupted_agent_tasks() == [task_id]

    payload = db.get_agent_task_payload(task_id)
    payload.pop("recovery_event_id", None)
    payload.pop("recovery_event_pending", None)
    with db.connection() as conn:
        conn.execute(
            "UPDATE agent_tasks SET payload_json=? WHERE id=?",
            (json.dumps(payload, ensure_ascii=False), task_id),
        )

    assert db.list_pending_agent_task_recoveries() == [task_id]
    repaired = db.get_agent_task_payload(task_id)
    event_id = repaired["recovery_event_id"]
    assert event_id.startswith("agent-task-recovered:")
    assert repaired["recovery_event_pending"] is True
    assert db.mark_agent_task_recovery_event_delivered(task_id, event_id) is True
    assert db.list_pending_agent_task_recoveries() == []

def test_reminder_outbox_ack_retry_does_not_duplicate_ui_signal(tmp_path, qt_app, monkeypatch):
    from datetime import datetime, timedelta, timezone

    db = Database(tmp_path / "oleg.sqlite3")
    reminder_id = db.create_task(
        "Повторная доставка без дубля UI",
        (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
    )
    bus = EventBus()
    engine = TaskEngine(db, bus)
    bus_events = []
    ui_signals = []
    bus.subscribe("task.reminder_due", bus_events.append)
    engine.reminder_due.connect(lambda task_id, title: ui_signals.append((task_id, title)))

    original_mark = db.mark_reminder_delivery_delivered
    attempts = {"count": 0}

    def flaky_mark(event_id):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise RuntimeError("temporary outbox acknowledgement failure")
        return original_mark(event_id)

    monkeypatch.setattr(db, "mark_reminder_delivery_delivered", flaky_mark)
    with pytest.raises(RuntimeError, match="temporary outbox acknowledgement failure"):
        engine.check_due_tasks()

    assert len(bus_events) == 1
    assert ui_signals == [(reminder_id, "Повторная доставка без дубля UI")]
    assert len(db.list_pending_reminder_deliveries()) == 1

    engine.check_due_tasks()

    assert len(bus_events) == 1
    assert ui_signals == [(reminder_id, "Повторная доставка без дубля UI")]
    assert db.list_pending_reminder_deliveries() == []


def test_concurrent_reminder_claims_are_serialized_before_select(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from datetime import datetime, timedelta, timezone
    from threading import Barrier

    db = Database(tmp_path / "oleg.sqlite3")
    reminder_id = db.create_task(
        "Одновременное получение напоминания",
        (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
    )
    barrier = Barrier(2)

    def claim():
        barrier.wait(timeout=5)
        return db.claim_due_reminders(datetime.now(timezone.utc).isoformat())

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _index: claim(), range(2)))

    claimed = [item for batch in results for item in batch]
    assert len(claimed) == 1
    assert claimed[0]["task_id"] == reminder_id
    pending = db.list_pending_reminder_deliveries()
    assert len(pending) == 1
    assert pending[0]["task_id"] == reminder_id

def test_concurrent_idempotent_task_creation_keeps_one_dependency_set(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    db = Database(tmp_path / "oleg.sqlite3")
    first_parent = db.create_agent_task("Первый prerequisite", idempotency_key="atomic-parent-a")
    second_parent = db.create_agent_task("Второй prerequisite", idempotency_key="atomic-parent-b")
    barrier = Barrier(2)

    def create(parent_id):
        barrier.wait(timeout=5)
        return db.create_agent_task(
            "Одна идемпотентная задача",
            idempotency_key="atomic-child",
            dependencies=[parent_id],
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        task_ids = list(pool.map(create, [first_parent, second_parent]))

    assert task_ids[0] == task_ids[1]
    assert db.get_task_dependencies(task_ids[0]) in ([first_parent], [second_parent])


def test_task_creation_rolls_back_when_initial_dependency_is_invalid(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")

    with pytest.raises(ValueError, match="Зависимая задача не найдена"):
        db.create_agent_task(
            "Не должна остаться частичная задача",
            idempotency_key="atomic-create-invalid-dependency",
            dependencies=["missing-dependency"],
        )

    assert db.get_agent_task_by_idempotency_key("atomic-create-invalid-dependency") is None


def test_start_agent_task_rechecks_cancelled_dependency_atomically(tmp_path, qt_app):
    db = Database(tmp_path / "oleg.sqlite3")
    engine = TaskEngine(db, EventBus())

    prerequisite = engine.create_agent_task("Подготовить данные", idempotency_key="prerequisite")
    dependent = engine.create_agent_task(
        "Опубликовать результат",
        dependencies=[prerequisite],
        idempotency_key="dependent",
    )
    assert db.get_agent_task(dependent)["status"] == "waiting_dependency"

    # Simulate a prerequisite state change after an earlier readiness observation.
    # The start boundary must re-read it inside the same write transaction as the claim.
    db.update_agent_task(prerequisite, "cancelled")

    with pytest.raises(ValueError, match="зависимые задачи"):
        engine.start_agent_task(dependent)

    assert db.get_agent_task(dependent)["status"] == "waiting_dependency"
    assert db.get_agent_task(prerequisite)["status"] == "cancelled"


def test_task_completion_atomically_releases_only_fully_satisfied_dependents(tmp_path, qt_app):
    db = Database(tmp_path / "oleg.sqlite3")
    engine = TaskEngine(db, EventBus())

    first = engine.create_agent_task("Первый prerequisite", idempotency_key="complete-parent-a")
    second = engine.create_agent_task("Второй prerequisite", idempotency_key="complete-parent-b")
    child = engine.create_agent_task(
        "Зависимая задача",
        dependencies=[first, second],
        idempotency_key="complete-child",
    )
    assert db.get_agent_task(child)["status"] == "waiting_dependency"

    engine.start_agent_task(first)
    engine.complete_agent_task(first)

    assert db.get_agent_task(first)["status"] == "completed"
    assert db.get_agent_task(child)["status"] == "waiting_dependency"

    engine.start_agent_task(second)
    engine.complete_agent_task(second)

    assert db.get_agent_task(second)["status"] == "completed"
    assert db.get_agent_task(child)["status"] == "scheduled"


def test_prerequisite_cancellation_is_serialized_with_dag_references(tmp_path, qt_app):
    db = Database(tmp_path / "oleg.sqlite3")
    engine = TaskEngine(db, EventBus())

    prerequisite = engine.create_agent_task("Общая prerequisite", idempotency_key="cancel-guard-parent")
    dependent = engine.create_agent_task(
        "Зависимая задача",
        dependencies=[prerequisite],
        idempotency_key="cancel-guard-child",
    )

    with pytest.raises(ValueError, match="сначала завершите или отмените"):
        engine.cancel_agent_task(prerequisite)
    assert db.get_agent_task(prerequisite)["status"] == "created"

    unreferenced = engine.create_agent_task("Независимая задача", idempotency_key="cancel-guard-free")
    engine.cancel_agent_task(unreferenced)
    with pytest.raises(ValueError, match="отменённой задачи"):
        engine.add_task_dependency(dependent, unreferenced)
    assert unreferenced not in db.get_task_dependencies(dependent)
    assert db.get_agent_task(unreferenced)["status"] == "cancelled"


def test_dependency_cannot_be_added_after_task_starts(tmp_path, qt_app):
    db = Database(tmp_path / "oleg.sqlite3")
    engine = TaskEngine(db, EventBus())

    task_id = engine.create_agent_task("Выполнить работу", idempotency_key="running-task")
    prerequisite = engine.create_agent_task("Подготовить входные данные", idempotency_key="late-prerequisite")
    engine.start_agent_task(task_id)

    with pytest.raises(ValueError, match="только до начала выполнения"):
        engine.add_task_dependency(task_id, prerequisite)

    assert db.get_task_dependencies(task_id) == []
    assert db.get_agent_task(task_id)["status"] == "running"


def test_guarded_dependency_update_detects_cycle_inside_transaction(tmp_path, qt_app):
    db = Database(tmp_path / "oleg.sqlite3")
    engine = TaskEngine(db, EventBus())

    first = engine.create_agent_task("Первая задача", idempotency_key="cycle-first")
    second = engine.create_agent_task("Вторая задача", idempotency_key="cycle-second")
    engine.add_task_dependency(first, second)

    with pytest.raises(ValueError, match="цикл"):
        engine.add_task_dependency(second, first)

    assert db.get_task_dependencies(first) == [second]
    assert db.get_task_dependencies(second) == []


@pytest.mark.parametrize("terminal_status", ["cancelled", "completed"])
def test_stale_failure_transition_cannot_overwrite_terminal_task(tmp_path, qt_app, terminal_status):
    db = Database(tmp_path / "oleg.sqlite3")
    engine = TaskEngine(db, EventBus())
    task_id = engine.create_agent_task(
        "Задача с гонкой завершения", idempotency_key=f"stale-failure-{terminal_status}",
    )

    engine.start_agent_task(task_id)
    if terminal_status == "completed":
        result, _ = db.complete_agent_task_and_unlock_dependents(task_id)
        assert result == "completed"
    else:
        db.update_agent_task(task_id, "cancelled")

    applied = db.fail_running_agent_task(
        task_id, "failed", "late worker failure", next_retry_at=None,
    )

    assert applied is False
    task = db.get_agent_task(task_id)
    assert task["status"] == terminal_status
    assert task["retry_count"] == 0
