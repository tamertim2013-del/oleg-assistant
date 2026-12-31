from __future__ import annotations

"""Integrity-checked, portable SQLite backup/restore for Oleg's local database."""

import hashlib
import json
import re
import sqlite3
import tempfile
import zipfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote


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
        source = _readonly_connection(snapshot)
        target = database.connect()
        try:
            source.backup(target)
            target.commit()
            result = target.execute("PRAGMA integrity_check").fetchone()[0]
            if result != "ok":
                raise KnowledgeBackupError(f"Restored database integrity check failed: {result}")
        except sqlite3.Error as exc:
            raise KnowledgeBackupError(f"Database restore failed: {exc}") from exc
        finally:
            target.close()
            source.close()
    return {"restored": True, "integrity": "ok", "backup": Path(backup_path).name}


class KnowledgeBackupManager:
    """Retention-aware backup catalog with guarded restore and automatic rollback copy."""

    def __init__(self, database: Any, backup_dir: str | Path, retention_count: int = 20) -> None:
        if retention_count < 1:
            raise ValueError("retention_count must be at least 1")
        self.database = database
        self.backup_dir = Path(backup_dir)
        self.retention_count = int(retention_count)

    def create_backup(self, purpose: str = "scheduled") -> dict[str, Any]:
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
        items = self.list_backups(verify=True)
        valid = [item for item in items if item.get("valid")]
        removed = []
        for item in valid[self.retention_count:]:
            Path(item["path"]).unlink(missing_ok=True)
            removed.append(item["name"])
        return {"retained": min(len(valid), self.retention_count), "removed": removed}

    def restore(self, backup_path: str | Path, approved: bool = False) -> dict[str, Any]:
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
