from pathlib import Path

import pytest

from app.core.developer_terminal import COMMANDS, DeveloperCommandError, run_developer_command


def test_terminal_rejects_arbitrary_shell_input(tmp_path: Path) -> None:
    with pytest.raises(DeveloperCommandError):
        run_developer_command(tmp_path, "python -c print(1)")


def test_terminal_rejects_unknown_command_ids(tmp_path: Path) -> None:
    with pytest.raises(DeveloperCommandError):
        run_developer_command(tmp_path, "powershell")


def test_terminal_command_catalog_is_fixed_and_shell_free() -> None:
    assert set(COMMANDS) == {"pytest", "compileall", "node_check", "git_status", "git_diff"}
    assert all(isinstance(parts, tuple) for parts in COMMANDS.values())


def test_terminal_runs_compile_check_inside_selected_workspace(tmp_path: Path) -> None:
    app = tmp_path / "app"
    app.mkdir()
    (app / "sample.py").write_text("value = 42\n", encoding="utf-8")
    result = run_developer_command(tmp_path, "compileall")
    assert result["success"] is True
    assert result["exit_code"] == 0
    assert result["command_id"] == "compileall"


def test_terminal_requires_existing_directory(tmp_path: Path) -> None:
    missing = tmp_path / "missing"
    with pytest.raises((DeveloperCommandError, FileNotFoundError)):
        run_developer_command(missing, "git_status")

def test_terminal_uses_external_python_when_frozen(tmp_path: Path, monkeypatch) -> None:
    import sys

    app = tmp_path / "app"
    app.mkdir()
    (app / "sample.py").write_text("value = 7\n", encoding="utf-8")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    result = run_developer_command(tmp_path, "compileall")
    assert result["success"] is True
    assert result["exit_code"] == 0
