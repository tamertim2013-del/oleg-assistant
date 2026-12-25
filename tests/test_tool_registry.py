from datetime import datetime, timedelta, timezone

import pytest

from app.core.database import Database
from app.core.event_bus import EventBus
from app.core.tool_registry import ToolExecutionError, ToolRegistry
from app.core.security import SecurityManager


class FakeTaskEngine:
    def __init__(self, db):
        self.db = db

    def create_agent_task(self, title, description="", priority="normal", idempotency_key=None):
        return self.db.create_agent_task(title, description, priority, idempotency_key=idempotency_key)


def make_tools(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    bus = EventBus()
    security = SecurityManager(db, bus, workspace_dir=tmp_path / "workspace")
    return db, ToolRegistry(db, FakeTaskEngine(db), bus, security)


def test_create_and_search_note(tmp_path):
    db, tools = make_tools(tmp_path)
    created = tools.execute("create_note", {"title": "План", "content": "Подготовить тест Олега"},
                            correlation_id="c1", call_index=1)
    found = tools.execute("search_notes", {"query": "тест Олега"}, correlation_id="c1", call_index=2)
    assert created["success"] is True
    assert found["count"] == 1
    assert found["notes"][0]["title"] == "План"


def test_calculator_is_arithmetic_only(tmp_path):
    _db, tools = make_tools(tmp_path)
    result = tools.execute("calculate", {"expression": "(12 + 8) * 3"},
                           correlation_id="c1", call_index=1)
    assert result["result"] == 60
    with pytest.raises(ToolExecutionError):
        tools.execute("calculate", {"expression": "__import__('os').system('whoami')"},
                      correlation_id="c1", call_index=2)


def test_create_agent_task_is_idempotent_per_call(tmp_path):
    db, tools = make_tools(tmp_path)
    first = tools.execute("create_agent_task", {"title": "Проверить сборку"},
                          correlation_id="c1", call_index=1)
    second = tools.execute("create_agent_task", {"title": "Проверить сборку"},
                           correlation_id="c1", call_index=1)
    assert first["task_id"] == second["task_id"]
    assert len(db.list_agent_tasks()) == 1


def test_create_reminder_requires_future_offset_datetime(tmp_path):
    db, tools = make_tools(tmp_path)
    due = (datetime.now().astimezone() + timedelta(hours=2)).isoformat()
    result = tools.execute("create_reminder", {"title": "Проверить задачу", "due_at": due},
                           correlation_id="c1", call_index=1)
    assert result["success"] is True
    assert db.list_tasks()[0]["title"] == "Проверить задачу"
    with pytest.raises(ToolExecutionError):
        tools.execute("create_reminder", {"title": "Без часового пояса", "due_at": "2026-12-31T10:00:00"},
                      correlation_id="c1", call_index=2)


def test_tool_calls_are_written_to_security_audit_without_note_contents(tmp_path):
    db, tools = make_tools(tmp_path)
    tools.execute("create_note", {"title": "Private title", "content": "VERY PRIVATE BODY"},
                  correlation_id="audit-1", call_index=1)
    audit = db.list_security_audit()
    assert any(item["resource"] == "create_note" and item["decision"] == "allowed" for item in audit)
    assert "VERY PRIVATE BODY" not in str(audit)


def test_unregistered_tool_is_denied_and_audited(tmp_path):
    db, tools = make_tools(tmp_path)
    with pytest.raises(ToolExecutionError, match="не зарегистрирован"):
        tools.execute("run_shell", {"command": "whoami"}, correlation_id="blocked", call_index=1)
    entries = db.list_security_audit()
    assert entries[0]["decision"] == "denied"
    assert entries[0]["resource"] == "run_shell"


def test_every_registered_tool_has_an_explicit_security_policy(tmp_path):
    _db, tools = make_tools(tmp_path)
    from app.core.security import SecurityManager

    names = {item["function"]["name"] for item in tools.definitions()}
    assert names <= set(SecurityManager.TOOL_POLICIES)
    assert {
        "open_application", "open_known_folder", "open_path", "open_url",
        "list_windows", "focus_window", "minimize_window", "maximize_window", "restore_window",
    } <= names


def test_new_automation_tools_have_explicit_security_policies(tmp_path):
    _db, tools = make_tools(tmp_path)
    from app.core.security import SecurityManager

    names = {item["function"]["name"] for item in tools.definitions()}
    expected = {
        "inspect_window_controls", "set_desktop_text", "activate_desktop_control",
        "open_controlled_browser", "navigate_controlled_browser", "inspect_controlled_browser_page",
        "list_controlled_browser_elements", "fill_controlled_browser_field",
        "click_controlled_browser_link", "click_controlled_browser_button",
    }
    assert expected <= names
    assert names <= set(SecurityManager.TOOL_POLICIES)
    assert SecurityManager.TOOL_POLICIES["activate_desktop_control"]["risk"] == "dangerous"
    assert SecurityManager.TOOL_POLICIES["click_controlled_browser_button"]["risk"] == "dangerous"


def test_dangerous_ui_activation_requires_approval_before_adapter_is_called(tmp_path):
    db, tools = make_tools(tmp_path)

    class FakeAutomation:
        called = False

        def activate_control(self, *args):
            self.called = True
            return {"success": True}

        class browser:
            pass

    fake = FakeAutomation()
    tools.automation = fake
    result = tools.execute(
        "activate_desktop_control", {"window_title": "Notepad", "control_id": "0123456789abcdef"},
        correlation_id="ui-click-test", call_index=1,
    )
    assert result["status"] == "approval_required"
    assert fake.called is False
    assert db.list_approval_requests("pending", 10)


def test_browser_fill_tool_does_not_log_entered_value(tmp_path):
    db, tools = make_tools(tmp_path)

    class FakeBrowser:
        def fill(self, label, value):
            return {"success": True, "field": label, "characters": len(value),
                    "message": "Текст введён. Форма не отправлялась."}

    class FakeAutomation:
        browser = FakeBrowser()

    tools.automation = FakeAutomation()
    tools.execute("fill_controlled_browser_field", {"label": "Поиск", "value": "PRIVATE VALUE"},
                  correlation_id="browser-fill", call_index=1)
    assert "PRIVATE VALUE" not in str(db.list_security_audit())


def test_browser_button_click_is_approval_gated(tmp_path):
    db, tools = make_tools(tmp_path)

    class FakeBrowser:
        called = False

        def click_button(self, name):
            self.called = True
            return {"success": True, "button": name}

    class FakeAutomation:
        browser = FakeBrowser()

    fake = FakeAutomation()
    tools.automation = fake
    result = tools.execute(
        "click_controlled_browser_button", {"button_name": "Отправить"},
        correlation_id="browser-button-test", call_index=1,
    )
    assert result["status"] == "approval_required"
    assert fake.browser.called is False


def test_figma_tools_have_explicit_security_policies(tmp_path):
    _db, tools = make_tools(tmp_path)
    from app.core.security import SecurityManager

    names = {item["function"]["name"] for item in tools.definitions()}
    expected = {
        "figma_engine_status", "figma_rest_get_file", "figma_get_document_summary",
        "figma_create_frame", "figma_create_text", "figma_create_rectangle",
    }
    assert expected <= names
    assert names <= set(SecurityManager.TOOL_POLICIES)
    assert SecurityManager.TOOL_POLICIES["figma_get_document_summary"]["risk"] == "safe"
    assert SecurityManager.TOOL_POLICIES["figma_create_frame"]["risk"] == "sensitive"


def test_file_tools_are_registered_with_security_policies(tmp_path):
    _db, tools = make_tools(tmp_path)
    names = {item["function"]["name"] for item in tools.definitions()}
    assert {"create_directory", "write_file"} <= names
    assert {"create_directory", "write_file"} <= set(SecurityManager.TOOL_POLICIES)
