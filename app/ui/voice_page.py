from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox, QFrame,
)

from app.ui.particle_cloud import ParticleCloudWidget


class VoicePage(QWidget):
    record_requested = Signal()
    exit_requested = Signal()
    voice_model_changed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(34, 24, 34, 24)
        outer.setSpacing(14)

        top = QHBoxLayout()
        self.back_button = QPushButton("← Вернуться к диалогу")
        self.back_button.clicked.connect(self.exit_requested.emit)
        top.addWidget(self.back_button)
        top.addStretch(1)
        self.mode_chip = QLabel("ГОЛОСОВОЙ РЕЖИМ")
        self.mode_chip.setObjectName("modeChip")
        top.addWidget(self.mode_chip)
        outer.addLayout(top)

        self.title = QLabel("Голосовой режим")
        self.title.setObjectName("voiceTitle")
        self.title.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        outer.addWidget(self.title)
        self.subtitle = QLabel("Готов слушать")
        self.subtitle.setObjectName("voiceSubtitle")
        self.subtitle.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        outer.addWidget(self.subtitle)

        outer.addStretch(1)
        self.cloud = ParticleCloudWidget()
        self.cloud.setMinimumSize(380, 330)
        self.cloud.setMaximumHeight(500)
        outer.addWidget(self.cloud, 4, Qt.AlignmentFlag.AlignHCenter)
        outer.addStretch(1)

        self.transcript = QLabel("Нажми на микрофон и говори свободно")
        self.transcript.setObjectName("voiceTranscript")
        self.transcript.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.transcript.setWordWrap(True)
        self.transcript.setMaximumWidth(760)
        outer.addWidget(self.transcript, 0, Qt.AlignmentFlag.AlignHCenter)

        controls = QHBoxLayout()
        controls.setSpacing(12)
        self.record_button = QPushButton("🎙  Начать говорить")
        self.record_button.setObjectName("voicePrimaryButton")
        self.record_button.setMinimumHeight(48)
        self.record_button.setMinimumWidth(190)
        self.record_button.clicked.connect(self.record_requested.emit)
        controls.addStretch(1)
        controls.addWidget(self.record_button)
        controls.addStretch(1)
        outer.addLayout(controls)

        settings = QFrame()
        settings.setObjectName("voiceSettings")
        settings_row = QHBoxLayout(settings)
        settings_row.setContentsMargins(14, 8, 14, 8)
        settings_row.addWidget(QLabel("Распознавание"))
        self.model_box = QComboBox()
        self.model_box.addItem("GigaAM v4 · основная / Whisper Small · резерв", "gigaam")
        self.model_box.addItem("Whisper Small · вручную", "whisper-small")
        self.model_box.currentIndexChanged.connect(self._model_changed)
        settings_row.addWidget(self.model_box, 2)
        outer.addWidget(settings, 0, Qt.AlignmentFlag.AlignHCenter)
        settings.setMaximumWidth(620)

        self.status_label = QLabel("Распознавание и обработка аудио выполняются локально")
        self.status_label.setObjectName("voiceStatus")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        outer.addWidget(self.status_label)

    def _model_changed(self, index: int) -> None:
        value = self.model_box.itemData(index)
        if value:
            self.voice_model_changed.emit(str(value))

    def set_state(self, state: str, status: str | None = None) -> None:
        labels = {
            "idle": ("Голосовой режим", "Готов слушать"),
            "listening": ("Я слушаю", "Облако реагирует на громкость твоего голоса"),
            "thinking": ("Обрабатываю речь", "Преобразую запись в текст"),
            "speaking": ("\u041e\u0442\u0432\u0435\u0447\u0430\u044e", "\u0413\u043e\u043b\u043e\u0433\u0440\u0430\u043c\u043c\u0430 \u0433\u043e\u0432\u043e\u0440\u0438\u0442 \u0438 \u0434\u0432\u0438\u0433\u0430\u0435\u0442 \u0433\u0443\u0431\u0430\u043c"),
            "error": ("Не удалось выполнить распознавание", "Проверь сообщение об ошибке ниже"),
        }
        title, subtitle = labels.get(state, labels["idle"])
        self.cloud.set_state(state)
        if state != "listening":
            self.cloud.set_audio_level(0.0)
        self.title.setText(title)
        self.subtitle.setText(subtitle)
        if status is not None:
            self.status_label.setText(status)
        elif state == "idle":
            self.status_label.setText("Распознавание и обработка аудио выполняются локально")

    def set_audio_level(self, level: float) -> None:
        self.cloud.set_audio_level(level)

    def set_transcript(self, text: str) -> None:
        self.transcript.setText(f"«{text}»")
