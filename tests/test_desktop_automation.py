from __future__ import annotations

from pathlib import Path

import pytest

from app.core.desktop_automation import (
    BrowserSession, DesktopAutomation, DesktopAutomationError,
)


class FakeInfo:
    def __init__(self, name, control_type, automation_id="", is_password=False, is_offscreen=False):
        self.name = name
        self.control_type = control_type
        self.automation_id = automation_id
        self.is_password = is_password
        self.is_offscreen = is_offscreen


class FakeControl:
    def __init__(self, name, control_type, automation_id="", *, password=False, enabled=True, visible=True,
                 can_invoke=True):
        self.element_info = FakeInfo(name, control_type, automation_id, password)
        self._enabled = enabled
        self._visible = visible
        self.invoked = False
        self.value = None
        if can_invoke:
            self.invoke = self._invoke
        if control_type == "Edit":
            self.set_edit_text = self._set_text

    def is_enabled(self):
        return self._enabled

    def is_visible(self):
        return self._visible

    def _invoke(self):
        self.invoked = True

    def _set_text(self, value):
        self.value = value


class FakeWindow:
    def __init__(self, title, controls, handle=100):
        self._title = title
        self._controls = controls
        self.handle = handle

    def window_text(self):
        return self._title

    def descendants(self):
        return self._controls


class FakeDesktop:
    def __init__(self, windows):
        self._windows = windows

    def windows(self, visible_only=True):
        return self._windows


def test_inspect_window_controls_returns_accessible_metadata_only(tmp_path):
    edit = FakeControl("Поиск", "Edit", "search-box")
    password = FakeControl("Пароль", "Edit", "password-box", password=True)
    button = FakeControl("Найти", "Button", "search-button")
    window = FakeWindow("Поиск — Demo", [edit, password, button])
    automation = DesktopAutomation(
        tmp_path / "browser", is_windows=True,
        desktop_factory=lambda: FakeDesktop([window]),
    )
    result = automation.inspect_window("Demo")
    assert result["count"] == 3
    assert {item["name"] for item in result["controls"]} == {"Поиск", "Пароль", "Найти"}
    assert all("value" not in item for item in result["controls"])
    assert all("password" not in item for item in result["controls"])


def test_set_desktop_text_only_targets_edit_and_does_not_activate(tmp_path):
    edit = FakeControl("Поиск", "Edit", "search-box")
    button = FakeControl("Найти", "Button", "search-button")
    window = FakeWindow("Demo", [edit, button])
    automation = DesktopAutomation(
        tmp_path / "browser", is_windows=True,
        desktop_factory=lambda: FakeDesktop([window]),
    )
    data = automation.inspect_window("Demo")
    edit_id = next(x["control_id"] for x in data["controls"] if x["name"] == "Поиск")
    result = automation.set_control_text("Demo", edit_id, "тест")
    assert result["success"] is True
    assert edit.value == "тест"
    assert not button.invoked


def test_password_field_is_never_filled(tmp_path):
    password = FakeControl("Пароль", "Edit", "password-box", password=True)
    window = FakeWindow("Demo", [password])
    automation = DesktopAutomation(
        tmp_path / "browser", is_windows=True,
        desktop_factory=lambda: FakeDesktop([window]),
    )
    control_id = automation.inspect_window("Demo")["controls"][0]["control_id"]
    with pytest.raises(DesktopAutomationError, match="парольные"):
        automation.set_control_text("Demo", control_id, "secret")
    assert password.value is None


def test_password_detection_uses_native_uia_current_is_password(tmp_path):
    class RawUiaElement:
        CurrentIsPassword = False

    class NativeInfo:
        name = "Search"
        automation_id = "search"
        control_type = "Edit"
        is_offscreen = False
        element = RawUiaElement()

    class NativeEdit(FakeControl):
        def __init__(self):
            super().__init__("Search", "Edit", "search")
            self.element_info = NativeInfo()

    edit = NativeEdit()
    window = FakeWindow("Demo", [edit])
    automation = DesktopAutomation(
        tmp_path / "browser", is_windows=True,
        desktop_factory=lambda: FakeDesktop([window]),
    )
    control_id = automation.inspect_window("Demo")["controls"][0]["control_id"]
    result = automation.set_control_text("Demo", control_id, "hello")
    assert result["success"] is True
    assert edit.value == "hello"


