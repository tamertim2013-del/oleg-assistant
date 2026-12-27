from __future__ import annotations

from datetime import datetime, timezone
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QListWidget, QListWidgetItem,
    QDialog, QFormLayout, QLineEdit, QTextEdit, QDateTimeEdit, QMessageBox, QCheckBox,
)

from app.core.database import Database
from app.core.time_utils import format_local_datetime


class NotesPage(QWidget):
    def __init__(self, db: Database) -> None:
        super().__init__()
        self.db = db
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        header = QHBoxLayout()
        title = QLabel("Заметки")
        title.setObjectName("pageTitle")
        header.addWidget(title)
        header.addStretch(1)
        add = QPushButton("＋ Новая заметка")
        add.setObjectName("primaryButton")
        add.clicked.connect(self.add_note)
        header.addWidget(add)
        layout.addLayout(header)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(self.open_note)
        layout.addWidget(self.list, 1)
        self.refresh()

    def refresh(self) -> None:
        self.list.clear()
        for note in self.db.list_notes():
            self.list.addItem(f"{note['title']}   ·   {format_local_datetime(note['updated_at'])}")

    def add_note(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Новая заметка")
        form = QFormLayout(dialog)
        title = QLineEdit()
        content = QTextEdit()
        content.setMinimumSize(420, 220)
        form.addRow("Заголовок", title)
        form.addRow("Текст", content)
        buttons = QHBoxLayout()
        save = QPushButton("Сохранить")
        cancel = QPushButton("Отмена")
        save.clicked.connect(dialog.accept)
        cancel.clicked.connect(dialog.reject)
        buttons.addWidget(save)
        buttons.addWidget(cancel)
        form.addRow(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted and title.text().strip():
            self.db.create_note(title.text().strip(), content.toPlainText())
            self.refresh()

    def open_note(self, item) -> None:
        index = self.list.row(item)
        notes = self.db.list_notes()
        if index < len(notes):
            note = notes[index]
            QMessageBox.information(self, note["title"], note["content"] or "(Пустая заметка)")


class TasksPage(QWidget):
    """CRUD interface for local reminders; task IDs stay attached to list items."""

    TASK_ID_ROLE = Qt.ItemDataRole.UserRole

    def __init__(self, db: Database) -> None:
        super().__init__()
        self.db = db
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        header = QHBoxLayout()
        title = QLabel("Задачи и напоминания")
        title.setObjectName("pageTitle")
        header.addWidget(title)
        header.addStretch(1)
        self.add_button = QPushButton("＋ Добавить напоминание")
        self.add_button.setObjectName("primaryButton")
        self.add_button.clicked.connect(self.add_task)
        header.addWidget(self.add_button)
        self.edit_button = QPushButton("Изменить")
        self.edit_button.setEnabled(False)
        self.edit_button.clicked.connect(self.edit_task)
        header.addWidget(self.edit_button)
        self.delete_button = QPushButton("Удалить")
        self.delete_button.setEnabled(False)
        self.delete_button.clicked.connect(self.delete_task)
        header.addWidget(self.delete_button)
        layout.addLayout(header)
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self._selection_changed)
        layout.addWidget(self.list, 1)
        self.refresh()

    def _selection_changed(self, current, _previous=None) -> None:
        selected = current is not None
        self.edit_button.setEnabled(selected)
        self.delete_button.setEnabled(selected)

    def refresh(self) -> None:
        selected_id = (
            self.list.currentItem().data(self.TASK_ID_ROLE)
            if self.list.currentItem() else None
        )
        self.list.clear()
        selected_row = -1
        for task in self.db.list_tasks():
            due = format_local_datetime(task["due_at"]) if task["due_at"] else "Без срока"
            state = "Ожидает" if task["status"] == "scheduled" else "Выполнено"
            item = QListWidgetItem(f"{state}   ·   {task['title']}   ·   {due}")
            item.setData(self.TASK_ID_ROLE, task["id"])
            self.list.addItem(item)
            if task["id"] == selected_id:
                selected_row = self.list.count() - 1
        if selected_row >= 0:
            self.list.setCurrentRow(selected_row)
        else:
            self.list.setCurrentRow(-1)
        self._selection_changed(self.list.currentItem())

    def _task_dialog(self, task: dict | None = None) -> tuple[str, str | None] | None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Изменить напоминание" if task else "Новое напоминание")
        form = QFormLayout(dialog)
        title = QLineEdit(task["title"] if task else "")
        due = QDateTimeEdit(datetime.now().astimezone())
        due.setCalendarPopup(True)
        due.setDisplayFormat("dd.MM.yyyy HH:mm")
        has_due = QCheckBox("Указать дату и время")
        has_due.setChecked(bool(task and task.get("due_at")) if task else True)
        due.setEnabled(has_due.isChecked())
        has_due.toggled.connect(due.setEnabled)
        if task and task.get("due_at"):
            try:
                due.setDateTime(datetime.fromisoformat(task["due_at"]).astimezone())
            except (TypeError, ValueError):
                pass
        form.addRow("Название", title)
        form.addRow(has_due)
        form.addRow("Дата и время", due)
        buttons = QHBoxLayout()
        save = QPushButton("Сохранить")
        cancel = QPushButton("Отмена")
        save.clicked.connect(dialog.accept)
        cancel.clicked.connect(dialog.reject)
        buttons.addWidget(save)
        buttons.addWidget(cancel)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        clean_title = title.text().strip()
        if not clean_title:
            QMessageBox.warning(self, "Пустое название", "Укажи, о чём нужно напомнить.")
            return None
        due_utc = (
            due.dateTime().toPython().astimezone(timezone.utc).isoformat()
            if has_due.isChecked() else None
        )
        return clean_title, due_utc

    def add_task(self) -> None:
        values = self._task_dialog()
        if values is None:
            return
        self.db.create_task(*values)
        self.refresh()

    def edit_task(self) -> None:
        item = self.list.currentItem()
        if item is None:
            return
        task_id = item.data(self.TASK_ID_ROLE)
        task = next((row for row in self.db.list_tasks() if row["id"] == task_id), None)
        if task is None:
            self.refresh()
            return
        values = self._task_dialog(task)
        if values is None:
            return
        self.db.update_task(task_id, *values)
        self.refresh()

    def delete_task(self) -> None:
        item = self.list.currentItem()
        if item is None:
            return
        task_id = item.data(self.TASK_ID_ROLE)
        answer = QMessageBox.question(
            self, "Удалить напоминание?",
            f"Удалить «{item.text()}»? Это действие нельзя отменить.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.db.delete_task(task_id)
        self.refresh()
