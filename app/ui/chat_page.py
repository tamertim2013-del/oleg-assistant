from __future__ import annotations

from typing import Any

from PySide6.QtCore import QThread, Signal, Qt, QSize
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTextBrowser, QPushButton, QLabel,
    QComboBox, QSizePolicy, QFrame, QPlainTextEdit, QToolButton, QMenu, QTextEdit,
)

from app.core.ollama_client import CoordinatedOllamaClient, OllamaClient
from app.core.agent_runtime import AgentRuntime
from app.core.ui_layout import chat_content_width
from app.ui.icons import icon


class OllamaWorker(QThread):
    finished_text = Signal(str)
    failed = Signal(str)
    models_loaded = Signal(list)
    progress = Signal(str)

    def __init__(
        self, action: str, model: str = "", messages: list[dict[str, Any]] | None = None,
        agent_runtime: AgentRuntime | None = None, conversation_id: str | None = None,
        coordination_services: Any | None = None,
    ):
        super().__init__()
        self.action = action
        self.model = model
        self.messages = messages or []
        self.agent_runtime = agent_runtime
        self.conversation_id = conversation_id
        self.coordination_services = coordination_services

    def run(self) -> None:
        try:
            client = (
                CoordinatedOllamaClient(self.coordination_services.model_router, self.model)
                if self.action == "agent" and self.coordination_services is not None
                else OllamaClient()
            )
            if self.action == "models":
                self.models_loaded.emit(client.list_models())
            elif self.action == "agent" and self.agent_runtime is not None:
                answer = self.agent_runtime.run(
                    self.model, self.messages, client=client, on_progress=self.progress.emit,
                    conversation_id=self.conversation_id,
                )
                self.finished_text.emit(answer)
            else:
                self.finished_text.emit(client.chat(self.model, self.messages))
        except Exception as exc:
            self.failed.emit(str(exc))


