from __future__ import annotations

import asyncio
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar


class SandboxUnavailable(RuntimeError):
    """Raised when the isolated execution backend is not installed or ready."""


@dataclass(frozen=True, slots=True)
class SandboxLimits:
    memory: str = "2g"
    cpus: str = "2"
    pids: int = 128
    timeout_seconds: float = 180.0
    output_limit: int = 30_000


class DockerSandbox:
    """Run project checks in a disposable, network-isolated Docker container."""

    IMAGES: ClassVar[dict[str, str]] = {
        "python": "python:3.12-slim",
        "node": "node:22-slim",
    }
    EXECUTABLES: ClassVar[set[str]] = {
        "python", "python3", "pytest", "ruff", "node", "npm", "npx",
    }

    def __init__(
        self,
        workspace: str | Path,
        *,
        docker_executable: str | None = None,
        limits: SandboxLimits | None = None,
    ) -> None:
        self.workspace = Path(workspace).resolve(strict=True)
        if not self.workspace.is_dir():
            raise ValueError("Sandbox workspace must be a directory")
        self.docker = docker_executable or shutil.which("docker")
        self.limits = limits or SandboxLimits()

    async def available(self) -> dict[str, object]:
        if not self.docker:
            return {"available": False, "reason": "Docker CLI is not installed"}
        try:
            result = await asyncio.to_thread(
                subprocess.run,
                [self.docker, "info", "--format", "{{.ServerVersion}}"],
                capture_output=True, text=True, timeout=5, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {"available": False, "reason": f"Docker daemon unavailable: {exc}"}
        return {
            "available": result.returncode == 0,
            "server_version": result.stdout.strip() if result.returncode == 0 else None,
            "reason": result.stderr[-1000:] if result.returncode else None,
        }

    async def run(
        self,
        argv: list[str],
        *,
        runtime: str = "python",
        timeout: float | None = None,
    ) -> dict[str, object]:
        if not self.docker:
            raise SandboxUnavailable("Docker CLI is not installed")
        if runtime not in self.IMAGES:
            raise ValueError(f"Unsupported sandbox runtime: {runtime}")
        if not argv or not all(isinstance(item, str) and item for item in argv):
            raise ValueError("Sandbox command must be a non-empty argv list")
        if Path(argv[0]).name.casefold() not in self.EXECUTABLES:
            raise ValueError("Executable is not allowed in the coding sandbox")
        duration = min(timeout or self.limits.timeout_seconds, self.limits.timeout_seconds)
        if duration <= 0:
            raise ValueError("Sandbox timeout must be positive")

        image = self.IMAGES[runtime]
        inspect = await asyncio.to_thread(
            subprocess.run,
            [self.docker, "image", "inspect", image],
            capture_output=True, text=True, timeout=10, check=False,
        )
        if inspect.returncode != 0:
            raise SandboxUnavailable(
                f"Required image {image} is not present locally; pull it explicitly before use"
            )

        command = [
            self.docker, "run", "--rm", "--pull=never",
            "--network=none", "--read-only",
            "--cap-drop=ALL", "--security-opt=no-new-privileges",
            f"--pids-limit={self.limits.pids}",
            f"--memory={self.limits.memory}", f"--cpus={self.limits.cpus}",
            "--tmpfs=/tmp:rw,noexec,nosuid,size=256m",
            "--mount", f"type=bind,source={self.workspace},target=/workspace",
            "--workdir=/workspace", image, *argv,
        ]

        def invoke() -> dict[str, object]:
            try:
                result = subprocess.run(
                    command, capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=duration, shell=False, check=False,
                )
                return {
                    "argv": argv, "runtime": runtime, "image": image,
                    "returncode": result.returncode,
                    "stdout": result.stdout[-self.limits.output_limit:],
                    "stderr": result.stderr[-self.limits.output_limit:],
                    "timed_out": False, "network": "disabled",
                    "workspace_mount": "read-write",
                }
            except subprocess.TimeoutExpired as exc:
                return {
                    "argv": argv, "runtime": runtime, "image": image,
                    "returncode": None,
                    "stdout": str(exc.stdout or "")[-self.limits.output_limit:],
                    "stderr": str(exc.stderr or "")[-self.limits.output_limit:],
                    "timed_out": True, "network": "disabled",
                    "workspace_mount": "read-write",
                }

        return await asyncio.to_thread(invoke)
