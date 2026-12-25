from pathlib import Path


def test_chat_page_uses_valid_qt_tool_button_style_name() -> None:
    source = (Path(__file__).parents[1] / "app" / "ui" / "chat_page.py").read_text(encoding="utf-8")
    assert "Qt.ToolButtonStyle.ToolButtonTextBesideIcon" in source
    assert "Qt.ToolButtonStyle.TextBesideIcon" not in source