def test_native_uia_password_detection_blocks_password_fields(tmp_path):
    class RawUiaElement:
        CurrentIsPassword = True

    class NativeInfo:
        name = "Input"
        automation_id = "input"
        control_type = "Edit"
        is_offscreen = False
        element = RawUiaElement()

    field = FakeControl("Input", "Edit", "input")
    field.element_info = NativeInfo()
    window = FakeWindow("Demo", [field])
    automation = DesktopAutomation(
        tmp_path / "browser", is_windows=True,
        desktop_factory=lambda: FakeDesktop([window]),
    )
    control_id = automation.inspect_window("Demo")["controls"][0]["control_id"]
    with pytest.raises(DesktopAutomationError, match="парольные"):
        automation.set_control_text("Demo", control_id, "secret")
    assert field.value is None


def test_native_uia_password_detection_fails_closed_when_unavailable(tmp_path):
    class NativeInfo:
        name = "Input"
        automation_id = "input"
        control_type = "Edit"
        is_offscreen = False

    field = FakeControl("Input", "Edit", "input")
    field.element_info = NativeInfo()
    window = FakeWindow("Demo", [field])
    automation = DesktopAutomation(
        tmp_path / "browser", is_windows=True,
        desktop_factory=lambda: FakeDesktop([window]),
    )
    control_id = automation.inspect_window("Demo")["controls"][0]["control_id"]
    with pytest.raises(DesktopAutomationError, match="достоверно определить"):
        automation.set_control_text("Demo", control_id, "hello")
    assert field.value is None


def test_activate_control_requires_supported_type_and_invoke_pattern(tmp_path):
    button = FakeControl("Сохранить", "Button", "save")
    edit = FakeControl("Текст", "Edit", "text", can_invoke=False)
    window = FakeWindow("Demo", [button, edit])
    automation = DesktopAutomation(
        tmp_path / "browser", is_windows=True,
        desktop_factory=lambda: FakeDesktop([window]),
    )
    controls = automation.inspect_window("Demo")["controls"]
    button_id = next(x["control_id"] for x in controls if x["name"] == "Сохранить")
    edit_id = next(x["control_id"] for x in controls if x["name"] == "Текст")
    automation.activate_control("Demo", button_id)
    assert button.invoked is True
    with pytest.raises(DesktopAutomationError, match="не разрешена"):
        automation.activate_control("Demo", edit_id)


def test_ui_automation_rejects_ambiguous_window_and_stale_control_id(tmp_path):
    one = FakeWindow("Документ — Editor", [FakeControl("Поле", "Edit")], 10)
    two = FakeWindow("Документ — Browser", [FakeControl("Поле", "Edit")], 20)
    desktop = FakeDesktop([one, two])
    automation = DesktopAutomation(tmp_path / "browser", is_windows=True, desktop_factory=lambda: desktop)
    with pytest.raises(DesktopAutomationError, match="несколько окон"):
        automation.inspect_window("Документ")
    fresh = automation.inspect_window("Editor")
    desktop._windows = [FakeWindow("Другое окно", [FakeControl("Поле", "Edit")], 11)]
    with pytest.raises(DesktopAutomationError, match="больше не найден"):
        automation.set_control_text("Другое", fresh["controls"][0]["control_id"], "x")


def test_browser_url_validator_allows_public_hosts_and_localhost_but_blocks_private_network(monkeypatch):
    import socket

    def fake_getaddrinfo(host, port, type=0):
        if host == "example.com":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]
        if host == "mixed.example":
            return [
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port)),
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.8", port)),
            ]
        raise OSError("DNS lookup failed")

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    assert BrowserSession._validate_http_url("https://example.com/path") == "https://example.com/path"
    assert BrowserSession._validate_http_url("http://localhost:8000") == "http://localhost:8000"
    assert BrowserSession._validate_http_url("http://127.0.0.1:8000") == "http://127.0.0.1:8000"
    assert BrowserSession._validate_http_url("http://[::1]:8000") == "http://[::1]:8000"
    assert BrowserSession._validate_http_url("http://dev.localhost:8000") == "http://dev.localhost:8000"
    for url in ("http://192.168.1.1", "http://10.0.0.8",
                "https://mixed.example", "https://unresolved.example",
                "javascript:alert(1)", "file:///C:/secret.txt", "data:text/html,x",
                "https://user:pass@example.com", "ftp://example.com"):
        with pytest.raises(DesktopAutomationError):
            BrowserSession._validate_http_url(url)


