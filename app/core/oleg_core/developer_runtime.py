from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .audit_store import AuditStore
from .coding_agent import CodingAgent
from .coding_session_store import CodingSessionStore
from .coding_team import CodingTeam, CodingTeamResult
from .coding_workspace import CodingWorkspace, register_coding_tools
from .developer_tools import register_developer_tools
from .hooks import HookRegistry
from .model_runtime import ModelRouter
from .policy import PolicyEngine
from .skills import SkillRegistry, SkillRunner
from .tool_broker import ToolBroker, ToolRegistry
from .workflow import WorkflowEngine
from .workflow_store import WorkflowStore


@dataclass(slots=True)
class DeveloperRuntime:
    """Ready-to-use coding runtime for one explicitly selected project workspace."""

    workspace: CodingWorkspace
    registry: ToolRegistry
    broker: ToolBroker
    coder: CodingAgent
    team: CodingTeam
    session_store: CodingSessionStore
    hooks: HookRegistry
    skill_registry: SkillRegistry
    skill_runner: SkillRunner
    workflow_store: WorkflowStore

    @classmethod
    def create(
        cls,
        root: str | Path,
        router: ModelRouter,
        *,
        max_steps: int = 40,
        output_tokens: int = 1800,
    ) -> DeveloperRuntime:
        workspace = CodingWorkspace(root)
        registry = ToolRegistry()
        register_coding_tools(registry, workspace)
        register_developer_tools(registry, workspace)
        audit_dir = workspace.root / ".oleg"
        audit_dir.mkdir(parents=True, exist_ok=True)
        hooks = HookRegistry()
        broker = ToolBroker(registry, PolicyEngine(), AuditStore(audit_dir / "audit.sqlite3"), hooks)
        session_store = CodingSessionStore(audit_dir / "coding_sessions.sqlite3")
        coder = CodingAgent(router, broker, max_steps=max_steps, output_tokens=output_tokens,
                            session_store=session_store)
        team = CodingTeam(router, coder)
        workflow_store = WorkflowStore(audit_dir / "workflows.sqlite3")
        workflows = WorkflowEngine(workflow_store)
        skill_registry = SkillRegistry(registry)
        skill_runner = SkillRunner(skill_registry, broker, workflows)
        return cls(workspace, registry, broker, coder, team, session_store, hooks,
                   skill_registry, skill_runner, workflow_store)

    def inventory(self, *, limit: int = 250) -> str:
        listing = self.workspace.list_files(".", limit=min(max(limit, 1), 250))
        lines = listing["files"]
        suffix = "\n[truncated]" if listing["truncated"] else ""
        return "\n".join(lines) + suffix

    async def run_task(
        self,
        task: str,
        *,
        capabilities: frozenset[str] | None = None,
    ) -> CodingTeamResult:
        grants = capabilities or frozenset({
            "code.read", "code.write", "code.check", "git.read",
        })
        return await self.team.run(
            task, capabilities=grants, workspace_inventory=self.inventory()
        )
