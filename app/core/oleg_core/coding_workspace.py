from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import tempfile
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, ClassVar

from .models import ActionRisk, ToolSpec
from .tool_broker import ToolContext, ToolRegistry


class WorkspaceViolation(ValueError):
    """Raised when a coding operation escapes its configured workspace."""


class CodingWorkspace:
    """Workspace-scoped coding tools with path guards, checkpoints and audited execution."""

    EXCLUDED_DIRS: ClassVar[set[str]] = {".git", ".oleg", ".venv", "venv", "__pycache__", "node_modules", ".pytest_cache"}
    SENSITIVE_NAMES: ClassVar[set[str]] = {".env", ".env.local", ".env.production", "credentials.json", "secrets.json", "id_rsa", "id_ed25519"}
    SENSITIVE_SUFFIXES: ClassVar[set[str]] = {".pem", ".pfx", ".p12", ".key"}
    PROTECTED_DIRS: ClassVar[set[str]] = {".git", ".oleg", ".venv", "venv", "node_modules"}
    CHECK_COMMANDS: ClassVar[set[tuple[str, ...]]] = {
        ("python", "-m", "pytest"),
        ("py", "-3.12", "-m", "pytest"),
        ("python", "-m", "ruff", "check"),
        ("ruff", "check"),
        ("node", "--check"),
        ("python", "-m", "compileall"),
    }

    def __init__(
        self,
        root: str | Path,
        *,
        max_read_bytes: int = 1_000_000,
        max_search_files: int = 5000,
        command_timeout: float = 120.0,
    ) -> None:
        self.root = Path(root).expanduser().resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError("Workspace root must be a directory")
        if max_read_bytes < 1 or max_search_files < 1 or command_timeout <= 0:
            raise ValueError("Workspace limits must be positive")
        self.max_read_bytes = max_read_bytes
        self.max_search_files = max_search_files
        self.command_timeout = command_timeout
        self.checkpoint_dir = self.root / ".oleg" / "checkpoints"

    def resolve(self, relative_path: str, *, allow_root: bool = False) -> Path:
        if not isinstance(relative_path, str) or not relative_path.strip():
            raise WorkspaceViolation("A non-empty workspace-relative path is required")
        candidate = Path(relative_path)
        if candidate.is_absolute():
            raise WorkspaceViolation("Absolute paths are not accepted")
        resolved = (self.root / candidate).resolve(strict=False)
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise WorkspaceViolation("Path escapes the configured workspace") from exc
        if not allow_root and resolved == self.root:
            raise WorkspaceViolation("The workspace root itself is not a file")
        return resolved

    @classmethod
    def _is_sensitive(cls, path: Path) -> bool:
        name = path.name.casefold()
        return name in cls.SENSITIVE_NAMES or name.startswith(".env.") or path.suffix.casefold() in cls.SENSITIVE_SUFFIXES

    def _is_protected(self, path: Path) -> bool:
        return any(part.casefold() in self.PROTECTED_DIRS for part in path.relative_to(self.root).parts)

    def read_file(self, relative_path: str) -> dict[str, Any]:
        path = self.resolve(relative_path)
        if self._is_protected(path):
            raise WorkspaceViolation("Internal and dependency directories are not readable through coding tools")
        if self._is_sensitive(path):
            raise WorkspaceViolation("Reading credential and private-key files is blocked")
        if not path.is_file():
            raise FileNotFoundError(relative_path)
        size = path.stat().st_size
        if size > self.max_read_bytes:
            raise WorkspaceViolation(f"File exceeds read limit ({self.max_read_bytes} bytes)")
        return {
            "path": path.relative_to(self.root).as_posix(),
            "content": path.read_text(encoding="utf-8"),
            "size_bytes": size,
        }

    def list_files(self, relative_path: str = ".", *, limit: int = 500) -> dict[str, Any]:
        base = self.root if relative_path == "." else self.resolve(relative_path, allow_root=True)
        if not base.is_dir():
            raise NotADirectoryError(relative_path)
        if not 1 <= limit <= 10000:
            raise ValueError("limit must be between 1 and 10000")
        files: list[str] = []
        for current, dirs, names in os.walk(base, followlinks=False):
            dirs[:] = sorted(d for d in dirs if d not in self.EXCLUDED_DIRS)
            for name in sorted(names):
                item = Path(current) / name
                if item.is_symlink():
                    continue
                files.append(item.relative_to(self.root).as_posix())
                if len(files) >= limit:
                    return {"files": files, "truncated": True}
        return {"files": files, "truncated": False}

    def search_text(self, query: str, relative_path: str = ".", *, limit: int = 100) -> dict[str, Any]:
        if not query:
            raise ValueError("Search query cannot be empty")
        if not 1 <= limit <= 10000:
            raise ValueError("limit must be between 1 and 10000")
        base = self.root if relative_path == "." else self.resolve(relative_path, allow_root=True)
        matches: list[dict[str, Any]] = []
        scanned = 0
        for current, dirs, names in os.walk(base, followlinks=False):
            dirs[:] = sorted(d for d in dirs if d not in self.EXCLUDED_DIRS)
            for name in sorted(names):
                path = Path(current) / name
                if path.is_symlink() or not path.is_file() or self._is_sensitive(path):
                    continue
                scanned += 1
                if scanned > self.max_search_files:
                    return {"matches": matches, "truncated": True, "scanned_files": scanned - 1}
                try:
                    if path.stat().st_size > self.max_read_bytes:
                        continue
                    lines = path.read_text(encoding="utf-8").splitlines()
                except (OSError, UnicodeError):
                    continue
                for number, line in enumerate(lines, 1):
                    if query.casefold() in line.casefold():
                        matches.append({
                            "path": path.relative_to(self.root).as_posix(),
                            "line": number,
                            "text": line[:1000],
                        })
                        if len(matches) >= limit:
                            return {"matches": matches, "truncated": True, "scanned_files": scanned}
        return {"matches": matches, "truncated": False, "scanned_files": scanned}

    def write_file(self, relative_path: str, content: str) -> dict[str, Any]:
        path = self.resolve(relative_path)
        if self._is_protected(path):
            raise WorkspaceViolation("Internal and dependency directories are protected from writes")
        if self._is_sensitive(path):
            raise WorkspaceViolation("Writing credential and private-key files is blocked")
        if not isinstance(content, str):
            raise TypeError("File content must be text")
        path.parent.mkdir(parents=True, exist_ok=True)
        backup = None
        if path.exists():
            if not path.is_file():
                raise WorkspaceViolation("Target exists and is not a regular file")
            stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
            backup_path = self.checkpoint_dir / stamp / path.relative_to(self.root)
            backup_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, backup_path)
            backup = backup_path.relative_to(self.root).as_posix()
        encoded = content.encode("utf-8")
        fd, temp_name = tempfile.mkstemp(prefix=".oleg-write-", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_name, path)
        except BaseException:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass
            raise
        return {
            "path": path.relative_to(self.root).as_posix(),
            "size_bytes": len(encoded),
            "backup": backup,
        }

    async def run_check(self, argv: list[str], *, timeout: float | None = None) -> dict[str, Any]:
        if not argv or not all(isinstance(arg, str) for arg in argv):
            raise ValueError("Command must be a non-empty argv list")
        if not any(tuple(argv[:len(prefix)]) == prefix for prefix in self.CHECK_COMMANDS):
            raise WorkspaceViolation("Command is not in the non-interactive check allowlist")
        return await self._run(argv, timeout=timeout)

    async def run_command(self, argv: list[str], *, timeout: float | None = None) -> dict[str, Any]:
        if not argv or not all(isinstance(arg, str) for arg in argv):
            raise ValueError("Command must be a non-empty argv list")
        return await self._run(argv, timeout=timeout)

    async def _run(self, argv: list[str], *, timeout: float | None = None) -> dict[str, Any]:
        duration = min(timeout or self.command_timeout, self.command_timeout)
        if duration <= 0:
            raise ValueError("Command timeout must be positive")

        def invoke() -> dict[str, Any]:
            result = subprocess.run(
                argv,
                cwd=self.root,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=duration,
                shell=False,
                check=False,
            )
            return {
                "argv": argv,
                "returncode": result.returncode,
                "stdout": result.stdout[-30000:],
                "stderr": result.stderr[-30000:],
                "timed_out": False,
            }

        try:
            return await asyncio.to_thread(invoke)
        except subprocess.TimeoutExpired as exc:
            return {
                "argv": argv,
                "returncode": None,
                "stdout": str(exc.stdout or "")[-30000:],
                "stderr": str(exc.stderr or "")[-30000:],
                "timed_out": True,
            }


