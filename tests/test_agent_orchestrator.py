from __future__ import annotations

import json
import pytest

from app.core.agent_orchestrator import AgentOrchestrator, PlanValidationError
from app.core.database import Database
from app.core.event_bus import EventBus
from app.core.security import SecurityManager
from app.core.tool_registry import ToolRegistry
from app.core.task_engine import TaskEngine


class FakeTools:
    def __init__(self, responses=None):
        self.calls = []
        self.responses = list(responses or [])

    def definitions(self):
        return [
            {"type": "function", "function": {"name": "calculate", "parameters": {
                "type": "object", "properties": {"expression": {"type": "string"}},
                "required": ["expression"],
            }}},
            {"type": "function", "function": {"name": "open_application", "parameters": {
                "type": "object", "properties": {"app_id": {"type": "string", "enum": ["notepad", "calculator"]}},
                "required": ["app_id"],
            }}},
        ]

    def execute(self, name, arguments, *, correlation_id, call_index):
        self.calls.append((name, arguments, correlation_id, call_index))
        if self.responses:
            return self.responses.pop(0)
        return {"success": True, "result": 7}


class FakeTaskEngine:
    def __init__(self, db, bus):
        self.db = db
        self.event_bus = bus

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


def make_orchestrator(tmp_path, tools=None):
    db = Database(tmp_path / "oleg.sqlite3")
    bus = EventBus()
    tasks = FakeTaskEngine(db, bus)
    registry = tools or FakeTools()
    return db, tasks, AgentOrchestrator(tasks, registry, bus), registry


def test_create_inspect_and_execute_persistent_plan(tmp_path):
    db, _tasks, orchestrator, tools = make_orchestrator(tmp_path)
    task_id = orchestrator.create_plan("Посчитать", "Вычислить пример", [
        {"tool": "calculate", "arguments": {"expression": "3+4"}, "label": "Вычисление"},
        {"tool": "calculate", "arguments": {"expression": "7*2"}},
    ])

    preview = orchestrator.inspect_plan(task_id)
    assert preview["status"] == "created"
    assert [step["status"] for step in preview["steps"]] == ["pending", "pending"]
    assert preview["task_spec"]["goal"] == "Вычислить пример"
    assert preview["task_spec"]["expected_artifact"]["type"] == "execution_result"
    assert db.get_agent_task_payload(task_id)["task_spec"] == preview["task_spec"]
    reopened_db = Database(tmp_path / "oleg.sqlite3")
    assert reopened_db.get_agent_task_payload(task_id)["task_spec"] == preview["task_spec"]

    result = orchestrator.execute_plan(task_id)
    assert result == {"status": "completed", "task_id": task_id, "completed_steps": 2}
    assert len(tools.calls) == 2
    assert db.get_agent_task(task_id)["status"] == "completed"
    assert [step["status"] for step in orchestrator.inspect_plan(task_id)["steps"]] == ["completed", "completed"]


def test_plan_persists_document_artifact_and_selected_style_in_task_spec(tmp_path):
    db, _tasks, orchestrator, _tools = make_orchestrator(tmp_path)
    goal = "Подготовить статью о климате\\nВыбранный жанр/стиль: аналитический"
    task_id = orchestrator.create_plan("Статья о климате", goal, [
        {"tool": "calculate", "arguments": {"expression": "1+1"}},
    ])

    spec = orchestrator.inspect_plan(task_id)["task_spec"]

    assert spec["parameters"] == {"style": "аналитический"}
    assert spec["expected_artifact"]["type"] == "document"
    assert spec["risk_level"] == "unassessed"
    assert spec["constraints"]
    assert spec["acceptance_criteria"]
    assert db.get_agent_task_payload(task_id)["task_spec"] == spec


def test_plan_rejects_unknown_tool_and_invalid_arguments(tmp_path):
    _db, _tasks, orchestrator, _tools = make_orchestrator(tmp_path)
    with pytest.raises(PlanValidationError, match="allow-list"):
        orchestrator.create_plan("Опасный", "Не выполнять", [{"tool": "run_shell", "arguments": {}}])
    with pytest.raises(PlanValidationError, match="отсутствуют обязательные поля"):
        orchestrator.create_plan("Неверный", "Нет аргумента", [{"tool": "calculate", "arguments": {}}])
    with pytest.raises(PlanValidationError, match="недопустимое значение"):
        orchestrator.create_plan("Неверный", "Неверный enum", [
            {"tool": "open_application", "arguments": {"app_id": "cmd"}}
        ])


