from __future__ import annotations

from datetime import datetime, timezone
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QListWidget,
    QDialog, QFormLayout, QLineEdit, QTextEdit, QDateTimeEdit, QMessageBox,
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
        add = QPushButton("＋ Добавить напоминание")
        add.setObjectName("primaryButton")
        add.clicked.connect(self.add_task)
        header.addWidget(add)
        layout.addLayout(header)
        self.list = QListWidget()
        layout.addWidget(self.list, 1)
        self.refresh()

    def refresh(self) -> None:
        self.list.clear()
        for task in self.db.list_tasks():
            due = format_local_datetime(task["due_at"]) if task["due_at"] else "Без срока"
            state = "Ожидает" if task["status"] == "scheduled" else "Выполнено"
            self.list.addItem(f"{state}   ·   {task['title']}   ·   {due}")

    def add_task(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Новое напоминание")
        form = QFormLayout(dialog)
        title = QLineEdit()
        due = QDateTimeEdit(datetime.now().astimezone())
        due.setCalendarPopup(True)
        due.setDisplayFormat("dd.MM.yyyy HH:mm")
        form.addRow("Что напомнить", title)
        form.addRow("Дата и время", due)
        buttons = QHBoxLayout()
        save = QPushButton("Создать")
        cancel = QPushButton("Отмена")
        save.clicked.connect(dialog.accept)
        cancel.clicked.connect(dialog.reject)
        buttons.addWidget(save)
        buttons.addWidget(cancel)
        form.addRow(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted and title.text().strip():
            # Храним время в UTC, чтобы корректно сравнивать сроки.
            due_utc = due.dateTime().toPython().astimezone(timezone.utc).isoformat()
            self.db.create_task(title.text().strip(), due_utc)
            self.refresh()
