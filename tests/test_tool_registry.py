from datetime import datetime, timedelta, timezone

import pytest

from app.core.database import Database
from app.core.event_bus import EventBus
from app.core.tool_registry import ToolExecutionError, ToolRegistry
from app.core.security import SecurityManager


class FakeTaskEngine:
    def __init__(self, db):
        self.db = db

    def create_agent_task(self, title, description="", priority="normal", idempotency_key=None, max_retries=0):
        return self.db.create_agent_task(title, description, priority, idempotency_key=idempotency_key,
                                         max_retries=max_retries)

    def start_agent_task(self, task_id):
        task = self.db.get_agent_task(task_id)
        if task["status"] not in {"created", "scheduled", "waiting_resource", "waiting_approval"}:
            raise ValueError("Cannot start")
        self.db.update_agent_task(task_id, "running")

    def save_checkpoint(self, task_id, key, data):
        self.db.save_task_checkpoint(task_id, key, data)

    def complete_agent_task(self, task_id):
        self.db.update_agent_task(task_id, "completed")

    def set_waiting_resource(self, task_id):
        self.db.update_agent_task(task_id, "waiting_resource")

    def set_waiting_approval(self, task_id):
        self.db.update_agent_task(task_id, "waiting_approval")

    def fail_agent_task(self, task_id, error):
        self.db.update_agent_task(task_id, "failed", error_message=error)


def make_tools(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    bus = EventBus()
    workspace = tmp_path / "workspace"
    workspace.mkdir(parents=True, exist_ok=True)
    security = SecurityManager(db, bus, workspace_dir=workspace)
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

def test_create_agent_task_distinguishes_call_indexes_with_same_arguments(tmp_path):
    db, tools = make_tools(tmp_path)
    arguments = {"title": "Проверить сборку"}
    first = tools.execute(
        "create_agent_task", arguments, correlation_id="same-request", call_index=1,
    )
    repeated = tools.execute(
        "create_agent_task", arguments, correlation_id="same-request", call_index=1,
    )
    second_call = tools.execute(
        "create_agent_task", arguments, correlation_id="same-request", call_index=2,
    )

    assert first["task_id"] == repeated["task_id"]
    assert second_call["task_id"] != first["task_id"]
    assert len(db.list_agent_tasks()) == 2


@pytest.mark.parametrize(
    "correlation_id",
    ["", "   ", None, 7, "x" * 257],
)
def test_tool_execution_rejects_invalid_correlation_id(tmp_path, correlation_id):
    _db, tools = make_tools(tmp_path)

    with pytest.raises(ToolExecutionError, match="Идентификатор корреляции"):
        tools.execute(
            "calculate", {"expression": "6 * 7"},
            correlation_id=correlation_id, call_index=1,
        )


@pytest.mark.parametrize("invalid_index", [-1, True, 1.5, "1", None])
def test_tool_execution_rejects_invalid_call_index(tmp_path, invalid_index):
    _db, tools = make_tools(tmp_path)
    with pytest.raises(ToolExecutionError, match="Индекс вызова"):
        tools.execute(
            "calculate", {"expression": "6 * 7"},
            correlation_id="invalid-call-index", call_index=invalid_index,
        )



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
        "desktop_agent_status", "desktop_observe", "desktop_act", "video_engine_status",
        "inspect_window_controls", "set_desktop_text", "activate_desktop_control",
        "open_controlled_browser", "navigate_controlled_browser", "inspect_controlled_browser_page",
        "list_controlled_browser_elements", "fill_controlled_browser_field",
        "click_controlled_browser_link", "click_controlled_browser_button",
    }
    assert expected <= names
    assert names <= set(SecurityManager.TOOL_POLICIES)
    assert SecurityManager.TOOL_POLICIES["activate_desktop_control"]["risk"] == "dangerous"
    assert SecurityManager.TOOL_POLICIES["click_controlled_browser_button"]["risk"] == "dangerous"
    assert SecurityManager.TOOL_POLICIES["desktop_act"]["risk"] == "dangerous"
    assert SecurityManager.TOOL_POLICIES["desktop_observe"]["risk"] == "sensitive"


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
    assert SecurityManager.TOOL_POLICIES["figma_create_frame"]["risk"] == "dangerous"


def test_file_tools_are_registered_with_security_policies(tmp_path):
    _db, tools = make_tools(tmp_path)
    names = {item["function"]["name"] for item in tools.definitions()}
    assert {"create_directory", "write_file"} <= names
    assert {"create_directory", "write_file"} <= set(SecurityManager.TOOL_POLICIES)



