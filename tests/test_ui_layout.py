from app.core.ui_layout import chat_content_width


def test_wide_chat_window_uses_chatgpt_reading_width():
    assert chat_content_width(1420) == 768


def test_chat_content_adapts_on_medium_window():
    assert chat_content_width(764) == 708


def test_chat_content_keeps_minimum_width_on_narrow_window():
    assert chat_content_width(430) == 420
