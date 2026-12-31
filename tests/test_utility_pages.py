from __future__ import annotations

import os
from uuid import uuid4

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from app.ui.utility_pages import TasksPage


# Keep the QApplication wrapper alive until the test module is unloaded.
_APP = (QApplication.instance() or QApplication([])) if os.name != "nt" else None


class FakeDatabase:
    def __init__(self):
        self.rows = []

    def list_tasks(self):
        return [dict(row) for row in self.rows]

    def create_task(self, title, due_at):
        task_id = str(uuid4())
        self.rows.append({
            "id": task_id, "title": title, "due_at": due_at,
            "status": "scheduled",
        })
        return task_id

    def update_task(self, task_id, title, due_at):
        row = next(row for row in self.rows if row["id"] == task_id)
        row.update(title=title, due_at=due_at)

    def delete_task(self, task_id):
        self.rows = [row for row in self.rows if row["id"] != task_id]


def _app():
    return _APP


@pytest.mark.skipif(os.name == "nt", reason="Hosted Windows runners are headless; native UI is covered by UIA-X.")
def test_reminder_page_exposes_stable_ids_and_supports_crud(monkeypatch):
    _app()
    db = FakeDatabase()
    page = TasksPage(db)

    page._task_dialog = lambda task=None: ("Call the supplier", None)
    page.add_task()
    assert len(db.rows) == 1
    task_id = db.rows[0]["id"]
    assert page.list.item(0).data(page.TASK_ID_ROLE) == task_id

    page.list.setCurrentRow(0)
    page._task_dialog = lambda task=None: ("Call the supplier tomorrow", None)
    page.edit_task()
    assert db.rows[0]["title"] == "Call the supplier tomorrow"

    monkeypatch.setattr(
        QMessageBox, "question",
        lambda *args, **kwargs: QMessageBox.StandardButton.Yes,
    )
    page.delete_task()
    assert db.rows == []
    assert page.list.count() == 0
    page.close()