def test_agent_core_and_workspace_tools_have_explicit_security_policies(tmp_path):
    _db, tools = make_tools(tmp_path)
    names = {item["function"]["name"] for item in tools.definitions()}
    expected = {
        "create_agent_plan", "inspect_agent_plan", "execute_agent_plan",
        "list_workspace_files", "read_workspace_file", "search_workspace_text",
        "check_python_syntax", "workspace_git_status", "workspace_git_diff",
        "run_workspace_tests", "get_workspace_directory", "set_workspace_directory",
    }
    assert expected <= names
    assert names <= set(SecurityManager.TOOL_POLICIES)
    assert SecurityManager.TOOL_POLICIES["run_workspace_tests"]["risk"] == "dangerous"
    assert SecurityManager.TOOL_POLICIES["execute_agent_plan"]["risk"] == "sensitive"


def test_agent_plan_is_persisted_inspected_and_executed_through_registry(tmp_path):
    db, tools = make_tools(tmp_path)
    created = tools.execute(
        "create_agent_plan",
        {"title": "Проверить план", "goal": "Вычислить 6 на 7", "steps": [
            {"tool": "calculate", "arguments": {"expression": "6*7"}, "label": "Вычисление"}
        ]},
        correlation_id="plan-create", call_index=1,
    )
    task_id = created["task_id"]
    assert created["success"] is True
    assert created["status"] == "created"

    inspected = tools.execute(
        "inspect_agent_plan", {"task_id": task_id},
        correlation_id="plan-inspect", call_index=1,
    )
    assert inspected["status"] == "created"
    assert inspected["steps"][0]["status"] == "pending"

    executed = tools.execute(
        "execute_agent_plan", {"task_id": task_id},
        correlation_id="plan-execute", call_index=1,
    )
    assert executed["success"] is True
    assert executed["status"] == "completed"
    assert db.get_agent_task(task_id)["status"] == "completed"

    listed = tools.execute("list_agent_tasks", {}, correlation_id="plan-list", call_index=1)
    assert listed["tasks"][0]["task_id"] == task_id
    assert tools.orchestrator.inspect_plan(task_id)["steps"][0]["status"] == "completed"


def test_agent_plan_rejects_nested_plan_management_tools(tmp_path):
    _db, tools = make_tools(tmp_path)
    with pytest.raises(ValueError, match="вложенное управление планами"):
        tools.execute(
            "create_agent_plan",
            {"title": "Вложенный план", "goal": "Не допускать рекурсию", "steps": [
                {"tool": "execute_agent_plan", "arguments": {"task_id": "not-a-real-id"}}
            ]},
            correlation_id="nested-plan", call_index=1,
        )


def test_workspace_read_tool_is_scoped_and_redacts_secrets(tmp_path):
    _db, tools = make_tools(tmp_path)
    workspace = tools.security.workspace_dir
    (workspace / "app.py").write_text('API_KEY = "secret-value-should-not-leak"\nVALUE = 3\n', encoding="utf-8")
    result = tools.execute(
        "read_workspace_file", {"path": "app.py"},
        correlation_id="workspace-read", call_index=1,
    )
    assert result["success"] is True
    assert "secret-value-should-not-leak" not in result["content"]
    assert "[СКРЫТО]" in result["content"]
    with pytest.raises(ValueError):
        tools.execute(
            "read_workspace_file", {"path": "../outside.txt"},
            correlation_id="workspace-traversal", call_index=1,
        )


def test_workspace_test_runner_requires_approval_before_running_code(tmp_path):
    db, tools = make_tools(tmp_path)
    result = tools.execute(
        "run_workspace_tests", {"path": ".", "timeout_seconds": 30},
        correlation_id="workspace-tests-approval", call_index=1,
    )
    assert result["success"] is False
    assert result["status"] == "approval_required"
    assert db.list_approval_requests("pending", 10)



def test_agent_plan_pauses_for_dangerous_step_and_resumes_after_approval(tmp_path):
    db, tools = make_tools(tmp_path)

    class FakeAutomation:
        called = False

        def activate_control(self, window_title, control_id):
            self.called = True
            return {"success": True, "window_title": window_title, "control_id": control_id}

    fake = FakeAutomation()
    tools.automation = fake
    created = tools.execute(
        "create_agent_plan",
        {"title": "Подтверждаемое действие", "goal": "Проверить паузу и продолжение", "steps": [
            {"tool": "activate_desktop_control",
             "arguments": {"window_title": "Notepad", "control_id": "0123456789abcdef"},
             "label": "Нажать элемент после подтверждения"}
        ]},
        correlation_id="approval-plan-create", call_index=1,
    )
    task_id = created["task_id"]

    paused = tools.execute(
        "execute_agent_plan", {"task_id": task_id},
        correlation_id="approval-plan-run-1", call_index=1,
    )
    assert paused["status"] == "waiting_approval"
    assert fake.called is False
    assert db.get_agent_task(task_id)["status"] == "waiting_approval"
    assert tools.orchestrator.inspect_plan(task_id)["steps"][0]["status"] == "waiting_approval"

    assert tools.security.resolve_approval(paused["approval_id"], True) is True
    resumed = tools.execute(
        "execute_agent_plan", {"task_id": task_id},
        correlation_id="approval-plan-run-2", call_index=1,
    )
    assert resumed["success"] is True
    assert resumed["status"] == "completed"
    assert fake.called is True
    assert db.get_agent_task(task_id)["status"] == "completed"



