from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .database_lock import maintenance_lock_for
from uuid import uuid4


class MigrationError(RuntimeError):
    """Raised when a database migration cannot be applied safely."""


@dataclass(frozen=True, slots=True)
class Migration:
    version: int
    name: str
    sql: str

    def __post_init__(self) -> None:
        if self.version < 1:
            raise ValueError("Migration versions must be positive")
        if not self.name.strip() or not self.sql.strip():
            raise ValueError("Migration name and SQL are required")


def _execute_script(connection: sqlite3.Connection, script: str) -> None:
    statement = ""
    for character in script:
        statement += character
        if character == ";" and sqlite3.complete_statement(statement):
            sql = statement.strip()
            if sql:
                connection.execute(sql)
            statement = ""
    if statement.strip():
        if not sqlite3.complete_statement(statement):
            raise MigrationError("Migration contains an incomplete SQL statement")
        connection.execute(statement.strip())

def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _backup_database(database_path: Path, target_version: int) -> str:
    backup_dir = database_path.parent / "backups" / "migrations"
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup_path = backup_dir / (
        f"{database_path.stem}.pre-v{target_version}-{timestamp}-{uuid4().hex[:8]}.sqlite3"
    )
    source = sqlite3.connect(str(database_path), timeout=30)
    destination = sqlite3.connect(str(backup_path), timeout=30)
    try:
        source.backup(destination)
        destination.commit()
        integrity = destination.execute("PRAGMA integrity_check").fetchone()
        if integrity != ("ok",):
            raise MigrationError(f"Pre-migration backup is not healthy: {integrity}")
    except BaseException:
        destination.close()
        backup_path.unlink(missing_ok=True)
        raise
    else:
        destination.close()
    finally:
        source.close()
    return str(backup_path)


def _run_migrations_locked(
    database_path: str | Path,
    migrations: list[Migration] | tuple[Migration, ...],
) -> list[int]:
    """Apply ordered SQLite migrations with a durable pre-migration snapshot.

    SQLite BEGIN IMMEDIATE serializes migration writers across processes. Each
    migration is atomic; a failed migration rolls back while its backup remains.
    """
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(migrations, key=lambda item: item.version)
    if len({item.version for item in ordered}) != len(ordered):
        raise MigrationError("Duplicate migration version")

    applied: list[int] = []
    database_had_state = path.exists() and path.stat().st_size > 0
    connection = sqlite3.connect(str(path), timeout=30, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout=30000")
    connection.execute("PRAGMA journal_mode=WAL")
    try:
        current = int(connection.execute("PRAGMA user_version").fetchone()[0])
        highest = ordered[-1].version if ordered else 0
        if current > highest:
            raise MigrationError(
                f"Database schema version {current} is newer than supported version {highest}"
            )
        if current > 0:
            ledger_exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
            ).fetchone()
            if ledger_exists is None:
                raise MigrationError(
                    f"Database schema version is {current}, but migration history is missing"
                )
            ledger_rows = {
                int(row["version"]): row["checksum_sha256"]
                for row in connection.execute(
                    "SELECT version, checksum_sha256 FROM schema_migrations"
                )
            }
            for migration in ordered:
                if migration.version <= current:
                    expected_checksum = hashlib.sha256(
                        migration.sql.encode("utf-8")
                    ).hexdigest()
                    recorded_checksum = ledger_rows.get(migration.version)
                    if recorded_checksum != expected_checksum:
                        raise MigrationError(
                            f"Applied migration {migration.version} checksum mismatch "
                            "or missing migration history"
                        )
        expected_versions = list(range(current + 1, highest + 1))
        available_versions = [item.version for item in ordered if item.version > current]
        if available_versions != expected_versions:
            raise MigrationError(
                f"Migration sequence has a gap: expected {expected_versions}, got {available_versions}"
            )

        for migration in ordered:
            # Snapshot before every schema-changing migration. Fresh/empty databases
            # have no user state to protect and do not need a redundant backup.
            backup_path = (
                _backup_database(path, migration.version)
                if database_had_state and current < migration.version
                else ""
            )
            connection.execute("BEGIN IMMEDIATE")
            try:
                locked_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
                if locked_version > highest:
                    raise MigrationError(
                        f"Database schema version {locked_version} is newer than supported version {highest}"
                    )
                if locked_version >= migration.version:
                    connection.rollback()
                    current = locked_version
                    database_had_state = True
                    continue
                if locked_version != migration.version - 1:
                    raise MigrationError(
                        f"Unexpected schema version {locked_version} before migration {migration.version}"
                    )
                _execute_script(connection, migration.sql)
                connection.execute(
                    """CREATE TABLE IF NOT EXISTS schema_migrations (
                        version INTEGER PRIMARY KEY,
                        name TEXT NOT NULL,
                        checksum_sha256 TEXT NOT NULL,
                        applied_at TEXT NOT NULL,
                        backup_path TEXT NOT NULL DEFAULT '',
                        backup_sha256 TEXT NOT NULL DEFAULT ''
                    )"""
                )
                checksum = hashlib.sha256(migration.sql.encode("utf-8")).hexdigest()
                backup_sha256 = _sha256_file(Path(backup_path)) if backup_path else ""
                connection.execute(
                    """INSERT INTO schema_migrations
                       (version, name, checksum_sha256, applied_at, backup_path, backup_sha256)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (
                        migration.version,
                        migration.name,
                        checksum,
                        datetime.now(timezone.utc).isoformat(),
                        backup_path,
                        backup_sha256,
                    ),
                )
                connection.execute(f"PRAGMA user_version = {migration.version}")
                integrity = connection.execute("PRAGMA integrity_check").fetchone()
                if integrity is None or integrity[0] != "ok":
                    detail = integrity[0] if integrity is not None else "no result"
                    raise MigrationError(
                        f"Database integrity check failed after migration {migration.version}: {detail}"
                    )
                foreign_key_violations = connection.execute(
                    "PRAGMA foreign_key_check"
                ).fetchall()
                if foreign_key_violations:
                    first = foreign_key_violations[0]
                    raise MigrationError(
                        "Database foreign-key check failed after migration "
                        f"{migration.version}: table={first[0]!r}, rowid={first[1]!r}, "
                        f"parent={first[2]!r}, constraint_index={first[3]!r}; "
                        f"{len(foreign_key_violations)} violation(s) found"
                    )
                connection.commit()
                current = migration.version
                database_had_state = True
                applied.append(current)
            except BaseException as exc:
                connection.rollback()
                if backup_path:
                    raise MigrationError(
                        f"Migration {migration.version} ({migration.name}) failed; "
                        f"pre-migration backup retained at {backup_path}: {exc}"
                    ) from exc
                raise
        return applied
    finally:
        connection.close()



def run_migrations(
    database_path: str | Path,
    migrations: list[Migration] | tuple[Migration, ...],
) -> list[int]:
    """Serialize migration backup + execution with every managed DB session."""
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with maintenance_lock_for(path).hold():
        return _run_migrations_locked(path, migrations)
