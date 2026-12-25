from __future__ import annotations
import shutil, subprocess
from pathlib import Path
from urllib.parse import urlparse

class MediaDownloadError(RuntimeError): pass

class YtDlpSkill:
    """Safe yt-dlp wrapper. Uses argument arrays, never a shell; user owns URL selection."""
    def __init__(self, output_dir: Path): self.output_dir = Path(output_dir).resolve()
    def download(self, url: str) -> dict:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password:
            raise MediaDownloadError("Разрешены только корректные HTTP(S)-ссылки без встроенных учётных данных.")
        exe = shutil.which("yt-dlp")
        if not exe: raise MediaDownloadError("yt-dlp не найден. Установи его по инструкции docs/INTEGRATIONS_RU.md.")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        template = str(self.output_dir / "%(title).150B [%(id)s].%(ext)s")
        cmd = [exe, "--no-playlist", "--restrict-filenames", "--windows-filenames", "-o", template, url]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=3600, shell=False)
        if result.returncode:
            raise MediaDownloadError((result.stderr or result.stdout or "Ошибка yt-dlp")[-3000:])
        return {"status": "success", "output_dir": str(self.output_dir), "log": (result.stdout or "")[-3000:]}
