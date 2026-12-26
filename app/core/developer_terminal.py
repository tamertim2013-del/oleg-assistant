from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class DeveloperCommandError(ValueError):
    """A rejected command or an invalid developer workspace."""


COMMANDS: dict[str, tuple[str, ...]] = {
    "pytest": ("python", "-m", "pytest", "-q"),
    "compileall": ("python", "-m", "compileall", "-q", "app"),
    "node_check": ("node", "--check", "app/webui/app.js"),
    "git_status": ("git", "status", "--short", "--branch"),
    "git_diff": ("git", "diff", "--no-ext-diff", "--unified=3"),
}


def _workspace(path: str | Path) -> Path:
    root = Path(path).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise DeveloperCommandError("Рабочая область должна быть папкой.")
    return root


def run_developer_command(workspace: str | Path, command_id: str) -> dict[str, Any]:
    """Run one predefined command without a shell, inside the selected project.

    No arbitrary shell input, command chaining, environment overrides or network
    commands are accepted by this interface.
    """
    if command_id not in COMMANDS:
        raise DeveloperCommandError("Команда отсутствует в безопасном списке.")
    root = _workspace(workspace)
    raw = COMMANDS[command_id]
    prefix: list[str] = []
    if raw[0] == "python":
        if getattr(sys, "frozen", False):
            launcher = shutil.which("py")
            executable = launcher or shutil.which("python")
            if launcher:
                prefix = ["-3.12"]
        else:
            executable = sys.executable
    else:
        executable = shutil.which(raw[0])
    if not executable:
        return {
            "success": False, "command_id": command_id,
            "command": " ".join(raw), "exit_code": None,
            "output": f"Исполняемый файл {raw[0]} не найден в PATH. Для команд Python в EXE нужна установленная Python 3.12.",
            "duration_seconds": 0.0,
            "finished_at": datetime.now(timezone.utc).isoformat(),
        }
    args = [executable, *prefix, *raw[1:]]
    started = time.monotonic()
    env = {
        key: os.environ[key]
        for key in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE", "HOMEDRIVE", "HOMEPATH")
        if key in os.environ
    }
    env.update({"PYTHONNOUSERSITE": "1", "GIT_TERMINAL_PROMPT": "0"})
    timeout = 300 if command_id == "pytest" else 90
    try:
        result = subprocess.run(
            args, cwd=str(root), env=env, shell=False, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=timeout,
            check=False,
        )
        output = (result.stdout or "") + (("\n" + result.stderr) if result.stderr else "")
        return {
            "success": result.returncode == 0, "command_id": command_id,
            "command": " ".join(raw), "exit_code": result.returncode,
            "output": output[-30000:], "truncated": len(output) > 30000,
            "duration_seconds": round(time.monotonic() - started, 2),
            "finished_at": datetime.now(timezone.utc).isoformat(),
        }
    except subprocess.TimeoutExpired as exc:
        partial = exc.stdout or ""
        if isinstance(partial, bytes):
            partial = partial.decode("utf-8", errors="replace")
        return {
            "success": False, "command_id": command_id,
            "command": " ".join(raw), "exit_code": None,
            "output": f"Превышен лимит {timeout} с.\n{partial}"[-30000:],
            "duration_seconds": round(time.monotonic() - started, 2),
            "finished_at": datetime.now(timezone.utc).isoformat(),
        }
    except OSError as exc:
        return {
            "success": False, "command_id": command_id,
            "command": " ".join(raw), "exit_code": None, "output": str(exc),
            "duration_seconds": round(time.monotonic() - started, 2),
            "finished_at": datetime.now(timezone.utc).isoformat(),
        }
