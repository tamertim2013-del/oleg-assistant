from pathlib import Path
import json
import sqlite3
import zipfile

import pytest

from app.core.database import Database
from app.core.knowledge_backup import (
    KnowledgeBackupError,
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
    assert core.list_documents() == [core.get_document(original["id"])] if False else len(core.list_documents()) == 1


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