def test_browser_route_guard_blocks_private_redirects_and_requires_explicit_local_origin(tmp_path):
    class Request:
        def __init__(self, url):
            self.url = url

    class Route:
        def __init__(self, url):
            self.request = Request(url)
            self.aborted = False
            self.continued = False

        def abort(self, reason):
            self.aborted = reason

        def continue_(self):
            self.continued = True

    session = BrowserSession(tmp_path)
    blocked = Route("http://169.254.169.254/latest/meta-data/")
    session._guard_route(blocked)
    assert blocked.aborted == "blockedbyclient"

    unsolicited_local = Route("http://localhost:8000/health")
    session._guard_route(unsolicited_local)
    assert unsolicited_local.aborted == "blockedbyclient"

    session._allowed_local_origin = ("http", "localhost", 8000)
    explicitly_opened_local = Route("http://localhost:8000/health")
    session._guard_route(explicitly_opened_local)
    assert explicitly_opened_local.continued is True

    redirected_to_other_local_port = Route("http://localhost:9000/admin")
    session._guard_route(redirected_to_other_local_port)
    assert redirected_to_other_local_port.aborted == "blockedbyclient"


def test_browser_page_text_is_bounded_and_reports_title_url():
    class FakeText:
        def inner_text(self, timeout=0):
            return "Привет" * 1500

    class FakePage:
        url = "https://example.com"

        def title(self):
            return "Example"

        def locator(self, selector):
            return FakeText()

    result = BrowserSession._inspect_page(FakePage())
    assert result["success"] is True
    assert result["title"] == "Example"
    assert len(result["visible_page_text_untrusted"]) == 7000
    assert result["truncated"] is True


class FakeLocator:
    def __init__(self, count=1, metadata=None, href="https://example.com/next"):
        self._count = count
        self.metadata = metadata or {"tag": "input", "type": "text", "disabled": False, "readOnly": False}
        self.href = href
        self.filled = None
        self.clicked = False

    def count(self):
        return self._count

    def evaluate(self, script):
        if "tagName" in script:
            return self.metadata
        return False

    def get_attribute(self, name):
        if name == "href":
            return self.href
        if name == "contenteditable":
            return None
        return None

    def fill(self, value, timeout=0):
        self.filled = value

    def click(self, timeout=0):
        self.clicked = True


class FakeBrowserPage:
    url = "https://example.com"

    def __init__(self, locator):
        self.locator_value = locator

    def get_by_label(self, label, exact=True):
        return self.locator_value

    def get_by_placeholder(self, label, exact=True):
        return self.locator_value

    def get_by_role(self, role, name=None, exact=True):
        return self.locator_value

    def title(self):
        return "Example"

    def wait_for_load_state(self, *args, **kwargs):
        return None


def test_browser_fill_never_fills_password_hidden_or_file_fields():
    for field_type in ("password", "hidden", "file"):
        locator = FakeLocator(metadata={"tag": "input", "type": field_type, "disabled": False, "readOnly": False})
        with pytest.raises(DesktopAutomationError, match="паролей"):
            BrowserSession._fill_field(FakeBrowserPage(locator), "Поле", "test")
        assert locator.filled is None


def test_browser_fill_changes_only_exact_field_and_does_not_submit():
    locator = FakeLocator()
    result = BrowserSession._fill_field(FakeBrowserPage(locator), "Поиск", "текст запроса")
    assert locator.filled == "текст запроса"
    assert result["success"] is True
    assert result["characters"] == len("текст запроса")
    assert "не отправлялась" in result["message"]


