from __future__ import annotations

from pathlib import Path
from dataclasses import replace
from tempfile import TemporaryDirectory
from shutil import copy2
import json
from PySide6.QtCore import Qt, QThread, Signal, QSize, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QPushButton, QLabel,
    QStackedWidget, QFrame, QSystemTrayIcon, QMessageBox, QMenu, QApplication, QStyle,
    QListWidget, QListWidgetItem, QToolButton, QLineEdit, QFileDialog, QDialog, QInputDialog,
)

from app.core.event_bus import AppEvent
from app.core.knowledge_graph import KnowledgeGraphManager
from app.core.knowledge_backup import inspect_database_backup
from app.core.mobile_gateway import MobileGateway, MobileGatewayError
from app.core.agent_orchestrator import AgentOrchestrator
from app.core.paths import get_data_dir
from app.core.dependency_manager import DependencyManager
from app.core.first_run_setup import FirstRunSetupCoordinator, setup_recovery_status
from app.core.ollama_provisioner import OllamaModelProvisioner
from app.core.ollama_windows_installer import OllamaWindowsInstaller
from app.bootstrap.runtime import create_runtime_foundation, complete_runtime_services
from app.core.voice import MicrophoneRecorder, VoiceService, VoiceError
from app.core.speech_output import SpeechOutput
from app.ui.agent_pages import ActivityLogPage, AgentTasksPage, MemoryPage
from app.ui.chat_page import ChatPage, OllamaWorker
from app.ui.utility_pages import NotesPage, TasksPage
from app.ui.security_page import SecurityPage
from app.ui.voice_page import VoicePage
from app.ui.icons import icon
from app.ui.web_bridge import OlegWebBridge
from app.ui.html_app import HtmlAppPage
from app.agents.figma.photo_intake import inspect_product_photo
from app.agents.figma.ollama_vision import OllamaProductPhotoAnalyzer
from app.agents.figma.product_card import render_product_card_svg
from app.agents.figma.export_dialog import choose_product_card_export
from app.agents.figma.export_selection import ProductCardExportFormat
from app.agents.figma.export_result import export_selected_product_card
from app.core.developer_mode import create_developer_runtime, run_developer_task, resume_developer_task
from app.core.developer_inspector import inspect_git_workspace, run_project_tests
from app.core.developer_terminal import run_developer_command


STYLES = """
QMainWindow, QWidget { background: #212121; color: #ECECEC; font-family: 'Segoe UI'; font-size: 10pt; }
QFrame#sidebar { background: #171717; border-right: 1px solid #292929; }
QFrame#chatHeader { background: #212121; border: 0; }
QLabel#brand { font-size: 15pt; font-weight: 700; color: #F5F5F5; padding: 1px 2px; }
QLabel#brandSub { color: #777777; font-size: 8pt; padding-left: 5px; letter-spacing: .5px; }
QLabel#pageTitle, QLabel#voiceTitle { font-size: 23pt; font-weight: 650; color: #F4F4F4; }
QLabel#mutedLabel, QLabel#voiceSubtitle, QLabel#voiceStatus, QLabel#connectionLabel { color: #999999; font-size: 9pt; }
QLabel#voiceTranscript { color: #DEDEDE; font-size: 11pt; padding: 8px 22px; }
QLabel#modeChip { color: #B9D8F0; background: #1D2B35; border: 1px solid #2D4B5C; border-radius: 12px; padding: 6px 11px; font-size: 8pt; font-weight: 600; }
QPushButton { background: #2F2F2F; border: 1px solid #414141; border-radius: 10px; color: #E7E7E7; padding: 9px 13px; }
QPushButton:hover { background: #3A3A3A; border-color: #555555; }
QPushButton#primaryButton { background: #F4F4F4; border: 0; color: #151515; font-weight: 700; }
QPushButton#primaryButton:hover { background: #FFFFFF; }
QPushButton#newChatButton { background: transparent; border: 0; text-align: left; padding: 10px 12px; border-radius: 9px; }
QPushButton#newChatButton:hover { background: #252525; }
QToolButton#sidebarButton { background: transparent; color: #C5C5C5; border: 0; border-radius: 9px; text-align: left; padding: 9px 10px; spacing: 11px; }
QToolButton#sidebarButton:hover { background: #252525; color: #FFFFFF; }
QToolButton#sidebarButton:checked { background: #2B2B2B; color: #FFFFFF; }
QToolButton#headerIconButton, QToolButton#composerToolButton { background: transparent; border: 0; border-radius: 18px; padding: 7px; }
QToolButton#headerIconButton:hover, QToolButton#composerToolButton:hover { background: #343434; }
QToolButton#modelHeaderButton { background: transparent; border: 0; color: #F2F2F2; font-size: 12pt; font-weight: 600; padding: 7px 3px; }
QComboBox#modelPicker { background: transparent; border: 0; color: #B9B9B9; padding: 6px 8px; min-height: 26px; }
QComboBox#modelPicker:hover { background: #2B2B2B; border-radius: 8px; }
QLineEdit#sidebarSearch { background: #242424; border: 1px solid #333333; border-radius: 9px; color: #EEEEEE; padding: 9px 10px; }
QLineEdit#sidebarSearch:focus { border: 1px solid #606060; }
QLabel#sidebarSection { color: #858585; font-size: 8.5pt; font-weight: 600; padding: 8px 10px 2px 10px; }
QLabel#sidebarFoot { color: #888888; font-size: 8.5pt; padding: 4px 8px; }
QPushButton#voicePrimaryButton { background: #E9F7FF; color: #0B1D28; border: 0; border-radius: 24px; font-weight: 700; padding: 13px 22px; }
QPushButton#voicePrimaryButton:hover { background: #FFFFFF; }
QTextBrowser, QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QDateTimeEdit, QListWidget { background: #242424; border: 1px solid #3B3B3B; border-radius: 10px; color: #EDEDED; padding: 10px; selection-background-color: #475569; }
QTextBrowser#transcript { background: transparent; border: 0; padding: 16px 22px; }
QPlainTextEdit#composerInput { background: transparent; border: 0; padding: 4px 7px; font-size: 11pt; selection-background-color: #515151; }
QFrame#composerFrame { background: #303030; border: 1px solid #414141; border-radius: 25px; }
QFrame#composerFrame:hover { border-color: #555555; }
QFrame#voiceSettings { background: #252525; border: 1px solid #3B3B3B; border-radius: 13px; }
QLabel#composerToolsLabel { color: #A4A4A4; font-size: 9pt; }
QToolButton#suggestionButton { background: transparent; border: 1px solid #3A3A3A; border-radius: 18px; padding: 7px 11px; color: #C9C9C9; font-size: 9pt; }
QToolButton#suggestionButton:hover { background: #2A2A2A; border-color: #555555; color: #FFFFFF; }
QLabel#disclaimerLabel { color: #818181; font-size: 8pt; }
QPushButton#sendButton { background: #F3F3F3; border: 0; border-radius: 18px; padding: 0; }
QPushButton#sendButton:hover { background: #FFFFFF; }
QPushButton#sendButton:disabled { background: #777777; }
QListWidget#historyList { background: transparent; border: 0; padding: 2px; }
QListWidget#historyList::item { padding: 9px 10px; border: 0; border-radius: 8px; color: #B7B7B7; }
QListWidget#historyList::item:hover { background: #242424; color: #EEEEEE; }
QListWidget#historyList::item:selected { background: #2C2C2C; color: #FFFFFF; }
QListWidget { padding: 8px; }
QListWidget::item { padding: 12px; border-bottom: 1px solid #343434; }
QListWidget::item:selected { background: #333333; }
QScrollBar:vertical { background: #202020; width: 9px; margin: 0; }
QScrollBar::handle:vertical { background: #505050; border-radius: 4px; min-height: 25px; }
QMenu { background: #2D2D2D; color: #EEEEEE; border: 1px solid #444444; padding: 5px; }
QMenu::item { padding: 8px 22px; border-radius: 6px; }
QMenu::item:selected { background: #404040; }
QDialog { background: #242424; }
"""


class VoiceWorker(QThread):
    """Runs CPU-heavy speech recognition away from the GUI thread."""

    text_ready = Signal(str)
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, service: VoiceService, action: str, payload: str, model_name: str = "gigaam") -> None:
        super().__init__()
        self.service = service
        self.action = action
        self.payload = payload
        self.model_name = model_name

    def run(self) -> None:
        try:
            if self.action == "transcribe":
                text = self.service.transcribe(Path(self.payload), self.model_name)
                self.text_ready.emit(text)
                details = self.service.stt.last_info
                duration = details.get("duration_seconds")
                sample_rate = details.get("source_sample_rate")
                language = details.get("language", "ru")
                probability = details.get("language_probability")
                parts = [str(details.get("backend", "GigaAM v4"))]
                if details.get("fallback_used"):
                    parts.append("автоматически включён резервный распознаватель")
                if isinstance(duration, (int, float)):
                    parts.append(f"{duration:.1f} с")
                if isinstance(sample_rate, int):
                    parts.append(f"исходный звук {sample_rate / 1000:.1f} кГц")
                if isinstance(probability, (int, float)):
                    parts.append(f"язык {language} · {probability:.0%}")
                self.completed.emit("Речь распознана · " + " · ".join(parts))
        except Exception as exc:
            self.failed.emit(str(exc))


class SpeechOutputWorker(QThread):
    failed = Signal(str)

    def __init__(self, engine: SpeechOutput, text: str) -> None:
        super().__init__()
        self.engine = engine
        self.text = text

    def run(self) -> None:
        try:
            self.engine.speak(self.text)
        except Exception as exc:
            self.failed.emit(str(exc))


class AgentPlanDraftWorker(QThread):
    drafted = Signal(str)
    failed = Signal(str)

    def __init__(self, orchestrator: AgentOrchestrator, goal: str, model: str) -> None:
        super().__init__()
        self.orchestrator = orchestrator
        self.goal = goal
        self.model = model

    def run(self) -> None:
        try:
            draft = self.orchestrator.draft_plan(self.goal, self.model)
            self.drafted.emit(json.dumps(draft, ensure_ascii=False))
        except Exception as exc:
            self.failed.emit(str(exc))


class AgentPlanExecutionWorker(QThread):
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, orchestrator: AgentOrchestrator, task_id: str) -> None:
        super().__init__()
        self.orchestrator = orchestrator
        self.task_id = task_id

    def run(self) -> None:
        try:
            result = self.orchestrator.dispatcher.run_and_wait(self.task_id)
            self.completed.emit(json.dumps(result, ensure_ascii=False))
        except Exception as exc:
            self.failed.emit(str(exc))


class DeveloperTaskWorker(QThread):
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, runtime, task: str = "", session_id: str = "", approved: bool | None = None) -> None:
        super().__init__()
        self.runtime = runtime
        self.task = task
        self.session_id = session_id
        self.approved = approved

    def run(self) -> None:
        try:
            if self.session_id:
                self.completed.emit(resume_developer_task(self.runtime, self.session_id, bool(self.approved)))
            else:
                self.completed.emit(run_developer_task(self.runtime, self.task))
        except Exception as exc:
            self.failed.emit(str(exc))


class DeveloperToolsWorker(QThread):
    completed = Signal(str, str)
    failed = Signal(str, str)

    def __init__(self, action: str, workspace: str) -> None:
        super().__init__()
        self.action = action
        self.workspace = workspace

    def run(self) -> None:
        try:
            if self.action == "git":
                import json
                result = json.dumps(inspect_git_workspace(self.workspace).to_dict(), ensure_ascii=False)
            elif self.action == "tests":
                result = run_project_tests(self.workspace)
            else:
                raise ValueError("Неизвестное действие среды разработки.")
            self.completed.emit(self.action, result)
        except Exception as exc:
            self.failed.emit(self.action, str(exc))


class DeveloperCommandWorker(QThread):
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, workspace: str, command_id: str) -> None:
        super().__init__()
        self.workspace = workspace
        self.command_id = command_id

    def run(self) -> None:
        try:
            self.completed.emit(json.dumps(
                run_developer_command(self.workspace, self.command_id),
                ensure_ascii=False,
            ))
        except Exception as exc:
            self.failed.emit(str(exc))


class FinanceSheetsSyncWorker(QThread):
    succeeded = Signal(str)
    failed = Signal(str)

    def __init__(self, client_file: Path, token_file: Path, config_file: Path, transactions: list[dict]) -> None:
        super().__init__()
        self.client_file = client_file
        self.token_file = token_file
        self.config_file = config_file
        self.transactions = transactions

    def run(self) -> None:
        try:
            import json
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
            from google_auth_oauthlib.flow import InstalledAppFlow
            from app.core.google_sheets import sync_finance_transactions

            scopes = ["https://www.googleapis.com/auth/spreadsheets"]
            config = json.loads(self.config_file.read_text(encoding="utf-8")) if self.config_file.exists() else {}
            credentials = None
            if self.token_file.exists():
                credentials = Credentials.from_authorized_user_file(str(self.token_file), scopes)
            if credentials and credentials.expired and credentials.refresh_token:
                credentials.refresh(Request())
            if not credentials or not credentials.valid:
                flow = InstalledAppFlow.from_client_secrets_file(str(self.client_file), scopes)
                credentials = flow.run_local_server(port=0, open_browser=True)
            self.token_file.write_text(credentials.to_json(), encoding="utf-8")
            spreadsheet_id, url = sync_finance_transactions(
                credentials, config.get("spreadsheet_id"), self.transactions
            )
            config.update({"spreadsheet_id": spreadsheet_id, "client_file": str(self.client_file)})
            self.config_file.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
            self.succeeded.emit(url)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class KnowledgeGraphAIWorker(QThread):
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, db, model: str, knowledge_core=None) -> None:
        super().__init__()
        self.db = db
        self.model = model
        self.knowledge_core = knowledge_core

    def run(self) -> None:
        try:
            from app.core.semantic_knowledge_extractor import SemanticKnowledgeExtractor
            from app.core.knowledge_graph import KnowledgeGraphManager

            graph = KnowledgeGraphManager(self.db, knowledge_core=self.knowledge_core)
            graph.sync_sources()
            if self.knowledge_core is not None:
                result = graph.propose_first_party_semantic_relations(self.model)
            else:
                result = SemanticKnowledgeExtractor(self.db).propose(self.model)
            self.completed.emit(json.dumps(result, ensure_ascii=False))
        except Exception as exc:
            self.failed.emit(str(exc))