def register_coding_tools(registry: ToolRegistry, workspace: CodingWorkspace) -> None:
    """Register coding tools; all calls still pass through ToolBroker policy and audit."""

    async def read_file(args: Mapping[str, Any], _: ToolContext) -> Any:
        return workspace.read_file(str(args["path"]))

    async def list_files(args: Mapping[str, Any], _: ToolContext) -> Any:
        return workspace.list_files(str(args.get("path", ".")), limit=min(int(args.get("limit", 100)), 100))

    async def search_text(args: Mapping[str, Any], _: ToolContext) -> Any:
        return workspace.search_text(
            str(args["query"]), str(args.get("path", ".")), limit=min(int(args.get("limit", 50)), 50)
        )

    async def write_file(args: Mapping[str, Any], _: ToolContext) -> Any:
        return workspace.write_file(str(args["path"]), str(args["content"]))

    async def run_check(args: Mapping[str, Any], _: ToolContext) -> Any:
        return await workspace.run_check(list(args["argv"]), timeout=args.get("timeout"))

    async def run_command(args: Mapping[str, Any], _: ToolContext) -> Any:
        return await workspace.run_command(list(args["argv"]), timeout=args.get("timeout"))

    specs_and_handlers = (
        (ToolSpec("code.read_file", "Read a UTF-8 file inside the coding workspace", "code.read"), read_file),
        (ToolSpec("code.list_files", "List files inside the coding workspace", "code.read"), list_files),
        (ToolSpec("code.search_text", "Search text inside the coding workspace", "code.read"), search_text),
        (ToolSpec("code.write_file", "Atomically write a file with a checkpoint backup", "code.write", ActionRisk.WRITE), write_file),
        (ToolSpec("code.run_check", "Run allowlisted tests, lint and syntax checks", "code.check", ActionRisk.WRITE), run_check),
        (ToolSpec("code.run_command", "Run an arbitrary argv command in the workspace", "code.command", ActionRisk.WRITE, requires_approval=True), run_command),
    )
    for spec, handler in specs_and_handlers:
        registry.register(spec, handler)
