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


def test_voice_transcript_toggle_is_accessible_from_orb_and_button():
    html = (WEBUI / "index.html").read_text(encoding="utf-8")
    js = (WEBUI / "app.js").read_text(encoding="utf-8")
    assert 'id="voiceOrbWrap" role="button" tabindex="0"' in html
    assert "addEventListener('click', toggleVoiceTranscript)" in js
    assert "addEventListener('keydown'" in js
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