class DependencyCheckWorker(QThread):
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, selected_model: str) -> None:
        super().__init__()
        self.selected_model = selected_model

    def run(self) -> None:
        try:
            report = DependencyManager().inspect(self.selected_model)
            payload = {
                "status": "ready" if report.ready_for_chat else "needs_setup",
                "ready_for_chat": report.ready_for_chat,
                "ollama_url": report.ollama_url,
                "ollama_version": report.ollama_version,
                "selected_model": report.selected_model,
                "installed_models": list(report.installed_models),
                "checks": [
                    {
                        "name": item.name,
                        "available": item.available,
                        "required": item.required,
                        "details": item.details,
                        "remediation": item.remediation,
                    }
                    for item in report.checks
                ],
                "required_missing": [
                    item.name for item in report.missing_required
                ],
            }
            self.completed.emit(json.dumps(payload, ensure_ascii=False))
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class FirstRunSetupWorker(QThread):
    progress = Signal(str)
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, action: str, selected_model: str, state_path: Path) -> None:
        super().__init__()
        self.action = action
        self.selected_model = selected_model
        self.state_path = state_path

    def run(self) -> None:
        try:
            import os
            installer = OllamaWindowsInstaller() if os.name == "nt" else None
            coordinator = FirstRunSetupCoordinator(
                dependency_manager=DependencyManager(),
                installer=installer,
                provisioner=OllamaModelProvisioner(),
                state_path=self.state_path,
            )

            def emit_progress(progress) -> None:
                self.progress.emit(json.dumps({
                    "status": progress.status,
                    "completed": progress.completed,
                    "total": progress.total,
                    "fraction": progress.fraction,
                }, ensure_ascii=False))

            snapshot = coordinator.run(
                self.selected_model,
                install_ollama_approved=self.action == "install_ollama",
                model_download_approved=self.action == "download_model",
                on_progress=emit_progress,
            )
            report = snapshot.report
            report_payload = None
            if report is not None:
                report_payload = {
                    "status": "ready" if report.ready_for_chat else "needs_setup",
                    "ready_for_chat": report.ready_for_chat,
                    "ollama_url": report.ollama_url,
                    "ollama_version": report.ollama_version,
                    "selected_model": report.selected_model,
                    "installed_models": list(report.installed_models),
                    "checks": [
                        {"name": item.name, "available": item.available, "required": item.required,
                         "details": item.details, "remediation": item.remediation}
                        for item in report.checks
                    ],
                    "required_missing": [item.name for item in report.missing_required],
                }
            self.completed.emit(json.dumps({
                "stage": snapshot.stage.value,
                "message": snapshot.message,
                "error": snapshot.error,
                "report": report_payload,
            }, ensure_ascii=False))
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class FigmaAnalysisWorker(QThread):
    completed = Signal(object, object)
    failed = Signal(str)

    def __init__(self, image_path: Path, model_name: str, parent=None) -> None:
        super().__init__(parent)
        self.image_path = image_path
        self.model_name = model_name

    def run(self) -> None:
        try:
            analyzer = OllamaProductPhotoAnalyzer(self.model_name)
            analysis, spec = inspect_product_photo(self.image_path, analyzer)
            self.completed.emit(analysis, spec)
        except Exception as exc:
            self.failed.emit(str(exc))


class KnowledgeBackupWorker(QThread):
    completed = Signal(str, str)
    failed = Signal(str, str)

    def __init__(self, manager, operation: str, backup_path: str = "") -> None:
        super().__init__()
        self.manager = manager
        self.operation = operation
        self.backup_path = backup_path

    def run(self) -> None:
        try:
            if self.operation == "create":
                result = self.manager.create_backup("manual")
            elif self.operation == "verify":
                result = inspect_database_backup(self.backup_path)
            elif self.operation == "restore":
                result = self.manager.restore(self.backup_path, approved=True)
            else:
                raise ValueError("Неизвестная операция с резервной копией.")
            self.completed.emit(self.operation, json.dumps(result, ensure_ascii=False, default=str))
        except Exception as exc:
            self.failed.emit(self.operation, f"{type(exc).__name__}: {exc}")


