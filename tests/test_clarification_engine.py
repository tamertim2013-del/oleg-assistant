from app.core.agent_runtime import AgentRuntime
from app.core.clarification import ClarificationEngine
from app.core.database import Database
from app.core.event_bus import EventBus
from app.core.memory import MemoryManager
from app.core.tool_registry import ToolRegistry


class FakeTaskEngine:
    def __init__(self, db):
        self.db = db

    def create_agent_task(self, title, description="", priority="normal", idempotency_key=None, max_retries=0):
        return self.db.create_agent_task(title, description, priority, idempotency_key=idempotency_key, max_retries=max_retries)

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


def test_material_request_without_style_returns_clarification():
    result = ClarificationEngine.inspect([{"role": "user", "content": "Подготовь статью о глобальном потеплении"}])
    assert result["status"] == "question"
    assert result["question"].startswith(ClarificationEngine.QUESTION_PREFIX)
    assert "1. Научно-популярный" in result["question"]
    assert "5. Академический" in result["question"]


def test_explicit_style_does_not_trigger_clarification():
    result = ClarificationEngine.inspect([{"role": "user", "content": "Подготовь научно-популярную статью о глобальном потеплении"}])
    assert result is None


def test_clarification_answer_restores_original_goal_and_maps_option():
    result = ClarificationEngine.inspect([
        {"role": "user", "content": "Подготовь статью о глобальном потеплении"},
        {"role": "assistant", "content": ClarificationEngine.QUESTION_PREFIX + "\nКакой стиль выбрать?"},
        {"role": "user", "content": "2"},
    ])
    assert result == {
        "status": "resolved",
        "goal": "Подготовь статью о глобальном потеплении\nВыбранный жанр/стиль: аналитический",
    }


def test_clarification_can_be_cancelled():
    result = ClarificationEngine.inspect([
        {"role": "user", "content": "Напиши доклад о робототехнике"},
        {"role": "assistant", "content": ClarificationEngine.QUESTION_PREFIX + "\nКакой стиль выбрать?"},
        {"role": "user", "content": "Отмена"},
    ])
    assert result == {"status": "cancelled"}


def test_runtime_asks_before_calling_model_or_tools(tmp_path):
    runtime = AgentRuntime(MemoryManager(Database(tmp_path / "oleg.sqlite3")))

    class MustNotCallModel:
        def chat(self, model, messages):
            raise AssertionError("Clarification must happen before model inference")

        def chat_with_tools(self, model, messages, tools, options=None):
            raise AssertionError("Clarification must happen before tool execution")

    answer = runtime.run(
        "qwen2.5:7b",
        [{"role": "user", "content": "Подготовь статью о глобальном потеплении"}],
        client=MustNotCallModel(),
    )
    assert answer.startswith(ClarificationEngine.QUESTION_PREFIX)


def test_runtime_resumes_original_request_after_user_selects_style(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    bus = EventBus()
    registry = ToolRegistry(db, FakeTaskEngine(db), bus)
    runtime = AgentRuntime(MemoryManager(db), registry, bus)

    class PlanClient:
        def __init__(self):
            self.latest_user_message = None

        def chat_with_tools(self, model, messages, tools, options=None):
            self.latest_user_message = next(
                str(item["content"]) for item in reversed(messages) if item.get("role") == "user"
            )
            return {"message": {"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "create_agent_plan", "arguments": {
                    "title": "Проверка продолжения после уточнения",
                    "goal": "Проверить выбранный стиль",
                    "steps": [{"tool": "calculate", "arguments": {"expression": "6*7"}}],
                }}}
            ]}}

    client = PlanClient()
    answer = runtime.run(
        "qwen2.5:7b",
        [
            {"role": "system", "content": "System prompt"},
            {"role": "user", "content": "Подготовь статью о глобальном потеплении"},
            {"role": "assistant", "content": ClarificationEngine.QUESTION_PREFIX + "\nКакой стиль выбрать?"},
            {"role": "user", "content": "2"},
        ],
        client=client,
    )

    assert client.latest_user_message is not None
    assert "Подготовь статью о глобальном потеплении" in client.latest_user_message
    assert "Выбранный жанр/стиль: аналитический" in client.latest_user_message
    assert "42" in answer
    assert db.list_agent_tasks()[0]["status"] == "completed"


def test_clarification_session_survives_restart_and_resolves_original_goal(tmp_path):
    db_path = tmp_path / "oleg.sqlite3"
    db = Database(db_path)
    conversation_id = db.create_conversation("Уточнение")
    db.add_message(conversation_id, "user", "Подготовь статью о робототехнике")
    runtime = AgentRuntime(MemoryManager(db))

    class MustNotCallModel:
        def chat(self, model, messages):
            raise AssertionError("Clarification must happen before model inference")

        def chat_with_tools(self, model, messages, tools, options=None):
            raise AssertionError("Clarification must happen before tool execution")

    question = runtime.run(
        "qwen2.5:7b", db.get_messages(conversation_id),
        client=MustNotCallModel(), conversation_id=conversation_id,
    )
    assert question.startswith(ClarificationEngine.QUESTION_PREFIX)
    db.add_message(conversation_id, "assistant", question)
    db.add_message(conversation_id, "user", "2")

    reopened = Database(db_path)
    session = reopened.get_clarification_session(conversation_id)
    assert session["status"] == "pending"
    assert session["original_goal"] == "Подготовь статью о робототехнике"
    assert session["question"] == question

    bus = EventBus()
    registry = ToolRegistry(reopened, FakeTaskEngine(reopened), bus)
    resumed_runtime = AgentRuntime(MemoryManager(reopened), registry, bus)

    class PlanClient:
        def __init__(self):
            self.latest_user_message = ""

        def chat_with_tools(self, model, messages, tools, options=None):
            self.latest_user_message = next(
                str(item["content"]) for item in reversed(messages) if item.get("role") == "user"
            )
            return {"message": {"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "create_agent_plan", "arguments": {
                    "title": "План после перезапуска",
                    "goal": "Проверка сохранённого уточнения",
                    "steps": [{"tool": "calculate", "arguments": {"expression": "6*7"}}],
                }}}
            ]}}

    client = PlanClient()
    answer = resumed_runtime.run(
        "qwen2.5:7b",
        [{"role": "system", "content": "System prompt"}] + reopened.get_messages(conversation_id),
        client=client,
        conversation_id=conversation_id,
    )

    assert "Подготовь статью о робототехнике" in client.latest_user_message
    assert "Выбранный жанр/стиль: аналитический" in client.latest_user_message
    assert "42" in answer
    assert reopened.get_clarification_session(conversation_id)["status"] == "resolved"


def test_clarification_session_can_be_cancelled_after_restart(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    conversation_id = db.create_conversation("Отмена уточнения")
    db.save_clarification_session(
        conversation_id,
        "Напиши доклад о робототехнике",
        ClarificationEngine.QUESTION_PREFIX + "\\nКакой стиль выбрать?",
    )
    runtime = AgentRuntime(MemoryManager(Database(db.db_path)))

    class MustNotCallModel:
        def chat(self, model, messages):
            raise AssertionError("Cancelled clarification must not call model inference")

        def chat_with_tools(self, model, messages, tools, options=None):
            raise AssertionError("Cancelled clarification must not call tools")

    answer = runtime.run(
        "qwen2.5:7b",
        [{"role": "user", "content": "Отмена"}],
        client=MustNotCallModel(),
        conversation_id=conversation_id,
    )

    assert "отменил" in answer.lower()
    assert Database(db.db_path).get_clarification_session(conversation_id)["status"] == "cancelled"
