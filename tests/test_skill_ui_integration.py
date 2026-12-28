import json
from types import SimpleNamespace

import pytest

from app.ui.main_window import MainWindow
from app.core.skill_registry import SkillRegistry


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


class FakeSignal:
    def emit(self, *args):
        pass


def make_run_window(extension, enabled=True):
    calls = {}
    registry = SimpleNamespace(
        list_extensions=lambda: {"extensions": [extension]},
        is_enabled=lambda name: enabled,
    )
    dispatcher = SimpleNamespace(
        enqueue=lambda task_id: {"task_id": task_id, "status": "queued"}
    )
    def create_plan(**kwargs):
        calls["plan"] = kwargs
        return "task-2"

    orchestrator = SimpleNamespace(create_plan=create_plan, dispatcher=dispatcher)
    db = SimpleNamespace(
        merge_agent_task_payload=lambda task_id, payload: calls.setdefault("payload", (task_id, payload))
    )
    window = SimpleNamespace(
        tool_registry=SimpleNamespace(skill_registry=registry),
        agent_orchestrator=orchestrator,
        db=db,
        web_bridge=SimpleNamespace(toastRequested=FakeSignal()),
    )
    window._refresh_workspace_data = lambda: None
    return window, calls


def test_run_skill_from_ui_creates_plan_with_versioned_metadata():
    extension = {
        "name": "sample_skill",
        "kind": "skill",
        "version": "2.1.0",
        "description": "A test workflow",
        "steps": [{"tool": "create_note", "arguments": {"title": "hello"}}],
    }
    window, calls = make_run_window(extension)

    MainWindow.run_skill_from_ui(window, "sample_skill")

    assert calls["plan"]["steps"] == extension["steps"]
    assert calls["plan"]["title"] == "Skill sample_skill · v2.1.0"
    assert calls["payload"] == (
        "task-2",
        {"skill_extension": "sample_skill", "skill_version": "2.1.0"},
    )


def test_run_skill_from_ui_rejects_disabled_skill_before_plan_creation():
    extension = {
        "name": "sample_skill",
        "kind": "skill",
        "version": "1.0.0",
        "description": "A test workflow",
        "steps": [{"tool": "create_note", "arguments": {}}],
    }
    window, calls = make_run_window(extension, enabled=False)

    MainWindow.run_skill_from_ui(window, "sample_skill")

    assert "plan" not in calls
    assert "payload" not in calls


def test_disable_extension_is_not_applied_when_active_plan_cannot_be_cancelled():
    db = FakeDatabase({"id": "task-1", "status": "running"})
    dispatcher = FakeDispatcher(db, "not_cancellable")
    calls = {"set_enabled": []}
    registry = SimpleNamespace(
        set_enabled=lambda name, enabled: calls["set_enabled"].append((name, enabled)),
    )
    window = SimpleNamespace(
        db=db,
        agent_orchestrator=SimpleNamespace(dispatcher=dispatcher),
        tool_registry=SimpleNamespace(skill_registry=registry),
        web_bridge=SimpleNamespace(toastRequested=FakeSignal()),
    )
    window._refresh_workspace_data = lambda: None

    MainWindow.set_extension_enabled_from_ui(window, "sample_skill", False)

    assert calls["set_enabled"] == []


@pytest.mark.parametrize(
    ("method_name", "manifest_json"),
    [
        ("update_skill_from_ui", "{not-json"),
        ("update_plugin_from_ui", "[]"),
    ],
)
def test_invalid_extension_update_does_not_cancel_active_plan(method_name, manifest_json):
    calls = {"cancel": [], "update": []}
    registry = SimpleNamespace(
        update_skill=lambda name, manifest: calls["update"].append(("skill", name, manifest)),
        update_plugin=lambda name, manifest: calls["update"].append(("plugin", name, manifest)),
    )
    window = SimpleNamespace(
        tool_registry=SimpleNamespace(skill_registry=registry),
        web_bridge=SimpleNamespace(toastRequested=FakeSignal()),
    )
    window._cancel_extension_plans = lambda name: calls["cancel"].append(name)
    window._refresh_workspace_data = lambda: None

    getattr(MainWindow, method_name)(window, "sample_extension", manifest_json)

    assert calls["cancel"] == []
    assert calls["update"] == []


@pytest.mark.parametrize(
    ("method_name", "manifest_json"),
    [
        ("update_skill_from_ui", json.dumps({"name": "safe", "description": "я" * 17_000}, ensure_ascii=False)),
        ("update_plugin_from_ui", json.dumps({"name": "safe", "description": "я" * 17_000}, ensure_ascii=False)),
    ],
)
def test_oversized_utf8_manifest_update_does_not_cancel_active_plan(method_name, manifest_json):
    assert len(manifest_json) < 32_000
    assert len(manifest_json.encode("utf-8")) > 32_000
    calls = {"cancel": [], "update": []}
    registry = SimpleNamespace(
        parse_manifest_json=SkillRegistry.parse_manifest_json,
        update_skill=lambda name, manifest: calls["update"].append(("skill", name, manifest)),
        update_plugin=lambda name, manifest: calls["update"].append(("plugin", name, manifest)),
    )
    window = SimpleNamespace(
        tool_registry=SimpleNamespace(skill_registry=registry),
        web_bridge=SimpleNamespace(toastRequested=FakeSignal()),
    )
    window._cancel_extension_plans = lambda name: calls["cancel"].append(name)
    window._refresh_workspace_data = lambda: None

    MainWindow.__dict__[method_name](window, "sample_extension", manifest_json)

    assert calls["cancel"] == []
    assert calls["update"] == []



@pytest.mark.parametrize(
    ("method_name", "manifest_json", "lifecycle_method"),
    [
        ("install_skill_from_ui", '{"name":"safe","name":"shadow"}', "install_skill"),
        ("install_plugin_from_ui", '{"name":"safe","name":"shadow"}', "install_plugin"),
        ("update_skill_from_ui", '{"name":"safe","name":"shadow"}', "update_skill"),
        ("update_plugin_from_ui", '{"name":"safe","name":"shadow"}', "update_plugin"),
    ],
)
def test_ui_rejects_duplicate_manifest_keys_before_extension_lifecycle(
    method_name, manifest_json, lifecycle_method,
):
    calls = {"lifecycle": [], "cancel": []}
    registry = SimpleNamespace(
        parse_manifest_json=SkillRegistry.parse_manifest_json,
        install_skill=lambda manifest: calls["lifecycle"].append(("install_skill", manifest)),
        install_plugin=lambda manifest: calls["lifecycle"].append(("install_plugin", manifest)),
        update_skill=lambda name, manifest: calls["lifecycle"].append(("update_skill", name, manifest)),
        update_plugin=lambda name, manifest: calls["lifecycle"].append(("update_plugin", name, manifest)),
    )
    window = SimpleNamespace(
        tool_registry=SimpleNamespace(skill_registry=registry),
        web_bridge=SimpleNamespace(toastRequested=FakeSignal()),
    )
    window._cancel_extension_plans = lambda name: calls["cancel"].append(name)
    window._refresh_workspace_data = lambda: None

    method = getattr(MainWindow, method_name)
    if method_name.startswith("update_"):
        method(window, "sample_extension", manifest_json)
    else:
        method(window, manifest_json)

    assert calls["lifecycle"] == []
    assert calls["cancel"] == []