def test_workspace_test_runner_runs_only_after_approval_and_uses_temp_profile(tmp_path, monkeypatch):
    import subprocess
    from app.core import developer_tools as developer_tools_module

    db, tools = make_tools(tmp_path)
    workspace = tools.security.workspace_dir
    tests_dir = workspace / "tests"
    tests_dir.mkdir(parents=True, exist_ok=True)
    (tests_dir / "test_profile.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")

    captured = {}
    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["env"] = kwargs["env"]
        return subprocess.CompletedProcess(command, 0, stdout="1 passed", stderr="")

    monkeypatch.setattr(developer_tools_module.subprocess, "run", fake_run)
    first = tools.execute(
        "run_workspace_tests", {"path": ".", "timeout_seconds": 30},
        correlation_id="approved-workspace-tests", call_index=1,
    )
    assert first["status"] == "approval_required"
    assert first["success"] is False

    assert tools.security.resolve_approval(first["approval_id"], True) is True
    second = tools.execute(
        "run_workspace_tests", {"path": ".", "timeout_seconds": 30},
        correlation_id="approved-workspace-tests", call_index=1,
    )
    assert second["success"] is True, second
    assert second["profile_isolated"] is True
    assert second["execution_sandbox"] == "none"
    assert "OlegWorkspaceTests_" in captured["env"]["LOCALAPPDATA"]
    assert "OlegWorkspaceTests_" in captured["env"]["USERPROFILE"]
    assert "pytest" in captured["command"]
    assert not (workspace / ".pytest_cache").exists()
    assert not list(workspace.rglob("__pycache__"))


def test_workspace_directory_change_requires_approval_and_updates_scope(tmp_path):
    _db, tools = make_tools(tmp_path)
    original = tools.security.workspace_dir
    new_workspace = tmp_path / "approved-project-root"
    first = tools.execute(
        "set_workspace_directory", {"path": str(new_workspace)},
        correlation_id="workspace-change", call_index=1,
    )
    assert first["status"] == "approval_required"
    assert tools.security.workspace_dir == original

    assert tools.security.resolve_approval(first["approval_id"], True) is True
    second = tools.execute(
        "set_workspace_directory", {"path": str(new_workspace)},
        correlation_id="workspace-change", call_index=1,
    )
    assert second["success"] is True, second
    assert tools.security.workspace_dir == new_workspace.resolve()
    current = tools.execute("get_workspace_directory", {}, correlation_id="workspace-get", call_index=1)
    assert current["workspace_directory"] == str(new_workspace.resolve())



def test_deskdive_observe_is_available_and_desktop_act_requires_approval(tmp_path):
    from datetime import datetime, timezone

    from app.core.engine_contracts import EngineHealth, EngineManifest, EngineState
    from app.core.engine_manager import EngineManager

    class FakeDeskDiveEngine:
        manifest = EngineManifest(name="deskdive", version="test")
        calls = []

        def start(self):
            self.running = True

        def stop(self):
            self.running = False

        def health(self):
            state = EngineState.RUNNING if getattr(self, "running", False) else EngineState.DEGRADED
            return EngineHealth(state, datetime.now(timezone.utc).isoformat())

        def call_tool(self, name, arguments, *, authorized=False):
            self.calls.append((name, dict(arguments), authorized))
            return {"success": True, "tool": name}

    db = Database(tmp_path / "oleg.sqlite3")
    bus = EventBus()
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    security = SecurityManager(db, bus, workspace_dir=workspace)
    engine_manager = EngineManager(bus)
    deskdive = FakeDeskDiveEngine()
    engine_manager.register(deskdive)
    tools = ToolRegistry(
        db, FakeTaskEngine(db), bus, security,
        engine_manager=engine_manager, deskdive_engine=deskdive,
    )

    observed = tools.execute(
        "desktop_observe", {},
        correlation_id="deskdive-observe", call_index=1,
    )
    assert observed["success"] is True
    assert deskdive.calls[-1] == ("desktop_observe", {"include_image": False}, False)

    action = {"action": {"click": {"target": {"query": "Save"}, "button": "left", "count": 1}}}
    pending = tools.execute(
        "desktop_act", action, correlation_id="deskdive-act", call_index=1,
    )
    assert pending["status"] == "approval_required"
    assert deskdive.calls[-1][0] == "desktop_observe"
    approval = db.list_approval_requests("pending", 10)[0]
    assert security.resolve_approval(approval["id"], True)

    executed = tools.execute(
        "desktop_act", action, correlation_id="deskdive-act", call_index=2,
    )
    assert executed["success"] is True
    assert deskdive.calls[-1] == ("desktop_act", action, True)