class ComposerEdit(QPlainTextEdit):
    send_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("composerInput")
        self.setPlaceholderText("Спросите что угодно")
        self.setMinimumHeight(48)
        self.setMaximumHeight(132)
        self.setFixedHeight(54)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setTabChangesFocus(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.textChanged.connect(self._adjust_height)

    def _adjust_height(self) -> None:
        # ChatGPT-like composer: compact by default, expands only for multiline text.
        doc_height = int(self.document().size().height())
        target = max(54, min(132, doc_height + 18))
        if self.height() != target:
            self.setFixedHeight(target)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                super().keyPressEvent(event)
            else:
                self.send_requested.emit()
        else:
            super().keyPressEvent(event)


class ChatPage(QWidget):
    send_requested = Signal(str)
    model_changed = Signal(str)
    refresh_models_requested = Signal()
    voice_mode_requested = Signal()

    # ChatGPT-like readable conversation width on wide desktop windows.
    CHAT_WIDTH = 768

    def __init__(self) -> None:
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.header = QFrame()
        self.header.setObjectName("chatHeader")
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(26, 9, 26, 8)
        header_layout.setSpacing(10)

        self.heading = QToolButton()
        self.heading.setObjectName("modelHeaderButton")
        self.heading.setText("Олег")
        self.heading.setIcon(icon("chevron-down", "#D7D7D7", 15))
        self.heading.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.heading.setToolTip("Локальный помощник")
        header_layout.addWidget(self.heading)

        self.model_box = QComboBox()
        self.model_box.setObjectName("modelPicker")
        self.model_box.setEditable(False)
        self.model_box.setMinimumWidth(156)
        self.model_box.addItem("Qwen2.5 7B", "qwen2.5:7b")
        self.model_box.currentTextChanged.connect(self.model_changed.emit)
        header_layout.addWidget(self.model_box)

        self.connection_label = QLabel("Подключение к Ollama…")
        self.connection_label.setObjectName("connectionLabel")
        header_layout.addStretch(1)
        header_layout.addWidget(self.connection_label)
        self.refresh_button = QToolButton()
        self.refresh_button.setObjectName("headerIconButton")
        self.refresh_button.setIcon(icon("refresh", "#B8B8B8", 18))
        self.refresh_button.setToolTip("Обновить список моделей")
        self.refresh_button.clicked.connect(self.refresh_models_requested.emit)
        header_layout.addWidget(self.refresh_button)
        outer.addWidget(self.header)

        content_wrap = QWidget()
        content_layout = QVBoxLayout(content_wrap)
        content_layout.setContentsMargins(0, 2, 0, 0)
        content_layout.setSpacing(0)

        self.transcript = QTextBrowser()
        self.transcript.setObjectName("transcript")
        self.transcript.setOpenExternalLinks(True)
        self.transcript.setFrameShape(QFrame.Shape.NoFrame)
        self.transcript.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.transcript.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.transcript.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.transcript.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.transcript.document().setDefaultStyleSheet("""
            body { color: #ECECEC; font-family: 'Segoe UI'; font-size: 11pt; line-height: 1.65; }
            .userRow { width: 100%; text-align: right; margin: 22px 0 24px 0; }
            .userMessage { background-color: #303030; color: #F3F3F3; padding: 12px 17px; border-radius: 19px; line-height: 1.55; }
            .assistantRow { margin: 20px 0 25px 0; padding: 0 2px; }
            .assistantMessage { color: #ECECEC; line-height: 1.7; }
            .systemMessage { color: #969696; font-size: 9pt; margin: 10px 0; padding: 7px 10px; border-radius: 8px; background: #292929; }
            .welcomeTitle { font-size: 25pt; font-weight: 600; color: #F5F5F5; text-align: center; margin-bottom: 10px; }
            .welcomeSub { font-size: 11pt; color: #A4A4A4; text-align: center; }
        """)
        self._has_messages = False
        self.show_welcome()
        content_layout.addWidget(self.transcript, 1, Qt.AlignmentFlag.AlignHCenter)
        outer.addWidget(content_wrap, 1)

        bottom_area = QWidget()
        bottom_layout = QVBoxLayout(bottom_area)
        bottom_layout.setContentsMargins(18, 7, 18, 12)
        bottom_layout.setSpacing(7)

        self.composer_frame = QFrame()
        self.composer_frame.setObjectName("composerFrame")
        self.composer_frame.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        composer_layout = QVBoxLayout(self.composer_frame)
        composer_layout.setContentsMargins(15, 10, 11, 10)
        composer_layout.setSpacing(6)

        self.input = ComposerEdit()
        self.input.send_requested.connect(self._send)
        composer_layout.addWidget(self.input)

        controls = QHBoxLayout()
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setSpacing(8)
        self.plus_button = QToolButton()
        self.plus_button.setObjectName("composerToolButton")
        self.plus_button.setIcon(icon("plus", "#D0D0D0", 20))
        self.plus_button.setIconSize(QSize(20, 20))
        self.plus_button.setToolTip("Быстрые действия")
        self.plus_button.clicked.connect(self._show_tools_menu)
        controls.addWidget(self.plus_button)
        self.tools_label = QLabel("Инструменты")
        self.tools_label.setObjectName("composerToolsLabel")
        controls.addWidget(self.tools_label)
        controls.addStretch(1)

        self.voice_button = QToolButton()
        self.voice_button.setObjectName("composerToolButton")
        self.voice_button.setIcon(icon("waveform", "#D0D0D0", 20))
        self.voice_button.setToolTip("Открыть голосовой режим")
        self.voice_button.clicked.connect(self.voice_mode_requested.emit)
        controls.addWidget(self.voice_button)

        self.send_button = QPushButton()
        self.send_button.setObjectName("sendButton")
        self.send_button.setIcon(icon("send", "#191919", 19))
        self.send_button.setIconSize(QSize(19, 19))
        self.send_button.setFixedSize(36, 36)
        self.send_button.setToolTip("Отправить сообщение")
        self.send_button.clicked.connect(self._send)
        controls.addWidget(self.send_button)
        composer_layout.addLayout(controls)
        bottom_layout.addWidget(self.composer_frame, 0, Qt.AlignmentFlag.AlignHCenter)

        # Compact prompt starters, shown only on an empty conversation like the
        # suggestion row in ChatGPT's new-chat screen.
        self.suggestions_widget = QWidget()
        self.suggestions_widget.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        suggestions_layout = QHBoxLayout(self.suggestions_widget)
        suggestions_layout.setContentsMargins(0, 1, 0, 0)
        suggestions_layout.setSpacing(7)
        suggestion_items = [
            ("brain", "Объясни тему", "Объясни простыми словами тему: "),
            ("code", "Напиши код", "Помоги написать код для: "),
            ("note", "Создай заметку", "Создай заметку с названием "),
            ("calendar", "Запланируй", "Помоги спланировать: "),
        ]
        for icon_name, label, template in suggestion_items:
            chip = QToolButton()
            chip.setObjectName("suggestionButton")
            chip.setText(label)
            chip.setIcon(icon(icon_name, "#C6C6C6", 15))
            chip.setIconSize(QSize(15, 15))
            chip.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            chip.clicked.connect(lambda checked=False, value=template: self.set_input_text(value))
            suggestions_layout.addWidget(chip)
        suggestions_layout.addStretch(1)
        bottom_layout.addWidget(self.suggestions_widget, 0, Qt.AlignmentFlag.AlignHCenter)

        self.disclaimer = QLabel("Олег может допускать ошибки. Проверяй важную информацию.")
        self.disclaimer.setObjectName("disclaimerLabel")
        self.disclaimer.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        bottom_layout.addWidget(self.disclaimer)
        outer.addWidget(bottom_area)
        self.suggestions_widget.setVisible(not self._has_messages)
        self._update_content_width()

    def _update_content_width(self) -> None:
        # The old max-width-only setup let Qt shrink the transcript/composer to
        # their sizeHint (~300 px). Set a real width and adapt only on narrow windows.
        target = chat_content_width(self.width(), maximum=self.CHAT_WIDTH)
        for widget in (self.transcript, self.composer_frame, self.suggestions_widget):
            widget.setFixedWidth(target)

    def _show_tools_menu(self) -> None:
        menu = QMenu(self)
        menu.setObjectName("composerToolsMenu")
        actions = [
            ("Создать заметку", "Создай заметку с названием "),
            ("Создать задачу", "Создай задачу "),
            ("Поставить напоминание", "Напомни мне "),
        ]
        for label, template in actions:
            action = menu.addAction(label)
            action.triggered.connect(lambda checked=False, value=template: self.set_input_text(value))
        menu.exec(self.plus_button.mapToGlobal(self.plus_button.rect().bottomLeft()))

    def _send(self) -> None:
        value = self.input.toPlainText().strip()
        if value:
            self.input.clear()
            self.send_requested.emit(value)

    def _render_welcome(self) -> None:
        top_gap = max(150, int(self.height() * 0.27))
        self.transcript.setHtml(
            f"<div style='margin-top:{top_gap}px;text-align:center;'>"
            "<div class='welcomeTitle'>Чем я могу помочь?</div>"
            "<div class='welcomeSub'>Спроси Олега или опиши задачу.</div>"
            "</div>"
        )

    def show_welcome(self) -> None:
        self._has_messages = False
        if hasattr(self, "suggestions_widget"):
            self.suggestions_widget.show()
        self._render_welcome()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        if hasattr(self, "transcript"):
            self._update_content_width()
        if not getattr(self, "_has_messages", False) and hasattr(self, "transcript"):
            self._render_welcome()

    def add_message(self, role: str, content: str) -> None:
        if not self._has_messages:
            self.transcript.clear()
            self._has_messages = True
            if hasattr(self, "suggestions_widget"):
                self.suggestions_widget.hide()
        safe = (content.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                .replace("\n", "<br>"))
        if role == "user":
            html = (
                '<table width="100%" cellspacing="0" cellpadding="0"><tr>'
                '<td align="right">'
                '<table cellspacing="0" cellpadding="12" style="background-color:#303030; border-radius:19px; color:#F3F3F3;">'
                f'<tr><td>{safe}</td></tr></table>'
                '</td></tr></table>'
            )
        elif role == "assistant":
            html = f'<div class="assistantRow"><div class="assistantMessage">{safe}</div></div>'
        else:
            html = f'<div class="systemMessage">{safe}</div>'
        self.transcript.append(html)
        self.transcript.verticalScrollBar().setValue(self.transcript.verticalScrollBar().maximum())

    def clear_transcript(self) -> None:
        self.show_welcome()

    def set_input_text(self, text: str) -> None:
        self.input.setPlainText(text)
        self.input.setFocus()
        cursor = self.input.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.input.setTextCursor(cursor)
