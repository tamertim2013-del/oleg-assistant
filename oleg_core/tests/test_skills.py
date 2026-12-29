import pytest
from oleg_core.audit_store import AuditStore
from oleg_core.models import ActionRisk, ToolSpec
from oleg_core.policy import PolicyEngine
from oleg_core.skills import SkillManifest, SkillRegistry, SkillRunner, SkillStep
from oleg_core.tool_broker import ToolBroker, ToolRegistry
from oleg_core.workflow import WorkflowEngine, WorkflowState
from oleg_core.workflow_store import WorkflowStore


@pytest.mark.asyncio
async def test_skill_chains_tool_outputs_and_user_inputs(tmp_path):
    tools = ToolRegistry()
    async def first(args, ctx):
        return {"greeting": f"Hello {args['name']}"}
    async def second(args, ctx):
        return {"message": args["text"], "locale": args["locale"]}
    tools.register(ToolSpec("greet", "Create greeting", "text.create"), first)
    tools.register(ToolSpec("format", "Format greeting", "text.format"), second)
    registry = SkillRegistry(tools)
    registry.register(SkillManifest("welcome", "1.0.0", "Welcome flow", (
        SkillStep("one", "greet", {"name": {"$input": "name"}}),
        SkillStep("two", "format", {"text": {"$step": "one", "path": ["greeting"]},
                                      "locale": {"$input": "locale"}}, depends_on=("one",)),
    )))
    workflow_store = WorkflowStore(tmp_path / "w.sqlite3")
    runner = SkillRunner(registry, ToolBroker(tools, PolicyEngine(), AuditStore(tmp_path / "a.sqlite3")),
                         WorkflowEngine(workflow_store))
    workflow_id, state = await runner.run("welcome", {"name": "Oleg", "locale": "ru"},
                                          granted_capabilities=frozenset({"text.create", "text.format"}))
    assert state is WorkflowState.COMPLETED
    assert workflow_store.completed_outputs(workflow_id)["two"] == {
        "message": "Hello Oleg", "locale": "ru"
    }

@pytest.mark.asyncio
async def test_skill_pauses_for_external_approval_then_resumes(tmp_path):
    tools = ToolRegistry()
    sent = []
    async def send(args, ctx):
        sent.append(args["message"])
        return {"sent": True}
    tools.register(ToolSpec("send", "Send message", "message.send", ActionRisk.EXTERNAL), send)
    registry = SkillRegistry(tools)
    registry.register(SkillManifest("send-message", "1", "Send", (
        SkillStep("send", "send", {"message": {"$input": "message"}}),
    )))
    workflows = WorkflowEngine(WorkflowStore(tmp_path / "w.sqlite3"))
    runner = SkillRunner(registry, ToolBroker(tools, PolicyEngine(), AuditStore(tmp_path / "a.sqlite3")), workflows)
    workflow_id, state = await runner.run("send-message", {"message": "hello"},
                                          granted_capabilities=frozenset({"message.send"}))
    assert state is WorkflowState.WAITING_APPROVAL and sent == []
    _, state = await runner.run("send-message", {"message": "hello"},
                                granted_capabilities=frozenset({"message.send"}),
                                workflow_id=workflow_id, approved_steps=frozenset({"send"}))
    assert state is WorkflowState.COMPLETED and sent == ["hello"]

def test_skill_registry_rejects_unknown_tools_and_duplicate_ids():
    tools = ToolRegistry(); registry = SkillRegistry(tools)
    with pytest.raises(ValueError, match="unknown tool"):
        registry.register(SkillManifest("bad", "1", "bad", (SkillStep("a", "missing", {}),)))
    async def handler(args, ctx):
        return None
    tools.register(ToolSpec("noop", "No-op", "test.noop"), handler)
    with pytest.raises(ValueError, match="unique"):
        registry.register(SkillManifest("dupe", "1", "duplicate", (
            SkillStep("a", "noop", {}), SkillStep("a", "noop", {}),
        )))

def test_skill_template_resolution_rejects_missing_input_and_step():
    with pytest.raises(KeyError, match="Missing skill input"):
        SkillRunner._resolve({"$input": "missing"}, {}, {})
    with pytest.raises(KeyError, match="Step output is not available"):
        SkillRunner._resolve({"$step": "missing", "path": ["x"]}, {}, {})
