from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, TYPE_CHECKING
from uuid import uuid4

from .models import utc_now
if TYPE_CHECKING:
    from .workflow_store import WorkflowStore


class WorkflowState(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class StepState(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True, slots=True)
class StepDefinition:
    step_id: str
    name: str
    depends_on: tuple[str, ...] = ()
    max_attempts: int = 1
    retry_delay_seconds: float = 0.0
    idempotency_key: str | None = None
    requires_approval: bool = False


@dataclass(frozen=True, slots=True)
class WorkflowPlan:
    steps: tuple[StepDefinition, ...]
    workflow_id: str = field(default_factory=lambda: str(uuid4()))
    name: str = "Workflow"


@dataclass(frozen=True, slots=True)
class StepContext:
    workflow_id: str
    step_id: str
    attempt: int
    idempotency_key: str
    completed_outputs: Mapping[str, Any]


StepExecutor = Callable[[StepDefinition, StepContext], Awaitable[Any]]


class WorkflowValidationError(ValueError):
    pass


class WorkflowEngine:
    """Checkpointed DAG executor. Completed steps are not rerun on resume."""

    def __init__(self, store: WorkflowStore) -> None:
        self.store = store
        self._cancel_events: dict[str, asyncio.Event] = {}

    @staticmethod
    def topological_order(plan: WorkflowPlan) -> tuple[StepDefinition, ...]:
        by_id = {step.step_id: step for step in plan.steps}
        if not plan.workflow_id.strip() or not plan.steps:
            raise WorkflowValidationError("Workflow ID and at least one step are required")
        if len(by_id) != len(plan.steps):
            raise WorkflowValidationError("Step IDs must be unique")
        for step in plan.steps:
            if not step.step_id.strip() or not step.name.strip():
                raise WorkflowValidationError("Every step needs a non-empty ID and name")
            if step.max_attempts < 1 or step.retry_delay_seconds < 0:
                raise WorkflowValidationError("Retry settings must be non-negative and max_attempts >= 1")
            missing = set(step.depends_on) - by_id.keys()
            if missing:
                raise WorkflowValidationError(f"Unknown dependencies for {step.step_id}: {sorted(missing)}")
            if step.step_id in step.depends_on:
                raise WorkflowValidationError(f"Step cannot depend on itself: {step.step_id}")
        pending = {step.step_id: set(step.depends_on) for step in plan.steps}
        ordered: list[StepDefinition] = []
        while pending:
            ready = [step_id for step_id, deps in pending.items() if not deps]
            if not ready:
                raise WorkflowValidationError("Workflow contains a dependency cycle")
            for step_id in ready:
                ordered.append(by_id[step_id])
                pending.pop(step_id)
                for deps in pending.values():
                    deps.discard(step_id)
        return tuple(ordered)

    async def cancel(self, workflow_id: str) -> None:
        event = self._cancel_events.get(workflow_id)
        if event is not None:
            event.set()

    async def resume(
        self, workflow_id: str, executor: StepExecutor, *, approved_steps: frozenset[str] = frozenset()
    ) -> WorkflowState:
        plan = self.store.load_plan(workflow_id)
        return await self.run(plan, executor, approved_steps=approved_steps)

    async def run(
        self, plan: WorkflowPlan, executor: StepExecutor, *, approved_steps: frozenset[str] = frozenset()
    ) -> WorkflowState:
        ordered = self.topological_order(plan)
        self.store.create_or_load(plan)
        cancel_event = self._cancel_events.setdefault(plan.workflow_id, asyncio.Event())
        self.store.set_workflow_state(plan.workflow_id, WorkflowState.RUNNING)
        outputs = self.store.completed_outputs(plan.workflow_id)

        for step in ordered:
            if step.step_id in outputs:
                continue
            if cancel_event.is_set():
                self.store.set_step_state(plan.workflow_id, step.step_id, StepState.CANCELLED, error="Cancelled by user")
                self.store.set_workflow_state(plan.workflow_id, WorkflowState.CANCELLED)
                return WorkflowState.CANCELLED
            if step.requires_approval and step.step_id not in approved_steps:
                self.store.set_workflow_state(plan.workflow_id, WorkflowState.WAITING_APPROVAL)
                return WorkflowState.WAITING_APPROVAL

            previous_attempts = self.store.step_attempts(plan.workflow_id, step.step_id)
            success = False
            while previous_attempts < step.max_attempts:
                if cancel_event.is_set():
                    self.store.set_step_state(plan.workflow_id, step.step_id, StepState.CANCELLED, error="Cancelled by user")
                    self.store.set_workflow_state(plan.workflow_id, WorkflowState.CANCELLED)
                    return WorkflowState.CANCELLED
                attempt = self.store.start_step(plan.workflow_id, step.step_id)
                context = StepContext(
                    workflow_id=plan.workflow_id,
                    step_id=step.step_id,
                    attempt=attempt,
                    idempotency_key=step.idempotency_key or f"{plan.workflow_id}:{step.step_id}",
                    completed_outputs=dict(outputs),
                )
                try:
                    result = await executor(step, context)
                    json.dumps(result, ensure_ascii=False)
                    self.store.complete_step(plan.workflow_id, step.step_id, result)
                    outputs[step.step_id] = result
                    success = True
                    break
                except asyncio.CancelledError:
                    self.store.set_step_state(plan.workflow_id, step.step_id, StepState.CANCELLED, error="Execution cancelled")
                    self.store.set_workflow_state(plan.workflow_id, WorkflowState.CANCELLED)
                    raise
                except Exception as exc:  # noqa: BLE001 - persisted for recovery/diagnostics
                    self.store.set_step_state(plan.workflow_id, step.step_id, StepState.FAILED, error=f"{type(exc).__name__}: {exc}")
                    previous_attempts = attempt
                    if previous_attempts < step.max_attempts and step.retry_delay_seconds:
                        try:
                            await asyncio.wait_for(cancel_event.wait(), timeout=step.retry_delay_seconds)
                        except TimeoutError:
                            pass
            if not success:
                self.store.set_workflow_state(plan.workflow_id, WorkflowState.FAILED)
                return WorkflowState.FAILED

        self.store.set_workflow_state(plan.workflow_id, WorkflowState.COMPLETED)
        return WorkflowState.COMPLETED
