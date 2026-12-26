from __future__ import annotations

import asyncio
import subprocess
from typing import Any, ClassVar

from .coding_workspace import CodingWorkspace, WorkspaceViolation


class GitWorkspace:
    """Git operations constrained to one workspace; destructive operations are explicit."""

    READ_COMMANDS: ClassVar[set[str]] = {"status", "diff", "log", "branch", "show", "rev-parse"}
    WRITE_COMMANDS: ClassVar[set[str]] = {"switch", "checkout", "add", "commit", "restore", "reset", "merge", "rebase", "cherry-pick"}

    def __init__(self, workspace: CodingWorkspace, *, timeout: float = 45.0) -> None:
        self.workspace = workspace
        self.timeout = timeout

    def _git(self, args: list[str]) -> list[str]:
        if not args or not all(isinstance(x, str) and x for x in args):
            raise ValueError("Git arguments must be a non-empty string list")
        if args[0] not in self.READ_COMMANDS | self.WRITE_COMMANDS:
            raise WorkspaceViolation("Git subcommand is not supported")
        if args[0] in {"-C", "--git-dir", "--work-tree"}:
            raise WorkspaceViolation("Git directory overrides are forbidden")
        return ["git", *args]

    async def _run(self, args: list[str]) -> dict[str, Any]:
        command = self._git(args)

        def invoke() -> dict[str, Any]:
            result = subprocess.run(
                command, cwd=self.workspace.root, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=self.timeout, shell=False, check=False,
            )
            return {"argv": command, "returncode": result.returncode,
                    "stdout": result.stdout[-30000:], "stderr": result.stderr[-30000:]}

        return await asyncio.to_thread(invoke)

    async def status(self) -> dict[str, Any]:
        return await self._run(["status", "--short", "--branch"])

    async def diff(self, *, staged: bool = False, path: str | None = None) -> dict[str, Any]:
        args = ["diff"]
        if staged:
            args.append("--cached")
        if path:
            safe = self.workspace.resolve(path)
            args.extend(["--", safe.relative_to(self.workspace.root).as_posix()])
        return await self._run(args)

    async def log(self, *, limit: int = 20) -> dict[str, Any]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be 1..100")
        return await self._run(["log", f"-{limit}", "--oneline", "--decorate"])

    async def branches(self) -> dict[str, Any]:
        return await self._run(["branch", "--list", "--no-color"])

    async def create_branch(self, name: str) -> dict[str, Any]:
        self._validate_branch(name)
        return await self._run(["switch", "-c", name])

    async def switch_branch(self, name: str) -> dict[str, Any]:
        self._validate_branch(name)
        return await self._run(["switch", name])

    async def stage(self, paths: list[str]) -> dict[str, Any]:
        if not paths or len(paths) > 100:
            raise ValueError("Provide 1..100 paths")
        safe = [self.workspace.resolve(path).relative_to(self.workspace.root).as_posix() for path in paths]
        return await self._run(["add", "--", *safe])

    async def commit(self, message: str) -> dict[str, Any]:
        if not message.strip() or len(message) > 200:
            raise ValueError("Commit message must be 1..200 characters")
        return await self._run(["commit", "-m", message])

    async def restore(self, paths: list[str], *, staged: bool = False) -> dict[str, Any]:
        if not paths:
            raise ValueError("Restore requires explicit paths")
        safe = [self.workspace.resolve(path).relative_to(self.workspace.root).as_posix() for path in paths]
        args = ["restore"]
        if staged:
            args.append("--staged")
        return await self._run([*args, "--", *safe])

    @staticmethod
    def _validate_branch(name: str) -> None:
        if not name or len(name) > 120 or name.startswith("-") or ".." in name:
            raise ValueError("Invalid branch name")
        if any(ch.isspace() for ch in name) or any(ch in name for ch in "~^:?*[\\"):
            raise ValueError("Invalid branch name")
