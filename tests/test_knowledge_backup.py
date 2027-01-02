import multiprocessing
import threading
import time
import zipfile
from pathlib import Path

import pytest

from app.core.database import Database
from app.core.knowledge_backup import (
    KnowledgeBackupError,
    KnowledgeBackupManager,
    create_database_backup,
    inspect_database_backup,
    restore_database_backup,
)
from app.core.knowledge_core import OlegKnowledgeCore



def _hold_database_maintenance_in_child(db_path, acquired, release):
    db = Database(Path(db_path))
    with db.maintenance():
        acquired.set()
        if not release.wait(15):
            raise TimeoutError("Parent did not release cross-process maintenance test lock")


def test_backup_is_verified_and_restores_knowledge(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    core = OlegKnowledgeCore(db)
    original = core.upsert_document("Original", "important knowledge")
    backup = tmp_path / "backups" / "oleg.zip"
    manifest = create_database_backup(db, backup)
    assert manifest["integrity"] == "ok"
    assert inspect_database_backup(backup)["verified"] is True

    core.upsert_document("Later", "new data")
    restored = restore_database_backup(db, backup)
    assert restored["restored"] is True
    assert core.get_document(original["id"])["content"] == "important knowledge"
    assert len(core.list_documents()) == 1


def test_backup_rejects_modified_payload(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    backup = tmp_path / "oleg.zip"
    create_database_backup(db, backup)
    damaged = tmp_path / "damaged.zip"
    with zipfile.ZipFile(backup) as source, zipfile.ZipFile(damaged, "w") as target:
        target.writestr("manifest.json", source.read("manifest.json"))
        payload = bytearray(source.read("oleg.sqlite3"))
        payload[-1] ^= 1
        target.writestr("oleg.sqlite3", payload)
    with pytest.raises(KnowledgeBackupError, match="checksum"):
        inspect_database_backup(damaged)


def test_backup_rejects_unexpected_archive_members(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    backup = tmp_path / "oleg.zip"
    create_database_backup(db, backup)
    bad = tmp_path / "extra.zip"
    with zipfile.ZipFile(backup) as source, zipfile.ZipFile(bad, "w") as target:
        for name in source.namelist():
            target.writestr(name, source.read(name))
        target.writestr("../../outside.txt", "no")
    with pytest.raises(KnowledgeBackupError, match="members"):
        inspect_database_backup(bad)


def test_backup_restore_preserves_database_integrity_and_other_tables(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    with db.connection() as conn:
        conn.execute("INSERT INTO notes VALUES(?,?,?,?,?)", ("n1", "Note", "Body", "now", "now"))
    backup = tmp_path / "oleg.zip"
    create_database_backup(db, backup)
    with db.connection() as conn:
        conn.execute("DELETE FROM notes")
    restore_database_backup(db, backup)
    with db.connection() as conn:
        assert conn.execute("SELECT content FROM notes WHERE id='n1'").fetchone()[0] == "Body"
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_manager_requires_approval_and_creates_pre_restore_copy(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    core = OlegKnowledgeCore(db)
    manager = KnowledgeBackupManager(db, tmp_path / "backups", retention_count=3)
    core.upsert_document("Before", "original")
    backup = manager.create_backup("manual")
    core.upsert_document("After", "later")
    with pytest.raises(KnowledgeBackupError, match="approval"):
        manager.restore(backup["path"])
    result = manager.restore(backup["path"], approved=True)
    assert result["restored"] is True
    assert result["pre_restore_backup"]
    assert len(core.list_documents()) == 1
    assert manager.list_backups(verify=True)


def test_manager_retention_prunes_only_verified_old_backups(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    manager = KnowledgeBackupManager(db, tmp_path / "backups", retention_count=2)
    for _ in range(4):
        manager.create_backup("manual")
    result = manager.prune()
    assert result["retained"] == 2
    assert len(manager.list_backups()) == 2


def test_backup_rejects_non_zip_destination(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    with pytest.raises(KnowledgeBackupError, match="zip"):
        create_database_backup(db, tmp_path / "backup.sqlite3")


def test_database_maintenance_blocks_other_sessions_and_allows_nested_restore_access(tmp_path):
    import threading
    import time

    db = Database(tmp_path / "oleg.sqlite3")
    attempted = threading.Event()
    entered = threading.Event()

    def open_session():
        attempted.set()
        with db.connection():
            entered.set()

    with db.maintenance():
        # Reentrant access from the maintenance owner must remain possible.
        with db.connection() as conn:
            assert conn.execute("SELECT 1").fetchone()[0] == 1

        worker = threading.Thread(target=open_session, daemon=True)
        worker.start()
        assert attempted.wait(1)
        time.sleep(0.05)
        assert not entered.is_set(), "normal database sessions must wait during maintenance"

    worker.join(timeout=2)
    assert not worker.is_alive()
    assert entered.is_set()


def test_backup_manager_restore_uses_database_maintenance_gate(tmp_path):
    import threading

    db = Database(tmp_path / "oleg.sqlite3")
    manager = KnowledgeBackupManager(db, tmp_path / "backups")
    with db.connection() as conn:
        conn.execute("INSERT INTO notes VALUES(?,?,?,?,?)", ("before", "Before", "body", "now", "now"))
    backup = manager.create_backup("before-restore")

    # A normal connection from another thread must not enter while restore owns maintenance.
    entered = threading.Event()
    def open_session():
        with db.connection():
            entered.set()

    with db.maintenance():
        worker = threading.Thread(target=open_session, daemon=True)
        worker.start()
        assert not entered.wait(0.05)
    worker.join(timeout=2)
    assert not worker.is_alive()
    assert entered.is_set()

    # Restore path remains reentrant under the manager's maintenance context.
    result = manager.restore(backup["path"], approved=True)
    assert result["restored"] is True


def test_database_instances_for_same_file_share_maintenance_gate(tmp_path):
    import threading

    path = tmp_path / "oleg.sqlite3"
    owner = Database(path)
    other_instance = Database(path)
    attempted = threading.Event()
    entered = threading.Event()

    def open_session():
        attempted.set()
        with other_instance.connection():
            entered.set()

    with owner.maintenance():
        worker = threading.Thread(target=open_session, daemon=True)
        worker.start()
        assert attempted.wait(1)
        assert not entered.wait(0.05)

    worker.join(timeout=2)
    assert not worker.is_alive()
    assert entered.is_set()


def test_direct_restore_waits_for_database_maintenance_gate(tmp_path):
    import threading

    db = Database(tmp_path / "oleg.sqlite3")
    backup = tmp_path / "snapshot.zip"
    create_database_backup(db, backup)
    finished = threading.Event()
    errors = []

    def restore():
        try:
            restore_database_backup(db, backup)
        except Exception as exc:
            errors.append(exc)
        finally:
            finished.set()

    with db.maintenance():
        worker = threading.Thread(target=restore, daemon=True)
        worker.start()
        assert not finished.wait(0.05)

    worker.join(timeout=2)
    assert not worker.is_alive()
    assert finished.is_set()
    assert not errors



def test_database_maintenance_lock_is_shared_across_processes(tmp_path):
    path = tmp_path / "oleg.sqlite3"
    owner = Database(path)
    context = multiprocessing.get_context("spawn")
    acquired = context.Event()
    release = context.Event()
    process = context.Process(
        target=_hold_database_maintenance_in_child,
        args=(str(path), acquired, release),
    )
    process.start()
    attempted = threading.Event()
    entered = threading.Event()

    def open_session():
        attempted.set()
        with owner.connection():
            entered.set()

    try:
        assert acquired.wait(10), "child process did not acquire the maintenance lock"
        worker = threading.Thread(target=open_session, daemon=True)
        worker.start()
        assert attempted.wait(2)
        assert not entered.wait(0.25), "parent connection entered while child process held maintenance"
        release.set()
        process.join(timeout=10)
        assert not process.is_alive()
        worker.join(timeout=10)
        assert not worker.is_alive()
        assert entered.is_set(), "parent connection did not resume after child released maintenance"
        assert process.exitcode == 0
    finally:
        release.set()
        process.join(timeout=3)
        if process.is_alive():
            process.terminate()
            process.join(timeout=3)
