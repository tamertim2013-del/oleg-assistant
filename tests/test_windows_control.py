from pathlib import Path

import pytest

from app.core.windows_control import WindowsControl, WindowsControlError


class FakeWindowApi:
    def __init__(self, windows):
        self.windows = windows
        self.foreground = None
        self.states = []

    def list_windows(self):
        return list(self.windows)

    def set_foreground(self, handle):
        self.foreground = handle
        return True

    def show_window(self, handle, command):
        self.states.append((handle, command))
        return True


def test_application_launch_uses_allowlisted_executable_and_no_shell(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr("app.core.windows_control.shutil.which", lambda name: "C:/Windows/notepad.exe")
    control = WindowsControl(
        tmp_path / "workspace", is_windows=True,
        popen=lambda command, **kwargs: calls.append((command, kwargs)),
    )
    result = control.open_application("notepad")
    assert result["success"] is True
    assert result["label"] == "Блокнот"
    assert calls == [(["C:/Windows/notepad.exe"], {"shell": False, "close_fds": True})]


def test_unknown_application_is_rejected(tmp_path):
    control = WindowsControl(tmp_path / "workspace", is_windows=True)
    with pytest.raises(WindowsControlError, match="разрешённого списка"):
        control.open_application("powershell")


def test_open_url_accepts_only_public_http_and_https(tmp_path, monkeypatch):
    import socket
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, type=0: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))
    ])
    opened = []
    control = WindowsControl(
        tmp_path / "workspace", is_windows=True,
        browser_open=lambda url, new=0: opened.append((url, new)) or True,
    )
    result = control.open_url("https://example.com/docs")
    assert result["success"] is True
    assert opened == [("https://example.com/docs", 2)]
    for url in ("javascript:alert(1)", "file:///C:/secret.txt", "https://user:pass@example.com",
                "http://192.168.1.1", "http://169.254.169.254"):
        with pytest.raises(WindowsControlError):
            control.open_url(url)


def test_open_path_is_limited_to_allowed_roots_and_non_executable_files(tmp_path):
    workspace = tmp_path / "workspace"
    documents = Path.home() / "Documents"
    workspace.mkdir()
    safe_file = workspace / "notes.txt"
    safe_file.write_text("hello", encoding="utf-8")
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    executable = workspace / "tool.exe"
    executable.write_text("not really executable", encoding="utf-8")

    control = WindowsControl(workspace, is_windows=True, startfile=lambda path: None)
    assert control.resolve_openable_path("notes.txt") == safe_file.resolve()
    with pytest.raises(WindowsControlError, match="разрешён"):
        control.resolve_openable_path(str(outside))
    with pytest.raises(WindowsControlError, match="исполняемых"):
        control.resolve_openable_path(str(executable))
    with pytest.raises(WindowsControlError, match="не найдены"):
        control.resolve_openable_path("missing.txt")


def test_open_path_blocks_symlink_escape(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    link = workspace / "shortcut.txt"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Symlinks are unavailable in this test environment")
    control = WindowsControl(workspace, is_windows=True, startfile=lambda path: None)
    with pytest.raises(WindowsControlError, match="разрешён"):
        control.resolve_openable_path(str(link))


def test_window_listing_focus_and_state_change(tmp_path):
    api = FakeWindowApi([
        {"title": "Oleg Assistant", "process_id": 100, "handle": 101},
        {"title": "Project - Visual Studio Code", "process_id": 200, "handle": 202},
    ])
    control = WindowsControl(tmp_path / "workspace", is_windows=True, window_api=api)
    listing = control.list_windows()
    assert listing["count"] == 2
    assert "handle" not in listing["windows"][0]
    focused = control.focus_window("visual studio")
    assert focused["title"] == "Project - Visual Studio Code"
    assert api.foreground == 202
    changed = control.change_window_state("Oleg Assistant", "minimize")
    assert changed["state"] == "minimize"
    assert api.states == [(101, 6)]


def test_ambiguous_window_selector_is_rejected(tmp_path):
    api = FakeWindowApi([
        {"title": "Report - Editor", "process_id": 1, "handle": 11},
        {"title": "Report - Browser", "process_id": 2, "handle": 22},
    ])
    control = WindowsControl(tmp_path / "workspace", is_windows=True, window_api=api)
    with pytest.raises(WindowsControlError, match="несколько окон"):
        control.focus_window("Report")


def test_windows_actions_are_unavailable_outside_windows(tmp_path):
    control = WindowsControl(tmp_path / "workspace", is_windows=False)
    with pytest.raises(WindowsControlError, match="только в Windows"):
        control.list_windows()


def test_open_path_blocks_macro_documents_and_active_html(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    macro_doc = workspace / "report.xlsm"
    macro_doc.write_text("test", encoding="utf-8")
    html = workspace / "preview.html"
    html.write_text("<script>alert(1)</script>", encoding="utf-8")
    control = WindowsControl(workspace, is_windows=True, startfile=lambda path: None)
    with pytest.raises(WindowsControlError, match="исполняемых"):
        control.resolve_openable_path(str(macro_doc))
    with pytest.raises(WindowsControlError, match="исполняемых"):
        control.resolve_openable_path(str(html))


def test_known_folder_resolver_uses_redirected_localized_desktop(tmp_path):
    desktop = tmp_path / "OneDrive" / "Рабочий стол"
    desktop.mkdir(parents=True)
    opened = []
    control = WindowsControl(
        tmp_path / "workspace", is_windows=True,
        startfile=lambda path: opened.append(path),
        known_folder_resolver=lambda folder_id: desktop if folder_id == "desktop" else None,
    )
    result = control.open_known_folder("desktop")
    assert result["path"] == str(desktop.resolve())
    assert opened == [str(desktop.resolve())]
    assert control.resolve_openable_path(str(desktop)) == desktop.resolve()


def test_create_directory_and_write_file_are_limited_and_verified(tmp_path):
    workspace = tmp_path / "workspace"
    desktop = tmp_path / "OneDrive" / "Рабочий стол"
    desktop.mkdir(parents=True)
    control = WindowsControl(
        workspace, is_windows=True,
        known_folder_resolver=lambda folder_id: desktop if folder_id == "desktop" else None,
    )
    target_dir = desktop / "Oleg_Test"
    created = control.create_directory(str(target_dir))
    assert created["success"] is True
    target = target_dir / "test.txt"
    written = control.write_text_file(str(target), "Олег успешно выполняет многошаговые задачи")
    assert written["verified"] is True
    assert target.read_text(encoding="utf-8") == "Олег успешно выполняет многошаговые задачи"
    with pytest.raises(WindowsControlError, match="уже существует"):
        control.write_text_file(str(target), "replacement")


def test_mutable_path_rejects_outside_and_executable_paths(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "outside.txt"
    control = WindowsControl(workspace, is_windows=True)
    with pytest.raises(WindowsControlError, match="только в рабочей папке"):
        control.resolve_mutable_path(str(outside))
    with pytest.raises(WindowsControlError, match="исполняемых"):
        control.resolve_mutable_path(str(workspace / "payload.exe"))
