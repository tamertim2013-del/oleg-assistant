from __future__ import annotations

"""Isolated Silero v5 CIS Base CPU worker for Oleg's Windows voice output.

The model is downloaded only from the official Silero model host and cached in
Oleg's local data directory. No text or audio is sent to a remote service.
"""

import hashlib
import json
import os
import sys
import urllib.request
import wave
from pathlib import Path

MODEL_URL = "https://models.silero.ai/models/tts/ru/v5_cis_base.pt"
SAMPLE_RATE = 24_000


def _ensure_model(model_path: Path) -> str:
    model_path.parent.mkdir(parents=True, exist_ok=True)
    if not model_path.is_file() or model_path.stat().st_size < 1_000_000:
        temporary = model_path.with_suffix(model_path.suffix + ".download")
        temporary.unlink(missing_ok=True)
        request = urllib.request.Request(MODEL_URL, headers={"User-Agent": "OlegAssistant/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response, temporary.open("wb") as target:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    target.write(chunk)
            if temporary.stat().st_size < 1_000_000:
                raise RuntimeError("Silero model download is unexpectedly small")
            temporary.replace(model_path)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
    digest = hashlib.sha256()
    with model_path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    if len(sys.argv) > 1:
        payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    else:
        payload = json.loads(sys.stdin.read() or "{}")
    model_path = Path(payload["model_path"])
    output_path = Path(payload["output_path"])
    chunks = [str(item).strip() for item in payload.get("chunks", []) if str(item).strip()]
    speaker = str(payload.get("speaker") or "ru_roman")
    if not chunks:
        raise ValueError("No speech text was provided")

    import numpy as np
    import torch

    torch.set_num_threads(max(1, min(4, os.cpu_count() or 1)))
    torch.set_grad_enabled(False)
    model_sha256 = _ensure_model(model_path)
    model = torch.package.PackageImporter(str(model_path)).load_pickle("tts_models", "model")
    model.to(torch.device("cpu"))

    silence = np.zeros(int(SAMPLE_RATE * 0.18), dtype=np.float32)
    pieces = []
    for index, chunk in enumerate(chunks):
        audio = model.apply_tts(text=chunk, speaker=speaker, sample_rate=SAMPLE_RATE)
        if hasattr(audio, "detach"):
            audio = audio.detach().cpu().numpy()
        audio = np.asarray(audio, dtype=np.float32).reshape(-1)
        if audio.size == 0:
            raise RuntimeError(f"Silero returned empty audio for chunk {index + 1}")
        pieces.append(np.clip(audio, -1.0, 1.0))
        if index + 1 < len(chunks):
            pieces.append(silence)

    result = np.concatenate(pieces)
    pcm = (result * 32767.0).astype(np.int16)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(SAMPLE_RATE)
        wav_file.writeframes(pcm.tobytes())

    print(json.dumps({
        "ok": True,
        "backend": "Silero v5 CIS Base · CPU",
        "speaker": speaker,
        "sample_rate": SAMPLE_RATE,
        "duration_seconds": round(len(pcm) / SAMPLE_RATE, 3),
        "model_sha256": model_sha256,
        "output_path": str(output_path),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
        raise SystemExit(1)