def test_browser_fill_rejects_ambiguous_field():
    locator = FakeLocator(count=2)
    with pytest.raises(DesktopAutomationError, match="несколько"):
        BrowserSession._fill_field(FakeBrowserPage(locator), "Поиск", "x")


def test_browser_link_rejects_javascript_href():
    locator = FakeLocator(href="javascript:alert(1)")
    with pytest.raises(DesktopAutomationError, match="HTTP"):
        BrowserSession._click_link(FakeBrowserPage(locator), "Ссылка")
    assert locator.clicked is False


def test_browser_button_only_clicks_exactly_one_accessible_button():
    locator = FakeLocator(count=1)
    result = BrowserSession._click_button(FakeBrowserPage(locator), "Продолжить")
    assert locator.clicked is True
    assert result["success"] is True
    ambiguous = FakeLocator(count=2)
    with pytest.raises(DesktopAutomationError, match="несколько"):
        BrowserSession._click_button(FakeBrowserPage(ambiguous), "Продолжить")


def test_browser_launch_prefers_installed_microsoft_edge(tmp_path):
    class FakeChromium:
        def __init__(self):
            self.calls = []

        def launch_persistent_context(self, **kwargs):
            self.calls.append(kwargs)
            return "edge-context"

    class FakePlaywright:
        def __init__(self):
            self.chromium = FakeChromium()

    playwright = FakePlaywright()
    result = BrowserSession._launch_persistent_context(playwright, user_data_dir=tmp_path / "edge-profile")

    assert result == "edge-context"
    assert len(playwright.chromium.calls) == 1
    assert playwright.chromium.calls[0]["channel"] == "msedge"
    assert playwright.chromium.calls[0]["headless"] is False


def test_browser_launch_falls_back_to_playwright_chromium(tmp_path):
    class FakeChromium:
        def __init__(self):
            self.calls = []

        def launch_persistent_context(self, **kwargs):
            self.calls.append(kwargs)
            if kwargs.get("channel") == "msedge":
                raise RuntimeError("Edge not installed")
            return "chromium-context"

    class FakePlaywright:
        def __init__(self):
            self.chromium = FakeChromium()

    playwright = FakePlaywright()
    result = BrowserSession._launch_persistent_context(playwright, user_data_dir=tmp_path / "chromium-profile")

    assert result == "chromium-context"
    assert len(playwright.chromium.calls) == 2
    assert playwright.chromium.calls[0]["channel"] == "msedge"
    assert "channel" not in playwright.chromium.calls[1]


def test_browser_launch_reports_when_edge_and_playwright_chromium_are_missing(tmp_path):
    class FakeChromium:
        def launch_persistent_context(self, **kwargs):
            raise RuntimeError("browser runtime missing")

    class FakePlaywright:
        chromium = FakeChromium()

    with pytest.raises(DesktopAutomationError, match="Microsoft Edge недоступен"):
        BrowserSession._launch_persistent_context(FakePlaywright(), user_data_dir=tmp_path / "missing-profile")


def test_browser_websocket_guard_blocks_private_destinations_and_allows_explicit_local_origin(monkeypatch, tmp_path):
    import socket

    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, type=0: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))
    ])

    class FakeWebSocketRoute:
        def __init__(self, url):
            self.url = url
            self.closed = None
            self.connected = False

        def close(self, code=1000, reason=""):
            self.closed = (code, reason)

        def connect_to_server(self):
            self.connected = True

    session = BrowserSession(tmp_path)
    public = FakeWebSocketRoute("wss://example.com/socket")
    session._guard_websocket(public)
    assert public.connected is True

    private = FakeWebSocketRoute("ws://192.168.1.1/socket")
    session._guard_websocket(private)
    assert private.closed[0] == 1008

    local_without_explicit_open = FakeWebSocketRoute("ws://localhost:8765/socket")
    session._guard_websocket(local_without_explicit_open)
    assert local_without_explicit_open.closed[0] == 1008

    session._allowed_local_origin = ("http", "localhost", 8765)
    explicitly_opened_local = FakeWebSocketRoute("ws://localhost:8765/socket")
    session._guard_websocket(explicitly_opened_local)
    assert explicitly_opened_local.connected is True