def test_plan_pauses_at_step_limit_and_can_resume(tmp_path):
    db, _tasks, orchestrator, tools = make_orchestrator(tmp_path)
    task_id = orchestrator.create_plan("Три шага", "Проверка паузы", [
        {"tool": "calculate", "arguments": {"expression": "1+1"}},
        {"tool": "calculate", "arguments": {"expression": "2+2"}},
        {"tool": "calculate", "arguments": {"expression": "3+3"}},
    ])
    paused = orchestrator.execute_plan(task_id, max_steps=1)
    assert paused["status"] == "paused"
    assert db.get_agent_task(task_id)["status"] == "waiting_resource"
    done = orchestrator.execute_plan(task_id)
    assert done["status"] == "completed"
    assert len(tools.calls) == 3


def test_approval_required_is_checkpointed_without_claiming_execution(tmp_path):
    tools = FakeTools(responses=[{"success": False, "status": "approval_required", "approval_id": "ap-1"}])
    db, _tasks, orchestrator, _ = make_orchestrator(tmp_path, tools)
    task_id = orchestrator.create_plan("Открыть блокнот", "Ожидает подтверждения", [
        {"tool": "open_application", "arguments": {"app_id": "notepad"}}
    ])
    result = orchestrator.execute_plan(task_id)
    assert result["status"] == "waiting_approval"
    assert db.get_agent_task(task_id)["status"] == "waiting_approval"
    assert orchestrator.inspect_plan(task_id)["steps"][0]["status"] == "waiting_approval"


def test_plan_has_bounded_number_of_steps(tmp_path):
    _db, _tasks, orchestrator, _tools = make_orchestrator(tmp_path)
    steps = [{"tool": "calculate", "arguments": {"expression": "1+1"}}] * 21
    with pytest.raises(PlanValidationError, match="не более"):
        orchestrator.create_plan("Слишком длинный", "Тест лимита", steps)


def test_local_model_plan_draft_is_validated_without_executing_tools(tmp_path):
    _db, _tasks, orchestrator, tools = make_orchestrator(tmp_path)

    class DraftClient:
        def chat(self, model, messages):
            assert model == "qwen2.5:7b"
            return '{"title":"Расчёт","goal":"Посчитать значение","steps":[' \
                   '{"tool":"calculate","arguments":{"expression":"6*7"},"label":"Умножение"}]}'

    draft = orchestrator.draft_plan("Посчитай 6 умножить на 7", "qwen2.5:7b", DraftClient())
    assert draft["validated"] is True
    assert draft["executable"] is True
    assert draft["steps"][0]["tool"] == "calculate"
    assert tools.calls == []


def test_local_model_plan_draft_rejects_unregistered_tool(tmp_path):
    _db, _tasks, orchestrator, _tools = make_orchestrator(tmp_path)

    class UnsafeDraftClient:
        def chat(self, model, messages):
            return '{"title":"Плохой план","goal":"x","steps":[' \
                   '{"tool":"run_shell","arguments":{}}]}'

    with pytest.raises(PlanValidationError, match="allow-list"):
        orchestrator.draft_plan("Выполни команду", "qwen2.5:7b", UnsafeDraftClient())


def test_plan_fails_when_tool_returns_unsuccessful_result(tmp_path):
    tools = FakeTools(responses=[{"success": False, "message": "Файл не записан"}])
    db, _tasks, orchestrator, _ = make_orchestrator(tmp_path, tools)
    task_id = orchestrator.create_plan("Записать файл", "Проверка результата", [
        {"tool": "calculate", "arguments": {"expression": "1+1"}}
    ])
    result = orchestrator.execute_plan(task_id)
    assert result["status"] == "failed"
    assert "Файл не записан" in result["error"]
    assert db.get_agent_task(task_id)["status"] == "failed"
    assert orchestrator.inspect_plan(task_id)["steps"][0]["status"] == "failed"



def test_draft_plan_exposes_workspace_tools_but_not_recursive_plan_tools(tmp_path):
    db = Database(tmp_path / "draft.sqlite3")
    bus = EventBus()
    task_engine = FakeTaskEngine(db, bus)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    tools = ToolRegistry(db, task_engine, bus, SecurityManager(db, bus, workspace_dir=workspace))
    orchestrator = tools.orchestrator
    captured = {}

    class DraftClient:
        def chat(self, model, messages, options=None):
            captured["prompt"] = messages[0]["content"]
            return json.dumps({
                "title": "Проверка плана",
                "goal": "Проверить доступные инструменты",
                "steps": [{"tool": "calculate", "arguments": {"expression": "2+2"}}],
            }, ensure_ascii=False)

    result = orchestrator.draft_plan("Проверь простой расчёт", "qwen2.5:7b", DraftClient())

    assert result["executable"] is True
    assert "list_workspace_files" in captured["prompt"]
    assert "read_workspace_file" in captured["prompt"]
    assert '"name": "create_agent_plan"' not in captured["prompt"]
    assert '"name": "execute_agent_plan"' not in captured["prompt"]


