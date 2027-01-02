from __future__ import annotations

"""Integrity-checked, portable SQLite backup/restore for Oleg's local database."""

import hashlib
import json
import re
import sqlite3
import tempfile
import threading
import zipfile
from contextlib import contextmanager, nullcontext
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


FORMAT_VERSION = 1
DATABASE_MEMBER = "oleg.sqlite3"
MANIFEST_MEMBER = "manifest.json"
MAX_BACKUP_BYTES = 2 * 1024 * 1024 * 1024
MAX_MANIFEST_BYTES = 1024 * 1024
COPY_BUFFER_SIZE = 1024 * 1024


class KnowledgeBackupError(ValueError):
    """Raised when a backup is invalid, incompatible, or cannot be restored."""


@contextmanager
def _readonly_connection(path: Path):
    uri = path.resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    try:
        yield connection
    finally:
        connection.close()


@contextmanager
def _maintenance_context(database: Any):
    """Use the database's shared maintenance gate when the adapter exposes it."""
    maintenance = getattr(database, "maintenance", None)
    context = maintenance() if callable(maintenance) else nullcontext()
    with context:
        yield


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(COPY_BUFFER_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _integrity(path: Path) -> str:
    try:
        with _readonly_connection(path) as conn:
            rows = conn.execute("PRAGMA integrity_check").fetchall()
            if rows != [("ok",)]:
                return "; ".join(str(row[0]) for row in rows[:20])
            return "ok"
    except sqlite3.Error as exc:
        raise KnowledgeBackupError(f"SQLite integrity check failed: {exc}") from exc


def create_database_backup(database: Any, destination: str | Path) -> dict[str, Any]:
    """Create a consistent SQLite snapshot and a SHA-256 protected manifest."""
    target = Path(destination)
    if target.suffix.lower() != ".zip":
        raise KnowledgeBackupError("Backup destination must use .zip extension")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="oleg-backup-") as folder:
        snapshot = Path(folder) / DATABASE_MEMBER
        with _maintenance_context(database):
            source = database.connect()
            output = sqlite3.connect(snapshot)
            try:
                source.backup(output)
                output.commit()
            finally:
                output.close()
                source.close()
        integrity = _integrity(snapshot)
        if integrity != "ok":
            raise KnowledgeBackupError(f"Snapshot integrity check failed: {integrity}")
        with _readonly_connection(snapshot) as conn:
            schema_version = int(conn.execute("PRAGMA user_version").fetchone()[0])
            table_count = int(conn.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchone()[0])
        manifest = {
            "format": "oleg-sqlite-backup",
            "format_version": FORMAT_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "database_sha256": _sha256(snapshot),
            "database_size": snapshot.stat().st_size,
            "sqlite_user_version": schema_version,
            "table_count": table_count,
            "integrity": integrity,
        }
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                prefix=f".{target.name}.", suffix=".tmp", dir=target.parent, delete=False
            ) as stream:
                temporary = Path(stream.name)
            with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
                archive.write(snapshot, DATABASE_MEMBER)
                archive.writestr(
                    MANIFEST_MEMBER,
                    json.dumps(manifest, ensure_ascii=False, sort_keys=True),
                )
            temporary.replace(target)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    return manifest


def _copy_and_hash(source: Any, destination: Path, expected_size: int) -> str:
    digest = hashlib.sha256()
    copied = 0
    with destination.open("wb") as output:
        while True:
            chunk = source.read(COPY_BUFFER_SIZE)
            if not chunk:
                break
            copied += len(chunk)
            if copied > expected_size or copied > MAX_BACKUP_BYTES:
                raise KnowledgeBackupError("Backup member exceeds declared size")
            digest.update(chunk)
            output.write(chunk)
    if copied != expected_size:
        raise KnowledgeBackupError("Backup database size does not match its archive metadata")
    return digest.hexdigest()


