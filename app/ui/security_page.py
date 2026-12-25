from __future__ import annotations

import json
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
    QFileDialog, QMessageBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QGroupBox, QAbstractItemView, QSplitter,
)

from app.core.security import SecurityManager, RISK_LABELS
from app.core.time_utils import format_local_datetime


class SecurityPage(QWidget):
    """Security center: workspace boundary, approval queue and audit trail."""

    def __init__(self, security: SecurityManager) -> None:
        super().__init__()
        self.security = security
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("Безопасность и разрешения")
        title.setObjectName("pageTitle")
        header.addWidget(title)
        header.addStretch(1)
        refresh = QPushButton("Обновить")
        refresh.clicked.connect(self.refresh)
        header.addWidget(refresh)
        root.addLayout(header)

        intro = QLabel(
            "Олег работает по принципу запрета по умолчанию: доступны только явно зарегистрированные инструменты. "
            "Опасные операции должны запрашивать одноразовое подтверждение."
        )
        intro.setObjectName("mutedLabel")
        intro.setWordWrap(True)
        root.addWidget(intro)

        workspace_group = QGroupBox("Рабочая папка")
        workspace_layout = QVBoxLayout(workspace_group)
        workspace_info = QLabel(
            "Будущие операции с файлами будут ограничены этой папкой. Абсолютные пути, выход через '..' "
            "и переход по ссылке за пределы рабочей папки блокируются. Сейчас файловые инструменты ещё не включены."
        )
        workspace_info.setWordWrap(True)
        workspace_info.setObjectName("mutedLabel")
        workspace_layout.addWidget(workspace_info)
        path_row = QHBoxLayout()
        self.workspace_edit = QLineEdit(str(self.security.workspace_dir))
        browse = QPushButton("Обзор…")
        browse.clicked.connect(self.browse_workspace)
        save_path = QPushButton("Сохранить папку")
        save_path.setObjectName("primaryButton")
        save_path.clicked.connect(self.save_workspace)
        path_row.addWidget(self.workspace_edit, 1)
        path_row.addWidget(browse)
        path_row.addWidget(save_path)
        workspace_layout.addLayout(path_row)
        root.addWidget(workspace_group)

        splitter = QSplitter(Qt.Orientation.Vertical)
        approvals_group = QGroupBox("Запросы подтверждения")
        approvals_layout = QVBoxLayout(approvals_group)
        self.approvals_table = QTableWidget(0, 5)
        self.approvals_table.setHorizontalHeaderLabels(["Время", "Инструмент", "Аргументы", "Причина", "Истекает"])
        self._configure_table(self.approvals_table)
        approvals_layout.addWidget(self.approvals_table)
        approval_actions = QHBoxLayout()
        self.approve_button = QPushButton("Одобрить на один вызов")
        self.approve_button.setObjectName("primaryButton")
        self.approve_button.clicked.connect(lambda: self.resolve_selected(True))
        self.reject_button = QPushButton("Отклонить")
        self.reject_button.clicked.connect(lambda: self.resolve_selected(False))
        approval_actions.addWidget(self.approve_button)
        approval_actions.addWidget(self.reject_button)
        approval_actions.addStretch(1)
        approvals_layout.addLayout(approval_actions)
        splitter.addWidget(approvals_group)

        audit_group = QGroupBox("Журнал безопасности")
        audit_layout = QVBoxLayout(audit_group)
        self.audit_table = QTableWidget(0, 6)
        self.audit_table.setHorizontalHeaderLabels(["Время", "Действие", "Ресурс", "Риск", "Решение", "Причина"])
        self._configure_table(self.audit_table)
        audit_layout.addWidget(self.audit_table)
        splitter.addWidget(audit_group)
        splitter.setSizes([270, 300])
        root.addWidget(splitter, 1)

        policy_group = QGroupBox("Политики инструментов")
        policy_layout = QVBoxLayout(policy_group)
        self.policy_table = QTableWidget(0, 3)
        self.policy_table.setHorizontalHeaderLabels(["Инструмент", "Уровень риска", "Правило"])
        self._configure_table(self.policy_table)
        policy_layout.addWidget(self.policy_table)
        root.addWidget(policy_group)
        self.refresh()

    @staticmethod
    def _configure_table(table: QTableWidget) -> None:
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setStretchLastSection(True)

    def browse_workspace(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "Выбери рабочую папку", self.workspace_edit.text())
        if selected:
            self.workspace_edit.setText(selected)

    def save_workspace(self) -> None:
        try:
            path = self.security.set_workspace_dir(self.workspace_edit.text().strip())
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Не удалось сохранить папку", str(exc))
            return
        self.workspace_edit.setText(str(path))
        QMessageBox.information(self, "Рабочая папка сохранена", f"Путь для будущих файловых операций:\n{path}")
        self.refresh()

    def _selected_approval_id(self) -> str | None:
        row = self.approvals_table.currentRow()
        if row < 0:
            return None
        item = self.approvals_table.item(row, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def resolve_selected(self, approve: bool) -> None:
        approval_id = self._selected_approval_id()
        if not approval_id:
            QMessageBox.information(self, "Нет выбранного запроса", "Сначала выбери запрос подтверждения.")
            return
        request = next((r for r in self.security.list_pending_approvals() if r["id"] == approval_id), None)
        if not request:
            self.refresh()
            QMessageBox.warning(self, "Запрос недоступен", "Запрос уже обработан или срок его действия истёк.")
            return
        action = "одобрить" if approve else "отклонить"
        preview = json.dumps(request.get("arguments_preview", {}), ensure_ascii=False, indent=2)
        answer = QMessageBox.question(
            self, "Подтверждение опасного действия",
            f"Ты действительно хочешь {action} этот вызов?\n\n"
            f"Инструмент: {request['tool_name']}\nАргументы (секретные поля скрыты):\n{preview}\n\n"
            "Одобрение действует 5 минут и только для одного повторного вызова с теми же аргументами. Сам запрос сейчас не запускается.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        changed = self.security.resolve_approval(approval_id, approve)
        self.refresh()
        if changed:
            if approve:
                QMessageBox.information(
                    self, "Вызов одобрен",
                    "Одноразовое разрешение сохранено. Чтобы действие выполнилось, Олег должен повторить "
                    "тот же вызов инструмента в течение 5 минут. Само одобрение не выполняет действие.",
                )
            else:
                QMessageBox.information(self, "Вызов отклонён", "Действие не выполнялось.")
        else:
            QMessageBox.warning(self, "Не удалось обработать запрос", "Возможно, срок подтверждения истёк.")

    def refresh(self) -> None:
        if hasattr(self, "workspace_edit"):
            self.workspace_edit.setText(str(self.security.workspace_dir))

        policies = self.security.policy_rows()
        self.policy_table.setRowCount(len(policies))
        for row, policy in enumerate(policies):
            values = [policy["tool"], policy["risk_label"], policy["decision"]]
            for col, value in enumerate(values):
                self.policy_table.setItem(row, col, QTableWidgetItem(value))

        approvals = self.security.list_pending_approvals()
        self.approvals_table.setRowCount(len(approvals))
        for row, request in enumerate(approvals):
            preview = json.dumps(request.get("arguments_preview", {}), ensure_ascii=False)
            values = [
                format_local_datetime(request["created_at"]), request["tool_name"], preview,
                request["reason"], format_local_datetime(request["expires_at"]),
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col == 0:
                    item.setData(Qt.ItemDataRole.UserRole, request["id"])
                self.approvals_table.setItem(row, col, item)
        self.approve_button.setEnabled(bool(approvals))
        self.reject_button.setEnabled(bool(approvals))

        audit = self.security.db.list_security_audit(150)
        self.audit_table.setRowCount(len(audit))
        for row, item_data in enumerate(audit):
            values = [
                format_local_datetime(item_data["occurred_at"]), item_data["action"],
                item_data["resource"], RISK_LABELS.get(item_data["risk_level"], item_data["risk_level"]),
                item_data["decision"], item_data["reason"],
            ]
            for col, value in enumerate(values):
                self.audit_table.setItem(row, col, QTableWidgetItem(value))