def test_video_engine_status_is_observational_and_does_not_start_engine(tmp_path):
    from datetime import datetime, timezone

    from app.core.engine_contracts import EngineHealth, EngineManifest, EngineState

    class FakeVideoEngine:
        manifest = EngineManifest(name="video-agent", version="test")

        def __init__(self):
            self.start_calls = 0

        def start(self):
            self.start_calls += 1

        def health(self):
            return EngineHealth(
                EngineState.DEGRADED,
                datetime.now(timezone.utc).isoformat(),
                message="Video runtime is not provisioned",
                details={"missing": ["node", "ffmpeg"]},
            )

    db, base_tools = make_tools(tmp_path)
    video = FakeVideoEngine()
    tools = ToolRegistry(
        db, base_tools.task_engine, base_tools.event_bus, base_tools.security,
        video_engine=video,
    )

    result = tools.execute(
        "video_engine_status", {},
        correlation_id="video-status", call_index=1,
    )

    assert result["state"] == "degraded"
    assert result["details"]["missing"] == ["node", "ffmpeg"]
    assert video.start_calls == 0


def test_video_agent_tools_are_registered_and_render_requires_approval(tmp_path):
    db, tools = make_tools(tmp_path)
    names = {item["function"]["name"] for item in tools.definitions()}
    assert {
        "video_engine_status", "get_explainer_video_guide", "create_explainer_video_project",
        "write_explainer_video_project_file", "render_explainer_video",
        "inspect_explainer_video_project", "list_explainer_video_projects",
    } <= names

    result = tools.execute(
        "render_explainer_video", {"project_id": "demo"},
        correlation_id="video-render-approval-test", call_index=0,
    )
    assert result["status"] == "approval_required"
    assert result["success"] is False



def test_figma_canvas_dimensions_are_bounded_and_finite():
    from app.core.tool_registry import ToolRegistry, ToolExecutionError

    assert ToolRegistry._validate_canvas_size(1920, 1080) == (1920.0, 1080.0)
    for width, height in [(0, 100), (10001, 100), (float("inf"), 100), (True, 100), (10**10000, 100)]:
        with pytest.raises(ToolExecutionError):
            ToolRegistry._validate_canvas_size(width, height)


def test_figma_font_size_is_bounded_and_finite():
    from app.core.tool_registry import ToolRegistry, ToolExecutionError

    assert ToolRegistry._validate_font_size(24) == 24.0
    for value in [0, 513, float("nan"), True, 10**10000]:
        with pytest.raises(ToolExecutionError):
            ToolRegistry._validate_font_size(value)


def test_figma_document_mutations_require_one_time_approval_policy():
    from app.core.security import SecurityManager

    for name in ("figma_create_frame", "figma_create_text", "figma_create_rectangle"):
        assert SecurityManager.TOOL_POLICIES[name]["risk"] == "dangerous"


def test_google_workspace_tools_are_registered_with_explicit_security_policies(tmp_path):
    _db, tools = make_tools(tmp_path)
    from app.core.security import SecurityManager

    names = {item["function"]["name"] for item in tools.definitions()}
    expected = {
        "google_workspace_status", "google_workspace_connect",
        "google_calendar_list_events", "google_calendar_create_event",
        "gmail_search_messages", "gmail_create_draft",
    }
    assert expected <= names
    assert names <= set(SecurityManager.TOOL_POLICIES)
    assert SecurityManager.TOOL_POLICIES["google_calendar_create_event"]["risk"] == "dangerous"
    assert SecurityManager.TOOL_POLICIES["gmail_create_draft"]["risk"] == "dangerous"
    assert SecurityManager.TOOL_POLICIES["google_workspace_connect"]["risk"] == "dangerous"


def test_google_workspace_status_does_not_start_oauth_flow(tmp_path, monkeypatch):
    _db, tools = make_tools(tmp_path)
    monkeypatch.setattr(tools.google_workspace_auth, "status", lambda: {"connected": False})
    result = tools.execute("google_workspace_status", {}, correlation_id="workspace-status", call_index=1)
    assert result == {"connected": False}


