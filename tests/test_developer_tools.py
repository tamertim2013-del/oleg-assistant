from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from app.core.database import Database
from app.core.developer_tools import DeveloperTools, DeveloperToolsError
from app.core.event_bus import EventBus
from app.core.security import SecurityManager


def make_developer(tmp_path: Path) -> tuple[DeveloperTools, Path]:
    workspace = tmp_path / "workspace"
    workspace.mkdir(parents=True)
    db = Database(tmp_path / "security.sqlite3")
    security = SecurityManager(db, EventBus(), workspace_dir=workspace)
    return DeveloperTools(security), workspace


def test_read_workspace_file_redacts_secret_assignments(tmp_path):
    developer, workspace = make_developer(tmp_path)
    (workspace / "config.py").write_text(
        'API_KEY = "very-secret-token-value"\nVALUE = 42\n', encoding="utf-8"
    )

    result = developer.read_file("config.py")

    assert result["success"] is True
    assert result["redactions"] >= 1
    assert "very-secret-token-value" not in result["content"]
    assert "[СКРЫТО]" in result["content"]
    assert "VALUE = 42" in result["content"]


def test_read_workspace_file_blocks_secret_files_and_path_traversal(tmp_path):
    developer, workspace = make_developer(tmp_path)
    (workspace / ".env").write_text("API_KEY=private", encoding="utf-8")
    (tmp_path / "outside.txt").write_text("outside", encoding="utf-8")

    with pytest.raises(DeveloperToolsError):
        developer.read_file(".env")
    with pytest.raises(DeveloperToolsError):
        developer.read_file("../outside.txt")


def test_list_workspace_files_skips_vendor_build_and_secret_directories(tmp_path):
    developer, workspace = make_developer(tmp_path)
    (workspace / "src").mkdir()
    (workspace / ".venv" / "Scripts").mkdir(parents=True)
    (workspace / "node_modules" / "pkg").mkdir(parents=True)
    (workspace / "secrets").mkdir()
    (workspace / "src" / "main.py").write_text("print('ok')", encoding="utf-8")
    (workspace / ".venv" / "Scripts" / "ignored.py").write_text("x=1", encoding="utf-8")
    (workspace / "node_modules" / "pkg" / "index.js").write_text("x", encoding="utf-8")
    (workspace / "secrets" / "token.txt").write_text("private", encoding="utf-8")

    result = developer.list_files(".", max_entries=50)

    paths = {item["path"] for item in result["files"]}
    assert "src/main.py" in paths
    assert not any(".venv" in path or "node_modules" in path or "secrets" in path for path in paths)


def test_search_workspace_text_returns_redacted_snippets(tmp_path):
    developer, workspace = make_developer(tmp_path)
    (workspace / "app.py").write_text(
        'API_KEY = "another-super-secret-value"\ndef run():\n    return 1\n',
        encoding="utf-8",
    )

    result = developer.search_text("API_KEY")

    assert result["count"] == 1
    assert "another-super-secret-value" not in result["matches"][0]["preview"]
    assert "[СКРЫТО]" in result["matches"][0]["preview"]


def test_python_syntax_check_compiles_without_executing_or_writing_pyc(tmp_path):
    developer, workspace = make_developer(tmp_path)
    (workspace / "good.py").write_text("value = 1 + 2\n", encoding="utf-8")
    (workspace / "broken.py").write_text("def broken(:\n    pass\n", encoding="utf-8")

    result = developer.check_python_syntax(".")

    assert result["success"] is False
    assert result["checked_files"] == 1
    assert result["error_count"] == 1
    assert result["errors"][0]["path"] == "broken.py"
    assert not list(workspace.rglob("__pycache__"))


def test_git_status_and_diff_are_read_only_and_bounded(tmp_path):
    developer, workspace = make_developer(tmp_path)
    if not shutil_which_git():
        pytest.skip("Git is not installed")
    subprocess.run(["git", "init", str(workspace)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(workspace), "config", "user.email", "oleg-test@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(workspace), "config", "user.name", "Oleg Test"], check=True)
    source = workspace / "README.md"
    source.write_text("first line\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(workspace), "add", "README.md"], check=True)
    subprocess.run(["git", "-C", str(workspace), "-c", "core.hooksPath=NUL", "commit", "-m", "initial"], check=True, capture_output=True)
    source.write_text("first line\nsecond line\n", encoding="utf-8")

    status = developer.git_status(".")
    diff = developer.git_diff(".", max_chars=5000)

    assert status["success"] is True
    assert "README.md" in status["output"]
    assert diff["success"] is True
    assert "+second line" in diff["output"]
    assert source.read_text(encoding="utf-8") == "first line\nsecond line\n"


def shutil_which_git() -> str | None:
    import shutil
    return shutil.which("git")


def test_read_workspace_file_redacts_json_and_camel_case_secret_fields(tmp_path):
    developer, workspace = make_developer(tmp_path)
    (workspace / "config.json").write_text(
        '{"api_key": "json-api-secret-value", "accessToken": "camel-secret-value", '
        '"clientSecret": "client-secret-value", "safe": "visible"}\n',
        encoding="utf-8",
    )

    result = developer.read_file("config.json")

    assert result["success"] is True
    assert result["redactions"] >= 3
    for secret in ("json-api-secret-value", "camel-secret-value", "client-secret-value"):
        assert secret not in result["content"]
    assert result["content"].count("[СКРЫТО]") >= 3
    assert '"safe": "visible"' in result["content"]