class MainWindow(QMainWindow):
    microphone_level_changed = Signal(float)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Олег 4.3.0-dev1 · MVP candidate")
        screen = QApplication.primaryScreen()
        available = screen.availableGeometry() if screen else None
        if available is not None:
            dpr = max(1.0, float(screen.devicePixelRatio()))
            target_width = max(900, int((available.width() / dpr) * 0.97))
            target_height = max(560, int((available.height() / dpr) * 0.98))
            self.setMinimumSize(min(900, target_width), min(560, target_height))
            self.resize(target_width, target_height)
        else:
            self.setMinimumSize(900, 560)
            self.resize(1280, 760)

        foundation = create_runtime_foundation()
        self.runtime_foundation = foundation
        data_dir = foundation.data_dir
        self.db = foundation.db
        self.knowledge_graph = foundation.knowledge_graph
        self.knowledge_core = foundation.knowledge_core
        self.knowledge_backup_manager = foundation.knowledge_backup_manager
        self.knowledge_backup_scheduler = foundation.knowledge_backup_scheduler
        self.knowledge_backup_worker: KnowledgeBackupWorker | None = None
        self.bus = foundation.bus
        self.engine_manager = foundation.engine_manager
        self.deskdive_engine = foundation.deskdive_engine
        self.video_agent_engine = foundation.video_agent_engine
        self.conversation_id = foundation.conversation_id
        self.model_name = foundation.model_name
        self.dependency_report = {"status": "checking", "ready_for_chat": False, "checks": []}
        self.dependency_check_worker: DependencyCheckWorker | None = None
        self._dependency_check_pending = False
        self.setup_status = {"stage": "idle", "message": ""}
        self.first_run_setup_worker: FirstRunSetupWorker | None = None
        self._restore_first_run_checkpoint(data_dir / "first_run_setup.json")

        self.worker: OllamaWorker | None = None
        self.figma_analysis_worker: FigmaAnalysisWorker | None = None
        self._active_chat_lock = None
        self.agent_plan_worker: AgentPlanDraftWorker | None = None
        self.agent_execution_worker: AgentPlanExecutionWorker | None = None
        self.knowledge_graph_ai_worker: KnowledgeGraphAIWorker | None = None
        self.memory_manager = foundation.memory_manager
        self.task_engine = foundation.task_engine
        self.security_manager = foundation.security_manager
        self.voice_service = VoiceService(data_dir)
        # Model-download consent is session-scoped and is never persisted.
        self._voice_model_download_consent = False
        self.speech_output = SpeechOutput(data_dir / "models" / "piper")
        self.speech_output_enabled = self.db.get_setting("voice_output_enabled", "0") == "1"
        self.speech_worker: SpeechOutputWorker | None = None
        self.microphone_recorder = MicrophoneRecorder(data_dir / "voice" / "temporary_audio")
        self.voice_worker: VoiceWorker | None = None
        self.voice_mode_active = False
        self.voice_session_active = False
        self.voice_vad_timer = QTimer(self)
        self.voice_vad_timer.setInterval(120)
        self.voice_vad_timer.timeout.connect(self._poll_voice_vad)
        self.voice_vad_timer.start()
        self.current_page_index = 0
        self.current_page_name = "chat"
        self.finance_voice_entry = False
        self._model_list: list[str] = []
        self._connection_label = "Подключение к локальному ядру…"

        saved_voice_backend = self.db.get_setting("voice_stt_model", "gigaam")
        if saved_voice_backend in {"tiny", "base", "small"}:
            saved_voice_backend = "gigaam"
            self.db.set_setting("voice_stt_model", saved_voice_backend)
        if saved_voice_backend not in {"gigaam", "whisper-small"}:
            saved_voice_backend = "gigaam"
            self.db.set_setting("voice_stt_model", saved_voice_backend)
        self.voice_model_name = saved_voice_backend

        runtime = complete_runtime_services(foundation)
        self.runtime_services = runtime
        self.core_coordination = runtime.core_coordination
        self.tool_registry = runtime.tool_registry
        self.agent_orchestrator = runtime.agent_orchestrator
        self.shutdown_coordinator = runtime.shutdown_coordinator
        self.dispatcher_ui_timer = QTimer(self)
        self.dispatcher_ui_timer.setInterval(1000)
        self.dispatcher_ui_timer.timeout.connect(self._refresh_dispatcher_ui_if_active)
        self.dispatcher_ui_timer.start()
        self.agent_runtime = runtime.agent_runtime
        self.mobile_gateway: MobileGateway | None = runtime.mobile_gateway
        self.mobile_gateway_pairing_info: dict[str, str] = {}
        self.developer_workspace = ""
        self.developer_runtime = None
        self.developer_worker: DeveloperTaskWorker | None = None
        self.developer_result = ""
        self.developer_inventory = ""
        self.developer_pending_session = ""
        self.developer_pending_tool = ""
        self.developer_busy = False
        self.developer_tools_busy = False
        self.developer_tools_worker: DeveloperToolsWorker | None = None
        self.developer_git_state: dict = {}
        self.developer_tests_output = ""
        self.developer_command_worker: DeveloperCommandWorker | None = None
        self.developer_console_busy = False
        self.developer_console_output = "Выбери безопасную команду из списка."
        self.developer_console_events: list[dict[str, str]] = []
        self.developer_status = "Выбери папку проекта для начала работы."

        # Keep the existing Qt pages as hidden compatibility adapters for the mature
        # business logic. The visible application is now HTML/CSS/JS in Qt WebEngine.
        self._legacy_host = QWidget(self)
        self._legacy_host.hide()
        self.stack = QStackedWidget(self._legacy_host)
        self.chat_page = ChatPage()
        self.tasks_page = TasksPage(self.db)
        self.notes_page = NotesPage(self.db)
        self.agent_tasks_page = AgentTasksPage(
            self.db, self.task_engine, getattr(self.runtime_services, "continuous_execution_engine", None),
        )
        self.memory_page = MemoryPage(self.db)
        self.activity_page = ActivityLogPage(self.db)
        self.security_page = SecurityPage(self.security_manager)
        self.voice_page = VoicePage()
        self.pages = [
            self.chat_page, self.tasks_page, self.notes_page,
            self.agent_tasks_page, self.memory_page, self.activity_page,
            self.security_page, self.voice_page,
        ]
        for page in self.pages:
            self.stack.addWidget(page)
        self.stack.hide()
        self.nav_buttons: list[QToolButton] = []
        self.nav_page_indices: list[int] = []

        self.web_bridge = OlegWebBridge(self)
        self.web_app = HtmlAppPage(self.web_bridge)
        self.setCentralWidget(self.web_app)
        self.microphone_level_changed.connect(self.voice_page.set_audio_level)
        self.microphone_level_changed.connect(self.web_bridge.audioLevelChanged.emit)
        self.microphone_recorder.level_callback = self.microphone_level_changed.emit

        self.chat_page.send_requested.connect(self.send_message)
        self.chat_page.model_changed.connect(self.set_model)
        self.chat_page.refresh_models_requested.connect(self.refresh_models)
        self.chat_page.voice_mode_requested.connect(self.open_voice_mode)
        self.voice_page.record_requested.connect(self.toggle_voice_recording)
        self.voice_page.exit_requested.connect(self.close_voice_mode)
        self.voice_page.voice_model_changed.connect(self.set_voice_model)
        self.voice_page.model_box.setCurrentIndex(
            max(0, self.voice_page.model_box.findData(self.voice_model_name))
        )
        self.chat_page.model_box.setCurrentText(self.model_name)
        self.web_bridge.toastRequested.connect(self._show_web_toast)
        self.bus.subscribe("agent_task.recovered", self._on_agent_task_recovered)

        self.show_page(0)
        self._restore_history()
        self.refresh_conversation_list()
        self.refresh_models()

        self.task_engine.reminder_due.connect(self.show_reminder)
        self.task_engine.agent_tasks_changed.connect(self._agent_tasks_changed)
        self._setup_tray()
        self.knowledge_backup_scheduler.start()

        self._shortcut_new_chat = QShortcut(QKeySequence("Ctrl+N"), self)
        self._shortcut_new_chat.activated.connect(self.new_chat)
        self._shortcut_sidebar = QShortcut(QKeySequence("Ctrl+B"), self)
        self._shortcut_sidebar.activated.connect(self.toggle_sidebar)
        self._shortcut_search = QShortcut(QKeySequence("Ctrl+K"), self)
        self._shortcut_search.activated.connect(self.toggle_search)
        self._shortcut_voice = QShortcut(QKeySequence("Ctrl+Shift+V"), self)
        self._shortcut_voice.activated.connect(self.open_voice_mode)
        # Start only after the notification receiver, tray and window shortcuts are ready.
        self.task_engine.start()
        QTimer.singleShot(900, self._start_dependency_check)

    def _make_placeholder(self, title_text: str, description: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 24, 28, 24)
        title = QLabel(title_text)
        title.setObjectName("pageTitle")
        desc = QLabel(description)
        desc.setObjectName("mutedLabel")
        desc.setWordWrap(True)
        layout.addWidget(title)
        layout.addSpacing(10)
        layout.addWidget(desc)
        layout.addStretch(1)
        return page

    def show_page(self, index: int, page_name: str | None = None) -> None:
        was_voice_mode = self.voice_mode_active
        if was_voice_mode and index != 7:
            self.voice_session_active = False
        if was_voice_mode and index != 7 and self.microphone_recorder.is_recording:
            self.microphone_recorder.abort()
            self.voice_page.record_button.setEnabled(True)
            self.voice_page.record_button.setText("🎙  Начать говорить")
            self.voice_page.set_audio_level(0.0)
            self.voice_page.set_state("idle", "Запись остановлена при выходе из голосового режима")
            self.web_bridge.voiceStateChanged.emit("idle", "Запись остановлена")
        self.current_page_index = index
        self.current_page_name = page_name or {
            0: "chat", 1: "reminders", 2: "notes", 3: "tasks",
            4: "memory", 5: "activity", 6: "security", 7: "voice",
        }.get(index, "chat")
        self.stack.setCurrentIndex(index)
        self.voice_mode_active = index == 7
        if index == 1:
            self.tasks_page.refresh()
        elif index == 2:
            self.notes_page.refresh()
        elif index == 3:
            self.agent_tasks_page.refresh()
        elif index == 4:
            self.memory_page.refresh()
        elif index == 5:
            self.activity_page.refresh()
        elif index == 6:
            self.security_page.refresh()
        elif index == 7:
            self.voice_page.set_state("idle")
            self.web_bridge.voiceStateChanged.emit("idle", "Нажми микрофон, чтобы начать голосовой ввод.")
        self.web_bridge.pageChanged.emit(self.current_page_name)

    def _restore_history(self) -> None:
        self.chat_page.clear_transcript()
        for item in self.db.get_messages(self.conversation_id):
            self.chat_page.add_message(item["role"], item["content"])
        self.web_bridge.stateUpdated.emit(self.export_ui_state())

    def refresh_conversation_list(self, query: str | None = None) -> None:
        conversations = self.db.list_conversations(100)
        self.web_bridge.historyUpdated.emit(json.dumps(conversations, ensure_ascii=False))

    def toggle_search(self) -> None:
        self.web_bridge.searchRequested.emit()

    def toggle_sidebar(self) -> None:
        self.web_bridge.sidebarToggleRequested.emit()

    def open_settings_menu(self) -> None:
        self.navigate_page("security")

    def request_tool_recovery_from_ui(
        self, operation_id: str, tool_name: str, resolution: str, evidence_note: str,
    ) -> None:
        try:
            result = self.tool_registry.tool_execution_recovery.request_resolution(
                operation_id=operation_id,
                tool_name=tool_name,
                resolution=resolution,
                evidence_note=evidence_note,
                correlation_id="security-ui-recovery",
            )
            if result.get("status") == "approval_required":
                self.web_bridge.toastRequested.emit(
                    "Требуется подтверждение",
                    "Открой раздел «Безопасность» и подтверди точное решение по операции.",
                )
            elif result.get("status") == "approved":
                self.tool_registry.tool_execution_recovery.apply_approved_request(
                    str(result.get("approval_id") or "")
                )
                self.web_bridge.toastRequested.emit("Сверка операции завершена", "Решение применено.")
            else:
                self.web_bridge.toastRequested.emit(
                    "Сверка не запущена", str(result.get("message") or result.get("status") or "Нет разрешения.")
                )
        except Exception as exc:
            self.web_bridge.toastRequested.emit("Ошибка сверки операции", str(exc))
        self.web_bridge.refreshState()

    def resolve_tool_approval_from_ui(self, approval_id: str, approved: bool) -> None:
        """Resolve one exact pending tool approval from the visible Security page."""
        approval_id = str(approval_id or "").strip()
        request = next(
            (item for item in self.security_manager.list_pending_approvals()
             if item.get("id") == approval_id),
            None,
        )
        if request is None:
            self.web_bridge.toastRequested.emit(
                "\u0417\u0430\u043f\u0440\u043e\u0441 \u043d\u0435\u0434\u043e\u0441\u0442\u0443\u043f\u0435\u043d",
                "\u041e\u043d \u0443\u0436\u0435 \u043e\u0431\u0440\u0430\u0431\u043e\u0442\u0430\u043d \u0438\u043b\u0438 \u0441\u0440\u043e\u043a \u043f\u043e\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0435\u043d\u0438\u044f \u0438\u0441\u0442\u0451\u043a.",
            )
            self.web_bridge.refreshState()
            return

        action = "\u043e\u0434\u043e\u0431\u0440\u0438\u0442\u044c" if approved else "\u043e\u0442\u043a\u043b\u043e\u043d\u0438\u0442\u044c"
        preview = json.dumps(request.get("arguments_preview", {}), ensure_ascii=False, indent=2)
        answer = QMessageBox.question(
            self,
            "\u041f\u043e\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0435\u043d\u0438\u0435 \u043e\u043f\u0430\u0441\u043d\u043e\u0433\u043e \u0434\u0435\u0439\u0441\u0442\u0432\u0438\u044f",
            f"\u0422\u044b \u0434\u0435\u0439\u0441\u0442\u0432\u0438\u0442\u0435\u043b\u044c\u043d\u043e \u0445\u043e\u0447\u0435\u0448\u044c {action} \u044d\u0442\u043e\u0442 \u0432\u044b\u0437\u043e\u0432?\n\n"
            f"\u0418\u043d\u0441\u0442\u0440\u0443\u043c\u0435\u043d\u0442: {request.get('tool_name', '')}\n"
            f"\u0410\u0440\u0433\u0443\u043c\u0435\u043d\u0442\u044b (\u0441\u0435\u043a\u0440\u0435\u0442\u043d\u044b\u0435 \u043f\u043e\u043b\u044f \u0441\u043a\u0440\u044b\u0442\u044b):\n{preview}\n\n"
            "\u041e\u0434\u043e\u0431\u0440\u0435\u043d\u0438\u0435 \u0434\u0435\u0439\u0441\u0442\u0432\u0443\u0435\u0442 5 \u043c\u0438\u043d\u0443\u0442 \u0438 \u0442\u043e\u043b\u044c\u043a\u043e \u0434\u043b\u044f \u043e\u0434\u043d\u043e\u0433\u043e \u043f\u043e\u0432\u0442\u043e\u0440\u043d\u043e\u0433\u043e \u0432\u044b\u0437\u043e\u0432\u0430 \u0441 \u0442\u0435\u043c\u0438 \u0436\u0435 \u0430\u0440\u0433\u0443\u043c\u0435\u043d\u0442\u0430\u043c\u0438. "
            "\u0421\u0430\u043c \u0437\u0430\u043f\u0440\u043e\u0441 \u0441\u0435\u0439\u0447\u0430\u0441 \u043d\u0435 \u0437\u0430\u043f\u0443\u0441\u043a\u0430\u0435\u0442\u0441\u044f.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        changed = self.security_manager.resolve_approval(approval_id, approved)
        if changed and approved and request.get("tool_name") == "tool_execution_reconciliation":
            try:
                result = self.tool_registry.tool_execution_recovery.apply_approved_request(approval_id)
                self.web_bridge.toastRequested.emit(
                    "Сверка операции завершена",
                    "Журнал обновлён. " + (
                        "Операция отмечена как выполненная." if result["journal_completed"]
                        else "Создано разрешение на новую попытку с новым ID."
                    ),
                )
            except Exception as exc:
                self.web_bridge.toastRequested.emit("Не удалось применить сверку", str(exc))
        self.web_bridge.refreshState()
        if not changed:
            self.web_bridge.toastRequested.emit(
                "\u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u043e\u0431\u0440\u0430\u0431\u043e\u0442\u0430\u0442\u044c \u0437\u0430\u043f\u0440\u043e\u0441",
                "\u0412\u043e\u0437\u043c\u043e\u0436\u043d\u043e, \u0441\u0440\u043e\u043a \u043f\u043e\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0435\u043d\u0438\u044f \u0443\u0436\u0435 \u0438\u0441\u0442\u0451\u043a.",
            )
        elif approved:
            self.web_bridge.toastRequested.emit(
                "\u0412\u044b\u0437\u043e\u0432 \u043e\u0434\u043e\u0431\u0440\u0435\u043d",
                "\u041e\u0434\u043d\u043e\u0440\u0430\u0437\u043e\u0432\u043e\u0435 \u0440\u0430\u0437\u0440\u0435\u0448\u0435\u043d\u0438\u0435 \u0441\u043e\u0445\u0440\u0430\u043d\u0435\u043d\u043e. \u041e\u043b\u0435\u0433 \u0434\u043e\u043b\u0436\u0435\u043d \u043f\u043e\u0432\u0442\u043e\u0440\u0438\u0442\u044c \u0442\u043e\u0442 \u0436\u0435 \u0432\u044b\u0437\u043e\u0432 \u0432 \u0442\u0435\u0447\u0435\u043d\u0438\u0435 5 \u043c\u0438\u043d\u0443\u0442; \u0441\u0430\u043c\u043e \u043e\u0434\u043e\u0431\u0440\u0435\u043d\u0438\u0435 \u0434\u0435\u0439\u0441\u0442\u0432\u0438\u0435 \u043d\u0435 \u0437\u0430\u043f\u0443\u0441\u043a\u0430\u0435\u0442.",
            )
        else:
            self.web_bridge.toastRequested.emit(
                "\u0412\u044b\u0437\u043e\u0432 \u043e\u0442\u043a\u043b\u043e\u043d\u0451\u043d",
                "\u0414\u0435\u0439\u0441\u0442\u0432\u0438\u0435 \u043d\u0435 \u0432\u044b\u043f\u043e\u043b\u043d\u044f\u043b\u043e\u0441\u044c.",
            )

    def new_chat(self) -> None:
        if self.worker and self.worker.isRunning():
            self.web_bridge.toastRequested.emit("Олег занят", "Дождись завершения текущего ответа, затем создай новую сессию.")
            return
        self.conversation_id = self.db.create_conversation()
        self.chat_page.clear_transcript()
        self.show_page(0, "chat")
        self.refresh_conversation_list()
        self.web_bridge.stateUpdated.emit(self.export_ui_state())

    def switch_conversation(self, item: QListWidgetItem) -> None:
        conversation_id = item.data(Qt.ItemDataRole.UserRole)
        self.load_conversation(str(conversation_id or ""))

    def load_conversation(self, conversation_id: str) -> None:
        if self.worker and self.worker.isRunning():
            self.web_bridge.toastRequested.emit("Олег занят", "Дождись завершения текущего ответа перед переключением сессии.")
            self.refresh_conversation_list()
            return
        if not conversation_id or conversation_id == self.conversation_id:
            return
        existing = {item["id"] for item in self.db.list_conversations(100)}
        if conversation_id not in existing:
            self.web_bridge.toastRequested.emit("Сессия не найдена", "Обнови список диалогов.")
            return
        self.conversation_id = conversation_id
        self._restore_history()
        self.show_page(0, "chat")
        self.refresh_conversation_list()
        self.web_bridge.stateUpdated.emit(self.export_ui_state())


    def start_figma_export_from_ui(self) -> None:
        """Start local product-photo analysis without blocking the desktop UI."""
        if self.figma_analysis_worker and self.figma_analysis_worker.isRunning():
            self.web_bridge.toastRequested.emit(
                "Figma Agent уже работает",
                "Дождись завершения анализа текущей фотографии.",
            )
            return
        image_name, _ = QFileDialog.getOpenFileName(
            self,
            "Выбрать фотографию товара",
            "",
            "Изображения (*.jpg *.jpeg *.png *.webp)",
        )
        if not image_name:
            return

        model_name, accepted = QInputDialog.getText(
            self,
            "Локальная vision-модель",
            "Имя установленной в Ollama vision-модели:",
            text=self.model_name,
        )
        if not accepted or not model_name.strip():
            return

        self.figma_analysis_worker = FigmaAnalysisWorker(
            Path(image_name), model_name.strip(), self
        )
        self.figma_analysis_worker.completed.connect(
            self._continue_figma_export_after_analysis
        )
        self.figma_analysis_worker.failed.connect(self._figma_export_analysis_failed)
        self.figma_analysis_worker.start()
        self.web_bridge.toastRequested.emit(
            "Анализ фотографии начат",
            "Олег обрабатывает изображение локальной Ollama-моделью.",
        )

    def _figma_export_analysis_failed(self, error: str) -> None:
        QMessageBox.warning(
            self,
            "Не удалось проанализировать фотографию",
            f"Проверь Ollama, название vision-модели и файл изображения.\n\n{error}",
        )

    def _continue_figma_export_after_analysis(self, analysis, spec) -> None:
        """Show the approved preview, then collect format and destination."""
        # Keep the SVG and its relative photo reference alive while the preview is open.
        with TemporaryDirectory(prefix="oleg-figma-preview-") as temp_dir:
            preview_photo = Path(temp_dir) / f"preview{spec.image_path.suffix.lower()}"
            copy2(spec.image_path, preview_photo)
            preview_svg = Path(temp_dir) / "preview.svg"
            render_product_card_svg(replace(spec, image_path=preview_photo), preview_svg)

            preview_dialog = QDialog(self)
            preview_dialog.setWindowTitle("Проверка дизайна карточки")
            preview_dialog.setMinimumSize(520, 650)
            preview_layout = QVBoxLayout(preview_dialog)
            preview_note = QLabel(
                "Проверь макет. Экспорт начнётся только после твоего подтверждения."
            )
            preview_note.setWordWrap(True)
            preview_layout.addWidget(preview_note)
            preview_widget = QSvgWidget(str(preview_svg), preview_dialog)
            preview_widget.setMinimumSize(440, 520)
            preview_layout.addWidget(preview_widget, 1)
            summary = QLabel(
                f"Распознано: {analysis.product_label}\n"
                f"Описание: {analysis.visual_summary}\n"
                f"Уверенность модели: {analysis.confidence:.0%}"
            )
            summary.setWordWrap(True)
            preview_layout.addWidget(summary)
            preview_buttons = QHBoxLayout()
            continue_button = QPushButton("Продолжить к выбору формата")
            continue_button.setObjectName("primaryButton")
            cancel_button = QPushButton("Отмена")
            continue_button.clicked.connect(preview_dialog.accept)
            cancel_button.clicked.connect(preview_dialog.reject)
            preview_buttons.addWidget(continue_button)
            preview_buttons.addWidget(cancel_button)
            preview_layout.addLayout(preview_buttons)

            if preview_dialog.exec() != QDialog.DialogCode.Accepted:
                return

        selection = choose_product_card_export(self)
        if selection is None:
            return
        if selection.format in {ProductCardExportFormat.FIGMA, ProductCardExportFormat.PSD}:
            label = "Нативный проект Figma" if selection.format == ProductCardExportFormat.FIGMA else "Многослойный PSD"
            QMessageBox.information(
                self,
                "Экспорт пока не подключён",
                f"{label} выбран, но соответствующий экспортёр ещё не реализован.\n"
                "Файл не создан; макет не будет незаметно сведён в PNG/JPEG.",
            )
            return

        if selection.format == ProductCardExportFormat.PNG:
            default_name = "product_card.png"
            file_filter = "PNG (*.png)"
        else:
            default_name = "product_card.jpg"
            file_filter = "JPEG (*.jpg *.jpeg)"
        output_name, _ = QFileDialog.getSaveFileName(
            self, "Сохранить карточку товара", default_name, file_filter
        )
        if not output_name:
            return
        output_path = Path(output_name)
        expected_suffix = ".png" if selection.format == ProductCardExportFormat.PNG else ".jpg"
        if not output_path.suffix:
            output_path = output_path.with_suffix(expected_suffix)
        try:
            result = export_selected_product_card(spec, output_path, selection)
        except Exception as exc:
            QMessageBox.warning(self, "Ошибка экспорта", str(exc))
            return
        QMessageBox.information(
            self,
            "Экспорт завершён",
            f"Файл сохранён: {result}",
        )

    def choose_developer_workspace(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Выбрать проект для Олега")
        if path:
            self.set_developer_workspace(path)

    def set_developer_workspace(self, path: str) -> None:
        try:
            root = Path(path).expanduser().resolve(strict=True)
            if not root.is_dir():
                raise ValueError("Выбранный путь не является папкой.")
            runtime = create_developer_runtime(root, self.model_name)
            inventory = runtime.inventory()
            self.developer_workspace = str(root)
            self.developer_runtime = runtime
            self.developer_inventory = inventory
            self.developer_result = ""
            self.developer_status = f"Проект подключён · {len(inventory.splitlines())} элементов в обзоре"
        except Exception as exc:
            self.developer_status = f"Не удалось открыть проект: {exc}"
        self._emit_developer_state()

    def refresh_developer_workspace(self) -> None:
        if not self.developer_runtime:
            self.developer_status = "Сначала выбери папку проекта."
        else:
            try:
                self.developer_inventory = self.developer_runtime.inventory()
                self.developer_status = "Структура проекта обновлена."
            except Exception as exc:
                self.developer_status = f"Ошибка чтения проекта: {exc}"
        self._emit_developer_state()

    def run_developer_task(self, task: str) -> None:
        task = task.strip()
        if not self.developer_runtime:
            self.developer_status = "Сначала выбери папку проекта."
            self._emit_developer_state()
            return
        if not task:
            self.developer_status = "Опиши задачу для Coding Agent."
            self._emit_developer_state()
            return
        if self.developer_worker and self.developer_worker.isRunning():
            self.developer_status = "Олег уже выполняет задачу."
            self._emit_developer_state()
            return
        self.developer_status = "Олег анализирует проект и выполняет задачу…"
        self._emit_developer_state()
        self.developer_worker = DeveloperTaskWorker(self.developer_runtime, task)
        self.developer_worker.completed.connect(self._developer_task_completed)
        self.developer_worker.failed.connect(self._developer_task_failed)
        self.developer_busy = True
        self.developer_worker.start()
        self._emit_developer_state()

    def approve_developer_action(self, approved: bool) -> None:
        if not self.developer_runtime or not self.developer_pending_session:
            self.developer_status = "Нет ожидающего подтверждения действия."
            self._emit_developer_state()
            return
        if self.developer_worker and self.developer_worker.isRunning():
            return
        self.developer_status = "Продолжаю выполнение после решения пользователя…"
        self._emit_developer_state()
        self.developer_worker = DeveloperTaskWorker(
            self.developer_runtime, session_id=self.developer_pending_session, approved=approved
        )
        self.developer_worker.completed.connect(self._developer_task_completed)
        self.developer_worker.failed.connect(self._developer_task_failed)
        self.developer_busy = True
        self.developer_worker.start()
        self._emit_developer_state()

    def _developer_task_completed(self, result: str) -> None:
        self.developer_busy = False
        self.developer_result = result
        try:
            payload = json.loads(result)
            if payload.get("pending_approval"):
                self.developer_pending_session = str(payload.get("session_id") or "")
                self.developer_pending_tool = str(payload.get("pending_tool") or "инструмент")
                self.developer_status = f"Требуется разрешение на действие: {self.developer_pending_tool}"
            else:
                self.developer_pending_session = ""
                self.developer_pending_tool = ""
                self.developer_status = f"Выполнение завершено · {payload.get('state', 'результат получен')}"
        except (json.JSONDecodeError, TypeError):
            self.developer_status = "Олег вернул результат. Проверь отчёт."
        self._emit_developer_state()

    def _developer_task_failed(self, error: str) -> None:
        self.developer_busy = False
        self.developer_pending_session = ""
        self.developer_pending_tool = ""
        self.developer_result = error
        self.developer_status = f"Задача завершилась с ошибкой: {error}"
        self._emit_developer_state()

    def _emit_developer_state(self) -> None:
        payload = {
            "workspace": self.developer_workspace,
            "status": self.developer_status,
            "result": self.developer_result,
            "inventory": self.developer_inventory,
            "pending_approval": bool(self.developer_pending_session),
            "pending_tool": self.developer_pending_tool,
            "busy": self.developer_busy,
            "tools_busy": self.developer_tools_busy,
            "git": self.developer_git_state,
            "tests_output": self.developer_tests_output,
            "console_output": self.developer_console_output,
            "console_events": self.developer_console_events,
            "console_busy": self.developer_console_busy,
        }
        self.web_bridge.developerStateChanged.emit(json.dumps(payload, ensure_ascii=False))

    def refresh_developer_git(self) -> None:
        self._start_developer_tool("git")

    def run_developer_tests(self) -> None:
        self._start_developer_tool("tests")

    def _start_developer_tool(self, action: str) -> None:
        if not self.developer_workspace:
            self.developer_status = "Сначала выбери папку проекта."
            self._emit_developer_state()
            return
        if self.developer_tools_worker and self.developer_tools_worker.isRunning():
            self.developer_status = "Инструмент среды разработки уже выполняется."
            self._emit_developer_state()
            return
        self.developer_tools_busy = True
        self.developer_status = "Читаю состояние Git…" if action == "git" else "Запускаю тесты проекта…"
        self._emit_developer_state()
        self.developer_tools_worker = DeveloperToolsWorker(action, self.developer_workspace)
        self.developer_tools_worker.completed.connect(self._developer_tools_completed)
        self.developer_tools_worker.failed.connect(self._developer_tools_failed)
        self.developer_tools_worker.start()

    def _developer_tools_completed(self, action: str, result: str) -> None:
        self.developer_tools_busy = False
        if action == "git":
            try:
                self.developer_git_state = json.loads(result)
                self.developer_status = "Состояние Git обновлено."
            except json.JSONDecodeError:
                self.developer_git_state = {"available": False, "error": "Не удалось разобрать ответ Git."}
        else:
            self.developer_tests_output = result
            self.developer_status = "Проверка тестов завершена."
        self._emit_developer_state()

    def _developer_tools_failed(self, action: str, error: str) -> None:
        self.developer_tools_busy = False
        if action == "git":
            self.developer_git_state = {"available": False, "error": error}
        else:
            self.developer_tests_output = error
        self.developer_status = f"Ошибка инструмента: {error}"
        self._emit_developer_state()


    def run_developer_command(self, command_id: str) -> None:
        allowed = {"pytest", "compileall", "node_check", "git_status", "git_diff"}
        if command_id not in allowed:
            self.developer_console_output = "Команда отклонена: её нет в безопасном списке."
            self._emit_developer_state()
            return
        if not self.developer_workspace:
            self.developer_status = "Сначала выбери папку проекта."
            self._emit_developer_state()
            return
        if self.developer_console_busy or self.developer_tools_busy:
            self.developer_console_output = "Дождись завершения текущей команды."
            self._emit_developer_state()
            return
        if self.developer_command_worker and self.developer_command_worker.isRunning():
            return
        self.developer_console_busy = True
        self.developer_console_output = f"Запускаю: {command_id}…"
        self._record_developer_event("Запуск команды", command_id, "running")
        self._emit_developer_state()
        self.developer_command_worker = DeveloperCommandWorker(self.developer_workspace, command_id)
        self.developer_command_worker.completed.connect(self._developer_command_completed)
        self.developer_command_worker.failed.connect(self._developer_command_failed)
        self.developer_command_worker.start()

    def _record_developer_event(self, title: str, detail: str, status: str) -> None:
        from datetime import datetime
        self.developer_console_events.insert(0, {
            "time": datetime.now().astimezone().strftime("%H:%M:%S"),
            "title": title[:100], "detail": detail[:220], "status": status,
        })
        self.developer_console_events = self.developer_console_events[:30]

    def _developer_command_completed(self, payload: str) -> None:
        self.developer_console_busy = False
        try:
            result = json.loads(payload)
            status = "success" if result.get("success") else "failed"
            self.developer_console_output = (
                f"$ {result.get('command', '')}\n"
                f"Код завершения: {result.get('exit_code')} · "
                f"{result.get('duration_seconds', 0)} с\n\n"
                f"{result.get('output') or '(нет вывода)'}"
            )
            self._record_developer_event(
                "Команда завершена" if status == "success" else "Команда завершилась с ошибкой",
                f"{result.get('command_id')} · exit {result.get('exit_code')}",
                status,
            )
            self.developer_status = "Команда выполнена." if status == "success" else "Команда завершилась с ошибкой."
        except (ValueError, TypeError) as exc:
            self.developer_console_output = f"Не удалось разобрать результат: {exc}"
            self._record_developer_event("Ошибка результата", str(exc), "failed")
        self._emit_developer_state()

    def _developer_command_failed(self, error: str) -> None:
        self.developer_console_busy = False
        self.developer_console_output = error
        self._record_developer_event("Ошибка запуска команды", error, "failed")
        self.developer_status = "Не удалось выполнить команду."
        self._emit_developer_state()

    def navigate_page(self, page_id: str) -> None:
        page_id = (page_id or "chat").strip().lower()
        if page_id == "knowledge_graph":
            self.knowledge_graph.sync_sources()
            self.web_bridge.stateUpdated.emit(self.export_ui_state())
        mapping = {
            "chat": 0, "reminders": 1, "notes": 2, "tasks": 3,
            "memory": 4, "activity": 5, "security": 6, "voice": 7,
            "library": 2,
        }
        if page_id in mapping:
            self.show_page(mapping[page_id], page_id)
        else:
            # Tools/Skills are HTML-native workspace pages; they do not need legacy Qt forms.
            if self.voice_mode_active and self.microphone_recorder.is_recording:
                self.microphone_recorder.abort()
                self.web_bridge.audioLevelChanged.emit(0.0)
            self.voice_session_active = False
            self.voice_mode_active = False
            self.current_page_name = page_id
            self.web_bridge.pageChanged.emit(page_id)
            if page_id == "developer":
                self._emit_developer_state()

    def start_finance_voice_entry(self) -> None:
        self.finance_voice_entry = True
        self.open_voice_mode()

    def open_voice_mode(self) -> None:
        self.voice_session_active = True
        self.show_page(7, "voice")
        backend_label = (
            "GigaAM v4 · локально, Whisper Small в резерве"
            if self.voice_model_name == "gigaam"
            else "Whisper Small · локально"
        )
        message = f"Голосовой режим · {backend_label}"
        self.voice_page.set_state("idle", message)
        self.web_bridge.voiceStateChanged.emit("idle", message)
        # ChatGPT-like voice session: entering the screen starts listening automatically.
        QTimer.singleShot(450, self._start_voice_listener)

    def close_voice_mode(self) -> None:
        self.voice_session_active = False
        self.finance_voice_entry = False
        if self.microphone_recorder.is_recording:
            self.microphone_recorder.abort()
        self.voice_page.set_audio_level(0.0)
        self.voice_page.record_button.setText("🎙  Начать говорить")
        self.voice_page.record_button.setEnabled(True)
        self.web_bridge.audioLevelChanged.emit(0.0)
        self.web_bridge.voiceStateChanged.emit("idle", "Голосовой режим завершён")
        self.show_page(0, "chat")

    def _start_dependency_check(self) -> None:
        worker = self.dependency_check_worker
        if worker is not None and worker.isRunning():
            self._dependency_check_pending = True
            return
        self.dependency_report = {**self.dependency_report, "status": "checking"}
        self.dependency_check_worker = DependencyCheckWorker(self.model_name)
        self.dependency_check_worker.completed.connect(self._dependency_check_completed)
        self.dependency_check_worker.failed.connect(self._dependency_check_failed)
        self.dependency_check_worker.finished.connect(self._dependency_check_finished)
        self.dependency_check_worker.start()

    def _dependency_check_completed(self, raw_report: str) -> None:
        try:
            self.dependency_report = json.loads(raw_report)
        except (TypeError, ValueError):
            self.dependency_report = {
                "status": "error",
                "ready_for_chat": False,
                "checks": [],
                "error": "Не удалось прочитать отчёт диагностики.",
            }
        if self.setup_status.get("stage") == "checking":
            self.setup_status = {"stage": "idle", "message": ""}
        self.web_bridge.stateUpdated.emit(self.export_ui_state())

    def _dependency_check_failed(self, error: str) -> None:
        self.dependency_report = {
            "status": "error",
            "ready_for_chat": False,
            "checks": [],
            "error": error[:500],
        }
        if self.setup_status.get("stage") == "checking":
            self.setup_status = {"stage": "failed", "message": "Повторная проверка не удалась.", "error": error[:500]}
        self.web_bridge.stateUpdated.emit(self.export_ui_state())

    def _dependency_check_finished(self) -> None:
        worker = self.dependency_check_worker
        if worker is not None and not worker.isRunning():
            self.dependency_check_worker = None
        if self._dependency_check_pending:
            self._dependency_check_pending = False
            QTimer.singleShot(0, self._start_dependency_check)

    def _restore_first_run_checkpoint(self, checkpoint_path: Path) -> None:
        try:
            checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        status = setup_recovery_status(checkpoint)
        if status is not None:
            self.setup_status = status

    def start_first_run_setup(self, action: str) -> None:
        if action not in {"install_ollama", "download_model"}:
            self.web_bridge.toastRequested.emit("Неизвестное действие", "Выбери доступное действие настройки.")
            return
        worker = self.first_run_setup_worker
        if worker is not None and worker.isRunning():
            self.web_bridge.toastRequested.emit("Настройка уже выполняется", "Дождись завершения текущего шага.")
            return
        self.setup_status = {"stage": "starting", "message": "Запускаю настройку локальной среды…"}
        self.web_bridge.stateUpdated.emit(self.export_ui_state())
        worker = FirstRunSetupWorker(action, self.model_name, get_data_dir() / "first_run_setup.json")
        self.first_run_setup_worker = worker
        worker.progress.connect(self._first_run_setup_progress)
        worker.completed.connect(self._first_run_setup_completed)
        worker.failed.connect(self._first_run_setup_failed)
        worker.finished.connect(self._first_run_setup_finished)
        worker.start()

    def recheck_first_run_setup(self) -> None:
        self.setup_status = {"stage": "checking", "message": "Повторная проверка локальной среды…"}
        self.web_bridge.stateUpdated.emit(self.export_ui_state())
        self._start_dependency_check()

    def _first_run_setup_progress(self, raw_progress: str) -> None:
        try:
            progress = json.loads(raw_progress)
        except (TypeError, ValueError):
            progress = {"status": "Загрузка модели…"}
        self.setup_status = {"stage": "downloading_model", "message": progress.get("status", "Загрузка модели…"), "progress": progress}
        self.web_bridge.stateUpdated.emit(self.export_ui_state())

    def _first_run_setup_completed(self, raw_result: str) -> None:
        try:
            result = json.loads(raw_result)
        except (TypeError, ValueError):
            result = {"stage": "failed", "message": "Не удалось прочитать результат настройки."}
        self.setup_status = {"stage": result.get("stage", "failed"), "message": result.get("message", "Настройка завершена."), "error": result.get("error")}
        if isinstance(result.get("report"), dict):
            self.dependency_report = result["report"]
        self.web_bridge.stateUpdated.emit(self.export_ui_state())
        if result.get("stage") == "installer_launched":
            self.statusBar().showMessage("Заверши установку Ollama, затем нажми «Проверить снова».", 12000)
        elif result.get("stage") == "ready":
            self.statusBar().showMessage("Локальная среда готова.", 7000)
        elif result.get("error"):
            self.web_bridge.toastRequested.emit("Настройка не завершена", str(result["error"])[:500])

    def _first_run_setup_failed(self, error: str) -> None:
        self.setup_status = {"stage": "failed", "message": "Настройка не завершена.", "error": error[:500]}
        self.web_bridge.stateUpdated.emit(self.export_ui_state())
        self.web_bridge.toastRequested.emit("Ошибка настройки", error[:500])

    def _first_run_setup_finished(self) -> None:
        worker = self.first_run_setup_worker
        if worker is not None and not worker.isRunning():
            self.first_run_setup_worker = None

    def set_model(self, value: str) -> None:
        self.model_name = value.strip()
        if self.model_name:
            self.db.set_setting("ollama_model", self.model_name)
            if self.mobile_gateway:
                self.mobile_gateway.model_name = self.model_name
            if hasattr(self, "chat_page"):
                self.chat_page.model_box.setCurrentText(self.model_name)
        self.web_bridge.stateUpdated.emit(self.export_ui_state())
        QTimer.singleShot(100, self._start_dependency_check)

    def refresh_models(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        self._connection_label = "Подключение к Ollama…"
        self.web_bridge.connectionChanged.emit(self._connection_label)
        self.worker = OllamaWorker("models")
        self.worker.models_loaded.connect(self._models_loaded)
        self.worker.failed.connect(self._ollama_failed)
        self.worker.start()

    @staticmethod
    def _is_chat_model(model_name: str) -> bool:
        """Filter out embedding/reranking models from the chat model selector."""
        name = model_name.lower()
        non_chat_markers = ("embed", "embedding", "rerank", "reranker")
        return not any(marker in name for marker in non_chat_markers)

    def _models_loaded(self, models: list[str]) -> None:
        chat_models = [name for name in models if self._is_chat_model(name)]
        self._model_list = chat_models
        if not models:
            self._connection_label = "Ollama доступна, моделей нет"
            self.web_bridge.connectionChanged.emit(self._connection_label)
            self.web_bridge.toastRequested.emit("Ollama доступна", "В Ollama пока нет установленных моделей.")
            return
        if not chat_models:
            self._connection_label = "Нет чат-моделей"
            self.web_bridge.connectionChanged.emit(self._connection_label)
            self.web_bridge.messageAdded.emit(
                "system",
                "Ollama подключена, но найденные модели предназначены для embeddings/reranking, а не для диалога. Установи языковую модель.",
            )
            return

        self._connection_label = "Ollama подключена"
        preferred_models = (
            "qwen2.5:7b", "qwen3:4b", "qwen2.5:3b", "llama3.1:8b",
            "dolphin-llama3:8b", "qwen2.5-coder:7b", "qwen2.5:14b",
        )
        current = self.model_name if self.model_name in chat_models else next(
            (name for name in preferred_models if name in chat_models), chat_models[0]
        )
        self.chat_page.model_box.blockSignals(True)
        self.chat_page.model_box.clear()
        self.chat_page.model_box.addItems(chat_models)
        self.chat_page.model_box.setCurrentText(current)
        self.chat_page.model_box.blockSignals(False)
        self.set_model(current)
        self.web_bridge.modelsUpdated.emit(json.dumps(chat_models, ensure_ascii=False))
        self.web_bridge.connectionChanged.emit(self._connection_label)
        self.web_bridge.stateUpdated.emit(self.export_ui_state())

    def _ollama_failed(self, message: str) -> None:
        self._connection_label = "Ollama не подключена"
        self.chat_page.connection_label.setText("● Ollama не подключена")
        self.chat_page.add_message("system", message)
        self.web_bridge.connectionChanged.emit(self._connection_label)
        self.web_bridge.messageAdded.emit("system", message)

    def toggle_speech_output(self) -> None:
        self.speech_output_enabled = not self.speech_output_enabled
        self.db.set_setting("voice_output_enabled", "1" if self.speech_output_enabled else "0")
        if not self.speech_output_enabled:
            self.stop_speech()
        self.web_bridge.stateUpdated.emit(self.export_ui_state())
        label = "Озвучивание ответов включено" if self.speech_output_enabled else "Озвучивание ответов выключено"
        self.web_bridge.toastRequested.emit(label, "RHVoice SAPI5 · локально; Piper используется как резерв")

    def stop_speech(self) -> None:
        self.speech_output.stop()

    def _speak_answer(self, text: str) -> None:
        if not self.speech_output_enabled:
            return
        if self.speech_worker and self.speech_worker.isRunning():
            self.stop_speech()
            self.speech_worker.wait(1500)
            if self.speech_worker.isRunning():
                return
        self.speech_worker = SpeechOutputWorker(self.speech_output, text)
        self.speech_worker.failed.connect(self._speech_failed)
        self.speech_worker.finished.connect(self._speech_finished)
        self.web_bridge.speechPlaybackChanged.emit(True)
        self.speech_worker.start()

    def _speech_failed(self, message: str) -> None:
        self.web_bridge.toastRequested.emit("Не удалось озвучить ответ", message)

    def _speech_finished(self) -> None:
        self.speech_worker = None
        self.web_bridge.speechPlaybackChanged.emit(False)
        if self.voice_mode_active:
            self.voice_page.set_state("idle", "Ответ готов · можешь продолжить разговор")
            self.web_bridge.voiceStateChanged.emit("idle", "Ответ готов · можешь продолжить разговор")
            if self.voice_session_active:
                QTimer.singleShot(550, self._start_voice_listener)

    def send_message(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        if text.lower().startswith("/план ") or text.lower().startswith("/plan "):
            goal = text.split(" ", 1)[1].strip()
            if not goal:
                self.chat_page.add_message("system", "Укажи цель после команды /план.")
                self.web_bridge.messageAdded.emit("system", "Укажи цель после команды /план.")
                return
            if self.agent_plan_worker and self.agent_plan_worker.isRunning():
                self.web_bridge.toastRequested.emit("Планировщик занят", "Дождись завершения текущего планирования.")
                return
            if not self._acquire_chat_conversation_lock():
                return
            self.chat_page.add_message("user", text)
            self.web_bridge.messageAdded.emit("user", text)
            self.db.add_message(self.conversation_id, "user", text)
            self.db.title_conversation_from_first_message(self.conversation_id, text)
            self.refresh_conversation_list()
            self.web_bridge.busyChanged.emit(True)
            self.chat_page.send_button.setEnabled(False)
            self.agent_plan_worker = AgentPlanDraftWorker(self.agent_orchestrator, goal, self.model_name)
            self.agent_plan_worker.drafted.connect(self._agent_plan_drafted)
            self.agent_plan_worker.failed.connect(self._agent_plan_failed)
            self.agent_plan_worker.finished.connect(self._restore_send_button)
            self.agent_plan_worker.start()
            return
        if text.lower().startswith("/запустить ") or text.lower().startswith("/run "):
            task_id = text.split(" ", 1)[1].strip()
            if self.agent_execution_worker and self.agent_execution_worker.isRunning():
                self.web_bridge.toastRequested.emit("Олег уже выполняет план", "Дождись завершения текущего этапа.")
                return
            if not self._acquire_chat_conversation_lock():
                return
            self.chat_page.add_message("user", text)
            self.web_bridge.messageAdded.emit("user", text)
            self.db.add_message(self.conversation_id, "user", text)
            self.web_bridge.busyChanged.emit(True)
            self.chat_page.send_button.setEnabled(False)
            self.agent_execution_worker = AgentPlanExecutionWorker(self.agent_orchestrator, task_id)
            self.agent_execution_worker.completed.connect(self._agent_plan_execution_finished)
            self.agent_execution_worker.failed.connect(self._agent_plan_failed)
            self.agent_execution_worker.finished.connect(self._restore_send_button)
            self.agent_execution_worker.start()
            return
        if self.worker and self.worker.isRunning():
            notice = "Олег ещё формирует ответ. Дождись завершения текущего запроса."
            self.chat_page.add_message("system", notice)
            self.web_bridge.messageAdded.emit("system", notice)
            return
        if not self._acquire_chat_conversation_lock():
            return
        if self.speech_worker and self.speech_worker.isRunning():
            self.stop_speech()
        self.chat_page.add_message("user", text)
        self.web_bridge.messageAdded.emit("user", text)
        self.db.add_message(self.conversation_id, "user", text)
        self.db.title_conversation_from_first_message(self.conversation_id, text)
        self.refresh_conversation_list()
        self.web_bridge.busyChanged.emit(True)
        if self.voice_mode_active:
            self.voice_page.set_state("thinking", "Олег анализирует запрос и подготавливает ответ")
            self.web_bridge.voiceStateChanged.emit("thinking", "Олег анализирует запрос и подготавливает ответ")
        self.bus.publish(AppEvent("user.message_received", "chat", {"text": text}))

        saved_memory = self.memory_manager.try_save_explicit(text)
        if saved_memory:
            self.bus.publish(AppEvent(
                "memory.created", "memory_manager",
                {"memory_id": saved_memory["id"], "category": saved_memory["category"]},
            ))
            answer = (
                f"Сохранил в долговременную память: «{saved_memory['content']}».\n"
                "Эту запись можно посмотреть и удалить в разделе «Память»."
            )
            self.chat_page.add_message("assistant", answer)
            self.web_bridge.messageAdded.emit("assistant", answer)
            self.db.add_message(self.conversation_id, "assistant", answer)
            self._speak_answer(answer)
            self.memory_page.refresh()
            self.activity_page.refresh()
            self.web_bridge.busyChanged.emit(False)
            self.web_bridge.stateUpdated.emit(self.export_ui_state())
            if self.voice_mode_active and not self.speech_output_enabled:
                self.voice_page.set_state("idle", "Информация сохранена · можешь продолжить разговор")
                self.web_bridge.voiceStateChanged.emit("idle", "Информация сохранена · можешь продолжить разговор")
                if self.voice_session_active:
                    QTimer.singleShot(550, self._start_voice_listener)
            elif self.voice_mode_active and self.speech_output_enabled:
                self.voice_page.set_state("speaking", "Олег озвучивает ответ")
                self.web_bridge.voiceStateChanged.emit("speaking", "Олег озвучивает ответ")
            self._release_chat_conversation_lock()
            return

        history = self.db.get_messages(self.conversation_id, limit=8)
        system_prompt = self.agent_runtime.build_system_prompt(text)
        messages = [{"role": "system", "content": system_prompt}] + history
        self.chat_page.send_button.setEnabled(False)
        self.worker = OllamaWorker(
            "agent", self.model_name, messages, self.agent_runtime,
            conversation_id=self.conversation_id,
            coordination_services=self.core_coordination,
        )
        self.worker.progress.connect(self._agent_progress)
        self.worker.finished_text.connect(self._chat_finished)
        self.worker.failed.connect(self._chat_failed)
        self.worker.finished.connect(self._restore_send_button)
        self.worker.start()

    def set_voice_model(self, model_name: str) -> None:
        if model_name in {"gigaam", "whisper-small"}:
            self.voice_model_name = model_name
            self.db.set_setting("voice_stt_model", model_name)
            labels = {
                "gigaam": "GigaAM v4 · основная / Whisper Small · резерв",
                "whisper-small": "Whisper Small · выбран вручную",
            }
            self.voice_page.status_label.setText(labels[model_name])
            self.web_bridge.stateUpdated.emit(self.export_ui_state())

    def _confirm_voice_model_downloads(self) -> bool:
        if self._voice_model_download_consent:
            return True
        answer = QMessageBox.question(
            self,
            "Загрузка моделей распознавания",
            "Для первого голосового ввода Олег может загрузить модели GigaAM v4 "
            "и Whisper Small, если их ещё нет на компьютере. Загрузка требует "
            "интернета и может занять время. После загрузки распознавание "
            "выполняется локально. Разрешить загрузку моделей в этом сеансе?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.voice_page.status_label.setText(
                "Загрузка моделей не разрешена. Голосовой ввод не запущен."
            )
            return False
        self._voice_model_download_consent = True
        return True

    def toggle_voice_recording(self) -> None:
        if self.voice_worker and self.voice_worker.isRunning():
            message = "Дождись завершения текущей голосовой операции."
            self.voice_page.status_label.setText(message)
            self.web_bridge.toastRequested.emit("Голосовой ввод занят", message)
            return
        if self.worker and self.worker.isRunning():
            message = "Сначала дождись ответа Олега."
            self.voice_page.status_label.setText(message)
            self.web_bridge.toastRequested.emit("Олег занят", message)
            return

        if not self.microphone_recorder.is_recording:
            if not self._confirm_voice_model_downloads():
                return
            try:
                self.microphone_recorder.start()
            except VoiceError as exc:
                self.voice_page.set_state("error", str(exc))
                self.chat_page.add_message("system", str(exc))
                self.web_bridge.messageAdded.emit("system", str(exc))
                self.web_bridge.voiceStateChanged.emit("error", str(exc))
                return
            self.voice_page.set_audio_level(0.0)
            self.voice_page.record_button.setText("■  Завершить запись")
            status = "Идёт запись · облако реагирует на громкость речи"
            self.voice_page.set_state("listening", status)
            self.web_bridge.voiceStateChanged.emit("listening", status)
            return

        try:
            audio_path = self.microphone_recorder.stop()
        except VoiceError as exc:
            self.voice_page.record_button.setText("🎙  Начать говорить")
            self.voice_page.set_state("error", str(exc))
            self.chat_page.add_message("system", str(exc))
            self.web_bridge.messageAdded.emit("system", str(exc))
            self.web_bridge.voiceStateChanged.emit("error", str(exc))
            return
        self.voice_page.set_audio_level(0.0)
        self.web_bridge.audioLevelChanged.emit(0.0)
        self.voice_page.record_button.setEnabled(False)
        self.voice_page.record_button.setText("Распознаю…")
        selected_label = (
            "GigaAM v4 · CPU INT8; при ошибке — Whisper Small"
            if self.voice_model_name == "gigaam"
            else "Whisper Small · CPU INT8"
        )
        status = f"Распознаю речь · {selected_label}…"
        self.voice_page.set_state("thinking", status)
        self.web_bridge.voiceStateChanged.emit("thinking", status)
        self._start_voice_worker("transcribe", str(audio_path), self.voice_model_name)

    def _start_voice_listener(self) -> None:
        if not self.voice_session_active or not self.voice_mode_active:
            return
        if self.microphone_recorder.is_recording:
            return
        if self.voice_worker and self.voice_worker.isRunning():
            return
        if self.worker and self.worker.isRunning():
            return
        self.toggle_voice_recording()

    def _poll_voice_vad(self) -> None:
        if not self.voice_session_active or not self.voice_mode_active:
            return
        if self.microphone_recorder.should_auto_stop_after_silence(silence_seconds=1.25):
            self.toggle_voice_recording()

    def _start_voice_worker(self, action: str, payload: str, model_name: str = "gigaam") -> None:
        if self.voice_worker and self.voice_worker.isRunning():
            self.voice_page.status_label.setText("Предыдущая голосовая операция ещё выполняется.")
            return
        self.voice_worker = VoiceWorker(self.voice_service, action, payload, model_name)
        self.voice_worker.text_ready.connect(self._voice_text_ready)
        self.voice_worker.completed.connect(self._voice_operation_completed)
        self.voice_worker.failed.connect(self._voice_operation_failed)
        self.voice_worker.finished.connect(self._voice_worker_finished)
        self.voice_worker.start()

    def _voice_text_ready(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            message = "Речь не распознана. Попробуй говорить немного громче или повторить фразу."
            self.voice_page.set_state("idle", message)
            self.web_bridge.voiceStateChanged.emit("idle", message)
            if self.voice_session_active and self.voice_mode_active:
                QTimer.singleShot(700, self._start_voice_listener)
            return
        if self.finance_voice_entry:
            from app.core.finance_voice import parse_finance_voice
            self.finance_voice_entry = False
            draft = parse_finance_voice(text)
            if draft is None:
                self.web_bridge.toastRequested.emit(
                    "Could not parse transaction",
                    "Say the transaction type, amount and category. Example: Spent 850 rubles on groceries today. Nothing was saved.",
                )
                self.close_voice_mode()
                self.web_bridge.pageChanged.emit("finance")
                return
            import json
            self.close_voice_mode()
            self.web_bridge.pageChanged.emit("finance")
            self.web_bridge.financeDraftChanged.emit(json.dumps({
                "kind": draft.kind, "amount": str(draft.amount),
                "category": draft.category, "description": draft.description,
                "occurred_at": draft.occurred_at,
            }, ensure_ascii=False))
            self.web_bridge.toastRequested.emit(
                "Finance draft is ready",
                "Review the recognized fields and press Add transaction to save.",
            )
            return
        details = self.voice_service.stt.last_info
        backend = details.get("backend", "Распознавание завершено")
        fallback_note = " · сработал резерв Whisper" if details.get("fallback_used") else ""
        if self.voice_mode_active:
            self.voice_page.set_transcript(text)
            self.web_bridge.voiceTranscriptChanged.emit(text)
            normalized = " ".join(text.lower().replace("ё", "е").split()).strip(".!?, ")
            stop_phrases = {
                "олег заверши голосовой режим", "заверши голосовой режим",
                "олег закончи разговор", "закончи разговор", "останови голосовой режим",
                "олег останови голосовой режим", "выход из голосового режима",
            }
            if normalized in stop_phrases:
                self.web_bridge.messageAdded.emit("system", "Голосовой режим завершён по команде.")
                self.close_voice_mode()
                return
            status = f"Речь распознана · {backend}{fallback_note} · отправляю запрос Олегу"
            self.voice_page.set_state("thinking", status)
            self.web_bridge.voiceStateChanged.emit("thinking", status)
            self.send_message(text)
        else:
            self.chat_page.set_input_text(text)
            self.web_bridge.draftTextChanged.emit(text)
            self.voice_page.status_label.setText(
                f"Речь распознана · {backend}{fallback_note} · проверь текст и нажми «Отправить»"
            )

    def _voice_operation_completed(self, message: str) -> None:
        if "Речь распознана" in message and not self.voice_mode_active:
            self.voice_page.status_label.setText(message)

    def _voice_operation_failed(self, message: str) -> None:
        self.voice_page.set_state("error", message)
        self.web_bridge.voiceStateChanged.emit("error", message)
        self.chat_page.add_message("system", message)
        self.web_bridge.messageAdded.emit("system", message)
        if self.voice_session_active and self.voice_mode_active:
            QTimer.singleShot(1200, self._start_voice_listener)

    def _voice_worker_finished(self) -> None:
        self.voice_page.record_button.setEnabled(True)
        if not self.microphone_recorder.is_recording:
            self.voice_page.record_button.setText("🎙  Начать говорить")
        self.voice_worker = None

    def _agent_plan_drafted(self, raw: str) -> None:
        try:
            draft = json.loads(raw)
            if not draft.get("executable"):
                answer = "Не удалось составить исполнимый план. " + str(draft.get("goal", ""))
            else:
                task_id = self.agent_orchestrator.create_plan(
                    draft.get("title", "План Олега"), draft.get("goal", ""), draft.get("steps", [])
                )
                lines = [f"План подготовлен: {draft.get('title', 'План Олега')}",
                         f"Цель: {draft.get('goal', '')}", "", "Этапы:"]
                for index, step in enumerate(draft.get("steps", []), 1):
                    lines.append(f"{index}. {step.get('label') or step.get('tool')} ({step.get('tool')})")
                lines += ["", "План сохранён. Он пока НЕ выполнялся.",
                          f"ID плана: {task_id}",
                          f"Для запуска отправь: /запустить {task_id}"]
                answer = "\n".join(lines)
                self.web_bridge.stateUpdated.emit(self.export_ui_state())
        except Exception as exc:
            answer = f"Не удалось сохранить план: {exc}"
        self.chat_page.add_message("assistant", answer)
        self.web_bridge.messageAdded.emit("assistant", answer)
        self.db.add_message(self.conversation_id, "assistant", answer)
        self.web_bridge.busyChanged.emit(False)

    def _agent_plan_execution_finished(self, raw: str) -> None:
        try:
            result = json.loads(raw)
            status = result.get("status", "unknown")
            if status == "completed":
                answer = f"План выполнен. Завершено этапов: {result.get('completed_steps', 0)}."
            elif status == "waiting_approval":
                answer = f"Выполнение остановлено: требуется подтверждение действия. {result.get('message', '')}"
            elif status == "paused":
                answer = "План приостановлен. Его можно продолжить повторной командой /запустить с тем же ID."
            else:
                answer = f"Статус выполнения: {status}. {result.get('error', '')}"
        except Exception as exc:
            answer = f"Не удалось прочитать результат выполнения: {exc}"
        self.chat_page.add_message("assistant", answer)
        self.web_bridge.messageAdded.emit("assistant", answer)
        self.db.add_message(self.conversation_id, "assistant", answer)
        self.web_bridge.stateUpdated.emit(self.export_ui_state())
        self.web_bridge.busyChanged.emit(False)

    def _agent_plan_failed(self, message: str) -> None:
        answer = f"Ошибка Agent Core: {message}"
        self.chat_page.add_message("system", answer)
        self.web_bridge.messageAdded.emit("system", answer)
        self.web_bridge.busyChanged.emit(False)

    def _agent_progress(self, message: str) -> None:
        self.chat_page.add_message("system", message)
        self.web_bridge.messageAdded.emit("system", message)

    def _chat_finished(self, text: str) -> None:
        answer = text or "Модель вернула пустой ответ. Проверь выбранную модель в Ollama."
        self.chat_page.add_message("assistant", answer)
        self.web_bridge.messageAdded.emit("assistant", answer)
        self.db.add_message(self.conversation_id, "assistant", answer)
        self.web_bridge.busyChanged.emit(False)
        self.web_bridge.stateUpdated.emit(self.export_ui_state())
        self.refresh_conversation_list()
        self.bus.publish(AppEvent("assistant.response_completed", "ollama", {"characters": len(answer)}))
        if self.speech_output_enabled:
            self._speak_answer(answer)
            if self.voice_mode_active:
                self.voice_page.set_state("speaking", "Олег озвучивает ответ")
                self.web_bridge.voiceStateChanged.emit("speaking", "Олег озвучивает ответ")
        elif self.voice_mode_active:
            self.voice_page.set_state("idle", "Ответ показан текстом · можешь продолжить разговор")
            self.web_bridge.voiceStateChanged.emit("idle", "Ответ показан текстом · можешь продолжить разговор")
            if self.voice_session_active:
                QTimer.singleShot(550, self._start_voice_listener)

    def _chat_failed(self, message: str) -> None:
        self.chat_page.add_message("system", message)
        self.web_bridge.messageAdded.emit("system", message)
        self.web_bridge.busyChanged.emit(False)
        if self.voice_mode_active:
            self.voice_page.set_state("error", message)
            self.web_bridge.voiceStateChanged.emit("error", message)
            if self.voice_session_active:
                QTimer.singleShot(1200, self._start_voice_listener)
        self.bus.publish(AppEvent("assistant.response_failed", "ollama", {"error": message}, "high"))

    def _acquire_chat_conversation_lock(self) -> bool:
        if self._active_chat_lock is not None:
            return False
        lock = self.db.conversation_lock(self.conversation_id)
        if not lock.acquire(blocking=False):
            self.web_bridge.toastRequested.emit(
                "Диалог занят", "В этом диалоге уже обрабатывается запрос с другого устройства."
            )
            return False
        self._active_chat_lock = lock
        return True

    def _release_chat_conversation_lock(self) -> None:
        lock = self._active_chat_lock
        self._active_chat_lock = None
        if lock is not None:
            lock.release()

    def _restore_send_button(self) -> None:
        self._release_chat_conversation_lock()
        self.chat_page.send_button.setEnabled(True)
        self.chat_page.send_button.setIcon(icon("send", "#191919", 19))
        self.web_bridge.busyChanged.emit(False)


    def start_mobile_gateway(self) -> str:
        """Start the opt-in LAN gateway and return short-lived manual pairing details."""
        if self.mobile_gateway and getattr(self.mobile_gateway, "_server_thread", None):
            thread = self.mobile_gateway._server_thread
            if thread and thread.is_alive():
                certificate_path = self.mobile_gateway_certificate_path
                payload = self.mobile_gateway.pairing_payload(
                    self.mobile_gateway_pairing_info["base_url"], certificate_path,
                )
                payload["lan_addresses"] = self.mobile_gateway_pairing_info["lan_addresses"]
                payload["port"] = "8765"
                payload["security_note"] = self.mobile_gateway_pairing_info["security_note"]
                self.mobile_gateway_pairing_info = payload
                return json.dumps(payload, ensure_ascii=False)
        addresses = MobileGateway.detect_lan_addresses()
        if not addresses:
            raise MobileGatewayError(
                "Не удалось определить LAN-адрес. Подключи ПК к локальной сети и повтори запуск."
            )
        gateway = self.mobile_gateway or MobileGateway(self.db, self.agent_runtime, self.model_name)
        gateway.model_name = self.model_name
        certificate_path, private_key_path = gateway.generate_tls_identity(get_data_dir(), addresses)
        gateway.start_server(addresses[0], 8765, certificate_path, private_key_path)
        payload = gateway.pairing_payload(f"https://{addresses[0]}:8765", certificate_path)
        payload["lan_addresses"] = ", ".join(addresses)
        payload["port"] = "8765"
        payload["security_note"] = (
            "Только доверенная локальная сеть. Не публикуй порт в интернете. "
            "Разреши входящее подключение в Windows Firewall только для частной сети, если потребуется."
        )
        self.mobile_gateway = gateway
        self.mobile_gateway_certificate_path = certificate_path
        self.mobile_gateway_pairing_info = payload
        self.statusBar().showMessage("Мобильный шлюз запущен · TLS · сопряжение по одноразовому коду", 10000)
        return json.dumps(payload, ensure_ascii=False)


    def list_mobile_devices(self) -> str:
        devices = self.mobile_gateway.list_devices() if self.mobile_gateway else []
        return json.dumps({"devices": devices}, ensure_ascii=False, default=str)

    def revoke_mobile_device(self, device_id: str) -> str:
        if not self.mobile_gateway:
            return json.dumps({"revoked": False, "error": "Мобильный шлюз не инициализирован."}, ensure_ascii=False)
        revoked = self.mobile_gateway.revoke_device(device_id)
        self.statusBar().showMessage(
            "Доступ мобильного устройства отозван" if revoked else "Устройство уже отключено или не найдено",
            5000,
        )
        return json.dumps({"revoked": revoked}, ensure_ascii=False)

    def stop_mobile_gateway(self) -> None:
        if self.mobile_gateway:
            self.mobile_gateway.stop_server()
        self.mobile_gateway_pairing_info = {}
        self.statusBar().showMessage("Мобильный шлюз остановлен", 5000)

    def export_ui_state(self) -> str:
        graph_state = self.knowledge_graph.snapshot()
        extension_state = self.tool_registry.skill_registry.list_extensions()
        state = {
            "knowledge_nodes": graph_state["knowledge_nodes"],
            "knowledge_edges": graph_state["knowledge_edges"],
            "knowledge_suggestions": graph_state["knowledge_suggestions"],
            "knowledge_conflicts": self.knowledge_core.list_fact_conflicts() if self.knowledge_core is not None else [],
            "conversation_id": self.conversation_id,
            "conversations": self.db.list_conversations(100),
            "messages": self.db.get_messages(self.conversation_id, limit=100),
            "agent_tasks": self._agent_task_ui_rows(),
            "finance_transactions": self.db.list_finance_transactions(limit=1000),
            "finance_summary": self.db.get_finance_summary(),
            "reminders": self.db.list_tasks(),
            "notes": self.db.list_notes(),
            "memories": self.db.list_memories(),
            "events": self.db.list_events(100),
            "security": self.db.list_security_audit(100),
            "pending_approvals": self.security_manager.list_pending_approvals(),
            "unresolved_tool_executions": self.tool_registry.list_unresolved_tool_executions(100),
            "model": self.model_name,
            "models": self._model_list,
            "voice_model": self.voice_model_name,
            "connection": self._connection_label,
            "dependency_report": self.dependency_report,
            "setup_status": self.setup_status,
            "page": self.current_page_name,
            "voice_output_enabled": self.speech_output_enabled,
            "custom_tools": self._get_catalog("custom_tools"),
            "custom_extensions": self._get_catalog("custom_extensions"),
            "extensions": extension_state["extensions"],
            "extension_discovery_errors": extension_state["discovery_errors"],
            "available_plugin_tools": [
                item["function"]["name"] for item in self.tool_registry.definitions()
                if item["function"]["name"] not in {"list_skills", "set_skill_enabled"}
                and item["function"]["name"] not in self.agent_orchestrator.PLAN_MANAGEMENT_TOOLS
                and self.tool_registry.skill_registry.skill_for_tool(item["function"]["name"]) is None
            ],
        }
        return json.dumps(state, ensure_ascii=False, default=str)

    def _refresh_dispatcher_ui_if_active(self) -> None:
        if self.current_page_name == "tasks":
            self.web_bridge.stateUpdated.emit(self.export_ui_state())

    def _agent_task_ui_rows(self) -> list[dict]:
        rows = []
        for task in self.db.list_agent_tasks():
            row = dict(task)
            try:
                plan = self.agent_orchestrator.inspect_plan(task["id"])
            except (ValueError, KeyError, TypeError):
                plan = None
            payload = self.db.get_agent_task_payload(task["id"])
            continuous_session = payload.get("continuous_session_v1")
            if isinstance(continuous_session, dict):
                row["is_continuous_session"] = True
                row["continuous_state"] = continuous_session.get("state", "queued")
                row["continuous_pause_phase"] = continuous_session.get("pause_phase")
                row["continuous_completed_packages"] = len(continuous_session.get("completed_plans", []))
                row["continuous_blocked_packages"] = len(continuous_session.get("blocked_plans", []))
                row["continuous_active_plan_id"] = continuous_session.get("active_plan_id")
                row["continuous_last_error"] = continuous_session.get("last_error")
            else:
                row["is_continuous_session"] = False
                row["continuous_state"] = ""
                row["continuous_pause_phase"] = None
                row["continuous_completed_packages"] = 0
                row["continuous_blocked_packages"] = 0
                row["continuous_active_plan_id"] = None
                row["continuous_last_error"] = None
            if plan:
                steps = plan.get("steps", [])
                row["is_agent_plan"] = True
                row["dispatcher_state"] = payload.get("dispatcher_state", "not_queued")
                row["step_count"] = len(steps)
                row["completed_steps"] = sum(1 for step in steps if step.get("status") == "completed")
                row["current_step"] = next((step.get("label") or step.get("tool") for step in steps if step.get("status") in {"running", "interrupted"}), "")
            else:
                row.update({"is_agent_plan": False, "dispatcher_state": "", "step_count": 0, "completed_steps": 0, "current_step": ""})
            rows.append(row)
        return rows

    def queue_agent_plan_from_ui(self, task_id: str) -> None:
        try:
            result = self.agent_orchestrator.dispatcher.enqueue(task_id)
            self.web_bridge.toastRequested.emit("План добавлен в очередь", str(result.get("status", "queued")))
        except Exception as exc:
            self.web_bridge.toastRequested.emit("Не удалось поставить план в очередь", str(exc))
        self._refresh_workspace_data()

    def cancel_agent_plan_from_ui(self, task_id: str) -> None:
        try:
            result = self.agent_orchestrator.dispatcher.cancel(task_id)
            self.web_bridge.toastRequested.emit("Отмена плана", str(result.get("status", "unknown")))
        except Exception as exc:
            self.web_bridge.toastRequested.emit("Не удалось отменить план", str(exc))
        self._refresh_workspace_data()

    def start_continuous_session_from_ui(self, title: str, goal: str, priority: str) -> None:
        engine = getattr(self.runtime_services, "continuous_execution_engine", None)
        if engine is None:
            self.web_bridge.toastRequested.emit("Автономный режим недоступен", "Движок автономного исполнения не подключён.")
            return
        try:
            session_id = engine.start_session(
                str(goal or "").strip(),
                title=(str(title or "").strip() or "Автономная сессия"),
                priority=priority if priority in {"low", "normal", "high"} else "normal",
            )
            self.web_bridge.toastRequested.emit("Автономная сессия запущена", f"ID: {session_id}")
        except Exception as exc:
            self.web_bridge.toastRequested.emit("Не удалось запустить автономную сессию", str(exc))
        self._refresh_workspace_data()

    def pause_continuous_session_from_ui(self, session_id: str) -> None:
        try:
            result = self.runtime_services.continuous_execution_engine.pause_session(session_id)
            self.web_bridge.toastRequested.emit(
                "Пауза автономной сессии",
                "Текущая операция завершится на безопасной границе." if result.get("state") == "pause_requested" else "Сессия приостановлена.",
            )
        except Exception as exc:
            self.web_bridge.toastRequested.emit("Не удалось приостановить сессию", str(exc))
        self._refresh_workspace_data()

    def resume_continuous_session_from_ui(self, session_id: str) -> None:
        try:
            result = self.runtime_services.continuous_execution_engine.resume_session(session_id)
            self.web_bridge.toastRequested.emit("Автономная сессия продолжена", str(result.get("state", "queued")))
        except Exception as exc:
            self.web_bridge.toastRequested.emit("Не удалось продолжить сессию", str(exc))
        self._refresh_workspace_data()

    def cancel_continuous_session_from_ui(self, session_id: str) -> None:
        try:
            result = self.runtime_services.continuous_execution_engine.cancel_session(session_id)
            self.web_bridge.toastRequested.emit("Отмена автономной сессии", str(result.get("state", "cancel_requested")))
        except Exception as exc:
            self.web_bridge.toastRequested.emit("Не удалось отменить сессию", str(exc))
        self._refresh_workspace_data()

    def _on_agent_task_recovered(self, event) -> None:
        """Surface durable crash recovery notices and refresh the review/acknowledgement UI."""
        task_id = str(event.payload.get("task_id") or "")
        task = self.db.get_agent_task(task_id) if task_id else None
        title = task["title"] if task else "Задача"
        self.web_bridge.toastRequested.emit(
            "Требуется проверка восстановления",
            f"«{title}» была прервана при закрытии Олега. Проверь контрольную точку и возможные внешние действия, затем подтверди безопасное возобновление.",
        )
        self.agent_tasks_page.refresh()
        self.web_bridge.stateUpdated.emit(self.export_ui_state())

    def _agent_tasks_changed(self) -> None:
        self.agent_tasks_page.refresh()
        self.web_bridge.stateUpdated.emit(self.export_ui_state())

    def complete_agent_task_from_ui(self, task_id: str) -> None:
        try:
            task = self.db.get_agent_task(task_id)
            if not task:
                raise ValueError("Задача не найдена.")
            if task["status"] in {"created", "scheduled", "failed"}:
                self.task_engine.start_agent_task(task_id)
            self.task_engine.complete_agent_task(task_id)
            self.web_bridge.toastRequested.emit("Задача завершена", task["title"])
            self.web_bridge.stateUpdated.emit(self.export_ui_state())
        except Exception as exc:
            self.web_bridge.toastRequested.emit("Не удалось завершить задачу", str(exc))

    def _get_catalog(self, key: str) -> list[dict]:
        try:
            value = json.loads(self.db.get_setting(key, "[]") or "[]")
            return value if isinstance(value, list) else []
        except (TypeError, ValueError):
            return []

    def save_catalog_item(self, catalog: str, item_id: str, title: str, description: str) -> None:
        key = "custom_tools" if catalog == "tools" else "custom_extensions" if catalog == "extensions" else ""
        if not key or not title.strip():
            return
        from uuid import uuid4
        entries = self._get_catalog(key)
        entry = {"id": item_id or str(uuid4()), "title": title.strip(), "description": description.strip()}
        found = False
        for index, current in enumerate(entries):
            if current.get("id") == item_id and item_id:
                entries[index] = entry; found = True; break
        if not found:
            entries.append(entry)
        self.db.set_setting(key, json.dumps(entries, ensure_ascii=False))
        self._refresh_workspace_data()

    def delete_catalog_item(self, catalog: str, item_id: str) -> None:
        key = "custom_tools" if catalog == "tools" else "custom_extensions" if catalog == "extensions" else ""
        if not key:
            return
        entries = [item for item in self._get_catalog(key) if item.get("id") != item_id]
        self.db.set_setting(key, json.dumps(entries, ensure_ascii=False))
        self._refresh_workspace_data()

    def install_skill_from_ui(self, manifest_json: str) -> None:
        try:
            if len(manifest_json.encode("utf-8")) > 32_000:
                raise ValueError("Manifest skill превышает 32 КБ.")
            manifest = self.tool_registry.skill_registry.parse_manifest_json(manifest_json)
            result = self.tool_registry.skill_registry.install_skill(manifest)
            self.web_bridge.toastRequested.emit(
                "Skill установлен",
                f"{result['name']} добавлен и отключён до проверки разрешений.",
            )
        except Exception as exc:
            self.web_bridge.toastRequested.emit("Не удалось установить skill", str(exc))
        self._refresh_workspace_data()

    def update_skill_from_ui(self, name: str, manifest_json: str) -> None:
        try:
            if len(manifest_json.encode("utf-8")) > 32_000:
                raise ValueError("Manifest skill превышает 32 КБ.")
            manifest = self.tool_registry.skill_registry.parse_manifest_json(manifest_json)
            if not isinstance(manifest, dict):
                raise ValueError("Manifest skill должен быть JSON-объектом.")
            self._cancel_extension_plans(name)
            result = self.tool_registry.skill_registry.update_skill(name, manifest)
            self.web_bridge.toastRequested.emit(
                "Skill обновлён",
                f"{result['name']} · v{result['version']}. Отключён до повторного включения.",
            )
        except Exception as exc:
            self.web_bridge.toastRequested.emit("Не удалось обновить skill", str(exc))
        self._refresh_workspace_data()

    def uninstall_skill_from_ui(self, name: str) -> None:
        try:
            self._cancel_extension_plans(name)
            result = self.tool_registry.skill_registry.uninstall_skill(name)
            if not result.get("removed"):
                raise ValueError("Skill остался в каталоге после удаления.")
            self.web_bridge.toastRequested.emit("Skill удалён", name)
        except Exception as exc:
            self.web_bridge.toastRequested.emit("Не удалось удалить skill", str(exc))
        self._refresh_workspace_data()

    def install_plugin_from_ui(self, manifest_json: str) -> None:
        try:
            if len(manifest_json.encode("utf-8")) > 32_000:
                raise ValueError("Manifest plugin превышает 32 КБ.")
            manifest = self.tool_registry.skill_registry.parse_manifest_json(manifest_json)
            result = self.tool_registry.skill_registry.install_plugin(manifest)
            self.web_bridge.toastRequested.emit(
                "Plugin установлен",
                f"{result['name']} добавлен и отключён до проверки разрешений.",
            )
        except Exception as exc:
            self.web_bridge.toastRequested.emit("Не удалось установить plugin", str(exc))
        self._refresh_workspace_data()

    def update_plugin_from_ui(self, name: str, manifest_json: str) -> None:
        try:
            if len(manifest_json.encode("utf-8")) > 32_000:
                raise ValueError("Manifest plugin превышает 32 КБ.")
            manifest = self.tool_registry.skill_registry.parse_manifest_json(manifest_json)
            if not isinstance(manifest, dict):
                raise ValueError("Manifest plugin должен быть JSON-объектом.")
            self._cancel_extension_plans(name)
            result = self.tool_registry.skill_registry.update_plugin(name, manifest)
            self.web_bridge.toastRequested.emit(
                "Plugin обновлён",
                f"{result['name']} · v{result['version']}. Отключён до повторного включения.",
            )
        except Exception as exc:
            self.web_bridge.toastRequested.emit("Не удалось обновить plugin", str(exc))
        self._refresh_workspace_data()

    def run_skill_from_ui(self, name: str) -> None:
        try:
            extension = next(
                (item for item in self.tool_registry.skill_registry.list_extensions()["extensions"]
                 if item["name"] == name and item["kind"] == "skill"),
                None,
            )
            if extension is None:
                raise ValueError("Skill не найден.")
            if not self.tool_registry.skill_registry.is_enabled(name):
                raise ValueError("Сначала включи skill и проверь его capabilities.")
            steps = extension.get("steps") or []
            if not steps:
                raise ValueError("У этого skill пока нет настроенной цепочки шагов.")
            task_id = self.agent_orchestrator.create_plan(
                title=f"Skill {name} · v{extension['version']}",
                goal=f"Выполнить декларативную цепочку skill «{name}»: {extension['description']}",
                steps=steps,
                priority="normal",
            )
            self.db.merge_agent_task_payload(task_id, {
                "skill_extension": name, "skill_version": extension["version"],
            })
            queued = self.agent_orchestrator.dispatcher.enqueue(task_id)
            self.web_bridge.toastRequested.emit(
                "Цепочка skill добавлена в очередь",
                f"{name} · задача {task_id} · {queued.get('status', 'queued')}",
            )
        except Exception as exc:
            self.web_bridge.toastRequested.emit("Не удалось запустить skill", str(exc))
        self._refresh_workspace_data()

    def _cancel_extension_plans(self, name: str) -> None:
        active_states = {"created", "scheduled", "running", "waiting_resource", "waiting_approval"}
        for task in self.db.list_agent_tasks():
            if task.get("status") not in active_states:
                continue
            payload = self.db.get_agent_task_payload(task["id"])
            if payload.get("skill_extension") != name:
                continue
            result = self.agent_orchestrator.dispatcher.cancel(task["id"])
            if result.get("status") not in {"cancelled", "cancellation_requested"}:
                # The plan may finish between the task snapshot and cancel().
                # Re-read its durable state before treating this as a real failure.
                latest = self.db.get_agent_task(task["id"])
                if latest is None or latest.get("status") in {"completed", "cancelled", "failed"}:
                    continue
                raise RuntimeError(
                    f"Не удалось безопасно остановить цепочку {name}: {result.get('status', 'unknown')}"
                )

    def set_extension_enabled_from_ui(self, name: str, enabled: bool) -> None:
        try:
            if not enabled:
                self._cancel_extension_plans(name)
            result = self.tool_registry.skill_registry.set_enabled(name, enabled)
            self.web_bridge.toastRequested.emit(
                "Расширение включено" if enabled else "Расширение отключено",
                result["name"],
            )
        except Exception as exc:
            self.web_bridge.toastRequested.emit("Не удалось изменить состояние", str(exc))
        self._refresh_workspace_data()

    def uninstall_plugin_from_ui(self, name: str) -> None:
        try:
            self._cancel_extension_plans(name)
            result = self.tool_registry.skill_registry.uninstall_plugin(name)
            if not result.get("removed"):
                raise ValueError("Plugin остался в каталоге после удаления.")
            self.web_bridge.toastRequested.emit("Plugin удалён", name)
        except Exception as exc:
            self.web_bridge.toastRequested.emit("Не удалось удалить plugin", str(exc))
        self._refresh_workspace_data()

    def refresh_extensions_from_ui(self) -> None:
        self.tool_registry.skill_registry.refresh()
        self._refresh_workspace_data()


    def get_backup_state_from_ui(self) -> str:
        state = {
            "schedule": self.knowledge_backup_scheduler.status(),
            "backups": self.knowledge_backup_manager.list_backups(verify=False),
        }
        return json.dumps(state, ensure_ascii=False, default=str)

    def _start_backup_worker(self, operation: str, backup_path: str = "") -> None:
        if self.knowledge_backup_worker is not None and self.knowledge_backup_worker.isRunning():
            self.web_bridge.toastRequested.emit("Резервная операция уже выполняется", "Дождись завершения текущей операции.")
            return
        worker = KnowledgeBackupWorker(self.knowledge_backup_manager, operation, backup_path)
        self.knowledge_backup_worker = worker
        worker.completed.connect(self._backup_worker_completed)
        worker.failed.connect(self._backup_worker_failed)
        worker.start()

    def create_backup_from_ui(self) -> None:
        self._start_backup_worker("create")

    def verify_backup_from_ui(self, backup_path: str) -> None:
        if backup_path:
            self._start_backup_worker("verify", backup_path)

    def restore_backup_from_ui(self, backup_path: str) -> None:
        if not backup_path:
            return
        answer = QMessageBox.question(
            self, "Восстановление базы Олега",
            "Текущая база данных будет заменена выбранной резервной копией.\n"
            "Перед заменой Олег создаст контрольную копию текущей базы. Продолжить?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._start_backup_worker("restore", backup_path)

    def set_backup_schedule_from_ui(self, enabled: bool, interval_hours: int, retention_count: int) -> None:
        try:
            self.knowledge_backup_scheduler.configure(
                enabled=enabled, interval_hours=interval_hours, retention_count=retention_count
            )
            self.web_bridge.toastRequested.emit("Настройки резервирования сохранены", "Параметры действуют локально.")
            self.web_bridge.stateUpdated.emit(self.export_ui_state())
        except (TypeError, ValueError) as exc:
            self.web_bridge.toastRequested.emit("Не удалось сохранить расписание", str(exc))

    def _backup_worker_completed(self, operation: str, result_json: str) -> None:
        labels = {"create": "Резервная копия создана", "verify": "Резервная копия проверена", "restore": "База Олега восстановлена"}
        self.web_bridge.toastRequested.emit(labels.get(operation, "Операция завершена"), "Операция завершена.")
        self.web_bridge.stateUpdated.emit(self.export_ui_state())

    def _backup_worker_failed(self, operation: str, message: str) -> None:
        self.web_bridge.toastRequested.emit("Ошибка резервной операции", message[:500])
        self.web_bridge.stateUpdated.emit(self.export_ui_state())

    def _refresh_workspace_data(self) -> None:
        self.web_bridge.stateUpdated.emit(self.export_ui_state())

    def create_agent_task_from_ui(self, title: str, description: str, priority: str) -> None:
        try:
            self.task_engine.create_agent_task(title.strip(), description.strip(), priority if priority in {"low", "normal", "high"} else "normal")
            self._refresh_workspace_data()
        except Exception as exc:
            self.web_bridge.toastRequested.emit("Не удалось создать задачу", str(exc))

    def edit_agent_task_from_ui(self, task_id: str, title: str, description: str, priority: str) -> None:
        task = self.db.get_agent_task(task_id)
        if not task or task["status"] in {"running", "completed"}:
            self.web_bridge.toastRequested.emit("Редактирование недоступно", "Выполняемую или завершённую задачу нельзя изменить.")
            return
        self.db.edit_agent_task(task_id, title.strip(), description.strip(), priority)
        self._refresh_workspace_data()

    def delete_agent_task_from_ui(self, task_id: str) -> None:
        task = self.db.get_agent_task(task_id)
        if not task or task["status"] in {"running", "completed"}:
            self.web_bridge.toastRequested.emit("Удаление недоступно", "Выполняемую или завершённую задачу нельзя удалить.")
            return
        self.db.delete_agent_task(task_id)
        self._refresh_workspace_data()

    def create_reminder_from_ui(self, title: str, due_at: str) -> None:
        if not title.strip():
            return
        try:
            self.db.create_task(title.strip(), due_at or None)
            self._refresh_workspace_data()
        except (TypeError, ValueError) as exc:
            self.web_bridge.toastRequested.emit("Не удалось создать напоминание", str(exc))

    def edit_reminder_from_ui(self, task_id: str, title: str, due_at: str) -> None:
        if not title.strip():
            return
        try:
            self.db.update_task(task_id, title.strip(), due_at or None)
            self._refresh_workspace_data()
        except (TypeError, ValueError) as exc:
            self.web_bridge.toastRequested.emit("Не удалось изменить напоминание", str(exc))

    def delete_reminder_from_ui(self, task_id: str) -> None:
        self.db.delete_task(task_id)
        self._refresh_workspace_data()

    def create_finance_transaction_from_ui(self, kind: str, amount: str, category: str, description: str, occurred_at: str) -> None:
        try:
            from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
            value = Decimal(str(amount).replace(",", "."))
            if not value.is_finite() or value <= 0:
                raise ValueError("????? ?????? ???? ?????? ????.")
            minor = int((value * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            self.db.create_finance_transaction(kind, minor, category, description, occurred_at or None, "RUB")
            self.web_bridge.toastRequested.emit("???????? ?????????", category)
            self._refresh_workspace_data()
        except (ValueError, InvalidOperation) as exc:
            self.web_bridge.toastRequested.emit("Could not parse transaction", str(exc))

    def export_finance_xlsx_from_ui(self) -> None:
        destination, _ = QFileDialog.getSaveFileName(
            self, "??????? ???????? ? Excel", "oleg-finances.xlsx",
            "????? Excel (*.xlsx)",
        )
        if not destination:
            return
        if not destination.lower().endswith(".xlsx"):
            destination += ".xlsx"
        try:
            from app.core.finance_export import export_finance_xlsx
            rows = self.db.list_finance_transactions(limit=5000)
            export_finance_xlsx(rows, Path(destination))
            self.web_bridge.toastRequested.emit("??????? ????????", destination)
        except Exception as exc:
            self.web_bridge.toastRequested.emit("?????? ???????? Excel", str(exc))

    def sync_finance_google_sheets_from_ui(self) -> None:
        data_dir = get_data_dir()
        config_file = data_dir / "google_sheets_config.json"
        token_file = data_dir / "google_sheets_token.json"
        config = {}
        try:
            if config_file.exists():
                config = json.loads(config_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            config = {}
        client_file = Path(config.get("client_file", "")) if config.get("client_file") else None
        if not client_file or not client_file.is_file():
            selected, _ = QFileDialog.getOpenFileName(
                self, "?????? OAuth client JSON ?? Google Cloud", "",
                "JSON (*.json)",
            )
            if not selected:
                return
            import shutil
            client_file = data_dir / "google_sheets_oauth_client.json"
            shutil.copy2(selected, client_file)
        if getattr(self, "finance_sheets_worker", None) and self.finance_sheets_worker.isRunning():
            self.web_bridge.toastRequested.emit("????????????? ??? ???????????", "??????? ?????????? ???????? ??????.")
            return
        transactions = self.db.list_finance_transactions(limit=5000)
        self.finance_sheets_worker = FinanceSheetsSyncWorker(client_file, token_file, config_file, transactions)
        self.finance_sheets_worker.succeeded.connect(
            lambda url: self.web_bridge.toastRequested.emit("Google Sheets ???????????????", url)
        )
        self.finance_sheets_worker.failed.connect(
            lambda error: self.web_bridge.toastRequested.emit("?????? Google Sheets", error)
        )
        self.finance_sheets_worker.start()
        self.web_bridge.toastRequested.emit(
            "??????????? Google Sheets", "????????? ???? ??????????? Google. ????? ?????????? ???? ??????? ???????."
        )

    def delete_finance_transaction_from_ui(self, transaction_id: str) -> None:
        self.db.delete_finance_transaction(transaction_id)
        self._refresh_workspace_data()

    def create_memory_from_ui(self, title: str, content: str, category: str, tags: str) -> None:
        if title.strip() and content.strip():
            self.db.create_memory(title.strip(), content.strip(), category or "general", tags.strip(), "manual_ui")
            self._refresh_workspace_data()

    def edit_memory_from_ui(self, memory_id: str, title: str, content: str, category: str, tags: str) -> None:
        if title.strip() and content.strip():
            self.db.update_memory(memory_id, title.strip(), content.strip(), category or "general", tags.strip())
            self._refresh_workspace_data()

    def delete_memory_from_ui(self, memory_id: str) -> None:
        self.db.delete_memory(memory_id)
        self._refresh_workspace_data()

    def create_knowledge_node_from_ui(self, node_type: str, title: str, description: str) -> None:
        try:
            allowed_types = {"project", "decision", "idea", "document", "milestone", "integration", "skill", "note"}
            if str(node_type or "").strip().lower() not in allowed_types:
                raise ValueError("Unsupported knowledge node type")
            self.db.upsert_knowledge_node(
                node_type=node_type, title=title, description=description,
                source_type="manual",
            )
            self._refresh_workspace_data()
        except (ValueError, TypeError) as exc:
            self.web_bridge.toastRequested.emit("Knowledge Graph", str(exc))

    def create_knowledge_edge_from_ui(
        self, source_id: str, target_id: str, relation_type: str, description: str = "",
    ) -> None:
        try:
            self.db.create_knowledge_edge(source_id, target_id, relation_type, description)
            self._refresh_workspace_data()
        except (ValueError, TypeError) as exc:
            self.web_bridge.toastRequested.emit("Knowledge Graph", str(exc))

    def delete_knowledge_node_from_ui(self, node_id: str) -> None:
        self.db.delete_knowledge_node(node_id)
        self._refresh_workspace_data()

    def delete_knowledge_edge_from_ui(self, edge_id: str) -> None:
        self.db.delete_knowledge_edge(edge_id)
        self._refresh_workspace_data()

    def refresh_knowledge_graph_from_ui(self) -> None:
        self.knowledge_graph.sync_sources()
        self._refresh_workspace_data()

    def find_knowledge_links_from_ui(self) -> None:
        self.knowledge_graph.sync_sources()
        created = self.knowledge_graph.propose_document_mentions()
        self.web_bridge.toastRequested.emit("Knowledge Graph", f"Evidence-based suggestions found: {created}")
        self._refresh_workspace_data()

    def find_semantic_knowledge_links_from_ui(self) -> None:
        if self.knowledge_graph_ai_worker and self.knowledge_graph_ai_worker.isRunning():
            self.web_bridge.toastRequested.emit("Knowledge Graph", "AI-анализ уже выполняется.")
            return
        model = str(self.model_name or "").strip()
        if not model:
            self.web_bridge.toastRequested.emit("Knowledge Graph", "Сначала выбери локальную модель Ollama.")
            return
        self.knowledge_graph_ai_worker = KnowledgeGraphAIWorker(
            self.db, model, knowledge_core=self.knowledge_core
        )
        self.knowledge_graph_ai_worker.completed.connect(self._semantic_knowledge_links_completed)
        self.knowledge_graph_ai_worker.failed.connect(self._semantic_knowledge_links_failed)
        self.knowledge_graph_ai_worker.finished.connect(self._clear_semantic_knowledge_worker)
        self.web_bridge.toastRequested.emit("Knowledge Graph", f"Локальная модель {model} анализирует индексированные документы…")
        self.knowledge_graph_ai_worker.start()

    def _semantic_knowledge_links_completed(self, raw_result: str) -> None:
        try:
            result = json.loads(raw_result)
            message = (
                f"Фрагментов: {result.get('chunks_considered', 0)}; "
                f"кандидатов: {result.get('model_candidates', 0)}; "
                f"новых предложений: {result.get('suggestions_created', 0)}; "
                f"ошибок модели: {result.get('model_errors', 0)}."
            )
            self.web_bridge.toastRequested.emit("AI-анализ графа завершён", message)
        except (TypeError, ValueError):
            self.web_bridge.toastRequested.emit("Knowledge Graph", "Анализ завершён, но результат не удалось прочитать.")
        self._refresh_workspace_data()

    def _semantic_knowledge_links_failed(self, message: str) -> None:
        self.web_bridge.toastRequested.emit("Ошибка AI-анализа графа", message[:500])

    def _clear_semantic_knowledge_worker(self) -> None:
        worker = self.knowledge_graph_ai_worker
        if worker is not None and not worker.isRunning():
            self.knowledge_graph_ai_worker = None

    def review_knowledge_suggestion_from_ui(self, suggestion_id: str, accept: bool) -> None:
        changed = self.knowledge_graph.review_first_party_suggestion(suggestion_id, bool(accept))
        if not changed:
            changed = self.db.review_knowledge_edge_suggestion(suggestion_id, bool(accept))
        if changed:
            self._refresh_workspace_data()

    def resolve_knowledge_conflict_from_ui(self, conflict_id: str, resolution: str) -> None:
        if self.knowledge_core is None:
            self.web_bridge.toastRequested.emit("Knowledge Core недоступен", "Разрешение конфликтов сейчас недоступно.")
            return
        try:
            self.knowledge_core.resolve_fact_conflict(str(conflict_id or ""), resolution=str(resolution or ""))
            label = "Сохранено исходное утверждение" if resolution == "keep_existing" else "Принято новое утверждение"
            self.web_bridge.toastRequested.emit(label, "Конфликт разрешён. Отклонённый факт сохранён в истории со статусом superseded.")
            self._refresh_workspace_data()
        except (ValueError, TypeError) as exc:
            self.web_bridge.toastRequested.emit("Не удалось разрешить конфликт", str(exc)[:400])

    def _show_web_toast(self, title: str, message: str) -> None:
        if getattr(self, "tray", None) and self.tray.isVisible():
            self.tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 5000)
        else:
            self.statusBar().showMessage(f"{title}: {message}", 5000)

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(self)
        self.tray.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon))
        self.tray.setToolTip("Олег — локальный ассистент")
        menu = QMenu()
        show_action = menu.addAction("Открыть Олега")
        show_action.triggered.connect(self.showNormal)
        quit_action = menu.addAction("Выход")
        quit_action.triggered.connect(QApplication.quit)
        self.tray.setContextMenu(menu)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    def show_reminder(self, task_id: str, title: str) -> None:
        if getattr(self, "tray", None) and self.tray.isVisible():
            self.tray.showMessage("Олег · напоминание", title, QSystemTrayIcon.MessageIcon.Information, 10000)
        else:
            QMessageBox.information(self, "Олег · напоминание", title)
        self.tasks_page.refresh()
        self.web_bridge.stateUpdated.emit(self.export_ui_state())

    def closeEvent(self, event) -> None:
        self.microphone_recorder.abort()
        self.stop_speech()
        if self.mobile_gateway:
            self.mobile_gateway.stop_server()
        if self.speech_worker and self.speech_worker.isRunning():
            self.speech_worker.wait(5000)
            if self.speech_worker.isRunning():
                event.ignore()
                return
        if self.voice_worker and self.voice_worker.isRunning():
            # Do not destroy a live QThread: let the user close again after it finishes.
            event.ignore()
            self.voice_page.status_label.setText(
                "Голосовая операция ещё выполняется. Дождись её завершения и закрой Олега снова."
            )
            return
        if self.first_run_setup_worker and self.first_run_setup_worker.isRunning():
            event.ignore()
            self.statusBar().showMessage("Настройка локальной среды ещё выполняется. Дождись завершения шага и закрой Олега снова.", 8000)
            return
        if self.dependency_check_worker and self.dependency_check_worker.isRunning():
            self.dependency_check_worker.wait(6000)
            if self.dependency_check_worker.isRunning():
                event.ignore()
                self.statusBar().showMessage(
                    "Проверка локальных зависимостей ещё выполняется. Закрой Олега после её завершения.", 8000
                )
                return
        if self.knowledge_graph_ai_worker and self.knowledge_graph_ai_worker.isRunning():
            event.ignore()
            self.statusBar().showMessage("Локальный AI-анализ карты знаний ещё выполняется. Дождись завершения и закрой Олега снова.", 8000)
            return
        if getattr(self, "tray", None) and self.tray.isVisible():
            # Пока закрытие завершает приложение: поведение сворачивания в трей добавим отдельным этапом.
            self.tray.hide()
        if self.knowledge_backup_worker is not None and self.knowledge_backup_worker.isRunning():
            event.ignore()
            self.statusBar().showMessage("Резервная операция ещё выполняется. Дождись её завершения и закрой Олега снова.", 8000)
            return
        if not self.knowledge_backup_scheduler.stop(timeout=5.0):
            event.ignore()
            self.statusBar().showMessage("Олег завершает резервное копирование. Повтори закрытие через несколько секунд.", 8000)
            return
        coordinator = getattr(self, "shutdown_coordinator", None)
        if coordinator is not None:
            result = coordinator.shutdown(timeout=5.0)
            if not result.get("ready"):
                stage = result.get("stage", "shutdown")
                message = result.get("message") or result.get("error") or "Завершение компонентов ещё не подтверждено."
                QMessageBox.warning(
                    self,
                    "Олег ещё завершает работу",
                    f"Этап: {stage}.\\n{message}\\n\\n"
                    "Зависимые ресурсы не будут закрыты, пока активные компоненты не остановятся. "
                    "Повтори закрытие после завершения операции.",
                )
                event.ignore()
                return
        self.task_engine.stop()
        event.accept()
