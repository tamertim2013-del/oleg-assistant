from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEBUI = ROOT / "app" / "webui"


def test_html_shell_is_local_and_has_webchannel_bridge():
    html = (WEBUI / "index.html").read_text(encoding="utf-8")
    assert 'qrc:///qtwebchannel/qwebchannel.js' in html
    assert 'src="app.js"' in html
    assert 'href="styles.css"' in html
    assert "connect-src 'none'" in html
    assert "default-src 'none'" in html


def test_web_ui_assets_do_not_depend_on_remote_cdn():
    for name in ("index.html", "styles.css", "app.js"):
        content = (WEBUI / name).read_text(encoding="utf-8")
        assert "https://cdn." not in content
        assert "http://cdn." not in content
        assert "fonts.googleapis.com" not in content


def test_voice_mode_uses_continuous_local_listening_and_text_responses():
    html = (WEBUI / "index.html").read_text(encoding="utf-8")
    js = (WEBUI / "app.js").read_text(encoding="utf-8")
    window = (ROOT / "app" / "ui" / "main_window.py").read_text(encoding="utf-8")
    assert 'id="voiceCanvas"' in html
    assert 'id="voiceTranscriptMessages"' in html
    assert "toggleVoiceTranscript" in js
    assert "renderVoiceTranscriptFromState" in js
    assert "QTimer.singleShot(450, self._start_voice_listener)" in window
    assert "should_auto_stop_after_silence(silence_seconds=1.25)" in window
    assert "Ответ показан текстом" in window
    assert '"voice_output_enabled": self.speech_output_enabled' in window
    assert 'id="speechToggleBtn"' in html
    assert 'id="speechStopBtn"' in html
    assert "toggleSpeechOutput" in js


def test_web_bridge_exposes_only_explicit_app_actions():
    bridge = (ROOT / "app" / "ui" / "web_bridge.py").read_text(encoding="utf-8")
    assert "class OlegWebBridge(QObject)" in bridge
    assert "draftTextChanged = Signal(str)" in bridge
    assert "def sendMessage" in bridge
    assert "def openVoiceMode" in bridge
    assert "def toggleVoiceRecording" in bridge
    assert "def executeShell" not in bridge
    assert "def runCommand" not in bridge
    assert "eval(" not in bridge


def test_webengine_shell_blocks_external_navigation_and_remote_requests():
    source = (ROOT / "app" / "ui" / "html_app.py").read_text(encoding="utf-8")
    assert "class LocalOnlyPage(QWebEnginePage)" in source
    assert "return False" in source
    assert '"LocalContentCanAccessRemoteUrls", False' in source
    assert '"LocalContentCanAccessFileUrls", False' in source
    assert "self.view.setHtml(html, QUrl(\"qrc:/oleg/webui/\"))" in source
    assert "nonce" in source
    assert "requested == app_root or app_root in requested.parents" in source


def test_voice_transcript_toggle_is_accessible_from_voice_panel():
    html = (WEBUI / "index.html").read_text(encoding="utf-8")
    js = (WEBUI / "app.js").read_text(encoding="utf-8")
    assert 'id="transcriptToggle"' in html
    assert 'id="voiceTranscript"' in html
    assert "addEventListener('click', toggleVoiceTranscript)" in js
    assert "transcript-entry" in js


def test_webengine_bootstrap_inlines_bundled_assets_and_registers_channel():
    source = (ROOT / "app" / "ui" / "html_app.py").read_text(encoding="utf-8")
    assert "nonce = secrets.token_urlsafe(18)" in source
    assert "<style nonce=\"{nonce}\">" in source
    assert "<script nonce=\"{nonce}\">" in source
    assert "self.channel.registerObject(\"bridge\", self.bridge)" in source
    assert "self.page.setWebChannel(self.channel)" in source
    assert "QUrl(\"qrc:/oleg/webui/\")" in source