def test_identical_tool_calls_in_distinct_plan_steps_have_unique_idempotency_scopes(tmp_path):
    _db, _tasks, orchestrator, tools = make_orchestrator(tmp_path)
    task_id = orchestrator.create_plan("Повторные шаги", "Одинаковые вызовы должны оставаться разными шагами", [
        {"tool": "calculate", "arguments": {"expression": "2+2"}},
        {"tool": "calculate", "arguments": {"expression": "2+2"}},
    ])

    result = orchestrator.execute_plan(task_id)

    assert result["status"] == "completed"
    assert len(tools.calls) == 2
    assert tools.calls[0][2] != tools.calls[1][2]


def test_interrupted_step_is_not_replayed_until_user_resolves_it(tmp_path):
    db, _tasks, orchestrator, tools = make_orchestrator(tmp_path)
    task_id = orchestrator.create_plan("Прерванный шаг", "Проверка восстановления", [
        {"tool": "calculate", "arguments": {"expression": "5+5"}},
    ])
    db.update_agent_task(task_id, "running")
    db.save_task_checkpoint(task_id, "agent_plan_step_1", {
        "status": "running", "tool": "calculate", "label": "Расчёт",
    })

    interrupted = orchestrator.execute_plan(task_id)

    assert interrupted["status"] == "interrupted"
    assert interrupted["interrupted_step"] == 1
    assert tools.calls == []
    assert db.get_agent_task(task_id)["status"] == "waiting_resource"
    assert orchestrator.inspect_plan(task_id)["steps"][0]["status"] == "interrupted"

    resolved = orchestrator.resolve_interrupted_step(task_id, 1, "retry")
    assert resolved["status"] == "resolved"
    resumed = orchestrator.execute_plan(task_id)

    assert resumed["status"] == "completed"
    assert len(tools.calls) == 1


def test_interrupted_step_can_be_marked_completed_and_plan_resumes_at_next_step(tmp_path):
    db, _tasks, orchestrator, tools = make_orchestrator(tmp_path)
    task_id = orchestrator.create_plan("Сверка прерывания", "Не повторять подтверждённый шаг", [
        {"tool": "calculate", "arguments": {"expression": "1+1"}},
        {"tool": "calculate", "arguments": {"expression": "2+2"}},
    ])
    db.update_agent_task(task_id, "running")
    db.save_task_checkpoint(task_id, "agent_plan_step_1", {
        "status": "running", "tool": "calculate", "label": "Первый шаг",
    })

    assert orchestrator.execute_plan(task_id)["status"] == "interrupted"
    resolved = orchestrator.resolve_interrupted_step(task_id, 1, "mark_completed")
    assert resolved["resolution"] == "mark_completed"

    resumed = orchestrator.execute_plan(task_id)

    assert resumed["status"] == "completed"
    assert len(tools.calls) == 1
    assert tools.calls[0][1] == {"expression": "2+2"}
    assert [step["status"] for step in orchestrator.inspect_plan(task_id)["steps"]] == ["completed", "completed"]


def test_retry_after_interrupted_call_uses_a_fresh_idempotency_scope(tmp_path):
    class CrashOnceTools(FakeTools):
        def execute(self, name, arguments, *, correlation_id, call_index):
            self.calls.append((name, arguments, correlation_id, call_index))
            if len(self.calls) == 1:
                raise RuntimeError("simulated process interruption after tool dispatch")
            return {"success": True, "result": 10}

    tools = CrashOnceTools()
    db, _tasks, orchestrator, _ = make_orchestrator(tmp_path, tools)
    task_id = orchestrator.create_plan("Повтор после сбоя", "Новый attempt id", [
        {"tool": "calculate", "arguments": {"expression": "5+5"}},
    ])

    with pytest.raises(RuntimeError, match="simulated process interruption"):
        orchestrator.execute_plan(task_id)
    first_scope = tools.calls[0][2]

    assert orchestrator.execute_plan(task_id)["status"] == "interrupted"
    orchestrator.resolve_interrupted_step(task_id, 1, "retry")
    assert orchestrator.execute_plan(task_id)["status"] == "completed"
    assert len(tools.calls) == 2
    assert tools.calls[1][2] != first_scope


def test_interrupted_step_resolution_tool_is_exposed_and_requires_approval(tmp_path):
    db = Database(tmp_path / "resolution.sqlite3")
    bus = EventBus()
    task_engine = FakeTaskEngine(db, bus)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    security = SecurityManager(db, bus, workspace_dir=workspace)
    tools = ToolRegistry(db, task_engine, bus, security)

    names = {item["function"]["name"] for item in tools.definitions()}
    assert "resolve_agent_plan_step" in names
    decision = security.authorize_tool(
        "resolve_agent_plan_step",
        {"task_id": "task-1", "step_index": 1, "resolution": "retry"},
    )
    assert decision.status == "approval_required"
    assert decision.risk_level == "dangerous"



