from __future__ import annotations

import base64
import json
import math
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any


class PhotoshopEngineError(RuntimeError):
    """A recoverable Photoshop automation error."""


class PhotoshopEngine:
    """Bounded Windows Photoshop COM adapter; never accepts arbitrary user scripts."""

    def __init__(self, workspace_dir: str | Path, timeout: int = 45) -> None:
        self.workspace_dir = Path(workspace_dir).expanduser().resolve()
        self.timeout = max(5, min(int(timeout), 120))

    @staticmethod
    def _number(value: Any, field: str, minimum: float, maximum: float) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise PhotoshopEngineError(f"{field} должен быть числом.")
        try:
            number = float(value)
        except (OverflowError, TypeError, ValueError) as exc:
            raise PhotoshopEngineError(f"{field} вне допустимого диапазона.") from exc
        if not math.isfinite(number) or not minimum <= number <= maximum:
            raise PhotoshopEngineError(f"{field} должен находиться в диапазоне {minimum:g}–{maximum:g}.")
        return number

    @staticmethod
    def _powershell_script() -> str:
        return r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$utf8 = New-Object System.Text.UTF8Encoding($false)
[Console]::InputEncoding = $utf8
[Console]::OutputEncoding = $utf8
try {
    $payload = [Console]::In.ReadToEnd() | ConvertFrom-Json
    $app = New-Object -ComObject Photoshop.Application
    $app.Visible = $true
    $result = $app.DoJavaScript([string]$payload.script)
    [Console]::Out.Write([string]$result)
}
catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
"""

    def _run_js(self, script: str) -> str:
        if os.name != "nt":
            raise PhotoshopEngineError("Photoshop COM automation доступна только в Windows.")
        powershell = shutil.which("powershell.exe") or shutil.which("powershell")
        if not powershell:
            raise PhotoshopEngineError("Windows PowerShell не найден.")
        encoded = base64.b64encode(self._powershell_script().encode("utf-16le")).decode("ascii")
        payload = json.dumps({"script": script}, ensure_ascii=False)
        try:
            result = subprocess.run(
                [powershell, "-NoProfile", "-NonInteractive", "-STA", "-EncodedCommand", encoded],
                input=payload, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=self.timeout, check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired as exc:
            raise PhotoshopEngineError("Photoshop не ответил в установленный лимит времени.") from exc
        except OSError as exc:
            raise PhotoshopEngineError(f"Не удалось запустить Photoshop automation: {exc}") from exc
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "Нет подробностей от Photoshop.").strip()[-1000:]
            raise PhotoshopEngineError(detail)
        return (result.stdout or "").strip()

    @staticmethod
    def _parse_result(raw: str) -> dict[str, Any]:
        try:
            value = json.loads(raw)
        except (TypeError, ValueError) as exc:
            raise PhotoshopEngineError("Photoshop вернул некорректный ответ.") from exc
        if not isinstance(value, dict):
            raise PhotoshopEngineError("Photoshop вернул ответ неожиданного формата.")
        return value

    def status(self) -> dict[str, Any]:
        script = (
            "JSON.stringify({version:app.version,documents:app.documents.length,"
            "activeDocument:app.documents.length?app.activeDocument.name:null})"
        )
        return self._parse_result(self._run_js(script))

    def create_document(self, name: str, width: Any, height: Any, resolution: Any = 300) -> dict[str, Any]:
        title = str(name or "").strip()
        if not title or len(title) > 120:
            raise PhotoshopEngineError("Название документа должно содержать от 1 до 120 символов.")
        w = self._number(width, "width", 1, 12000)
        h = self._number(height, "height", 1, 12000)
        dpi = self._number(resolution, "resolution", 72, 600)
        script = (
            "var d=app.documents.add(" + str(w) + "," + str(h) + "," + str(dpi) + ","
            + json.dumps(title, ensure_ascii=False) +
            ",NewDocumentMode.RGB,DocumentFill.WHITE);"
            "JSON.stringify({name:d.name,width:d.width.as('px'),height:d.height.as('px')})"
        )
        return self._parse_result(self._run_js(script))

    def add_text_layer(self, name: str, text: str, font_size: Any = 24) -> dict[str, Any]:
        title, content = str(name or "").strip(), str(text or "")
        if not title or len(title) > 120:
            raise PhotoshopEngineError("Название слоя должно содержать от 1 до 120 символов.")
        if not content.strip() or len(content) > 10000:
            raise PhotoshopEngineError("Текст слоя должен содержать от 1 до 10000 символов.")
        size = self._number(font_size, "font_size", 1, 512)
        script = (
            "var d=app.activeDocument;var l=d.artLayers.add();l.kind=LayerKind.TEXT;"
            "l.name=" + json.dumps(title, ensure_ascii=False) + ";"
            "l.textItem.contents=" + json.dumps(content, ensure_ascii=False) + ";"
            "l.textItem.size=" + str(size) + ";"
            "JSON.stringify({name:l.name,kind:'text',fontSize:l.textItem.size.as('pt')})"
        )
        return self._parse_result(self._run_js(script))

    def _resolve_save_path(self, destination: str | Path) -> Path:
        raw = Path(destination).expanduser()
        if raw.suffix.lower() != ".psd":
            raise PhotoshopEngineError("На этом этапе разрешено сохранение только в формате .psd.")
        try:
            root = self.workspace_dir.resolve(strict=True)
            parent = raw.parent.resolve(strict=True)
            target = parent / raw.name
        except OSError as exc:
            raise PhotoshopEngineError("Папка сохранения должна существовать внутри рабочей папки Олега.") from exc
        if not parent.is_relative_to(root) or not target.resolve(strict=False).is_relative_to(root):
            raise PhotoshopEngineError("Сохранение разрешено только внутри рабочей папки Олега.")
        if target.exists():
            raise PhotoshopEngineError("Файл уже существует. Выберите новое имя, чтобы не перезаписать документ.")
        return target

    def save_document(self, destination: str | Path) -> dict[str, Any]:
        target = self._resolve_save_path(destination)
        script = (
            "var d=app.activeDocument;var f=new File(" + json.dumps(str(target), ensure_ascii=False) + ");"
            "var o=new PhotoshopSaveOptions();o.layers=true;d.saveAs(f,o,true,Extension.LOWERCASE);"
            "JSON.stringify({saved:true,name:d.name})"
        )
        result = self._parse_result(self._run_js(script))
        result["path"] = str(target)
        return result
