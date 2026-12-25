from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path

BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main/ru/ru_RU/dmitri/medium"
FILES = {
    "ru_RU-dmitri-medium.onnx": "9ed9941bac7373f2ec1be36627e0e71a349a59ca5522d4363fd50701db05193a",
    "ru_RU-dmitri-medium.onnx.json": None,
}


def download(url: str, destination: Path) -> None:
    temporary = destination.with_suffix(destination.suffix + ".download")
    request = urllib.request.Request(url, headers={"User-Agent": "Oleg-Desktop/3.2"})
    with urllib.request.urlopen(request, timeout=60) as response, temporary.open("wb") as output:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            output.write(chunk)
    temporary.replace(destination)


def main() -> int:
    import os
    root = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "OlegAssistant" / "models" / "piper"
    root.mkdir(parents=True, exist_ok=True)
    for name, expected_sha in FILES.items():
        target = root / name
        if not target.exists():
            print(f"Downloading {name}...")
            download(f"{BASE}/{name}", target)
        if expected_sha:
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
            if digest != expected_sha:
                target.unlink(missing_ok=True)
                raise RuntimeError(f"SHA-256 verification failed for {name}")
        print(f"Ready: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
