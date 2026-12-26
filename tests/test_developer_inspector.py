from pathlib import Path

import pytest

from app.core.developer_inspector import inspect_git_workspace, run_project_tests


def test_git_inspection_reports_non_repository(tmp_path: Path) -> None:
    snapshot = inspect_git_workspace(tmp_path)
    assert snapshot.available is False
    assert "Git" in snapshot.error or "git" in snapshot.error.lower()


def test_test_runner_rejects_paths_outside_workspace(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    outside = tmp_path / "outside"
    workspace.mkdir()
    outside.mkdir()
    with pytest.raises(ValueError, match="за пределы"):
        run_project_tests(workspace, "../outside")


def test_test_runner_uses_project_root(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "test_sample.py").write_text("def test_ok():\n    assert 2 + 2 == 4\n", encoding="utf-8")
    output = run_project_tests(workspace, "test_sample.py", timeout=30)
    assert "1 passed" in output
    assert "Код завершения: 0" in output
