from app.core.database import Database


def test_new_schema_keeps_existing_notes_and_reminders(tmp_path):
    db_path = tmp_path / "oleg.sqlite3"
    db = Database(db_path)
    db.create_note("Старая заметка", "Старый текст")
    reminder_id = db.create_task("Старое напоминание", None)

    upgraded = Database(db_path)

    assert upgraded.list_notes()[0]["title"] == "Старая заметка"
    assert any(item["id"] == reminder_id for item in upgraded.list_tasks())
    assert upgraded.list_memories() == []
    assert upgraded.list_agent_tasks() == []


def test_security_schema_is_additive_and_does_not_rewrite_existing_records(tmp_path):
    db_path = tmp_path / "oleg.sqlite3"
    db = Database(db_path)
    db.create_note("До обновления", "Содержимое заметки")
    task_id = db.create_task("Старое напоминание", "2026-12-31T10:00:00+00:00")

    upgraded = Database(db_path)
    with upgraded.connection() as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    assert "security_audit" in tables
    assert "approval_requests" in tables
    assert upgraded.list_notes()[0]["content"] == "Содержимое заметки"
    assert any(row["id"] == task_id for row in upgraded.list_tasks())


def test_recent_conversations_and_first_message_title(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    conversation_id = db.create_conversation()
    db.add_message(conversation_id, "user", "Создай задачу на завтра")
    db.title_conversation_from_first_message(conversation_id, "Создай задачу на завтра")

    conversations = db.list_conversations()
    assert conversations[0]["id"] == conversation_id
    assert conversations[0]["title"] == "Создай задачу на завтра"


def test_conversation_title_is_not_overwritten_after_first_message(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    conversation_id = db.create_conversation()
    db.title_conversation_from_first_message(conversation_id, "Первое сообщение")
    db.title_conversation_from_first_message(conversation_id, "Второе сообщение")
    conversations = db.list_conversations()
    assert conversations[0]["title"] == "Первое сообщение"


def test_task_reminder_and_agent_task_crud(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    reminder_id = db.create_task("До", None)
    db.update_task(reminder_id, "После", "2026-12-20T09:00:00+05:00")
    assert next(t for t in db.list_tasks() if t["id"] == reminder_id)["title"] == "После"
    db.delete_task(reminder_id)
    assert not any(t["id"] == reminder_id for t in db.list_tasks())

    agent_id = db.create_agent_task("До", "Описание", "normal")
    db.edit_agent_task(agent_id, "После", "Новое описание", "high")
    edited = db.get_agent_task(agent_id)
    assert edited["title"] == "После" and edited["priority"] == "high"
    db.delete_agent_task(agent_id)
    assert db.get_agent_task(agent_id) is None


def test_note_and_memory_crud(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    note_id = db.create_note("Черновик", "Текст")
    note = db.list_notes()[0]
    db.update_note(note["id"], "Обновлено", "Новый текст")
    assert db.list_notes()[0]["title"] == "Обновлено"
    db.delete_note(note["id"])
    assert db.list_notes() == []

    memory_id = db.create_memory("Факт", "Значение")
    db.update_memory(memory_id, "Изменено", "Другое", "projects", "oleg")
    memory = db.list_memories()[0]
    assert memory["title"] == "Изменено" and memory["category"] == "projects"
    db.delete_memory(memory_id)
    assert db.list_memories() == []


import hashlib
import multiprocessing
import sqlite3
import threading

import pytest

from app.core.database_lock import maintenance_lock_for
from app.core.database_migrations import Migration, MigrationError, run_migrations


def _hold_maintenance_lock_in_child(database_path, acquired, release):
    with maintenance_lock_for(database_path).hold():
        acquired.set()
        if not release.wait(15):
            raise TimeoutError("Parent did not release migration maintenance lock")



def test_legacy_database_is_backed_up_before_baseline_migration(tmp_path):
    db_path = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(db_path) as connection:
        connection.execute("CREATE TABLE notes (id TEXT PRIMARY KEY, title TEXT NOT NULL)")
        connection.execute("INSERT INTO notes VALUES ('n1', 'legacy note')")

    db = Database(db_path)
    with db.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
        assert connection.execute(
            "SELECT name FROM schema_migrations WHERE version=1"
        ).fetchone()[0] == "baseline_schema"
        assert connection.execute("SELECT title FROM notes WHERE id='n1'").fetchone()[0] == "legacy note"

    backups = list((tmp_path / "backups" / "migrations").glob("*.sqlite3"))
    assert len(backups) == 1
    with sqlite3.connect(db_path) as connection:
        recorded_backup = connection.execute(
            "SELECT backup_path, backup_sha256 FROM schema_migrations WHERE version=1"
        ).fetchone()
    assert recorded_backup[0] == str(backups[0])
    assert recorded_backup[1] == hashlib.sha256(backups[0].read_bytes()).hexdigest()
    with sqlite3.connect(backups[0]) as backup:
        assert backup.execute("PRAGMA user_version").fetchone()[0] == 0
        assert backup.execute("SELECT title FROM notes WHERE id='n1'").fetchone()[0] == "legacy note"


def test_baseline_migration_is_idempotent_and_does_not_create_repeat_backups(tmp_path):
    db_path = tmp_path / "oleg.sqlite3"
    Database(db_path)
    Database(db_path)

    with sqlite3.connect(db_path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0] == 1
    assert len(list((tmp_path / "backups" / "migrations").glob("*.sqlite3"))) == 0


def test_failed_migration_rolls_back_schema_and_keeps_pre_migration_backup(tmp_path):
    db_path = tmp_path / "oleg.sqlite3"
    run_migrations(db_path, [Migration(1, "initial", "CREATE TABLE stable (id INTEGER PRIMARY KEY);")])

    with pytest.raises(MigrationError, match="pre-migration backup retained"):
        run_migrations(
            db_path,
            [
                Migration(1, "initial", "CREATE TABLE stable (id INTEGER PRIMARY KEY);"),
                Migration(
                    2,
                    "broken",
                    "CREATE TABLE should_rollback (id INTEGER PRIMARY KEY);\n"
                    "INSERT INTO missing_table VALUES (1);",
                ),
            ],
        )

    with sqlite3.connect(db_path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
        assert connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='should_rollback'"
        ).fetchone() is None
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert len(list((tmp_path / "backups" / "migrations").glob("*.sqlite3"))) == 1


def test_migration_runner_rejects_duplicate_and_future_schema_versions(tmp_path):
    db_path = tmp_path / "oleg.sqlite3"
    with pytest.raises(MigrationError, match="Duplicate"):
        run_migrations(
            db_path,
            [Migration(1, "one", "CREATE TABLE a (id INTEGER);"),
             Migration(1, "duplicate", "CREATE TABLE b (id INTEGER);")],
        )

    with sqlite3.connect(db_path) as connection:
        connection.execute("PRAGMA user_version = 3")
    with pytest.raises(MigrationError, match="newer than supported"):
        run_migrations(db_path, [Migration(1, "one", "CREATE TABLE a (id INTEGER);")])


def test_migration_runner_rejects_modified_applied_migration(tmp_path):
    db_path = tmp_path / "oleg.sqlite3"
    original = Migration(1, "initial", "CREATE TABLE stable (id INTEGER PRIMARY KEY);")
    run_migrations(db_path, [original])

    with pytest.raises(MigrationError, match="checksum mismatch"):
        run_migrations(
            db_path,
            [Migration(1, "initial", "CREATE TABLE changed (id INTEGER PRIMARY KEY);")],
        )


def test_migration_runner_rejects_missing_applied_migration_history(tmp_path):
    db_path = tmp_path / "oleg.sqlite3"
    run_migrations(
        db_path,
        [Migration(1, "initial", "CREATE TABLE stable (id INTEGER PRIMARY KEY);")],
    )
    with sqlite3.connect(db_path) as connection:
        connection.execute("DROP TABLE schema_migrations")

    with pytest.raises(MigrationError, match="history is missing"):
        run_migrations(
            db_path,
            [Migration(1, "initial", "CREATE TABLE stable (id INTEGER PRIMARY KEY);")],
        )



def test_migration_runner_waits_for_cross_process_maintenance_lock(tmp_path):
    db_path = tmp_path / "oleg.sqlite3"
    context = multiprocessing.get_context("spawn")
    acquired = context.Event()
    release = context.Event()
    process = context.Process(
        target=_hold_maintenance_lock_in_child,
        args=(str(db_path), acquired, release),
    )
    process.start()
    started = threading.Event()
    finished = threading.Event()
    errors = []

    def migrate():
        started.set()
        try:
            run_migrations(
                db_path,
                [Migration(1, "initial", "CREATE TABLE migration_gate (id INTEGER PRIMARY KEY);")],
            )
        except BaseException as exc:
            errors.append(exc)
        finally:
            finished.set()

    try:
        assert acquired.wait(10), "child process did not acquire the maintenance lock"
        worker = threading.Thread(target=migrate, daemon=True)
        worker.start()
        assert started.wait(2)
        assert not finished.wait(0.3), "migration started while another process held maintenance"
        release.set()
        process.join(timeout=10)
        worker.join(timeout=10)
        assert not process.is_alive()
        assert not worker.is_alive()
        assert process.exitcode == 0
        assert finished.is_set()
        assert not errors
        with sqlite3.connect(db_path) as connection:
            assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
            assert connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='migration_gate'"
            ).fetchone() is not None
    finally:
        release.set()
        process.join(timeout=3)
        if process.is_alive():
            process.terminate()
            process.join(timeout=3)

def test_migration_runner_rolls_back_foreign_key_violations(tmp_path):
    db_path = tmp_path / "oleg.sqlite3"
    run_migrations(
        db_path,
        [Migration(1, "initial", "CREATE TABLE stable (id INTEGER PRIMARY KEY);")],
    )

    with pytest.raises(MigrationError, match="foreign-key check failed"):
        run_migrations(
            db_path,
            [
                Migration(1, "initial", "CREATE TABLE stable (id INTEGER PRIMARY KEY);"),
                Migration(
                    2,
                    "invalid_foreign_key",
                    "CREATE TABLE parents (id INTEGER PRIMARY KEY);\\n"
                    "CREATE TABLE children (id INTEGER PRIMARY KEY, parent_id INTEGER NOT NULL, "
                    "FOREIGN KEY(parent_id) REFERENCES parents(id));\\n"
                    "INSERT INTO children (id, parent_id) VALUES (1, 999);",
                ),
            ],
        )

    with sqlite3.connect(db_path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
        assert connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='children'"
        ).fetchone() is None
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    backups = list((tmp_path / "backups" / "migrations").glob("*.sqlite3"))
    assert len(backups) == 1
