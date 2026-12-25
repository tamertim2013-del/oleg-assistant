from __future__ import annotations

import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse


class WindowsControlError(ValueError):
    """Raised when a requested Windows desktop action cannot be completed safely."""


class WindowsControl:
    """Small, allow-listed Windows desktop controller.

    This module deliberately does not expose arbitrary shell execution, keyboard
    injection, mouse injection, window closing, or file mutation. It can launch a
    short list of known applications, open non-executable files/folders under
    selected user roots, open HTTP(S) URLs, and inspect/manage visible windows.
    """

    APPLICATIONS: dict[str, str] = {
        "notepad": "Блокнот",
        "calculator": "Калькулятор",
        "explorer": "Проводник",
        "browser": "Браузер по умолчанию",
        "edge": "Microsoft Edge",
        "chrome": "Google Chrome",
        "firefox": "Mozilla Firefox",
        "vscode": "Visual Studio Code",
        "figma": "Figma",
    }

    BLOCKED_EXTENSIONS = {
        ".exe", ".com", ".bat", ".cmd", ".ps1", ".psm1", ".vbs", ".vbe",
        ".js", ".jse", ".wsf", ".wsh", ".msi", ".msp", ".mst", ".scr",
        ".hta", ".jar", ".reg", ".lnk", ".url", ".appref-ms", ".dll", ".sys",
        ".cpl", ".msc", ".ps1xml", ".py", ".pyw", ".html", ".htm", ".xhtml",
        ".svg", ".mht", ".mhtml", ".docm", ".xlsm", ".pptm", ".dotm", ".xlam", ".ppam",
    }

    KNOWN_FOLDERS = {
        "desktop": "Рабочий стол",
        "documents": "Документы",
        "downloads": "Загрузки",
        "pictures": "Изображения",
        "videos": "Видео",
        "music": "Музыка",
        "workspace": "Рабочая папка Олега",
    }

    def __init__(
        self,
        workspace_dir: str | Path,
        *,
        is_windows: bool | None = None,
        popen: Callable[..., Any] | None = None,
        startfile: Callable[[str], Any] | None = None,
        browser_open: Callable[[str], Any] | None = None,
        window_api: Any | None = None,
        known_folder_resolver: Callable[[str], str | Path | None] | None = None,
    ) -> None:
        self.workspace_dir = Path(workspace_dir).expanduser().resolve()
        self.is_windows = sys.platform == "win32" if is_windows is None else is_windows
        self._popen = popen or subprocess.Popen
        self._startfile = startfile or getattr(os, "startfile", None)
        self._browser_open = browser_open or webbrowser.open
        self._window_api = window_api
        self._known_folder_resolver = known_folder_resolver

    def _require_windows(self) -> None:
        if not self.is_windows:
            raise WindowsControlError("Управление окнами и запуск программ доступны только в Windows.")

    @staticmethod
    def _windows_program_candidates(app_id: str) -> list[Path]:
        env = os.environ
        local = Path(env.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
        pf = Path(env.get("ProgramFiles", r"C:\Program Files"))
        pf86 = Path(env.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        windir = Path(env.get("WINDIR", r"C:\Windows"))
        candidates: dict[str, list[Path]] = {
            "notepad": [windir / "System32" / "notepad.exe"],
            "calculator": [windir / "System32" / "calc.exe"],
            "explorer": [windir / "explorer.exe"],
            "edge": [
                pf86 / "Microsoft/Edge/Application/msedge.exe",
                pf / "Microsoft/Edge/Application/msedge.exe",
                local / "Microsoft/Edge/Application/msedge.exe",
            ],
            "chrome": [
                pf / "Google/Chrome/Application/chrome.exe",
                pf86 / "Google/Chrome/Application/chrome.exe",
                local / "Google/Chrome/Application/chrome.exe",
            ],
            "firefox": [
                pf / "Mozilla Firefox/firefox.exe",
                pf86 / "Mozilla Firefox/firefox.exe",
                local / "Mozilla Firefox/firefox.exe",
            ],
            "vscode": [
                local / "Programs/Microsoft VS Code/Code.exe",
                pf / "Microsoft VS Code/Code.exe",
            ],
            "figma": [
                local / "Programs/Figma/Figma.exe",
                local / "Figma/Figma.exe",
            ],
        }
        return candidates.get(app_id, [])

    def _resolve_application(self, app_id: str) -> list[str] | None:
        if app_id not in self.APPLICATIONS:
            raise WindowsControlError("Программа отсутствует в разрешённом списке.")
        if app_id == "browser":
            return None
        executable_names = {
            "notepad": "notepad.exe", "calculator": "calc.exe", "explorer": "explorer.exe",
            "edge": "msedge.exe", "chrome": "chrome.exe", "firefox": "firefox.exe",
            "vscode": "Code.exe", "figma": "Figma.exe",
        }
        name = executable_names[app_id]
        found = shutil.which(name)
        if found:
            return [found]
        for candidate in self._windows_program_candidates(app_id):
            if candidate.is_file():
                return [str(candidate)]
        # Packaged Windows Calculator is an AppX application; launch via the
        # Explorer AppsFolder namespace, not through a shell command string.
        if app_id == "calculator":
            explorer = str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "explorer.exe")
            return [explorer, r"shell:AppsFolder\Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"]
        return None

    def open_application(self, app_id: str) -> dict[str, Any]:
        self._require_windows()
        if app_id not in self.APPLICATIONS:
            raise WindowsControlError("Можно запускать только программы из разрешённого списка.")
        if app_id == "browser":
            opened = self._browser_open("about:blank", new=2)
            if not opened:
                raise WindowsControlError("Windows не смогла открыть браузер по умолчанию.")
            return {"success": True, "app_id": app_id, "label": self.APPLICATIONS[app_id]}
        command = self._resolve_application(app_id)
        if not command:
            raise WindowsControlError(f"Не удалось найти установленную программу: {self.APPLICATIONS[app_id]}.")
        self._popen(command, shell=False, close_fds=True)
        return {"success": True, "app_id": app_id, "label": self.APPLICATIONS[app_id]}

    @staticmethod
    def _system_known_folder(folder_id: str) -> Path | None:
        """Resolve a Windows Known Folder (including OneDrive redirection/localization)."""
        if sys.platform != "win32":
            return None
        # FOLDERID values from knownfolders.h. SHGetKnownFolderPath follows the
        # user's actual shell configuration instead of guessing localized names.
        guids = {
            "desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
            "documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
            "downloads": "374DE290-123F-4565-9164-39C4925E467B",
            "pictures": "33E28130-4E1E-4676-835A-98395C3BC3BB",
            "videos": "18989B1D-99B5-455B-841C-AB7C74E4DDFC",
            "music": "4BD8D571-6D19-48D3-BE97-422220080E43",
        }
        value = guids.get(folder_id)
        if not value:
            return None
        import ctypes
        import uuid
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [
                ("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8),
            ]

        parsed = uuid.UUID(value)
        guid = GUID(parsed.time_low, parsed.time_mid, parsed.time_hi_version,
                    (ctypes.c_ubyte * 8)(*parsed.bytes[8:]))
        pointer = wintypes.LPWSTR()
        result = ctypes.windll.shell32.SHGetKnownFolderPath(
            ctypes.byref(guid), 0, None, ctypes.byref(pointer)
        )
        if result != 0:
            return None
        try:
            return Path(pointer.value)
        finally:
            ctypes.windll.ole32.CoTaskMemFree(pointer)

    def _known_folder_path(self, folder_id: str) -> Path:
        if folder_id == "workspace":
            return self.workspace_dir
        if self._known_folder_resolver is not None:
            resolved = self._known_folder_resolver(folder_id)
            if resolved:
                return Path(resolved).expanduser().resolve()
        system_path = self._system_known_folder(folder_id)
        if system_path:
            return system_path.expanduser().resolve()
        if self.is_windows:
            raise WindowsControlError(
                f"Windows не смогла определить системную папку «{self.KNOWN_FOLDERS[folder_id]}» через Known Folder API."
            )
        # Non-Windows test/development fallback only. Windows uses the API above.
        fallback = {
            "desktop": "Desktop", "documents": "Documents", "downloads": "Downloads",
            "pictures": "Pictures", "videos": "Videos", "music": "Music",
        }
        return (Path.home() / fallback[folder_id]).resolve()

    def _allowed_roots(self) -> list[Path]:
        candidates = [self.workspace_dir]
        for folder_id in ("desktop", "documents", "downloads", "pictures", "videos", "music"):
            try:
                candidates.append(self._known_folder_path(folder_id))
            except (OSError, RuntimeError, ValueError):
                pass
        roots: list[Path] = []
        for item in candidates:
            try:
                resolved = item.expanduser().resolve()
            except OSError:
                continue
            if resolved not in roots:
                roots.append(resolved)
        return roots

    def resolve_mutable_path(self, raw_path: str) -> Path:
        """Resolve a new file/folder path, constrained to an approved user root."""
        if not isinstance(raw_path, str) or not raw_path.strip():
            raise WindowsControlError("Укажи путь для создания файла или папки.")
        candidate = Path(os.path.expandvars(raw_path.strip().strip('"'))).expanduser()
        if not candidate.is_absolute():
            candidate = self.workspace_dir / candidate
        try:
            resolved = candidate.resolve(strict=False)
        except (OSError, RuntimeError) as exc:
            raise WindowsControlError("Не удалось проверить путь.") from exc
        roots = self._allowed_roots()
        if not any(self._is_relative_to(resolved, root) for root in roots):
            raise WindowsControlError("Создание разрешено только в рабочей папке Олега и стандартных папках пользователя.")
        if resolved.suffix.casefold() in self.BLOCKED_EXTENSIONS:
            raise WindowsControlError("Создание исполняемых файлов и сценариев запрещено.")
        # Existing symlinked ancestors must not redirect writes outside an allowed root.
        parent = resolved.parent
        while not parent.exists() and parent != parent.parent:
            parent = parent.parent
        real_parent = parent.resolve(strict=True)
        if not any(self._is_relative_to(real_parent, root) for root in roots):
            raise WindowsControlError("Путь через ссылку выходит за пределы разрешённых каталогов.")
        return resolved

    def create_directory(self, raw_path: str) -> dict[str, Any]:
        self._require_windows()
        path = self.resolve_mutable_path(raw_path)
        if path.exists() and not path.is_dir():
            raise WindowsControlError("По указанному пути уже существует файл.")
        path.mkdir(parents=True, exist_ok=True)
        if not path.is_dir():
            raise WindowsControlError("Не удалось проверить создание папки.")
        return {"success": True, "path": str(path), "created": True}

    def write_text_file(self, raw_path: str, content: str, *, overwrite: bool = False) -> dict[str, Any]:
        self._require_windows()
        path = self.resolve_mutable_path(raw_path)
        if path.exists() and path.is_dir():
            raise WindowsControlError("По указанному пути находится папка, а не файл.")
        if not path.parent.is_dir():
            raise WindowsControlError("Родительская папка не существует. Сначала создай её.")
        if path.exists() and not overwrite:
            raise WindowsControlError("Файл уже существует. Для замены требуется overwrite=true.")
        data = content.encode("utf-8")
        if len(data) > 1_000_000:
            raise WindowsControlError("Размер текстового файла не должен превышать 1 МБ.")
        path.write_text(content, encoding="utf-8", newline="")
        if not path.is_file() or path.read_text(encoding="utf-8") != content:
            raise WindowsControlError("Не удалось подтвердить содержимое записанного файла.")
        return {"success": True, "path": str(path), "bytes_written": len(data), "verified": True}

    def resolve_openable_path(self, raw_path: str) -> Path:
        if not isinstance(raw_path, str) or not raw_path.strip():
            raise WindowsControlError("Укажи путь к существующему файлу или папке.")
        expanded = os.path.expandvars(raw_path.strip().strip('"'))
        candidate = Path(expanded).expanduser()
        if not candidate.is_absolute():
            candidate = self.workspace_dir / candidate
        try:
            resolved = candidate.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise WindowsControlError("Файл или папка не найдены.") from exc
        roots = self._allowed_roots()
        if not any(self._is_relative_to(resolved, root) for root in roots):
            raise WindowsControlError(
                "Доступ разрешён только к рабочей папке Олега, Рабочему столу, Документам, Загрузкам и пользовательским медиа-папкам."
            )
        if resolved.is_file() and resolved.suffix.casefold() in self.BLOCKED_EXTENSIONS:
            raise WindowsControlError("Запуск исполняемых файлов и сценариев через open_path запрещён.")
        return resolved

    @staticmethod
    def _is_relative_to(path: Path, root: Path) -> bool:
        try:
            path.relative_to(root)
            return True
        except ValueError:
            return False

    def open_path(self, raw_path: str) -> dict[str, Any]:
        self._require_windows()
        path = self.resolve_openable_path(raw_path)
        if self._startfile is None:
            raise WindowsControlError("Не найден системный обработчик открытия файлов Windows.")
        self._startfile(str(path))
        return {"success": True, "path": str(path), "kind": "folder" if path.is_dir() else "file"}

    def open_known_folder(self, folder_id: str) -> dict[str, Any]:
        if folder_id not in self.KNOWN_FOLDERS:
            raise WindowsControlError("Эта системная папка не входит в разрешённый список.")
        path = self._known_folder_path(folder_id)
        if folder_id == "workspace":
            path.mkdir(parents=True, exist_ok=True)
        if not path.exists() or not path.is_dir():
            raise WindowsControlError(f"Папка «{self.KNOWN_FOLDERS[folder_id]}» не найдена.")
        return self.open_path(str(path))

    def open_url(self, url: str) -> dict[str, Any]:
        self._require_windows()
        if not isinstance(url, str) or len(url) > 2048:
            raise WindowsControlError("Некорректный адрес страницы.")
        parsed = urlparse(url.strip())
        if parsed.scheme.casefold() not in {"http", "https"} or not parsed.hostname:
            raise WindowsControlError("Разрешено открывать только веб-адреса HTTP или HTTPS.")
        if parsed.username or parsed.password:
            raise WindowsControlError("Адреса со встроенными логином или паролем запрещены.")
        if any(ord(ch) < 32 for ch in url):
            raise WindowsControlError("Адрес содержит недопустимые управляющие символы.")
        opened = self._browser_open(url, new=2)
        if not opened:
            raise WindowsControlError("Не удалось открыть страницу в браузере по умолчанию.")
        return {"success": True, "url": url}

    def _get_window_api(self) -> Any:
        if self._window_api is not None:
            return self._window_api
        self._require_windows()
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        enum_callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def enumerate_windows() -> list[dict[str, Any]]:
            records: list[dict[str, Any]] = []

            @enum_callback_type
            def callback(hwnd: int, _lparam: int) -> bool:
                if not user32.IsWindowVisible(hwnd):
                    return True
                length = user32.GetWindowTextLengthW(hwnd)
                if length <= 0:
                    return True
                buffer = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buffer, length + 1)
                title = buffer.value.strip()
                if not title:
                    return True
                process_id = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
                records.append({"title": title, "process_id": int(process_id.value), "handle": int(hwnd)})
                return True

            user32.EnumWindows(callback, 0)
            return records

        class Api:
            @staticmethod
            def list_windows() -> list[dict[str, Any]]:
                return enumerate_windows()

            @staticmethod
            def show_window(handle: int, command: int) -> bool:
                user32.ShowWindow(wintypes.HWND(handle), command)
                return bool(user32.IsWindow(wintypes.HWND(handle)))

            @staticmethod
            def set_foreground(handle: int) -> bool:
                user32.ShowWindow(wintypes.HWND(handle), 9)  # SW_RESTORE
                return bool(user32.SetForegroundWindow(wintypes.HWND(handle)))

        return Api

    def list_windows(self) -> dict[str, Any]:
        self._require_windows()
        windows = self._get_window_api().list_windows()
        # Do not expose raw handles to the model or conversation history.
        public = [{"title": item["title"], "process_id": item.get("process_id")} for item in windows[:50]]
        return {"count": len(public), "windows": public}

    def _find_window(self, title_contains: str) -> dict[str, Any]:
        query = (title_contains or "").strip().casefold()
        if len(query) < 2 or len(query) > 120:
            raise WindowsControlError("Укажи не менее двух символов из заголовка окна.")
        windows = self._get_window_api().list_windows()
        matches = [item for item in windows if query in item["title"].casefold()]
        if not matches:
            raise WindowsControlError(f"Не найдено открытое окно с текстом «{title_contains}».")
        if len(matches) > 1:
            titles = "; ".join(item["title"] for item in matches[:5])
            raise WindowsControlError(f"Найдено несколько окон. Уточни заголовок: {titles}")
        return matches[0]

    def focus_window(self, title_contains: str) -> dict[str, Any]:
        self._require_windows()
        window = self._find_window(title_contains)
        if not self._get_window_api().set_foreground(window["handle"]):
            raise WindowsControlError("Windows не разрешила переключить фокус на это окно.")
        return {"success": True, "title": window["title"]}

    def change_window_state(self, title_contains: str, state: str) -> dict[str, Any]:
        self._require_windows()
        commands = {"minimize": 6, "maximize": 3, "restore": 9}
        if state not in commands:
            raise WindowsControlError("Недопустимое состояние окна.")
        window = self._find_window(title_contains)
        if not self._get_window_api().show_window(window["handle"], commands[state]):
            raise WindowsControlError("Не удалось изменить состояние окна.")
        return {"success": True, "title": window["title"], "state": state}
