from __future__ import annotations

from pathlib import Path
import secrets

from PySide6.QtCore import QUrl
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QVBoxLayout, QWidget

from app.ui.web_bridge import OlegWebBridge


class LocalOnlyPage(QWebEnginePage):
    """Allow the bundled local UI and Qt resources; reject external navigation."""

    def acceptNavigationRequest(self, url, navigation_type, is_main_frame):  # noqa: N802
        if url.scheme() in {"qrc", "data", "about"}:
            return True
        if url.isLocalFile():
            app_root = (Path(__file__).resolve().parents[1] / "webui").resolve()
            try:
                requested = Path(url.toLocalFile()).resolve()
                return requested == app_root or app_root in requested.parents
            except (OSError, RuntimeError, ValueError):
                return False
        return False


class HtmlAppPage(QWidget):
    """HTML/CSS/JS application hosted inside the native Windows desktop shell."""

    def __init__(self, bridge: OlegWebBridge, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.bridge = bridge
        self.view = QWebEngineView(self)
        self.page = LocalOnlyPage(self.view)
        self.view.setPage(self.page)

        settings = self.view.settings()
        # HTML/CSS/JS are inlined at runtime with a per-launch CSP nonce. The
        # page therefore does not need arbitrary local-file access or the network.
        attributes = (
            ("JavascriptEnabled", True),
            ("LocalContentCanAccessRemoteUrls", False),
            ("LocalContentCanAccessFileUrls", False),
            ("JavascriptCanOpenWindows", False),
            ("FullScreenSupportEnabled", False),
            ("PdfViewerEnabled", False),
        )
        for name, enabled in attributes:
            attribute = getattr(QWebEngineSettings.WebAttribute, name, None)
            if attribute is not None:
                settings.setAttribute(attribute, enabled)

        self.channel = QWebChannel(self.page)
        self.channel.registerObject("bridge", self.bridge)
        self.page.setWebChannel(self.channel)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.view)

        webui_dir = Path(__file__).resolve().parents[1] / "webui"
        html_path = webui_dir / "index.html"
        css_path = webui_dir / "styles.css"
        js_path = webui_dir / "app.js"
        html = html_path.read_text(encoding="utf-8")
        css = css_path.read_text(encoding="utf-8")
        js = js_path.read_text(encoding="utf-8").replace("</script", "<\\/script")
        nonce = secrets.token_urlsafe(18)

        # Keep a strict script policy: only the Qt WebChannel resource and this
        # bundled application script (nonce) may execute. User text is rendered
        # with textContent in app.js, never as HTML.
        html = html.replace(
            "script-src qrc:;",
            f"script-src qrc: 'nonce-{nonce}';",
        )
        html = html.replace(
            '<link rel="stylesheet" href="styles.css">',
            f'<style nonce="{nonce}">\n{css}\n</style>',
        )
        html = html.replace(
            '<script defer src="app.js"></script>',
            f'<script nonce="{nonce}">\n{js}\n</script>',
        )
        if 'href="styles.css"' in html or 'src="app.js"' in html:
            raise RuntimeError("Не удалось встроить локальные HTML/CSS/JS-ресурсы интерфейса.")
        self.view.setHtml(html, QUrl("qrc:/oleg/webui/"))
        self.view.loadFinished.connect(self._on_load_finished)

    def _on_load_finished(self, ok: bool) -> None:
        if not ok:
            self.bridge.toastRequested.emit(
                "Не удалось загрузить HTML-интерфейс",
                "Проверь целостность файлов app/webui и перезапусти Олега.",
            )
