from __future__ import annotations

"""Integrity-checked, portable SQLite backup/restore for Oleg's local database."""

import hashlib
import json
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


FORMAT_VERSION = 1
DATABASE_MEMBER = "oleg.sqlite3"
MANIFEST_MEMBER = "manifest.json"
MAX_BACKUP_BYTES = 2 * 1024 * 1024 * 1024


class KnowledgeBackupError(ValueError):
    """Raised when a backup is invalid, incompatible, or cannot be restored."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _integrity(path: Path) -> str:
    try:
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as conn:
            rows = conn.execute("PRAGMA integrity_check").fetchall()
            if rows != [("ok",)]:
                return "; ".join(str(row[0]) for row in rows[:20])
            return "ok"
    except sqlite3.Error as exc:
        raise KnowledgeBackupError(f"SQLite integrity check failed: {exc}") from exc


def create_database_backup(database: Any, destination: str | Path) -> dict[str, Any]:
    """Create a consistent SQLite snapshot and a SHA-256 protected manifest."""
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.suffix.lower() != ".zip":
        raise KnowledgeBackupError("Backup destination must use .zip extension")
    with tempfile.TemporaryDirectory(prefix="oleg-backup-") as folder:
        snapshot = Path(folder) / DATABASE_MEMBER
        source = database.connect()
        output = sqlite3.connect(snapshot)
        try:
            source.execute("PRAGMA wal_checkpoint(PASSIVE)")
            source.backup(output)
            output.commit()
        finally:
            output.close()
            source.close()
        integrity = _integrity(snapshot)
        if integrity != "ok":
            raise KnowledgeBackupError(f"Snapshot integrity check failed: {integrity}")
        with sqlite3.connect(f"file:{snapshot}?mode=ro", uri=True) as conn:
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
        temporary = target.with_name(target.name + ".tmp")
        try:
            with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.write(snapshot, DATABASE_MEMBER)
                archive.writestr(MANIFEST_MEMBER, json.dumps(manifest, ensure_ascii=False, sort_keys=True))
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    return manifest


def inspect_database_backup(backup_path: str | Path) -> dict[str, Any]:
    """Validate archive layout, manifest, payload digest, and SQLite integrity."""
    path = Path(backup_path)
    if not path.is_file():
        raise KnowledgeBackupError("Backup file does not exist")
    try:
        with zipfile.ZipFile(path, "r") as archive:
            names = archive.namelist()
            if sorted(names) != sorted([DATABASE_MEMBER, MANIFEST_MEMBER]):
                raise KnowledgeBackupError("Unexpected backup archive members")
            if any(info.file_size > MAX_BACKUP_BYTES for info in archive.infolist()):
                raise KnowledgeBackupError("Backup member exceeds the size limit")
            manifest = json.loads(archive.read(MANIFEST_MEMBER).decode("utf-8"))
            if manifest.get("format") != "oleg-sqlite-backup" or manifest.get("format_version") != FORMAT_VERSION:
                raise KnowledgeBackupError("Unsupported backup format or version")
            payload = archive.read(DATABASE_MEMBER)
    except (zipfile.BadZipFile, UnicodeDecodeError, json.JSONDecodeError, OSError) as exc:
        raise KnowledgeBackupError(f"Cannot read backup: {exc}") from exc
    if len(payload) > MAX_BACKUP_BYTES:
        raise KnowledgeBackupError("Backup database exceeds the size limit")
    digest = hashlib.sha256(payload).hexdigest()
    if digest != manifest.get("database_sha256") or len(payload) != manifest.get("database_size"):
        raise KnowledgeBackupError("Backup checksum or size mismatch")
    with tempfile.TemporaryDirectory(prefix="oleg-verify-") as folder:
        snapshot = Path(folder) / DATABASE_MEMBER
        snapshot.write_bytes(payload)
        integrity = _integrity(snapshot)
        if integrity != "ok":
            raise KnowledgeBackupError(f"Backup database is corrupt: {integrity}")
        with sqlite3.connect(f"file:{snapshot}?mode=ro", uri=True) as conn:
            actual_tables = int(conn.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchone()[0])
            schema_version = int(conn.execute("PRAGMA user_version").fetchone()[0])
    if actual_tables != manifest.get("table_count") or schema_version != manifest.get("sqlite_user_version"):
        raise KnowledgeBackupError("Backup metadata does not match the database")
    return {**manifest, "verified": True}


def restore_database_backup(database: Any, backup_path: str | Path) -> dict[str, Any]:
    """Restore a verified snapshot through SQLite's online backup API."""
    inspect_database_backup(backup_path)
    with tempfile.TemporaryDirectory(prefix="oleg-restore-") as folder:
        snapshot = Path(folder) / DATABASE_MEMBER
        with zipfile.ZipFile(backup_path, "r") as archive:
            snapshot.write_bytes(archive.read(DATABASE_MEMBER))
        source = sqlite3.connect(f"file:{snapshot}?mode=ro", uri=True)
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
    return {"restored": True, "integrity": "ok", "backup": str(Path(backup_path).name)}
