from __future__ import annotations

import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class GitSnapshot:
    available: bool
    branch: str = ""
    status: str = ""
    diff: str = ""
    error: str = ""

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _workspace_root(workspace: str | Path) -> Path:
    root = Path(workspace).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Рабочая область не является папкой.")
    return root


def _run_git(root: Path, *args: str, timeout: int = 20) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
        shell=False,
    )


def inspect_git_workspace(workspace: str | Path, diff_limit: int = 16000) -> GitSnapshot:
    """Read-only Git overview. Never stages, commits, checks out, or changes files."""
    root = _workspace_root(workspace)
    try:
        probe = _run_git(root, "rev-parse", "--show-toplevel")
        if probe.returncode:
            return GitSnapshot(False, error=(probe.stderr or probe.stdout or "Git-репозиторий не найден.").strip())
        branch_result = _run_git(root, "branch", "--show-current")
        status_result = _run_git(root, "status", "--short", "--branch")
        diff_result = _run_git(root, "diff", "--no-ext-diff", "--unified=3")
        errors = [part.strip() for part in (branch_result.stderr, status_result.stderr, diff_result.stderr) if part.strip()]
        diff = diff_result.stdout or ""
        if len(diff) > diff_limit:
            diff = diff[:diff_limit] + "\n\n… diff обрезан для отображения."
        return GitSnapshot(
            available=True,
            branch=(branch_result.stdout or "").strip(),
            status=(status_result.stdout or "").strip(),
            diff=diff,
            error="\n".join(errors),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return GitSnapshot(False, error=str(exc))


def run_project_tests(workspace: str | Path, target: str = "", timeout: int = 300) -> str:
    """Run the project's pytest suite after an explicit user action; no shell is used."""
    root = _workspace_root(workspace)
    command = [sys.executable, "-m", "pytest", "-q"]
    if target.strip():
        candidate = (root / target.strip()).resolve(strict=True)
        if candidate != root and root not in candidate.parents:
            raise ValueError("Путь тестов выходит за пределы выбранного проекта.")
        if not candidate.exists():
            raise ValueError("Указанный путь тестов не найден.")
        command.append(str(candidate))
    try:
        result = subprocess.run(
            command,
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired as exc:
        partial = exc.stdout or ""
        if isinstance(partial, bytes):
            partial = partial.decode("utf-8", errors="replace")
        return f"Тесты превысили лимит времени ({timeout} с).\n{partial}"
    except OSError as exc:
        return f"Не удалось запустить pytest: {exc}"
    output = (result.stdout or "") + (("\n" + result.stderr) if result.stderr else "")
    summary = f"Код завершения: {result.returncode}"
    return (output.strip() + "\n\n" + summary).strip()
