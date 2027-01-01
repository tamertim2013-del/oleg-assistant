from datetime import datetime, timedelta, timezone

import pytest

from app.core.database import Database
from app.core.knowledge_backup import KnowledgeBackupManager, KnowledgeBackupScheduler


def test_scheduler_creates_first_backup_and_persists_schedule(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    manager = KnowledgeBackupManager(db, tmp_path / "backups")
    scheduler = KnowledgeBackupScheduler(db, manager, poll_seconds=5)

    result = scheduler.run_if_due(now=datetime(2026, 12, 31, tzinfo=timezone.utc))
    assert result["created"] is True
    status = scheduler.status()
    assert status["enabled"] is True
    assert status["interval_hours"] == 24
    assert status["last_success"] == "2026-12-31T00:00:00+00:00"
    assert len(manager.list_backups()) == 1


def test_scheduler_respects_interval_and_disabled_state(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    manager = KnowledgeBackupManager(db, tmp_path / "backups")
    scheduler = KnowledgeBackupScheduler(db, manager)
    now = datetime(2026, 12, 31, tzinfo=timezone.utc)

    assert scheduler.run_if_due(now=now)["created"] is True
    assert scheduler.run_if_due(now=now + timedelta(hours=23))["reason"] == "not_due"
    scheduler.configure(enabled=False, interval_hours=24, retention_count=7)
    assert scheduler.run_if_due(now=now + timedelta(days=2))["reason"] == "disabled"
    assert scheduler.status()["retention_count"] == 7


def test_scheduler_configuration_validates_bounds(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    scheduler = KnowledgeBackupScheduler(db, KnowledgeBackupManager(db, tmp_path / "backups"))
    with pytest.raises(ValueError):
        scheduler.configure(enabled=True, interval_hours=0, retention_count=10)
    with pytest.raises(ValueError):
        scheduler.configure(enabled=True, interval_hours=24, retention_count=0)


def test_scheduler_can_start_and_stop_cleanly(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    scheduler = KnowledgeBackupScheduler(db, KnowledgeBackupManager(db, tmp_path / "backups"), poll_seconds=5)
    assert scheduler.start() is True
    assert scheduler.start() is False
    assert scheduler.stop(timeout=3) is True
    assert scheduler.status()["running"] is False
