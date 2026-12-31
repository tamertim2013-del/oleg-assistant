from __future__ import annotations

import json
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QListWidget,
    QListWidgetItem, QLineEdit, QTextEdit, QComboBox, QDialog, QFormLayout,
    QMessageBox, QInputDialog, QSplitter,
)

from app.core.database import Database
from app.core.time_utils import format_local_datetime
from app.core.task_engine import TaskEngine


class MemoryPage(QWidget):
    def __init__(self, db: Database) -> None:
        super().__init__()
        self.db = db
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("Долговременная память")
        title.setObjectName("pageTitle")
        header.addWidget(title)
        header.addStretch(1)
        add_button = QPushButton("＋ Добавить запись")
        add_button.setObjectName("primaryButton")
        add_button.clicked.connect(self.add_memory)
        header.addWidget(add_button)
        layout.addLayout(header)

        description = QLabel(
            "Здесь хранятся факты, которые Олег может использовать в следующих диалогах. "
            "Автоматическое сохранение без прямой просьбы пока отключено."
        )
        description.setObjectName("mutedLabel")
        description.setWordWrap(True)
        layout.addWidget(description)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск по памяти…")
        self.search.textChanged.connect(self.refresh)
        layout.addWidget(self.search)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self.show_selected)
        splitter.addWidget(self.list)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(12, 0, 0, 0)
        self.detail_title = QLabel("Выбери запись")
        self.detail_title.setObjectName("pageTitle")
        self.detail_content = QTextEdit()
        self.detail_content.setReadOnly(True)
        self.detail_content.setPlaceholderText("Содержимое записи появится здесь")
        self.detail_meta = QLabel("")
        self.detail_meta.setObjectName("mutedLabel")
        self.detail_meta.setWordWrap(True)
        right_layout.addWidget(self.detail_title)
        right_layout.addWidget(self.detail_content, 1)
        right_layout.addWidget(self.detail_meta)
        actions = QHBoxLayout()
        self.pin_button = QPushButton("Закрепить")
        self.pin_button.clicked.connect(self.toggle_pin)
        self.delete_button = QPushButton("Удалить запись")
        self.delete_button.clicked.connect(self.delete_memory)
        actions.addWidget(self.pin_button)
        actions.addWidget(self.delete_button)
        right_layout.addLayout(actions)
        splitter.addWidget(right)
        splitter.setSizes([360, 600])
        layout.addWidget(splitter, 1)
        self.refresh()

    def refresh(self, *_args) -> None:
        query = self.search.text().strip().lower() if hasattr(self, "search") else ""
        memories = self.db.list_memories()
        self.list.clear()
        for memory in memories:
            searchable = f"{memory['title']} {memory['content']} {memory['category']} {memory['tags']}".lower()
            if query and query not in searchable:
                continue
            marker = "★ " if memory["pinned"] else ""
            item = QListWidgetItem(f"{marker}{memory['title']}\n{memory['category']} · {format_local_datetime(memory['updated_at'])}")
            item.setData(Qt.ItemDataRole.UserRole, memory["id"])
            self.list.addItem(item)
        if self.list.count() == 0:
            self.detail_title.setText("Память пока пуста")
            self.detail_content.clear()
            self.detail_meta.setText("Напиши в чате «Запомни: …» или добавь запись вручную.")
            self.pin_button.setEnabled(False)
            self.delete_button.setEnabled(False)
        else:
            self.list.setCurrentRow(0)

    def _selected_memory(self) -> dict[str, Any] | None:
        item = self.list.currentItem()
        if not item:
            return None
        memory_id = item.data(Qt.ItemDataRole.UserRole)
        return next((m for m in self.db.list_memories() if m["id"] == memory_id), None)

    def show_selected(self, *_args) -> None:
        memory = self._selected_memory()
        if not memory:
            self.pin_button.setEnabled(False)
            self.delete_button.setEnabled(False)
            return
        self.detail_title.setText(memory["title"])
        self.detail_content.setPlainText(memory["content"])
        self.detail_meta.setText(
            f"Категория: {memory['category']} · Источник: {memory['source']} · "
            f"Добавлено: {format_local_datetime(memory['created_at'])}"
        )
        self.pin_button.setText("Открепить" if memory["pinned"] else "Закрепить")
        self.pin_button.setEnabled(True)
        self.delete_button.setEnabled(True)

    def add_memory(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Новая запись в памяти")
        dialog.resize(520, 420)
        form = QFormLayout(dialog)
        title = QLineEdit()
        content = QTextEdit()
        content.setMinimumHeight(180)
        category = QComboBox()
        category.addItem("Общее", "general")
        category.addItem("Предпочтения", "preferences")
        category.addItem("Проекты", "projects")
        category.addItem("Работа", "work")
        tags = QLineEdit()
        tags.setPlaceholderText("Например: Олег, разработка")
        form.addRow("Заголовок", title)
        form.addRow("Содержание", content)
        form.addRow("Категория", category)
        form.addRow("Теги", tags)
        buttons = QHBoxLayout()
        save = QPushButton("Сохранить")
        save.setObjectName("primaryButton")
        cancel = QPushButton("Отмена")
        save.clicked.connect(dialog.accept)
        cancel.clicked.connect(dialog.reject)
        buttons.addWidget(save)
        buttons.addWidget(cancel)
        form.addRow(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            if not title.text().strip() or not content.toPlainText().strip():
                QMessageBox.warning(self, "Не все поля заполнены", "Укажи заголовок и содержание записи.")
                return
            self.db.create_memory(
                title.text().strip(), content.toPlainText().strip(),
                category.currentData(), tags.text().strip(), "manual_ui",
            )
            self.refresh()

    def toggle_pin(self) -> None:
        memory = self._selected_memory()
        if memory:
            self.db.set_memory_pinned(memory["id"], not bool(memory["pinned"]))
            self.refresh()

    def delete_memory(self) -> None:
        memory = self._selected_memory()
        if not memory:
            return
        answer = QMessageBox.question(
            self, "Удалить запись", f"Удалить запись «{memory['title']}»?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.db.delete_memory(memory["id"])
            self.detail_title.setText("Выбери запись")
            self.detail_content.clear()
            self.detail_meta.clear()
            self.refresh()


class AgentTasksPage(QWidget):
    STATUS_LABELS = {
        "created": "Создана", "scheduled": "Запланирована", "running": "Выполняется",
        "waiting_resource": "Ожидает ресурс", "waiting_approval": "Ожидает подтверждение",
        "waiting_dependency": "Ожидает зависимость", "completed": "Завершена",
        "failed": "Ошибка", "cancelled": "Отменена",
    }

    def __init__(self, db: Database, engine: TaskEngine, continuous_engine: Any | None = None) -> None:
        super().__init__()
        self.db = db
        self.engine = engine
        self.continuous_engine = continuous_engine
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        header = QHBoxLayout()
        title = QLabel("Задачи агента")
        title.setObjectName("pageTitle")
        header.addWidget(title)
        header.addStretch(1)
        add = QPushButton("＋ Новая задача")
        add.setObjectName("primaryButton")
        add.clicked.connect(self.add_task)
        header.addWidget(add)
        layout.addLayout(header)

        info = QLabel(
            "Олег может создавать задачи через чат. В этом разделе можно отслеживать статусы и "
            "управлять ими вручную; автоматическое выполнение самих задач будет добавлено отдельно."
        )
        info.setObjectName("mutedLabel")
        info.setWordWrap(True)
        layout.addWidget(info)

        self.list = QListWidget()
        self.list.currentItemChanged.connect(self.update_buttons)
        layout.addWidget(self.list, 1)

        actions = QHBoxLayout()
        self.start_button = QPushButton("Начать")
        self.start_button.clicked.connect(self.start_selected)
        self.complete_button = QPushButton("Завершить")
        self.complete_button.clicked.connect(self.complete_selected)
        self.fail_button = QPushButton("Зафиксировать ошибку")
        self.fail_button.clicked.connect(self.fail_selected)
        self.cancel_button = QPushButton("Отменить")
        self.cancel_button.clicked.connect(self.cancel_selected)
        self.pause_session_button = QPushButton("Пауза")
        self.pause_session_button.clicked.connect(self.pause_continuous_selected)
        self.resume_session_button = QPushButton("Продолжить")
        self.resume_session_button.clicked.connect(self.resume_continuous_selected)
        self.recovery_button = QPushButton("Подтвердить безопасное возобновление")
        self.recovery_button.clicked.connect(self.acknowledge_recovery_selected)
        for button in (self.start_button, self.complete_button, self.fail_button, self.cancel_button,
                       self.pause_session_button, self.resume_session_button, self.recovery_button):
            actions.addWidget(button)
        layout.addLayout(actions)
        self.engine.agent_tasks_changed.connect(self.refresh)
        self._session_refresh_timer = QTimer(self)
        self._session_refresh_timer.setInterval(1000)
        self._session_refresh_timer.timeout.connect(self.refresh)
        self._session_refresh_timer.start()
        self.refresh()

    def _selected_task(self) -> dict[str, Any] | None:
        item = self.list.currentItem()
        if not item:
            return None
        task_id = item.data(Qt.ItemDataRole.UserRole)
        return self.db.get_agent_task(task_id)

    def refresh(self) -> None:
        selected_id = self.list.currentItem().data(Qt.ItemDataRole.UserRole) if self.list.currentItem() else None
        self.list.clear()
        for task in self.db.list_agent_tasks():
            status = self.STATUS_LABELS.get(task["status"], task["status"])
            task_payload = self.db.get_agent_task_payload(task["id"])
            continuous_session = task_payload.get("continuous_session_v1")
            if isinstance(continuous_session, dict):
                session_state = str(continuous_session.get("state", ""))
                session_labels = {
                    "queued": "Автономная сессия · в очереди",
                    "running": "Автономная сессия · работает",
                    "waiting_resource": "Автономная сессия · ожидает восстановления модели/ресурсов",
                    "pause_requested": "Автономная сессия · пауза запрошена",
                    "paused": "Автономная сессия · на паузе",
                    "blocked": "Автономная сессия · заблокирована",
                    "completed": "Автономная сессия · завершена",
                    "failed": "Автономная сессия · ошибка",
                    "cancel_requested": "Автономная сессия · отменяется",
                    "cancelled": "Автономная сессия · отменена",
                }
                status = session_labels.get(session_state, status)
            priority = {"high": "Высокий", "normal": "Обычный", "low": "Низкий"}.get(task["priority"], task["priority"])
            label = f"{status}  ·  {task['title']}  ·  приоритет: {priority}"
            if isinstance(continuous_session, dict) and continuous_session.get("state") == "waiting_resource":
                retry_at = continuous_session.get("planner_retry_at")
                if retry_at:
                    label += f"\nПовтор планировщика: {format_local_datetime(str(retry_at))}"
                if continuous_session.get("last_error"):
                    label += f"\n{str(continuous_session['last_error'])[:180]}"
            if task["next_retry_at"]:
                label += f"\nПовтор после: {format_local_datetime(task['next_retry_at'])} (местное время)"
            payload = self.db.get_agent_task_payload(task["id"])
            if payload.get("recovery_required"):
                checkpoints = self.db.get_task_checkpoints(task["id"])
                checkpoint_names = ", ".join(item["key"] for item in checkpoints) or "нет сохранённых"
                label += f"\n⚠ Требуется сверка внешних действий. Контрольные точки: {checkpoint_names}"
            if task["error_message"]:
                label += f"\nПоследняя ошибка: {task['error_message'][:180]}"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, task["id"])
            self.list.addItem(item)
            if task["id"] == selected_id:
                self.list.setCurrentItem(item)
        self.update_buttons()

    def update_buttons(self, *_args) -> None:
        task = self._selected_task()
        status = task["status"] if task else ""
        payload = self.db.get_agent_task_payload(task["id"]) if task else {}
        recovery_required = bool(payload.get("recovery_required"))
        session = payload.get("continuous_session_v1")
        is_session = isinstance(session, dict)
        session_state = str(session.get("state", "")) if is_session else ""
        self.pause_session_button.setEnabled(
            bool(self.continuous_engine and is_session and session_state not in
                 {"paused", "pause_requested", "completed", "failed", "cancelled"})
        )
        self.resume_session_button.setEnabled(
            bool(self.continuous_engine and is_session and session_state in {"paused", "blocked"})
        )
        self.start_button.setEnabled(
            bool(task) and not recovery_required
            and status in {"created", "scheduled", "failed", "waiting_resource", "waiting_approval", "waiting_dependency"}
        )
        self.recovery_button.setEnabled(recovery_required)
        self.complete_button.setEnabled(bool(task) and status == "running")
        self.fail_button.setEnabled(bool(task) and status == "running")
        self.cancel_button.setEnabled(bool(task) and status not in {"completed", "cancelled"})

    def add_task(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Новая задача агента")
        dialog.resize(520, 360)
        form = QFormLayout(dialog)
        title = QLineEdit()
        description = QTextEdit()
        description.setMinimumHeight(120)
        priority = QComboBox()
        priority.addItem("Обычный", "normal")
        priority.addItem("Высокий", "high")
        priority.addItem("Низкий", "low")
        form.addRow("Название", title)
        form.addRow("Описание", description)
        form.addRow("Приоритет", priority)
        buttons = QHBoxLayout()
        save = QPushButton("Создать задачу")
        save.setObjectName("primaryButton")
        cancel = QPushButton("Отмена")
        save.clicked.connect(dialog.accept)
        cancel.clicked.connect(dialog.reject)
        buttons.addWidget(save)
        buttons.addWidget(cancel)
        form.addRow(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted and title.text().strip():
            try:
                self.engine.create_agent_task(title.text(), description.toPlainText(), priority.currentData())
            except Exception as exc:
                QMessageBox.warning(self, "Не удалось создать задачу", str(exc))

    def _run_action(self, callback) -> None:
        task = self._selected_task()
        if not task:
            return
        try:
            callback(task["id"])
        except Exception as exc:
            QMessageBox.warning(self, "Операция не выполнена", str(exc))
        self.refresh()

    def start_selected(self) -> None:
        self._run_action(self.engine.start_agent_task)

    def complete_selected(self) -> None:
        self._run_action(self.engine.complete_agent_task)

    def fail_selected(self) -> None:
        task = self._selected_task()
        if not task:
            return
        error, ok = QInputDialog.getText(self, "Зафиксировать ошибку", "Описание ошибки:")
        if ok and error.strip():
            self._run_action(lambda task_id: self.engine.fail_agent_task(task_id, error.strip()))

    def cancel_selected(self) -> None:
        task = self._selected_task()
        if not task:
            return
        payload = self.db.get_agent_task_payload(task["id"])
        if isinstance(payload.get("continuous_session_v1"), dict) and self.continuous_engine:
            self._run_action(self.continuous_engine.cancel_session)
        else:
            self._run_action(self.engine.cancel_agent_task)

    def pause_continuous_selected(self) -> None:
        if self.continuous_engine:
            self._run_action(self.continuous_engine.pause_session)

    def resume_continuous_selected(self) -> None:
        if self.continuous_engine:
            self._run_action(self.continuous_engine.resume_session)

    def acknowledge_recovery_selected(self) -> None:
        task = self._selected_task()
        if not task or not self.db.get_agent_task_payload(task["id"]).get("recovery_required"):
            return
        checkpoints = self.db.get_task_checkpoints(task["id"])
        checkpoint_details = "\n".join(
            f"- {item['key']}: {json.dumps(item['data'], ensure_ascii=False)[:500]}"
            for item in checkpoints
        ) or "Сохранённых контрольных точек нет."
        answer = QMessageBox.question(
            self,
            "Безопасное возобновление задачи",
            "Контрольные точки:\n"
            + checkpoint_details
            + "\n\nПеред подтверждением сверьте эти данные и внешние эффекты: "
            "письмо могло быть отправлено, файл — сохранён, публикация — выполнена. "
            "Подтверждение снимает защитную блокировку, но само действие не повторяет. "
            "Продолжить?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._run_action(self.engine.acknowledge_recovered_agent_task)


class ActivityLogPage(QWidget):
    def __init__(self, db: Database) -> None:
        super().__init__()
        self.db = db
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        header = QHBoxLayout()
        title = QLabel("Журнал действий")
        title.setObjectName("pageTitle")
        header.addWidget(title)
        header.addStretch(1)
        refresh = QPushButton("Обновить")
        refresh.clicked.connect(self.refresh)
        header.addWidget(refresh)
        layout.addLayout(header)
        description = QLabel("События ядра: сообщения, сохранение памяти, изменение статусов задач и напоминания.")
        description.setObjectName("mutedLabel")
        layout.addWidget(description)
        self.list = QListWidget()
        layout.addWidget(self.list, 1)
        self.refresh()

    def refresh(self) -> None:
        self.list.clear()
        for event in self.db.list_events(300):
            occurred = format_local_datetime(event["occurred_at"])
            payload = json.dumps(event["payload"], ensure_ascii=False)
            self.list.addItem(f"{occurred}  ·  {event['event_type']}\nИсточник: {event['source']} · {payload[:260]}")