def test_photoshop_tools_are_registered_with_explicit_approval_policies(tmp_path):
    _db, tools = make_tools(tmp_path)
    from app.core.security import SecurityManager

    names = {item["function"]["name"] for item in tools.definitions()}
    expected = {
        "photoshop_engine_status", "photoshop_create_document",
        "photoshop_add_text_layer", "photoshop_save_document",
    }
    assert expected <= names
    assert names <= set(SecurityManager.TOOL_POLICIES)
    for name in expected - {"photoshop_engine_status"}:
        assert SecurityManager.TOOL_POLICIES[name]["risk"] == "dangerous"


def test_skill_catalog_tools_are_registered_and_have_policies(tmp_path):
    _db, tools = make_tools(tmp_path)
    from app.core.security import SecurityManager

    names = {item["function"]["name"] for item in tools.definitions()}
    assert {"list_skills", "set_skill_enabled"} <= names
    assert names <= set(SecurityManager.TOOL_POLICIES)
    result = tools.execute("list_skills", {}, correlation_id="skills-list", call_index=1)
    assert result["count"] >= 4


def test_disabling_skill_blocks_its_tools_before_execution(tmp_path):
    _db, tools = make_tools(tmp_path)
    tools.execute("set_skill_enabled", {"name": "photoshop", "enabled": False},
                  correlation_id="skills-disable", call_index=1)
    with pytest.raises(ToolExecutionError, match="отключено"):
        tools.execute("photoshop_engine_status", {}, correlation_id="skills-block", call_index=1)



def test_tool_registry_definitions_match_canonical_schema_baseline(tmp_path):
    import json
    from pathlib import Path

    _db, tools = make_tools(tmp_path)
    fixture_path = Path(__file__).parent / "fixtures" / "tool_registry_schemas.json"
    expected = json.loads(fixture_path.read_text(encoding="utf-8"))
    actual = tools.definitions()

    actual_names = [item["function"]["name"] for item in actual]
    expected_names = [item["function"]["name"] for item in expected]
    assert len(actual) == 72
    assert len(actual_names) == len(set(actual_names)) == 72
    assert actual_names == expected_names
    assert actual == expected


def test_every_registered_tool_has_an_explicit_dispatch_branch():
    import ast
    import json
    from pathlib import Path

    source_path = Path(__file__).parents[1] / "app" / "core" / "tool_registry.py"
    module = ast.parse(source_path.read_text(encoding="utf-8"))
    registry_class = next(
        node for node in module.body
        if isinstance(node, ast.ClassDef) and node.name == "ToolRegistry"
    )
    dispatch_method = next(
        node for node in registry_class.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "_dispatch_tool"
    )

    dispatched_names = set()
    for node in ast.walk(dispatch_method):
        if not isinstance(node, ast.If) or not isinstance(node.test, ast.Compare):
            continue
        comparison = node.test
        if not isinstance(comparison.left, ast.Name) or comparison.left.id != "name":
            continue
        if len(comparison.ops) != 1 or len(comparison.comparators) != 1:
            continue
        comparator = comparison.comparators[0]
        if isinstance(comparison.ops[0], ast.Eq) and isinstance(comparator, ast.Constant):
            if isinstance(comparator.value, str):
                dispatched_names.add(comparator.value)
        elif isinstance(comparison.ops[0], ast.In) and isinstance(comparator, ast.Set):
            dispatched_names.update(
                item.value for item in comparator.elts
                if isinstance(item, ast.Constant) and isinstance(item.value, str)
            )

    fixture_path = Path(__file__).parent / "fixtures" / "tool_registry_schemas.json"
    schemas = json.loads(fixture_path.read_text(encoding="utf-8"))
    registered_names = {item["function"]["name"] for item in schemas}
    assert dispatched_names == registered_names

def test_disabled_skill_is_denied_before_tool_dispatch(tmp_path):
    db, tools = make_tools(tmp_path)
    dispatched = []
    tools._safe_calculate = lambda expression: dispatched.append(expression) or 42

    class DisabledSkillRegistry:
        def skill_for_tool(self, name):
            return "sample_skill" if name == "calculate" else None

        def is_enabled(self, name):
            assert name == "sample_skill"
            return False

    tools.skill_registry = DisabledSkillRegistry()
    with pytest.raises(ToolExecutionError, match="отключено"):
        tools.execute(
            "calculate", {"expression": "6 * 7"},
            correlation_id="gateway-disabled-skill", call_index=1,
        )

    assert dispatched == []
    audit = db.list_security_audit()
    assert any(
        item["resource"] == "calculate" and item["decision"] == "denied"
        for item in audit
    )


