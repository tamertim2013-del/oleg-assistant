from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from app.core.security import SecurityManager


class DeveloperToolsError(ValueError):
    """Raised when a workspace developer operation is invalid or unsafe."""


class DeveloperTools:
    """Read-only project inspection and tightly bounded developer checks.

    Every path is relative to SecurityManager.workspace_dir. Shell strings and
    caller-supplied command arguments are never accepted. Test execution is a
    separate approval-gated operation in ToolRegistry.
    """

    TEXT_EXTENSIONS = {
        ".py", ".pyi", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx",
        ".html", ".htm", ".css", ".scss", ".json", ".jsonc", ".yaml",
        ".yml", ".toml", ".md", ".txt", ".ini", ".cfg", ".conf",
        ".bat", ".cmd", ".ps1", ".sql", ".xml", ".rst", ".sh",
    }
    EXCLUDED_DIRS = {
        ".git", ".hg", ".svn", ".venv", "venv", ".build-venv",
        "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
        "node_modules", "dist", "dist_candidate", "build", "build_candidate",
        "target", ".playwright", "browser-profile", "app_data", "user_data",
        "secrets", "credentials",
    }
    BLOCKED_NAMES = {
        ".env", "secrets", "credentials", "id_rsa", "id_ed25519",
        "authorized_keys", "known_hosts",
    }
    BLOCKED_SUFFIXES = {
        ".env", ".pem", ".key", ".p12", ".pfx", ".db", ".sqlite",
        ".sqlite3", ".log", ".kdbx",
    }
    MAX_FILE_BYTES = 256 * 1024
    MAX_SEARCH_FILES = 1500
    SECRET_ASSIGNMENT = re.compile(
        r"""(?i)(?P<prefix>["']?[A-Za-z0-9_.-]*(?:api[_-]?key|private[_-]?key|access[_-]?token|refresh[_-]?token|id[_-]?token|auth[_-]?token|token|password|passwd|secret|authorization|cookie)[A-Za-z0-9_.-]*["']?\s*[:=]\s*)(?P<value>"[^"]*"|'[^']*'|[^,\r\n}\]]+)"""
    )
    SECRET_VALUE = re.compile(
        r"(?i)(?:gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{20,}|"
        r"Bearer\s+[A-Za-z0-9._~+/-]{16,})"
    )

    def __init__(self, security: SecurityManager) -> None:
        self.security = security

    def _resolve(self, relative_path: str = ".", *, must_exist: bool = True) -> Path:
        try:
            return self.security.resolve_workspace_path(relative_path or ".", must_exist=must_exist)
        except (OSError, ValueError, RuntimeError) as exc:
            raise DeveloperToolsError(str(exc)) from exc

    @classmethod
    def _is_blocked(cls, path: Path) -> bool:
        if any(part.casefold() in cls.EXCLUDED_DIRS for part in path.parts):
            return True
        name = path.name.casefold()
        if name in cls.BLOCKED_NAMES or name.startswith(".env."):
            return True
        if path.suffix.casefold() in cls.BLOCKED_SUFFIXES:
            return True
        return False

    @classmethod
    def _redact_text(cls, text: str) -> tuple[str, int]:
        count = 0

        def redact_assignment(match: re.Match[str]) -> str:
            nonlocal count
            count += 1
            value = match.group("value")
            quote = value[0] if (value.startswith(chr(34)) or value.startswith(chr(39))) and value[-1:] == value[:1] else ""
            replacement = f"{quote}[СКРЫТО]{quote}" if quote else "[СКРЫТО]"
            return match.group("prefix") + replacement

        text = cls.SECRET_ASSIGNMENT.sub(redact_assignment, text)

        def redact_token(match: re.Match[str]) -> str:
            nonlocal count
            count += 1
            return "[СКРЫТО]"

        text = cls.SECRET_VALUE.sub(redact_token, text)
        return text, count

    @staticmethod
    def _decode(raw: bytes) -> str:
        try:
            return raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                return raw.decode("cp1251")
            except UnicodeDecodeError as exc:
                raise DeveloperToolsError("Файл не является поддерживаемым UTF-8/Windows-1251 текстом.") from exc

    def list_files(self, path: str = ".", max_entries: int = 100) -> dict[str, Any]:
        if isinstance(max_entries, bool) or not isinstance(max_entries, int) or not 1 <= max_entries <= 200:
            raise DeveloperToolsError("max_entries должен быть целым числом от 1 до 200.")
        root = self._resolve(path, must_exist=True)
        if not root.is_dir():
            raise DeveloperToolsError("Указанный путь не является папкой.")
        workspace = self.security.workspace_dir.resolve()
        entries: list[dict[str, Any]] = []
        for current, directories, filenames in os.walk(root, followlinks=False):
            current_path = Path(current)
            directories[:] = sorted(
                name for name in directories
                if name.casefold() not in self.EXCLUDED_DIRS
                and not name.startswith(".")
                and not (current_path / name).is_symlink()
            )
            for filename in sorted(filenames):
                candidate = current_path / filename
                if candidate.is_symlink() or self._is_blocked(candidate):
                    continue
                try:
                    relative = candidate.resolve().relative_to(workspace).as_posix()
                    stat = candidate.stat()
                except (OSError, ValueError):
                    continue
                entries.append({
                    "path": relative,
                    "size_bytes": stat.st_size,
                    "extension": candidate.suffix.casefold(),
                })
                if len(entries) >= max_entries:
                    return {"success": True, "root": str(root.relative_to(workspace) or Path(".")),
                            "count": len(entries), "truncated": True, "files": entries}
        return {"success": True, "root": str(root.relative_to(workspace) or Path(".")),
                "count": len(entries), "truncated": False, "files": entries}

    def read_file(self, path: str, max_chars: int = 30000) -> dict[str, Any]:
        if not isinstance(path, str) or not path.strip():
            raise DeveloperToolsError("Укажи относительный путь к файлу.")
        if isinstance(max_chars, bool) or not isinstance(max_chars, int) or not 1 <= max_chars <= 50000:
            raise DeveloperToolsError("max_chars должен быть целым числом от 1 до 50000.")
        candidate = self._resolve(path, must_exist=True)
        if not candidate.is_file():
            raise DeveloperToolsError("Указанный путь не является файлом.")
        if self._is_blocked(candidate):
            raise DeveloperToolsError("Чтение секретных, бинарных и служебных файлов запрещено.")
        if candidate.suffix.casefold() not in self.TEXT_EXTENSIONS:
            raise DeveloperToolsError("Разрешено читать только известные текстовые форматы исходников и документации.")
        if candidate.stat().st_size > self.MAX_FILE_BYTES:
            raise DeveloperToolsError("Файл превышает лимит чтения 256 КБ.")
        text, redactions = self._redact_text(self._decode(candidate.read_bytes()))
        truncated = len(text) > max_chars
        if truncated:
            text = text[:max_chars]
        return {
            "success": True,
            "path": candidate.relative_to(self.security.workspace_dir.resolve()).as_posix(),
            "content": text,
            "characters": len(text),
            "truncated": truncated,
            "redactions": redactions,
        }

    def search_text(self, query: str, path: str = ".", max_results: int = 40) -> dict[str, Any]:
        if not isinstance(query, str) or not query.strip() or len(query) > 200:
            raise DeveloperToolsError("Поисковый запрос должен содержать от 1 до 200 символов.")
        if isinstance(max_results, bool) or not isinstance(max_results, int) or not 1 <= max_results <= 100:
            raise DeveloperToolsError("max_results должен быть целым числом от 1 до 100.")
        root = self._resolve(path, must_exist=True)
        if not root.is_dir():
            raise DeveloperToolsError("Путь поиска должен указывать на папку.")
        needle = query.casefold()
        workspace = self.security.workspace_dir.resolve()
        matches: list[dict[str, Any]] = []
        scanned = 0
        for current, directories, filenames in os.walk(root, followlinks=False):
            current_path = Path(current)
            directories[:] = sorted(
                name for name in directories
                if name.casefold() not in self.EXCLUDED_DIRS
                and not name.startswith(".")
                and not (current_path / name).is_symlink()
            )
            for filename in sorted(filenames):
                candidate = current_path / filename
                if candidate.is_symlink() or self._is_blocked(candidate) or candidate.suffix.casefold() not in self.TEXT_EXTENSIONS:
                    continue
                scanned += 1
                if scanned > self.MAX_SEARCH_FILES:
                    return {"success": True, "query": query, "scanned_files": scanned - 1,
                            "count": len(matches), "truncated": True, "matches": matches}
                try:
                    if candidate.stat().st_size > self.MAX_FILE_BYTES:
                        continue
                    text, _ = self._redact_text(self._decode(candidate.read_bytes()))
                except (OSError, DeveloperToolsError):
                    continue
                for line_number, line in enumerate(text.splitlines(), start=1):
                    if needle in line.casefold():
                        matches.append({
                            "path": candidate.resolve().relative_to(workspace).as_posix(),
                            "line": line_number,
                            "preview": line.strip()[:240],
                        })
                        if len(matches) >= max_results:
                            return {"success": True, "query": query, "scanned_files": scanned,
                                    "count": len(matches), "truncated": True, "matches": matches}
        return {"success": True, "query": query, "scanned_files": scanned,
                "count": len(matches), "truncated": False, "matches": matches}

    def check_python_syntax(self, path: str = ".", max_files: int = 500) -> dict[str, Any]:
        if isinstance(max_files, bool) or not isinstance(max_files, int) or not 1 <= max_files <= 1000:
            raise DeveloperToolsError("max_files должен быть целым числом от 1 до 1000.")
        root = self._resolve(path, must_exist=True)
        if root.is_file():
            if root.suffix.casefold() != ".py":
                raise DeveloperToolsError("Для проверки синтаксиса укажи .py-файл или папку.")
            candidates = [root]
        elif root.is_dir():
            candidates = []
            for current, directories, filenames in os.walk(root, followlinks=False):
                current_path = Path(current)
                directories[:] = [
                    name for name in directories
                    if name.casefold() not in self.EXCLUDED_DIRS
                    and not name.startswith(".")
                    and not (current_path / name).is_symlink()
                ]
                for filename in sorted(filenames):
                    candidate = current_path / filename
                    if candidate.suffix.casefold() == ".py" and not candidate.is_symlink() and not self._is_blocked(candidate):
                        candidates.append(candidate)
                        if len(candidates) >= max_files:
                            break
                if len(candidates) >= max_files:
                    break
        else:
            raise DeveloperToolsError("Путь должен указывать на файл или папку.")
        workspace = self.security.workspace_dir.resolve()
        errors: list[dict[str, Any]] = []
        checked = 0
        for candidate in candidates:
            try:
                if candidate.stat().st_size > self.MAX_FILE_BYTES:
                    errors.append({"path": candidate.relative_to(workspace).as_posix(),
                                   "error": "Файл превышает лимит 256 КБ."})
                    continue
                source = self._decode(candidate.read_bytes())
                compile(source, str(candidate), "exec")
                checked += 1
            except SyntaxError as exc:
                errors.append({
                    "path": candidate.relative_to(workspace).as_posix(),
                    "line": exc.lineno,
                    "error": exc.msg,
                })
            except (OSError, DeveloperToolsError) as exc:
                errors.append({"path": candidate.relative_to(workspace).as_posix(), "error": str(exc)})
        return {
            "success": not errors,
            "checked_files": checked,
            "error_count": len(errors),
            "truncated": len(candidates) >= max_files,
            "errors": errors[:100],
        }

    @staticmethod
    def _run_git(path: Path, arguments: list[str], timeout_seconds: int = 10) -> dict[str, Any]:
        git = shutil.which("git")
        if not git:
            return {"success": False, "message": "Git не найден в PATH."}
        environment = {
            key: os.environ[key]
            for key in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE", "HOMEDRIVE", "HOMEPATH")
            if key in os.environ
        }
        environment.update({
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "NUL" if os.name == "nt" else os.devnull,
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_OPTIONAL_LOCKS": "0",
        })
        command = [
            git, "-c", "core.fsmonitor=false", "-c", "core.hooksPath=NUL",
            "-C", str(path), *arguments,
        ]
        try:
            completed = subprocess.run(
                command, cwd=str(path), env=environment, shell=False,
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=timeout_seconds, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {"success": False, "message": f"Git не завершился: {exc}"}
        output = (completed.stdout or "") + (completed.stderr or "")
        output, redactions = DeveloperTools._redact_text(output)
        return {
            "success": completed.returncode == 0,
            "exit_code": completed.returncode,
            "output": output[:30000],
            "truncated": len(output) > 30000,
            "redactions": redactions,
        }

    def git_status(self, path: str = ".") -> dict[str, Any]:
        root = self._resolve(path, must_exist=True)
        if not root.is_dir():
            raise DeveloperToolsError("Путь Git должен указывать на папку проекта.")
        return self._run_git(root, ["status", "--short", "--branch"])

    def git_diff(self, path: str = ".", staged: bool = False, max_chars: int = 20000) -> dict[str, Any]:
        if not isinstance(staged, bool):
            raise DeveloperToolsError("staged должен быть логическим значением.")
        if isinstance(max_chars, bool) or not isinstance(max_chars, int) or not 1 <= max_chars <= 30000:
            raise DeveloperToolsError("max_chars должен быть целым числом от 1 до 30000.")
        root = self._resolve(path, must_exist=True)
        if not root.is_dir():
            raise DeveloperToolsError("Путь Git должен указывать на папку проекта.")
        args = ["diff", "--no-ext-diff", "--no-textconv", "--no-color"]
        if staged:
            args.append("--cached")
        result = self._run_git(root, args)
        output = str(result.get("output", ""))
        result["output"] = output[:max_chars]
        result["truncated"] = bool(result.get("truncated")) or len(output) > max_chars
        return result

    def run_tests(self, path: str = ".", timeout_seconds: int = 300) -> dict[str, Any]:
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int) or not 10 <= timeout_seconds <= 600:
            raise DeveloperToolsError("timeout_seconds должен быть целым числом от 10 до 600.")
        root = self._resolve(path, must_exist=True)
        if not root.is_dir():
            raise DeveloperToolsError("Путь тестового проекта должен указывать на папку.")
        interpreter = Path(sys.executable)
        interpreter_prefix: list[str] = []
        project_interpreter = False
        for relative in (".build-venv/Scripts/python.exe", ".venv/Scripts/python.exe", "venv/Scripts/python.exe"):
            candidate = root / relative
            try:
                candidate = candidate.resolve(strict=True)
                candidate.relative_to(self.security.workspace_dir.resolve())
            except (OSError, ValueError):
                continue
            if candidate.is_file():
                interpreter = candidate
                project_interpreter = True
                break
        if getattr(sys, "frozen", False) and not project_interpreter:
            # Never invoke the frozen Oleg.exe with "-m pytest". Prefer the
            # Windows Python launcher so the intended 3.12 runtime is explicit.
            launcher = shutil.which("py")
            external_python = shutil.which("python")
            if launcher:
                interpreter = Path(launcher)
                interpreter_prefix = ["-3.12"]
            elif external_python:
                interpreter = Path(external_python)
            else:
                return {
                    "success": False, "exit_code": None,
                    "duration_seconds": 0.0,
                    "output": "Для запуска тестов установи Python 3.12 или создай .venv в проекте.",
                    "profile_isolated": False, "execution_sandbox": "none",
                }
        test_target = root / "tests"
        command = [str(interpreter), *interpreter_prefix, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider"]
        if test_target.is_dir():
            command.append(str(test_target))
        started = time.monotonic()
        try:
            with tempfile.TemporaryDirectory(prefix="OlegWorkspaceTests_") as sandbox:
                sandbox_root = Path(sandbox)
                local_appdata = sandbox_root / "LocalAppData"
                roaming_appdata = sandbox_root / "RoamingAppData"
                profile = sandbox_root / "Profile"
                temp_dir = sandbox_root / "Temp"
                pycache = sandbox_root / "PyCache"
                for directory in (local_appdata, roaming_appdata, profile, temp_dir, pycache):
                    directory.mkdir(parents=True, exist_ok=True)
                drive = sandbox_root.drive
                homepath = str(sandbox_root)[len(drive):] if drive else str(sandbox_root)
                environment = {
                    key: os.environ[key]
                    for key in ("PATH", "SYSTEMROOT", "WINDIR")
                    if key in os.environ
                }
                environment.update({
                    "PATH": str(interpreter.parent) + os.pathsep + environment.get("PATH", ""),
                    "TEMP": str(temp_dir), "TMP": str(temp_dir), "TMPDIR": str(temp_dir),
                    "USERPROFILE": str(profile), "HOME": str(profile),
                    "LOCALAPPDATA": str(local_appdata), "APPDATA": str(roaming_appdata),
                    "HOMEDRIVE": drive, "HOMEPATH": homepath,
                    "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8",
                    "PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1",
                    "PYTHONPYCACHEPREFIX": str(pycache),
                    "PIP_DISABLE_PIP_VERSION_CHECK": "1",
                    "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_CONFIG_GLOBAL": "NUL" if os.name == "nt" else os.devnull,
                })
                completed = subprocess.run(
                    command, cwd=str(root), env=environment, shell=False,
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=timeout_seconds, check=False,
                )
                stdout = completed.stdout or ""
                stderr = completed.stderr or ""
                output = stdout + (("\n" + stderr) if stderr else "")
                output, redactions = self._redact_text(output)
                return {
                    "success": completed.returncode == 0,
                    "exit_code": completed.returncode,
                    "duration_seconds": round(time.monotonic() - started, 2),
                    "output": output[-30000:],
                    "truncated": len(output) > 30000,
                    "redactions": redactions,
                    "profile_isolated": True,
                    "execution_sandbox": "none",
                }
        except subprocess.TimeoutExpired as exc:
            output = self._decode(exc.stdout or b"") if isinstance(exc.stdout, bytes) else str(exc.stdout or "")
            output += self._decode(exc.stderr or b"") if isinstance(exc.stderr, bytes) else str(exc.stderr or "")
            output, redactions = self._redact_text(output)
            return {
                "success": False,
                "timed_out": True,
                "duration_seconds": round(time.monotonic() - started, 2),
                "output": output[-30000:],
                "truncated": len(output) > 30000,
                "redactions": redactions,
                "profile_isolated": True,
                    "execution_sandbox": "none",
            }
