import zipfile
import threading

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



def _assert_direct_operation_waits_for_maintenance_lock(db, operation):
    started = threading.Event()
    finished = threading.Event()
    errors = []

    def run():
        started.set()
        try:
            operation()
        except BaseException as exc:
            errors.append(exc)
        finally:
            finished.set()

    worker = threading.Thread(target=run, daemon=True)
    with db.maintenance():
        worker.start()
        assert started.wait(1)
        assert not finished.wait(0.2), "operation bypassed the database maintenance lock"
    assert finished.wait(5), "operation did not resume after maintenance lock release"
    worker.join(timeout=1)
    assert not errors


def test_direct_backup_waits_for_database_maintenance_lock(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    destination = tmp_path / "direct-backup.zip"
    _assert_direct_operation_waits_for_maintenance_lock(
        db, lambda: create_database_backup(db, destination)
    )
    assert inspect_database_backup(destination)["verified"] is True


def test_direct_restore_waits_for_database_maintenance_lock(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    backup = tmp_path / "restore-source.zip"
    create_database_backup(db, backup)
    _assert_direct_operation_waits_for_maintenance_lock(
        db, lambda: restore_database_backup(db, backup)
    )
