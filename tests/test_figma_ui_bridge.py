from pathlib import Path

from app.ui.web_bridge import OlegWebBridge


class FakeMainWindow:
    def __init__(self):
        self.started = 0

    def start_figma_export_from_ui(self):
        self.started += 1


def test_figma_export_bridge_invokes_native_workflow():
    window = FakeMainWindow()
    bridge = OlegWebBridge(window)

    bridge.startFigmaExport()

    assert window.started == 1


def test_figma_workspace_page_is_connected_to_bridge():
    root = Path(__file__).parents[1]
    html = (root / "app" / "webui" / "index.html").read_text(encoding="utf-8")
    script = (root / "app" / "webui" / "app.js").read_text(encoding="utf-8")

    assert 'data-page="figma"' in html
    assert 'id="page-figma"' in html
    assert 'id="figmaStartBtn"' in html
    assert "startFigmaExport()" in script
