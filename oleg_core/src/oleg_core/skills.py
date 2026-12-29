from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from .models import ActionRisk
from .tool_broker import ToolBroker, ToolRegistry
from .workflow import StepContext, StepDefinition, WorkflowEngine, WorkflowPlan, WorkflowState


@dataclass(frozen=True, slots=True)
class SkillStep:
    step_id: str
    tool_name: str
    arguments: dict[str, Any]
    depends_on: tuple[str, ...] = ()
    max_attempts: int = 1
    requires_approval: bool = False


@dataclass(frozen=True, slots=True)
class SkillManifest:
    name: str
    version: str
    description: str
    steps: tuple[SkillStep, ...]


class SkillRegistry:
    """Declarative skills only: a skill can call registered tools, never execute source code."""

    def __init__(self, tools: ToolRegistry) -> None:
        self.tools = tools
        self._skills: dict[str, SkillManifest] = {}

    def register(self, manifest: SkillManifest) -> None:
        if not manifest.name.strip() or not manifest.version.strip() or not manifest.steps:
            raise ValueError("Skill name, version and at least one step are required")
        if manifest.name in self._skills:
            raise ValueError(f"Skill already registered: {manifest.name}")
        step_ids = {step.step_id for step in manifest.steps}
        if len(step_ids) != len(manifest.steps):
            raise ValueError("Skill step IDs must be unique")
        for step in manifest.steps:
            if self.tools.get(step.tool_name) is None:
                raise ValueError(f"Skill references unknown tool: {step.tool_name}")
            if set(step.depends_on) - step_ids:
                raise ValueError(f"Skill step {step.step_id} has unknown dependencies")
            if step.max_attempts < 1:
                raise ValueError("Skill max_attempts must be at least one")
        self._skills[manifest.name] = manifest

    def get(self, name: str) -> SkillManifest | None:
        return self._skills.get(name)

    def list(self) -> tuple[SkillManifest, ...]:
        return tuple(self._skills.values())


class SkillRunner:
    def __init__(self, registry: SkillRegistry, broker: ToolBroker, workflows: WorkflowEngine) -> None:
        self.registry = registry
        self.broker = broker
        self.workflows = workflows

    async def run(
        self, skill_name: str, inputs: dict[str, Any], *,
        granted_capabilities: frozenset[str], workflow_id: str | None = None,
        approved_steps: frozenset[str] = frozenset(),
    ) -> tuple[str, WorkflowState]:
        manifest = self.registry.get(skill_name)
        if manifest is None:
            raise KeyError(skill_name)
        by_id = {step.step_id: step for step in manifest.steps}
        definitions = []
        for step in manifest.steps:
            registered = self.registry.tools.get(step.tool_name)
            assert registered is not None
            spec, _ = registered
            needs_approval = step.requires_approval or spec.requires_approval or spec.risk in {
                ActionRisk.EXTERNAL, ActionRisk.DESTRUCTIVE,
            }
            definitions.append(StepDefinition(
                step_id=step.step_id, name=step.tool_name, depends_on=step.depends_on,
                max_attempts=step.max_attempts, requires_approval=needs_approval,
            ))
        plan = WorkflowPlan(
            workflow_id=workflow_id or str(uuid4()), name=f"{manifest.name}@{manifest.version}",
            steps=tuple(definitions),
        )

        async def execute(definition: StepDefinition, context: StepContext) -> Any:
            skill_step = by_id[definition.step_id]
            args = self._resolve(skill_step.arguments, inputs, dict(context.completed_outputs))
            result = await self.broker.execute(
                skill_step.tool_name, args, granted_capabilities=granted_capabilities,
                approval_granted=definition.step_id in approved_steps,
                correlation_id=context.workflow_id, idempotency_key=context.idempotency_key,
            )
            if not result.ok:
                raise PermissionError(result.error or "Tool execution denied")
            return result.output

        state = await self.workflows.run(plan, execute, approved_steps=approved_steps)
        return plan.workflow_id, state

    @classmethod
    def _resolve(cls, value: Any, inputs: dict[str, Any], outputs: dict[str, Any]) -> Any:
        if isinstance(value, dict):
            if set(value) == {"$input"}:
                key = value["$input"]
                if key not in inputs:
                    raise KeyError(f"Missing skill input: {key}")
                return inputs[key]
            if set(value) == {"$step", "path"}:
                step_id = value["$step"]
                if step_id not in outputs:
                    raise KeyError(f"Step output is not available: {step_id}")
                result = outputs[step_id]
                for part in value["path"]:
                    if isinstance(result, dict):
                        result = result[part]
                    elif isinstance(result, (list, tuple)) and isinstance(part, int):
                        result = result[part]
                    else:
                        raise KeyError(f"Invalid output path for step {step_id}: {part}")
                return result
            return {key: cls._resolve(item, inputs, outputs) for key, item in value.items()}
        if isinstance(value, list):
            return [cls._resolve(item, inputs, outputs) for item in value]
        return value