def make_stack(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    bus = EventBus()
    task_engine = TaskEngine(db, bus)
    tools = FakeTools()
    orchestrator = AgentOrchestrator(task_engine, tools, bus)
    return db, task_engine, tools, orchestrator


def make_plan(orchestrator, title):
    return orchestrator.create_plan(title, "Проверка восстановления плана", [
        {"tool": "calculate", "arguments": {"expression": "2+2"}},
    ])


def test_real_task_engine_recovery_requires_step_resolution_then_resumes(tmp_path):
    db, task_engine, tools, orchestrator = make_stack(tmp_path)
    task_id = make_plan(orchestrator, "Восстановление с подтверждением")
    task_engine.start_agent_task(task_id)
    db.save_task_checkpoint(task_id, "agent_plan_step_1", {
        "status": "running", "tool": "calculate", "attempt_id": "interrupted-attempt",
    })

    # Reopening TaskEngine performs the real crash-recovery transition to
    # scheduled + recovery_required, just as application startup does.
    restarted_tasks = TaskEngine(db, EventBus())
    restarted = AgentOrchestrator(restarted_tasks, tools, EventBus())
    interrupted = restarted.execute_plan(task_id)

    assert interrupted["status"] == "interrupted"
    assert db.get_agent_task(task_id)["status"] == "waiting_resource"
    assert db.get_agent_task_payload(task_id)["recovery_required"] is True
    assert tools.calls == []

    resolved = restarted.resolve_interrupted_step(task_id, 1, "retry")
    assert resolved["status"] == "resolved"
    assert "recovery_required" not in db.get_agent_task_payload(task_id)

    result = restarted.execute_plan(task_id)
    assert result["status"] == "completed"
    assert len(tools.calls) == 1


def test_real_task_engine_recovery_before_first_step_is_safe_to_resume(tmp_path):
    db, task_engine, tools, orchestrator = make_stack(tmp_path)
    task_id = make_plan(orchestrator, "Сбой до первого шага")
    task_engine.start_agent_task(task_id)

    # No step checkpoint means the dispatcher never crossed the durable
    # pre-side-effect boundary; the task can be resumed without user review.
    restarted_tasks = TaskEngine(db, EventBus())
    restarted = AgentOrchestrator(restarted_tasks, tools, EventBus())

    result = restarted.execute_plan(task_id)

    assert result["status"] == "completed"
    assert db.get_agent_task(task_id)["status"] == "completed"
    assert "recovery_required" not in db.get_agent_task_payload(task_id)
    assert len(tools.calls) == 1


def test_real_task_engine_recovery_after_final_step_checkpoint_completes_without_replay(tmp_path):
    db, task_engine, tools, orchestrator = make_stack(tmp_path)
    task_id = make_plan(orchestrator, "Сбой после последнего шага")
    task_engine.start_agent_task(task_id)

    # Model the narrow crash window after the final side effect has a durable
    # completed checkpoint but before the task status is committed as completed.
    db.save_task_checkpoint(task_id, "agent_plan_step_1", {
        "status": "completed", "tool": "calculate",
        "result": {"success": True, "result": 4}, "attempt_id": "finished-attempt",
    })

    restarted_tasks = TaskEngine(db, EventBus())
    restarted = AgentOrchestrator(restarted_tasks, tools, EventBus())

    result = restarted.execute_plan(task_id)

    assert result["status"] == "completed"
    assert db.get_agent_task(task_id)["status"] == "completed"
    assert "recovery_required" not in db.get_agent_task_payload(task_id)
    assert tools.calls == []


def test_recovery_event_delivery_acknowledges_waiting_resource_task(tmp_path):
    db, task_engine, _, orchestrator = make_stack(tmp_path)
    task_id = make_plan(orchestrator, "Доставка события восстановления")
    task_engine.start_agent_task(task_id)
    task_engine.set_waiting_resource(task_id)
    event_id = "agent-task-recovered:test-event"
    db.save_agent_task_payload(task_id, "recovery_required", True)
    db.save_agent_task_payload(task_id, "recovery_event_id", event_id)
    db.save_agent_task_payload(task_id, "recovery_event_pending", True)

    assert db.mark_agent_task_recovery_event_delivered(task_id, event_id) is True
    payload = db.get_agent_task_payload(task_id)
    assert payload["recovery_event_pending"] is False
    assert payload["recovery_required"] is True