def test_missing_security_policy_is_default_deny_before_dispatch(tmp_path, monkeypatch):
    db, tools = make_tools(tmp_path)
    dispatched = []
    tools._safe_calculate = lambda expression: dispatched.append(expression) or 42
    monkeypatch.delitem(SecurityManager.TOOL_POLICIES, "calculate")

    with pytest.raises(ToolExecutionError, match="политики безопасности"):
        tools.execute(
            "calculate", {"expression": "6 * 7"},
            correlation_id="gateway-default-deny", call_index=1,
        )

    assert dispatched == []
    audit = db.list_security_audit()
    assert any(
        item["resource"] == "calculate" and item["decision"] == "denied"
        for item in audit
    )


def test_unknown_authorization_status_is_default_deny_before_dispatch(tmp_path):
    from types import SimpleNamespace

    _db, tools = make_tools(tmp_path)
    dispatched = []
    tools._safe_calculate = lambda expression: dispatched.append(expression) or 42

    class UnknownDecisionSecurity:
        def authorize_tool(self, name, arguments, correlation_id):
            return SimpleNamespace(status="indeterminate", reason="unknown")

        def record_audit(self, *args, **kwargs):
            pass

    tools.security = UnknownDecisionSecurity()
    with pytest.raises(ToolExecutionError, match="неизвестное решение"):
        tools.execute(
            "calculate", {"expression": "6 * 7"},
            correlation_id="gateway-unknown-authorization", call_index=1,
        )

    assert dispatched == []


def test_pending_approval_never_reaches_dangerous_handler(tmp_path):
    db, tools = make_tools(tmp_path)
    called = []
    tools.automation = type(
        "FakeAutomation",
        (),
        {"activate_control": lambda self, *args: called.append(args) or {"success": True}},
    )()

    result = tools.execute(
        "activate_desktop_control",
        {"window_title": "Notepad", "control_id": "0123456789abcdef"},
        correlation_id="gateway-pending-approval", call_index=1,
    )

    assert result["status"] == "approval_required"
    assert called == []
    assert db.list_approval_requests("pending", 10)


def test_dispatch_exception_does_not_create_completed_call_cache_entry(tmp_path):
    _db, tools = make_tools(tmp_path)
    arguments = {"expression": "6 * 7"}
    attempts = []

    def fail_once(expression):
        attempts.append(expression)
        raise RuntimeError("temporary dispatch failure")

    tools._safe_calculate = fail_once
    with pytest.raises(RuntimeError, match="temporary dispatch failure"):
        tools.execute(
            "calculate", arguments,
            correlation_id="gateway-dispatch-retry", call_index=1,
        )

    tools._safe_calculate = lambda expression: attempts.append(expression) or 42
    retried = tools.execute(
        "calculate", arguments,
        correlation_id="gateway-dispatch-retry", call_index=1,
    )

    assert retried["result"] == 42
    assert attempts == ["6 * 7", "6 * 7"]


@pytest.mark.parametrize(
    "first_result,second_result",
    [
        ({"success": False}, {"success": True, "state": "recovered"}),
        ({"success": False, "status": "waiting_resource"}, {"success": True, "state": "resource_ready"}),
        ({"success": True, "status": "paused"}, {"success": True, "state": "resumed"}),
        ({"success": False, "status": "approval_required"}, {"success": True, "state": "approved"}),
    ],
)
def test_nonterminal_or_failed_results_are_not_cached(
    tmp_path, first_result, second_result,
):
    _db, tools = make_tools(tmp_path)

    class FakeDeveloper:
        def __init__(self):
            self.results = [first_result, second_result]
            self.calls = 0

        def list_files(self, path, max_entries):
            self.calls += 1
            return self.results.pop(0)

    developer = FakeDeveloper()
    tools.developer = developer
    kwargs = {"correlation_id": "gateway-nonterminal-cache", "call_index": 1}

    first = tools.execute("list_workspace_files", {"path": "."}, **kwargs)
    second = tools.execute("list_workspace_files", {"path": "."}, **kwargs)

    assert first == first_result
    assert second == second_result
    assert developer.calls == 2


def test_live_engine_status_is_refreshed_for_repeated_call_identity(tmp_path):
    _db, tools = make_tools(tmp_path)

    class FakeEngineManager:
        def __init__(self):
            self.calls = 0

        def snapshot(self):
            self.calls += 1
            return {"snapshot_number": self.calls}

    manager = FakeEngineManager()
    tools.engine_manager = manager
    kwargs = {"correlation_id": "gateway-live-status", "call_index": 1}

    first = tools.execute("desktop_agent_status", {}, **kwargs)
    second = tools.execute("desktop_agent_status", {}, **kwargs)

    assert first == {"engines": {"snapshot_number": 1}}
    assert second == {"engines": {"snapshot_number": 2}}
    assert manager.calls == 2

