from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .code_intelligence import CodeIntelligence
from .coding_workspace import CodingWorkspace
from .git_workspace import GitWorkspace
from .models import ActionRisk, ToolSpec
from .sandbox import DockerSandbox
from .tool_broker import ToolContext, ToolRegistry


def register_developer_tools(
    registry: ToolRegistry, workspace: CodingWorkspace
) -> None:
    """Register Git and static code intelligence tools behind ToolBroker policy."""
    git = GitWorkspace(workspace)
    intelligence = CodeIntelligence(workspace)
    sandbox = DockerSandbox(workspace.root)

    async def status(_: Mapping[str, Any], __: ToolContext) -> Any:
        return await git.status()

    async def diff(args: Mapping[str, Any], _: ToolContext) -> Any:
        return await git.diff(staged=bool(args.get("staged", False)), path=args.get("path"))

    async def log(args: Mapping[str, Any], _: ToolContext) -> Any:
        return await git.log(limit=min(int(args.get("limit", 20)), 100))

    async def branches(_: Mapping[str, Any], __: ToolContext) -> Any:
        return await git.branches()

    async def create_branch(args: Mapping[str, Any], _: ToolContext) -> Any:
        return await git.create_branch(str(args["name"]))

    async def switch_branch(args: Mapping[str, Any], _: ToolContext) -> Any:
        return await git.switch_branch(str(args["name"]))

    async def stage(args: Mapping[str, Any], _: ToolContext) -> Any:
        return await git.stage(list(args["paths"]))

    async def commit(args: Mapping[str, Any], _: ToolContext) -> Any:
        return await git.commit(str(args["message"]))

    async def restore(args: Mapping[str, Any], _: ToolContext) -> Any:
        return await git.restore(list(args["paths"]), staged=bool(args.get("staged", False)))

    async def sandbox_status(_: Mapping[str, Any], __: ToolContext) -> Any:
        return await sandbox.available()

    async def sandbox_run(args: Mapping[str, Any], _: ToolContext) -> Any:
        return await sandbox.run(
            list(args["argv"]), runtime=str(args.get("runtime", "python")),
            timeout=args.get("timeout"),
        )

    async def analyze(args: Mapping[str, Any], _: ToolContext) -> Any:
        return intelligence.analyze_python(str(args["path"]))

    async def index(args: Mapping[str, Any], _: ToolContext) -> Any:
        return intelligence.index(str(args.get("path", ".")), limit=min(int(args.get("limit", 1000)), 2000))

    async def references(args: Mapping[str, Any], _: ToolContext) -> Any:
        return intelligence.find_references(str(args["symbol"]), str(args.get("path", ".")))

    tools = (
        (ToolSpec("git.status", "Show workspace Git status", "git.read"), status),
        (ToolSpec("git.diff", "Show workspace Git diff", "git.read"), diff),
        (ToolSpec("git.log", "Show recent workspace commits", "git.read"), log),
        (ToolSpec("git.branches", "List local branches", "git.read"), branches),
        (ToolSpec("git.create_branch", "Create a local branch", "git.write", ActionRisk.WRITE, True), create_branch),
        (ToolSpec("git.switch_branch", "Switch local branch", "git.write", ActionRisk.WRITE, True), switch_branch),
        (ToolSpec("git.stage", "Stage explicit workspace paths", "git.write", ActionRisk.WRITE, True), stage),
        (ToolSpec("git.commit", "Create a local commit", "git.write", ActionRisk.WRITE, True), commit),
        (ToolSpec("git.restore", "Restore explicit paths from Git", "git.write", ActionRisk.DESTRUCTIVE, True), restore),
        (ToolSpec("code.sandbox_status", "Check whether isolated Docker execution is available", "code.read"), sandbox_status),
        (ToolSpec("code.run_sandboxed", "Run a command in a disposable network-isolated container", "code.sandbox", ActionRisk.WRITE, True), sandbox_run),
        (ToolSpec("code.analyze_python", "Extract Python symbols, imports and syntax diagnostics", "code.read"), analyze),
        (ToolSpec("code.index_symbols", "Build a lightweight Python symbol index", "code.read"), index),
        (ToolSpec("code.find_references", "Find textual references to a symbol", "code.read"), references),
    )
    for spec, handler in tools:
        registry.register(spec, handler)
