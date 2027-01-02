from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

# Immutable upstream revision; model SHA-256 is independently verified below.
BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/0ca208afc2a2ee102b1e961e72e0a7e4907be3d0/ru/ru_RU/dmitri/medium"
FILES = {
    "ru_RU-dmitri-medium.onnx": "9ed9941bac7373f2ec1be36627e0e71a349a59ca5522d4363fd50701db05193a",
    "ru_RU-dmitri-medium.onnx.json": None,
}
MAX_MODEL_BYTES = 512 * 1024 * 1024
MAX_CONFIG_BYTES = 1024 * 1024
_ALLOWED_DOWNLOAD_HOSTS = {"huggingface.co", "hf.co"}


class PiperDownloadError(RuntimeError):
    """Raised when a Piper voice asset cannot be safely downloaded or validated."""


def _is_allowed_download_url(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and (
        host in _ALLOWED_DOWNLOAD_HOSTS
        or host.endswith(".huggingface.co")
        or host.endswith(".hf.co")
    )


class _AllowlistedRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _is_allowed_download_url(newurl):
            raise PiperDownloadError("Piper asset redirected to an untrusted host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(
    url: str,
    destination: Path,
    *,
    expected_sha256: str | None = None,
    max_bytes: int = MAX_MODEL_BYTES,
) -> None:
    if not _is_allowed_download_url(url):
        raise PiperDownloadError("Piper asset URL must use HTTPS on an allowlisted host")
    if max_bytes <= 0:
        raise ValueError("max_bytes must be positive")

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".download")
    digest = hashlib.sha256()
    total = 0
    request = urllib.request.Request(url, headers={"User-Agent": "Oleg-Desktop/3.2"})
    opener = urllib.request.build_opener(_AllowlistedRedirectHandler())

    try:
        with opener.open(request, timeout=60) as response, temporary.open("wb") as output:
            declared_length = response.headers.get("Content-Length")
            if declared_length:
                try:
                    if int(declared_length) > max_bytes:
                        raise PiperDownloadError("Piper asset exceeds the configured size limit")
                except ValueError as exc:
                    raise PiperDownloadError("Invalid Content-Length for Piper asset") from exc
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise PiperDownloadError("Piper asset exceeds the configured size limit")
                digest.update(chunk)
                output.write(chunk)
            output.flush()
            os.fsync(output.fileno())

        if total == 0:
            raise PiperDownloadError("Piper asset download was empty")
        actual_sha256 = digest.hexdigest()
        if expected_sha256 and actual_sha256.lower() != expected_sha256.lower():
            raise PiperDownloadError("Piper asset SHA-256 verification failed")
        os.replace(temporary, destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def validate_voice_config(path: Path) -> dict:
    try:
        if path.stat().st_size <= 0 or path.stat().st_size > MAX_CONFIG_BYTES:
            raise PiperDownloadError("Piper voice config has an invalid size")
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise PiperDownloadError("Piper voice config is not valid UTF-8 JSON") from exc

    audio = config.get("audio") if isinstance(config, dict) else None
    sample_rate = audio.get("sample_rate") if isinstance(audio, dict) else None
    phoneme_map = config.get("phoneme_id_map") if isinstance(config, dict) else None
    if (
        not isinstance(sample_rate, int)
        or isinstance(sample_rate, bool)
        or not 8000 <= sample_rate <= 48000
        or not isinstance(config.get("phoneme_type"), str)
        or not isinstance(phoneme_map, dict)
        or not phoneme_map
    ):
        raise PiperDownloadError("Piper voice config is missing required audio/phoneme metadata")
    return config


def main() -> int:
    import os as _os

    root = Path(_os.getenv("LOCALAPPDATA", str(Path.home()))) / "OlegAssistant" / "models" / "piper"
    root.mkdir(parents=True, exist_ok=True)
    for name, expected_sha in FILES.items():
        target = root / name
        max_bytes = MAX_CONFIG_BYTES if name.endswith(".json") else MAX_MODEL_BYTES
        if not target.exists():
            print(f"Downloading {name}...")
            download(
                f"{BASE}/{name}",
                target,
                expected_sha256=expected_sha,
                max_bytes=max_bytes,
            )
        elif expected_sha:
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
            if digest != expected_sha:
                target.unlink(missing_ok=True)
                download(
                    f"{BASE}/{name}",
                    target,
                    expected_sha256=expected_sha,
                    max_bytes=max_bytes,
                )
        if name.endswith(".json"):
            try:
                validate_voice_config(target)
            except PiperDownloadError:
                target.unlink(missing_ok=True)
                raise
        print(f"Ready: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
