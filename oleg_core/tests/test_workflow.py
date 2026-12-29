import asyncio
import pytest
from oleg_core.workflow import (
    StepDefinition, StepState, WorkflowEngine, WorkflowPlan, WorkflowState,
    WorkflowValidationError,
)
from oleg_core.workflow_store import WorkflowStore

@pytest.mark.asyncio
async def test_workflow_executes_dag_in_dependency_order(tmp_path):
    store = WorkflowStore(tmp_path / "workflows.sqlite3")
    engine = WorkflowEngine(store)
    plan = WorkflowPlan(name="demo", steps=(
        StepDefinition("a", "First"),
        StepDefinition("b", "Second", depends_on=("a",)),
        StepDefinition("c", "Third", depends_on=("a",)),
        StepDefinition("d", "Join", depends_on=("b", "c")),
    ))
    seen = []
    async def executor(step, context):
        seen.append(step.step_id)
        return {"step": step.step_id, "prior": sorted(context.completed_outputs)}
    assert await engine.run(plan, executor) is WorkflowState.COMPLETED
    assert seen == ["a", "b", "c", "d"]
    assert store.completed_outputs(plan.workflow_id)["d"]["prior"] == ["a", "b", "c"]

@pytest.mark.asyncio
async def test_workflow_retries_then_completes(tmp_path):
    engine = WorkflowEngine(WorkflowStore(tmp_path / "w.sqlite3"))
    plan = WorkflowPlan(steps=(StepDefinition("retry", "Retry", max_attempts=3),))
    calls = 0
    async def executor(step, context):
        nonlocal calls
        calls += 1
        if calls < 3:
            raise RuntimeError("temporary")
        assert context.attempt == 3
        return "ok"
    assert await engine.run(plan, executor) is WorkflowState.COMPLETED
    assert calls == 3

@pytest.mark.asyncio
async def test_workflow_resume_skips_completed_steps(tmp_path):
    store = WorkflowStore(tmp_path / "w.sqlite3")
    engine = WorkflowEngine(store)
    plan = WorkflowPlan(steps=(StepDefinition("a", "A"), StepDefinition("b", "B", depends_on=("a",), max_attempts=2)))
    calls = []
    async def first_run(step, context):
        calls.append(step.step_id)
        if step.step_id == "b":
            raise asyncio.CancelledError()
        return {"ok": True}
    with pytest.raises(asyncio.CancelledError):
        await engine.run(plan, first_run)
    assert store.workflow_state(plan.workflow_id) is WorkflowState.CANCELLED
    async def second_run(step, context):
        calls.append(step.step_id)
        assert "a" in context.completed_outputs
        return {"resumed": True}
    restarted_engine = WorkflowEngine(store)
    assert await restarted_engine.resume(plan.workflow_id, second_run) is WorkflowState.COMPLETED
    assert calls == ["a", "b", "b"]

@pytest.mark.asyncio
async def test_workflow_pauses_before_step_requiring_approval(tmp_path):
    store = WorkflowStore(tmp_path / "w.sqlite3")
    engine = WorkflowEngine(store)
    plan = WorkflowPlan(steps=(StepDefinition("external", "External", requires_approval=True),))
    async def executor(step, context):
        raise AssertionError("must not execute before approval")
    assert await engine.run(plan, executor) is WorkflowState.WAITING_APPROVAL
    assert store.step_state(plan.workflow_id, "external") is StepState.PENDING
    async def approved_executor(step, context):
        return {"approved": True}
    assert await engine.resume(plan.workflow_id, approved_executor, approved_steps=frozenset({"external"})) is WorkflowState.COMPLETED

def test_workflow_rejects_cycles_and_unknown_dependencies():
    with pytest.raises(WorkflowValidationError, match="cycle"):
        WorkflowEngine.topological_order(WorkflowPlan(steps=(
            StepDefinition("a", "A", depends_on=("b",)),
            StepDefinition("b", "B", depends_on=("a",)),
        )))
    with pytest.raises(WorkflowValidationError, match="Unknown dependencies"):
        WorkflowEngine.topological_order(WorkflowPlan(steps=(StepDefinition("a", "A", depends_on=("missing",)),)))