def test_live_read_only_results_are_refreshed_for_repeated_call_identity(tmp_path):
    _db, tools = make_tools(tmp_path)
    task_snapshots = iter([
        [{"id": "task-1", "title": "Проверка", "description": "", "status": "created",
          "priority": "normal", "error_message": None}],
        [{"id": "task-1", "title": "Проверка", "description": "", "status": "completed",
          "priority": "normal", "error_message": None}],
    ])
    tools.db.list_agent_tasks = lambda: next(task_snapshots)
    kwargs = {"correlation_id": "gateway-live-task-list", "call_index": 1}

    first = tools.execute("list_agent_tasks", {}, **kwargs)
    second = tools.execute("list_agent_tasks", {}, **kwargs)

    assert first["tasks"][0]["status"] == "created"
    assert second["tasks"][0]["status"] == "completed"

    class FakeDeveloper:
        def __init__(self):
            self.calls = 0

        def list_files(self, path, max_entries):
            self.calls += 1
            return {"success": True, "snapshot_number": self.calls}

    developer = FakeDeveloper()
    tools.developer = developer
    file_kwargs = {"correlation_id": "gateway-live-files", "call_index": 1}
    first_files = tools.execute("list_workspace_files", {"path": "."}, **file_kwargs)
    second_files = tools.execute("list_workspace_files", {"path": "."}, **file_kwargs)

    assert first_files["snapshot_number"] == 1
    assert second_files["snapshot_number"] == 2
    assert developer.calls == 2


def test_live_observation_tools_are_excluded_from_completed_call_cache():
    expected = {
        "search_notes", "list_agent_tasks", "list_windows",
        "inspect_window_controls", "inspect_controlled_browser_page",
        "list_controlled_browser_elements", "figma_rest_get_file",
        "figma_get_document_summary", "list_skills", "google_calendar_list_events",
        "gmail_search_messages", "inspect_agent_plan", "list_workspace_files",
        "read_workspace_file", "search_workspace_text", "check_python_syntax",
        "workspace_git_status", "workspace_git_diff", "inspect_explainer_video_project",
        "list_explainer_video_projects",
    }
    assert expected <= ToolRegistry._NON_CACHEABLE_TOOLS



def test_failed_result_does_not_evict_completed_cache_entries(tmp_path):
    _db, tools = make_tools(tmp_path)
    retained = "oldest-completed-call"
    tools._completed_calls = {retained: {"success": True}}
    tools._completed_calls.update({
        f"completed-{index}": {"success": True}
        for index in range(255)
    })
    tools.developer = type(
        "FakeDeveloper", (),
        {"list_files": lambda self, path, max_entries: {"success": False}},
    )()

    result = tools.execute(
        "list_workspace_files", {"path": "."},
        correlation_id="gateway-no-eviction-on-failure", call_index=1,
    )

    assert result == {"success": False}
    assert retained in tools._completed_calls
    assert len(tools._completed_calls) == 256

def test_one_time_approval_allows_exactly_one_dangerous_dispatch(tmp_path):
    db, tools = make_tools(tmp_path)
    called = []
    tools.automation = type(
        "FakeAutomation",
        (),
        {"activate_control": lambda self, *args: called.append(args) or {"success": True}},
    )()
    arguments = {"window_title": "Notepad", "control_id": "0123456789abcdef"}

    pending = tools.execute(
        "activate_desktop_control", arguments,
        correlation_id="gateway-one-time-approval", call_index=1,
    )
    assert pending["status"] == "approval_required"
    assert tools.security.resolve_approval(pending["approval_id"], True) is True

    executed = tools.execute(
        "activate_desktop_control", arguments,
        correlation_id="gateway-one-time-approval", call_index=1,
    )
    assert executed["success"] is True
    assert len(called) == 1

    # Reuse the exact same call identity: authorization must run before the
    # completed-call cache lookup, so the cached result cannot bypass approval.
    second_pending = tools.execute(
        "activate_desktop_control", arguments,
        correlation_id="gateway-one-time-approval", call_index=1,
    )
    assert second_pending["status"] == "approval_required"
    assert len(called) == 1

def test_one_time_approval_is_scoped_to_its_correlation_id(tmp_path):
    db, tools = make_tools(tmp_path)
    called = []
    tools.automation = type(
        "FakeAutomation",
        (),
        {"activate_control": lambda self, *args: called.append(args) or {"success": True}},
    )()
    arguments = {"window_title": "Notepad", "control_id": "0123456789abcdef"}

    pending = tools.execute(
        "activate_desktop_control", arguments,
        correlation_id="approval-scope-original", call_index=1,
    )
    assert pending["status"] == "approval_required"
    assert tools.security.resolve_approval(pending["approval_id"], True) is True

    # An identical action in a different agent run must not consume approval
    # granted for the original request identity.
    other_run = tools.execute(
        "activate_desktop_control", arguments,
        correlation_id="approval-scope-other", call_index=1,
    )
    assert other_run["status"] == "approval_required"
    assert called == []

    original_run = tools.execute(
        "activate_desktop_control", arguments,
        correlation_id="approval-scope-original", call_index=1,
    )
    assert original_run["success"] is True
    assert len(called) == 1