def test_shared_opengl_context_is_enabled_before_qapplication_creation():
    source = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    attribute_position = source.index("QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)")
    app_creation_position = source.index("app = QApplication(sys.argv)")
    assert attribute_position < app_creation_position



def test_initial_state_uses_qt_webchannel_async_callback():
    js = (WEBUI / "app.js").read_text(encoding="utf-8")
    assert "bridge.getInitialState(raw => {" in js
    assert "JSON.parse(raw)" in js
    assert "JSON.parse(bridge.getInitialState())" not in js



def test_security_page_can_resolve_one_time_tool_approvals_through_python_confirmation():
    js = (WEBUI / "app.js").read_text(encoding="utf-8")
    bridge = (ROOT / "app" / "ui" / "web_bridge.py").read_text(encoding="utf-8")
    window = (ROOT / "app" / "ui" / "main_window.py").read_text(encoding="utf-8")
    assert "resolveToolApproval(item.id, true)" in js
    assert "resolveToolApproval(item.id, false)" in js
    assert "def resolveToolApproval" in bridge
    assert "resolve_tool_approval_from_ui" in window
    assert "QMessageBox.question" in window
    assert "security_manager.resolve_approval(approval_id, approved)" in window



def test_security_approval_handler_requires_yes_before_consuming_one_time_approval(monkeypatch):
    from types import SimpleNamespace

    from PySide6.QtWidgets import QMessageBox
    from app.ui.main_window import MainWindow

    class FakeSecurity:
        def __init__(self):
            self.resolved = []

        def list_pending_approvals(self):
            return [{
                "id": "approval-1",
                "tool_name": "desktop_act",
                "arguments_preview": {"action": {"semantic_action": {"target": "notepad.exe"}}},
            }]

        def resolve_approval(self, approval_id, approved):
            self.resolved.append((approval_id, approved))
            return True

    class FakeSignal:
        def emit(self, *args):
            pass

    class FakeBridge:
        def __init__(self):
            self.toastRequested = FakeSignal()
            self.refresh_count = 0

        def refreshState(self):
            self.refresh_count += 1

    security = FakeSecurity()
    bridge = FakeBridge()
    fake_window = SimpleNamespace(security_manager=security, web_bridge=bridge)

    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *args, **kwargs: QMessageBox.StandardButton.No))
    MainWindow.resolve_tool_approval_from_ui(fake_window, "approval-1", True)
    assert security.resolved == []

    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *args, **kwargs: QMessageBox.StandardButton.Yes))
    MainWindow.resolve_tool_approval_from_ui(fake_window, "approval-1", True)
    assert security.resolved == [("approval-1", True)]
    assert bridge.refresh_count == 1


def test_knowledge_graph_marks_and_filters_stale_projected_nodes():
    html = (WEBUI / "index.html").read_text(encoding="utf-8")
    js = (WEBUI / "app.js").read_text(encoding="utf-8")
    css = (WEBUI / "styles.css").read_text(encoding="utf-8")
    assert '<option value="stale">Устаревшие</option>' in html
    assert "node.metadata?.projection_status === 'stale'" in js
    assert "УСТАРЕЛ" in js
    assert "stale_since" in js
    assert "kg-stale-marker" in js
    assert ".kg-node.stale rect" in css
    assert "stroke-dasharray" in css

def test_reminders_use_local_datetime_dialog_and_send_utc_instants():
    html = (WEBUI / "index.html").read_text(encoding="utf-8")
    js = (WEBUI / "app.js").read_text(encoding="utf-8")
    assert 'id="reminderDialog"' in html
    assert 'id="reminderDueAt" type="datetime-local"' in html
    assert "Дата и время (по местному времени)" in html
    assert "function toLocalDateTimeInput(value)" in js
    assert "function localDateTimeToIso(value)" in js
    assert "return date.toISOString();" in js
    assert "openReminderDialog(task)" in js
    assert "Дата/время ISO" not in js


