from types import SimpleNamespace

import pytest

from app.ui.main_window import MainWindow


class FakeDatabase:
    def __init__(self, task):
        self.task = dict(task)

    def list_agent_tasks(self):
        return [dict(self.task)]

    def get_agent_task_payload(self, task_id):
        return {"skill_extension": "sample_skill"}

    def get_agent_task(self, task_id):
        return dict(self.task) if self.task else None


class FakeDispatcher:
    def __init__(self, db, status, finish_during_cancel=False):
        self.db = db
        self.status = status
        self.finish_during_cancel = finish_during_cancel

    def cancel(self, task_id):
        if self.finish_during_cancel:
            self.db.task["status"] = "completed"
        return {"task_id": task_id, "status": self.status}


def make_window_stub(db, dispatcher):
    return SimpleNamespace(
        db=db,
        agent_orchestrator=SimpleNamespace(dispatcher=dispatcher),
    )


def test_extension_cancellation_accepts_plan_that_completed_during_cancel():
    db = FakeDatabase({"id": "task-1", "status": "running"})
    dispatcher = FakeDispatcher(db, "not_cancellable", finish_during_cancel=True)
    window = make_window_stub(db, dispatcher)

    MainWindow._cancel_extension_plans(window, "sample_skill")


def test_extension_cancellation_still_rejects_uncancelled_active_plan():
    db = FakeDatabase({"id": "task-1", "status": "running"})
    dispatcher = FakeDispatcher(db, "not_cancellable")
    window = make_window_stub(db, dispatcher)

    with pytest.raises(RuntimeError, match="Не удалось безопасно остановить цепочку"):
        MainWindow._cancel_extension_plans(window, "sample_skill")