def test_execution_uses_live_security_reference_after_registry_construction(tmp_path):
    from types import SimpleNamespace

    _db, tools = make_tools(tmp_path)
    dispatched = []
    tools._safe_calculate = lambda expression: dispatched.append(expression) or 42
    authorization_calls = []

    class ReplacementSecurity:
        def authorize_tool(self, name, arguments, correlation_id):
            authorization_calls.append((name, correlation_id))
            return SimpleNamespace(status="denied", reason="replacement security denied")

    # The execution gateway must resolve the current security dependency at call
    # time; capturing the constructor-time object would bypass this replacement.
    tools.security = ReplacementSecurity()
    with pytest.raises(ToolExecutionError, match="replacement security denied"):
        tools.execute(
            "calculate", {"expression": "6 * 7"},
            correlation_id="gateway-live-security", call_index=1,
        )

    assert authorization_calls == [("calculate", "gateway-live-security")]
    assert dispatched == []


def test_execution_publishes_approval_through_live_event_bus_reference(tmp_path):
    _db, tools = make_tools(tmp_path)
    published = []

    class ReplacementEventBus:
        def publish(self, event):
            published.append(event)

    # Replacing the bus after ToolRegistry construction must be observed by the
    # approval path; the future gateway must not retain a stale bus reference.
    tools.event_bus = ReplacementEventBus()
    result = tools.execute(
        "activate_desktop_control",
        {"window_title": "Notepad", "control_id": "0123456789abcdef"},
        correlation_id="gateway-live-event-bus", call_index=1,
    )

    assert result["status"] == "approval_required"
    assert len(published) == 1
    assert published[0].event_type == "security.approval_required"

def test_execution_uses_live_schema_allowlist_after_registry_construction(tmp_path):
    _db, tools = make_tools(tmp_path)
    tools._schemas = []
    with pytest.raises(ToolExecutionError, match="не зарегистрирован"):
        tools.execute(
            "calculate", {"expression": "6 * 7"},
            correlation_id="gateway-live-schemas", call_index=1,
        )


def test_execution_uses_live_completed_call_cache_after_registry_construction(tmp_path):
    import hashlib
    import json

    _db, tools = make_tools(tmp_path)
    arguments = {"expression": "6 * 7"}
    correlation_id = "gateway-live-cache"
    canonical_args = json.dumps(arguments, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    fingerprint = hashlib.sha256(
        f"{correlation_id}:1:calculate:{canonical_args}".encode("utf-8")
    ).hexdigest()
    dispatched = []
    tools._safe_calculate = lambda expression: dispatched.append(expression) or 42

    # Replacing the cache object after construction must be visible to the
    # future gateway; it must not keep a stale dictionary captured in __init__.
    tools._completed_calls = {fingerprint: {"result": 42, "cached_by": "replacement"}}
    result = tools.execute(
        "calculate", arguments,
        correlation_id=correlation_id, call_index=1,
    )

    assert result == {"result": 42, "cached_by": "replacement"}
    assert dispatched == []


def test_disabled_plugin_blocks_owned_tool_before_security_dispatch(tmp_path, monkeypatch):
    app_data = tmp_path / "app_data"
    app_data.mkdir()
    monkeypatch.setattr("app.core.tool_registry.get_data_dir", lambda: app_data)
    db, tools = make_tools(tmp_path)
    tools.skill_registry.install_plugin({
        "name": "notes_plugin",
        "version": "1.0.0",
        "description": "A declarative plugin owning the note tools",
        "provider": "Oleg test provider",
        "entrypoint": "declarative",
        "tools": ["create_note"],
        "permissions": ["write_workspace"],
    })

    with pytest.raises(ToolExecutionError, match="Расширение.*отключено"):
        tools.execute(
            "create_note", {"title": "Blocked", "content": "Must not be written"},
            correlation_id="plugin-disabled", call_index=1,
        )
    assert db.list_notes() == []
    audit = db.list_security_audit()
    assert audit[0]["decision"] == "denied"
    assert audit[0]["details"]["extension"] == "notes_plugin"

    tools.skill_registry.set_enabled("notes_plugin", True)
    created = tools.execute(
        "create_note", {"title": "Allowed", "content": "After explicit enable"},
        correlation_id="plugin-enabled", call_index=1,
    )
    assert created["success"] is True
    assert db.list_notes()[0]["title"] == "Allowed"