def test_reminder_ui_bridge_reports_invalid_dates_without_crashing():
    window = (ROOT / "app" / "ui" / "main_window.py").read_text(encoding="utf-8")
    assert 'except (TypeError, ValueError) as exc:' in window
    assert 'Не удалось создать напоминание' in window
    assert 'Не удалось изменить напоминание' in window

def test_recovered_agent_tasks_notify_user_and_refresh_review_ui():
    source = (ROOT / "app" / "ui" / "main_window.py").read_text(encoding="utf-8")
    assert 'self.bus.subscribe("agent_task.recovered", self._on_agent_task_recovered)' in source
    assert "def _on_agent_task_recovered(self, event)" in source
    assert "Требуется проверка восстановления" in source
    assert "подтверди безопасное возобновление" in source
    assert "self.web_bridge.stateUpdated.emit(self.export_ui_state())" in source


def test_module_navigation_uses_capability_registry_and_development_modal():
    html = (WEBUI / "index.html").read_text(encoding="utf-8")
    js = (WEBUI / "app.js").read_text(encoding="utf-8")
    assert 'id="appFormDialog"' in html
    assert "const UI_CAPABILITIES" in js
    assert "function openModule(moduleId)" in js
    assert "function showModuleDevelopment(moduleId)" in js
    assert "status: 'development'" in js
    assert "PAGE_CAPABILITIES[page]" in js
    assert "photoshop-agent" in js
    assert "adult-creative-studio" in js
    assert "google-workspace" in js
    assert "android-companion" in js


def test_task_and_tool_forms_use_typed_fields_instead_of_prompt_dialogs():
    js = (WEBUI / "app.js").read_text(encoding="utf-8")
    assert "function openFormDialog(config)" in js
    assert "function createAgentTask()" in js
    assert "function editAgentTask(task)" in js
    assert "function saveCatalog(kind, item = null)" in js
    assert "type: 'textarea'" in js
    assert "type: 'select'" in js
    assert "type: 'number'" in js or "input.type = field.type" in js
    assert "prompt('Название задачи:" not in js
    assert "prompt('Название:'" not in js


def test_native_folder_and_application_pickers_are_exposed_only_through_qt_ui_bridge():
    bridge = (ROOT / "app" / "ui" / "web_bridge.py").read_text(encoding="utf-8")
    assert "from PySide6.QtWidgets import QFileDialog" in bridge
    assert "@Slot(result=str)\n    def chooseFolder" in bridge
    assert "@Slot(result=str)\n    def chooseApplication" in bridge
    assert "QFileDialog.getExistingDirectory" in bridge
    assert "QFileDialog.getOpenFileName" in bridge
    js = (WEBUI / "app.js").read_text(encoding="utf-8")
    assert "chooseFolder" in js
    assert "chooseApplication" in js
    assert "field.type === 'folder' || field.type === 'application'" in js


def test_errors_open_diagnostic_modal_with_file_line_stack_and_copy_action():
    html = (WEBUI / "index.html").read_text(encoding="utf-8")
    js = (WEBUI / "app.js").read_text(encoding="utf-8")
    assert 'id="errorDialog"' in html
    assert 'id="errorCode"' in html
    assert 'id="errorFile"' in html
    assert 'id="errorLine"' in html
    assert 'id="errorStack"' in html
    assert 'id="errorCopyBtn"' in html
    assert "function openErrorDialog(error, source" in js
    assert "window.addEventListener('error'" in js
    assert "window.addEventListener('unhandledrejection'" in js
    assert "navigator.clipboard?.writeText(payload)" in js
    assert "APP-OPERATION-ERROR" in js


def test_ui_module_layer_does_not_change_core_contracts():
    js = (WEBUI / "app.js").read_text(encoding="utf-8")
    bridge = (ROOT / "app" / "ui" / "web_bridge.py").read_text(encoding="utf-8")
    assert "UI_CAPABILITIES" in js
    assert "moduleCapabilities" in js
    assert "def chooseFolder" in bridge
    assert "def chooseApplication" in bridge
    assert "def executeShell" not in bridge
    assert "def runCommand" not in bridge
