from __future__ import annotations

import base64
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import wave
from pathlib import Path
from typing import Any


class SpeechOutputError(RuntimeError):
    """A recoverable local speech synthesis or playback error."""


class SpeechOutput:
    """Local Russian speech output: RHVoice through Windows SAPI5, then Piper.

    RHVoice is intentionally consumed as an independently installed SAPI5 voice.
    Oleg does not bundle or link the GPL-licensed RHVoice runtime.
    """

    def __init__(self, models_dir: Path) -> None:
        self.models_dir = Path(models_dir)
        self.model_path = self.models_dir / "ru_RU-dmitri-medium.onnx"
        self._voice = None
        self._stop_event = threading.Event()
        self._process_lock = threading.RLock()
        self._active_process: subprocess.Popen[bytes] | None = None
        self.last_backend = "not_started"
        self.last_voice = ""
        self.last_fallback_reason = ""

    @staticmethod
    def _clean_text(text: str) -> str:
        value = str(text or "")
        value = re.sub(r"```.*?```", " Кодовый блок пропущен. ", value, flags=re.S)
        value = re.sub(r"`([^`]+)`", r"\1", value)
        value = re.sub(r"!\[([^]]*)\]\([^)]*\)", r"\1", value)
        value = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", value)
        value = re.sub(r"https?://\S+", "ссылка", value)
        value = re.sub(r"[*_>#~]", "", value)
        return re.sub(r"\s+", " ", value).strip()

    @staticmethod
    def _chunks(text: str, limit: int = 420) -> list[str]:
        sentences = re.split(r"(?<=[.!?…])\s+", text)
        chunks: list[str] = []
        current = ""
        for sentence in sentences:
            if not sentence:
                continue
            while len(sentence) > limit:
                cut = sentence.rfind(" ", 0, limit)
                if cut < limit // 2:
                    cut = limit
                piece, sentence = sentence[:cut].strip(), sentence[cut:].strip()
                if current:
                    chunks.append(current)
                    current = ""
                if piece:
                    chunks.append(piece)
            candidate = f"{current} {sentence}".strip()
            if len(candidate) > limit and current:
                chunks.append(current)
                current = sentence
            else:
                current = candidate
        if current:
            chunks.append(current)
        return chunks

    @staticmethod
    def _is_windows() -> bool:
        return os.name == "nt"

    @staticmethod
    def _rhvoice_powershell_script() -> str:
        # Text and output path arrive as JSON over stdin. They are never interpolated
        # into PowerShell source or a command-line expression.
        return r"""
$ErrorActionPreference = 'Stop'
$payload = [Console]::In.ReadToEnd() | ConvertFrom-Json
$voice = New-Object -ComObject SAPI.SpVoice
$tokens = @($voice.GetVoices())
$token = $tokens | Where-Object { $_.GetDescription() -match 'RHVoice' } | Select-Object -First 1
if ($null -eq $token) {
    [Console]::Error.WriteLine('No installed RHVoice SAPI5 voice was found.')
    exit 21
}
$stream = New-Object -ComObject SAPI.SpFileStream
try {
    $stream.Open([string]$payload.output_path, 3, $false)
    $voice.Voice = $token
    $voice.AudioOutputStream = $stream
    [void]$voice.Speak([string]$payload.text)
    $stream.Close()
    [Console]::Out.Write($token.GetDescription())
}
finally {
    try { $stream.Close() } catch {}
}
"""

    def _synthesize_rhvoice_chunk(self, text: str, output_path: Path) -> str:
        if not self._is_windows():
            raise SpeechOutputError("RHVoice SAPI5 доступен только в Windows.")
        powershell = shutil.which("powershell.exe") or shutil.which("powershell")
        if not powershell:
            raise SpeechOutputError("Не найден Windows PowerShell для RHVoice SAPI5.")

        encoded_script = base64.b64encode(
            self._rhvoice_powershell_script().encode("utf-16le")
        ).decode("ascii")
        command = [
            powershell, "-NoLogo", "-NoProfile", "-NonInteractive",
            "-EncodedCommand", encoded_script,
        ]
        payload = json.dumps(
            {"text": text, "output_path": str(output_path)},
            ensure_ascii=False,
        ).encode("utf-8")
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                shell=False,
                close_fds=True,
                creationflags=creationflags,
            )
        except OSError as exc:
            raise SpeechOutputError(f"Не удалось запустить RHVoice SAPI5: {exc}") from exc

        with self._process_lock:
            if self._stop_event.is_set():
                process.terminate()
            self._active_process = process
        try:
            try:
                stdout, stderr = process.communicate(input=payload, timeout=180)
            except subprocess.TimeoutExpired:
                process.kill()
                stdout, stderr = process.communicate()
                raise SpeechOutputError("RHVoice SAPI5 превысил лимит синтеза 180 секунд.")
        finally:
            with self._process_lock:
                if self._active_process is process:
                    self._active_process = None

        if self._stop_event.is_set():
            return ""
        if process.returncode != 0:
            detail = (stderr or stdout).decode("utf-8", errors="replace").strip()
            raise SpeechOutputError(
                f"RHVoice SAPI5 завершился с кодом {process.returncode}: {detail[:500]}"
            )
        if not output_path.is_file() or output_path.stat().st_size <= 44:
            raise SpeechOutputError("RHVoice SAPI5 не создал корректный WAV-файл.")
        return stdout.decode("utf-8", errors="replace").strip()

    def _load_voice(self):
        if self._voice is not None:
            return self._voice
        if not self.model_path.is_file() or not self.model_path.with_suffix(".onnx.json").is_file():
            raise SpeechOutputError(
                "Не найдена русская модель Piper. Установи голос Piper Dmitri для резервного режима."
            )
        try:
            try:
                from piper_tts import PiperVoice
            except ImportError:
                from piper import PiperVoice  # compatibility with Piper 1.8.x
            self._voice = PiperVoice.load(str(self.model_path))
            return self._voice
        except Exception as exc:
            raise SpeechOutputError(f"Не удалось загрузить голос Piper: {exc}") from exc

    def _synthesize_piper_chunk(self, text: str) -> bytes:
        voice = self._load_voice()
        buffer = io.BytesIO()
        try:
            with wave.open(buffer, "wb") as wav_file:
                voice.synthesize_wav(text, wav_file)
        except Exception as exc:
            raise SpeechOutputError(f"Ошибка синтеза Piper: {exc}") from exc
        return buffer.getvalue()

    @staticmethod
    def _play_wav(audio_bytes: bytes) -> None:
        try:
            import numpy as np
            import sounddevice as sd
        except ImportError as exc:
            raise SpeechOutputError(
                "Для воспроизведения речи не установлен sounddevice. Запусти install_voice.bat."
            ) from exc
        try:
            with wave.open(io.BytesIO(audio_bytes), "rb") as wav_file:
                channels = wav_file.getnchannels()
                rate = wav_file.getframerate()
                width = wav_file.getsampwidth()
                frames = wav_file.readframes(wav_file.getnframes())
            if width == 2:
                audio = np.frombuffer(frames, dtype=np.int16)
            elif width == 4:
                audio = np.frombuffer(frames, dtype=np.int32)
            else:
                raise SpeechOutputError(f"Неподдерживаемый формат WAV: {width * 8} бит.")
            if channels > 1:
                audio = audio.reshape(-1, channels)
            sd.play(audio, samplerate=rate)
            sd.wait()
        except SpeechOutputError:
            raise
        except Exception as exc:
            raise SpeechOutputError(f"Ошибка воспроизведения речи: {exc}") from exc

    def stop(self) -> None:
        self._stop_event.set()
        with self._process_lock:
            process = self._active_process
        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except OSError:
                pass
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass

    def speak(self, text: str) -> None:
        cleaned = self._clean_text(text)
        if not cleaned:
            return
        self._stop_event.clear()
        self.last_backend = "not_started"
        self.last_voice = ""
        self.last_fallback_reason = ""
        rhvoice_available = self._is_windows()

        try:
            with tempfile.TemporaryDirectory(prefix="oleg-rhvoice-") as temp_dir:
                for index, chunk in enumerate(self._chunks(cleaned)):
                    if self._stop_event.is_set():
                        break
                    audio_bytes: bytes
                    if rhvoice_available:
                        wav_path = Path(temp_dir) / f"rhvoice-{index:04d}.wav"
                        try:
                            voice_name = self._synthesize_rhvoice_chunk(chunk, wav_path)
                            if self._stop_event.is_set():
                                break
                            audio_bytes = wav_path.read_bytes()
                            self.last_backend = "RHVoice SAPI5"
                            self.last_voice = voice_name or self.last_voice
                        except Exception as exc:
                            if self._stop_event.is_set():
                                break
                            rhvoice_available = False
                            self.last_fallback_reason = str(exc)[:500]
                            audio_bytes = self._synthesize_piper_chunk(chunk)
                            self.last_backend = "Piper fallback"
                    else:
                        audio_bytes = self._synthesize_piper_chunk(chunk)
                        self.last_backend = "Piper fallback"
                        if not self.last_fallback_reason:
                            self.last_fallback_reason = "RHVoice SAPI5 доступен только в Windows."
                    if self._stop_event.is_set():
                        break
                    self._play_wav(audio_bytes)
        finally:
            # Leave the stop flag set only when stop() was called during playback.
            # The next speak() call resets it before starting a new utterance.
            pass