def inspect_database_backup(backup_path: str | Path) -> dict[str, Any]:
    """Validate archive layout, manifest, payload digest, and SQLite integrity."""
    path = Path(backup_path)
    if not path.is_file():
        raise KnowledgeBackupError("Backup file does not exist")
    try:
        with zipfile.ZipFile(path, "r") as archive:
            infos = archive.infolist()
            names = [info.filename for info in infos]
            if sorted(names) != sorted([DATABASE_MEMBER, MANIFEST_MEMBER]):
                raise KnowledgeBackupError("Unexpected backup archive members")
            by_name = {info.filename: info for info in infos}
            if by_name[MANIFEST_MEMBER].file_size > MAX_MANIFEST_BYTES:
                raise KnowledgeBackupError("Backup manifest exceeds the size limit")
            database_info = by_name[DATABASE_MEMBER]
            if database_info.file_size > MAX_BACKUP_BYTES:
                raise KnowledgeBackupError("Backup database exceeds the size limit")
            manifest = json.loads(archive.read(MANIFEST_MEMBER).decode("utf-8"))
            if not isinstance(manifest, dict):
                raise KnowledgeBackupError("Backup manifest must be an object")
            if manifest.get("format") != "oleg-sqlite-backup" or manifest.get("format_version") != FORMAT_VERSION:
                raise KnowledgeBackupError("Unsupported backup format or version")
            if manifest.get("database_size") != database_info.file_size:
                raise KnowledgeBackupError("Backup size does not match manifest")
            with tempfile.TemporaryDirectory(prefix="oleg-verify-") as folder:
                snapshot = Path(folder) / DATABASE_MEMBER
                with archive.open(DATABASE_MEMBER, "r") as source:
                    digest = _copy_and_hash(source, snapshot, database_info.file_size)
                if digest != manifest.get("database_sha256"):
                    raise KnowledgeBackupError("Backup checksum mismatch")
                integrity = _integrity(snapshot)
                if integrity != "ok":
                    raise KnowledgeBackupError(f"Backup database is corrupt: {integrity}")
                with _readonly_connection(snapshot) as conn:
                    actual_tables = int(conn.execute(
                        "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                    ).fetchone()[0])
                    schema_version = int(conn.execute("PRAGMA user_version").fetchone()[0])
    except KnowledgeBackupError:
        raise
    except (zipfile.BadZipFile, UnicodeDecodeError, json.JSONDecodeError, OSError, KeyError) as exc:
        raise KnowledgeBackupError(f"Cannot read backup: {exc}") from exc
    if actual_tables != manifest.get("table_count") or schema_version != manifest.get("sqlite_user_version"):
        raise KnowledgeBackupError("Backup metadata does not match the database")
    if manifest.get("integrity") != "ok":
        raise KnowledgeBackupError("Backup manifest does not attest to a clean database")
    return {**manifest, "verified": True}


def restore_database_backup(database: Any, backup_path: str | Path) -> dict[str, Any]:
    """Restore a verified snapshot through SQLite's online backup API."""
    inspect_database_backup(backup_path)
    with tempfile.TemporaryDirectory(prefix="oleg-restore-") as folder:
        snapshot = Path(folder) / DATABASE_MEMBER
        try:
            with zipfile.ZipFile(backup_path, "r") as archive, archive.open(DATABASE_MEMBER) as source:
                _copy_and_hash(source, snapshot, archive.getinfo(DATABASE_MEMBER).file_size)
        except (zipfile.BadZipFile, OSError, KeyError) as exc:
            raise KnowledgeBackupError(f"Cannot stage backup for restore: {exc}") from exc
        with _maintenance_context(database):
            target = database.connect()
            try:
                with _readonly_connection(snapshot) as source:
                    source.backup(target)
                target.commit()
                result = target.execute("PRAGMA integrity_check").fetchone()[0]
                if result != "ok":
                    raise KnowledgeBackupError(f"Restored database integrity check failed: {result}")
            except sqlite3.Error as exc:
                raise KnowledgeBackupError(f"Database restore failed: {exc}") from exc
            finally:
                target.close()
    return {"restored": True, "integrity": "ok", "backup": Path(backup_path).name}


class KnowledgeBackupManager:
    """Retention-aware backup catalog with guarded restore and automatic rollback copy."""

    def __init__(self, database: Any, backup_dir: str | Path, retention_count: int = 20) -> None:
        if retention_count < 1:
            raise ValueError("retention_count must be at least 1")
        self.database = database
        self.backup_dir = Path(backup_dir)
        self.retention_count = int(retention_count)
        self._operation_lock = threading.RLock()

    def create_backup(self, purpose: str = "scheduled") -> dict[str, Any]:
        with self._operation_lock:
            return self._create_backup_locked(purpose)

    def _create_backup_locked(self, purpose: str) -> dict[str, Any]:
        safe_purpose = re.sub(r"[^a-zA-Z0-9_-]+", "-", purpose).strip("-_")[:32] or "manual"
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        path = self.backup_dir / f"oleg-{stamp}-{safe_purpose}.zip"
        manifest = create_database_backup(self.database, path)
        return {"path": str(path), **manifest}

    def list_backups(self, verify: bool = False) -> list[dict[str, Any]]:
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        items = []
        for path in self.backup_dir.glob("oleg-*.zip"):
            item: dict[str, Any] = {
                "path": str(path),
                "name": path.name,
                "size": path.stat().st_size,
                "modified_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
            }
            if verify:
                try:
                    item.update(inspect_database_backup(path))
                    item["valid"] = True
                except KnowledgeBackupError as exc:
                    item.update({"valid": False, "error": str(exc)})
            items.append(item)
        return sorted(items, key=lambda item: item["modified_at"], reverse=True)

    def prune(self) -> dict[str, Any]:
        with self._operation_lock:
            return self._prune_locked()

    def _prune_locked(self) -> dict[str, Any]:
        items = self.list_backups(verify=True)
        valid = [item for item in items if item.get("valid")]
        removed = []
        for item in valid[self.retention_count:]:
            Path(item["path"]).unlink(missing_ok=True)
            removed.append(item["name"])
        return {"retained": min(len(valid), self.retention_count), "removed": removed}

    def restore(self, backup_path: str | Path, approved: bool = False) -> dict[str, Any]:
        with self._operation_lock:
            maintenance = getattr(self.database, "maintenance", None)
            maintenance_context = maintenance() if callable(maintenance) else nullcontext()
            with maintenance_context:
                return self._restore_locked(backup_path, approved)

    def _restore_locked(self, backup_path: str | Path, approved: bool) -> dict[str, Any]:
        if approved is not True:
            raise KnowledgeBackupError("Restore requires explicit approval")
        inspect_database_backup(backup_path)
        rollback = self.create_backup("pre-restore")
        try:
            result = restore_database_backup(self.database, backup_path)
        except Exception as exc:
            try:
                restore_database_backup(self.database, rollback["path"])
            except Exception as rollback_exc:
                raise KnowledgeBackupError(
                    f"Restore failed and automatic rollback also failed; rollback backup retained at "
                    f"{rollback['path']}: {rollback_exc}"
                ) from exc
            raise KnowledgeBackupError(
                f"Restore failed; original database was recovered from {rollback['path']}: {exc}"
            ) from exc
        result["pre_restore_backup"] = rollback["path"]
        return result


class KnowledgeBackupScheduler:
    """Persistent, local-only backup schedule with a stoppable daemon worker."""

    ENABLED_KEY = "knowledge_backup_enabled"
    INTERVAL_KEY = "knowledge_backup_interval_hours"
    RETENTION_KEY = "knowledge_backup_retention_count"
    LAST_SUCCESS_KEY = "knowledge_backup_last_success"
    LAST_ATTEMPT_KEY = "knowledge_backup_last_attempt"
    LAST_ERROR_KEY = "knowledge_backup_last_error"

    def __init__(self, database: Any, manager: KnowledgeBackupManager, poll_seconds: float = 60.0) -> None:
        self.database = database
        self.manager = manager
        self.poll_seconds = max(5.0, float(poll_seconds))
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._run_lock = threading.Lock()

    def _get(self, key: str, default: str) -> str:
        return str(self.database.get_setting(key, default) or default)

    def configure(self, *, enabled: bool, interval_hours: int, retention_count: int) -> dict[str, Any]:
        if not 1 <= int(interval_hours) <= 720:
            raise ValueError("Интервал резервирования должен быть от 1 до 720 часов.")
        if not 1 <= int(retention_count) <= 500:
            raise ValueError("Количество хранимых копий должно быть от 1 до 500.")
        self.database.set_setting(self.ENABLED_KEY, "1" if enabled else "0")
        self.database.set_setting(self.INTERVAL_KEY, str(int(interval_hours)))
        self.database.set_setting(self.RETENTION_KEY, str(int(retention_count)))
        self.manager.retention_count = int(retention_count)
        return self.status()

    def status(self) -> dict[str, Any]:
        return {
            "enabled": self._get(self.ENABLED_KEY, "1") == "1",
            "interval_hours": int(self._get(self.INTERVAL_KEY, "24")),
            "retention_count": int(self._get(self.RETENTION_KEY, "20")),
            "last_success": self._get(self.LAST_SUCCESS_KEY, ""),
            "last_attempt": self._get(self.LAST_ATTEMPT_KEY, ""),
            "last_error": self._get(self.LAST_ERROR_KEY, ""),
            "running": bool(self._thread and self._thread.is_alive()),
        }

    def run_if_due(self, *, now: datetime | None = None, force: bool = False) -> dict[str, Any]:
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        current = current.astimezone(timezone.utc)
        settings = self.status()
        if not force and not settings["enabled"]:
            return {"created": False, "reason": "disabled"}
        if not self._run_lock.acquire(blocking=False):
            return {"created": False, "reason": "already_running"}
        try:
            settings = self.status()
            last_success = settings["last_success"]
            if not force and last_success:
                try:
                    last = datetime.fromisoformat(last_success.replace("Z", "+00:00"))
                    if current - last < timedelta(hours=settings["interval_hours"]):
                        return {"created": False, "reason": "not_due"}
                except ValueError:
                    pass
            self.database.set_setting(self.LAST_ATTEMPT_KEY, current.isoformat())
            self.manager.retention_count = settings["retention_count"]
            try:
                backup = self.manager.create_backup("scheduled" if not force else "manual")
                self.database.set_setting(self.LAST_SUCCESS_KEY, current.isoformat())
                self.database.set_setting(self.LAST_ERROR_KEY, "")
                retention = self.manager.prune()
                return {"created": True, "backup": backup, "retention": retention}
            except Exception as exc:
                self.database.set_setting(self.LAST_ERROR_KEY, f"{type(exc).__name__}: {exc}"[:1000])
                raise
        finally:
            self._run_lock.release()

    def _loop(self) -> None:
        try:
            self.run_if_due()
        except Exception:
            pass
        while not self._stop_event.wait(self.poll_seconds):
            try:
                self.run_if_due()
            except Exception:
                continue

    def start(self) -> bool:
        if self._thread and self._thread.is_alive():
            return False
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="oleg-knowledge-backup", daemon=True)
        self._thread.start()
        return True

    def stop(self, timeout: float = 5.0) -> bool:
        self._stop_event.set()
        thread = self._thread
        if thread is None:
            return True
        thread.join(max(0.0, float(timeout)))
        stopped = not thread.is_alive()
        if stopped:
            self._thread = None
        return stopped
