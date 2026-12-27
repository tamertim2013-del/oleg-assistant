from __future__ import annotations

import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import wave
from pathlib import Path
from uuid import uuid4


class SpeechOutputError(RuntimeError):
    """A recoverable local speech synthesis or playback error."""


class SpeechOutput:
    """Local RHVoice SAPI5 speech synthesis with Piper fallback and interruptible playback."""

    SILERO_SPEAKER = "ru_roman"

    def __init__(self, models_dir: Path) -> None:
        self.models_dir = Path(models_dir)
        self.model_path = self.models_dir / "ru_RU-dmitri-medium.onnx"
        self.silero_model_path = self.models_dir.parent / "silero" / "v5_cis_base.pt"
        self.data_dir = self.models_dir.parent.parent
        self._worker_path = Path(__file__).with_name("silero_tts_worker.py")
        self._voice = None
        self._stop_event = threading.Event()
        self._sapi_lock = threading.Lock()
        self._active_sapi_process: subprocess.Popen | None = None
        self.last_backend = ""
        self.last_voice = ""
        self.last_error = ""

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

    def _silero_python(self) -> Path | None:
        local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        candidates = [
            local / "OlegAssistant" / "tools" / "voice-python" / "Scripts" / "python.exe",
            local / "OlegAssistant" / "tools" / "video-python" / "Scripts" / "python.exe",
            Path(sys.executable) if not getattr(sys, "frozen", False) else Path(""),
            Path.home() / "AppData" / "Local" / "Programs" / "Python" / "Python312" / "python.exe",
        ]
        for candidate in candidates:
            if candidate and candidate.is_file():
                return candidate
        return None

    def _synthesize_silero(self, chunks: list[str]) -> Path:
        python = self._silero_python()
        if python is None:
            raise SpeechOutputError("Не найден Python 3.12 runtime с PyTorch для Silero.")
        if not self._worker_path.is_file():
            raise SpeechOutputError("Не найден локальный Silero worker в сборке Олега.")

        output_dir = self.data_dir / "voice" / "generated"
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"silero-{uuid4().hex}.wav"
        payload = {
            "model_path": str(self.silero_model_path),
            "output_path": str(output_path),
            "chunks": chunks,
            "speaker": os.environ.get("OLEG_SILERO_SPEAKER", self.SILERO_SPEAKER),
        }
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        try:
            result = subprocess.run(
                [str(python), str(self._worker_path)],
                input=json.dumps(payload, ensure_ascii=False),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=240,
                env=env,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired as exc:
            output_path.unlink(missing_ok=True)
            raise SpeechOutputError("Silero не завершил синтез за 4 минуты.") from exc
        except OSError as exc:
            output_path.unlink(missing_ok=True)
            raise SpeechOutputError(f"Не удалось запустить Silero runtime: {exc}") from exc

        if result.returncode != 0 or not output_path.is_file() or output_path.stat().st_size <= 44:
            output_path.unlink(missing_ok=True)
            detail = (result.stdout or result.stderr or "Нет подробностей от Silero.").strip()[-1200:]
            raise SpeechOutputError(f"Silero TTS завершился с ошибкой: {detail}")
        self.last_backend = "Silero v5 CIS Base · CPU"
        self.last_error = ""
        return output_path

    @staticmethod
    def _rhvoice_worker_script() -> str:
        return r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$utf8 = New-Object System.Text.UTF8Encoding($false)
[Console]::InputEncoding = $utf8
[Console]::OutputEncoding = $utf8
try {
    $payload = [Console]::In.ReadToEnd() | ConvertFrom-Json
    $voice = New-Object -ComObject SAPI.SpVoice
    $token = @($voice.GetVoices()) | Where-Object {
        $description = [string]$_.GetDescription()
        $tokenId = [string]$_.Id
        $language = [string]$_.GetAttribute('Language')
        (($description + ' ' + $tokenId) -match '(?i)RHVoice') -and
            ($language -match '(?i)(^|[;,\s])0?419([;,\s]|$)')
    } | Select-Object -First 1
    if ($null -eq $token) {
        throw 'Russian RHVoice SAPI5 voice not found (LCID 0419).'
    }
    $voice.Voice = $token
    $stream = New-Object -ComObject SAPI.SpFileStream
    try {
        $stream.Open([string]$payload.output_path, 3, $false)
        $voice.AudioOutputStream = $stream
        [void]$voice.Speak([string]$payload.text, 0)
    }
    finally {
        try { $stream.Close() } catch {}
    }
    Write-Output ('OK|' + $token.GetDescription())
}
catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
"""

    @staticmethod
    def _is_windows() -> bool:
        return os.name == "nt"

    def _synthesize_rhvoice_chunk(self, text: str, output_path: Path) -> str:
        if not self._is_windows():
            raise SpeechOutputError("RHVoice SAPI5 доступен только в Windows.")
        powershell = shutil.which("powershell.exe") or shutil.which("powershell")
        if not powershell:
            raise SpeechOutputError("Не найден Windows PowerShell для RHVoice SAPI5.")
        script = self._rhvoice_worker_script()
        encoded_script = base64.b64encode(script.encode("utf-16le")).decode("ascii")
        payload = json.dumps(
            {"text": text, "output_path": str(output_path)},
            ensure_ascii=False,
        )
        try:
            process = subprocess.Popen(
                [
                    powershell,
                    "-NoProfile",
                    "-NonInteractive",
                    "-STA",
                    "-EncodedCommand",
                    encoded_script,
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as exc:
            raise SpeechOutputError(f"Не удалось запустить RHVoice SAPI5: {exc}") from exc

        with self._sapi_lock:
            self._active_sapi_process = process
        try:
            try:
                stdout, stderr = process.communicate(input=payload, timeout=90)
            except subprocess.TimeoutExpired as exc:
                process.kill()
                process.communicate()
                raise SpeechOutputError("RHVoice SAPI5 не завершил синтез за 90 секунд.") from exc
        finally:
            with self._sapi_lock:
                if self._active_sapi_process is process:
                    self._active_sapi_process = None

        if self._stop_event.is_set():
            raise SpeechOutputError("Синтез RHVoice остановлен пользователем.")
        if process.returncode != 0 or not output_path.is_file() or output_path.stat().st_size <= 44:
            detail = (stderr or stdout or "Нет подробностей от RHVoice SAPI5.").strip()[-1200:]
            output_path.unlink(missing_ok=True)
            raise SpeechOutputError(f"RHVoice SAPI5 завершился с ошибкой: {detail}")
        marker = next((line for line in stdout.splitlines() if line.startswith("OK|")), "")
        return marker.partition("|")[2].strip() or "RHVoice"

    def _speak_rhvoice(self, chunks: list[str], sounddevice, numpy) -> None:
        with tempfile.TemporaryDirectory(prefix="oleg-rhvoice-") as temp_dir:
            for index, chunk in enumerate(chunks):
                if self._stop_event.is_set():
                    break
                output_path = Path(temp_dir) / f"rhvoice-{index:04d}.wav"
                try:
                    voice_name = self._synthesize_rhvoice_chunk(chunk, output_path)
                except SpeechOutputError as exc:
                    self.last_error = str(exc)
                    if self._stop_event.is_set():
                        break
                    self._speak_piper(chunks[index:], sounddevice, numpy)
                    return
                if self._stop_event.is_set():
                    break
                self._play_wav(output_path, sounddevice, numpy)
                self.last_backend = "RHVoice SAPI5"
                self.last_voice = voice_name
                self.last_error = ""

    def _load_voice(self):
        if self._voice is not None:
            return self._voice
        if not self.model_path.is_file() or not self.model_path.with_suffix(".onnx.json").is_file():
            raise SpeechOutputError(
                "Не найдена русская модель Piper. Запусти install_voice.bat для её загрузки."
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

    @staticmethod
    def _play_wav(path: Path, sounddevice, numpy) -> None:
        with wave.open(str(path), "rb") as wav_file:
            channels = wav_file.getnchannels()
            rate = wav_file.getframerate()
            width = wav_file.getsampwidth()
            frames = wav_file.readframes(wav_file.getnframes())
        if width == 2:
            audio = numpy.frombuffer(frames, dtype=numpy.int16)
        elif width == 4:
            audio = numpy.frombuffer(frames, dtype=numpy.int32)
        else:
            raise SpeechOutputError(f"Неподдерживаемый формат аудио: {width * 8} бит.")
        if channels > 1:
            audio = audio.reshape(-1, channels)
        sounddevice.play(audio, samplerate=rate)
        sounddevice.wait()

    def _speak_piper(self, chunks: list[str], sounddevice, numpy) -> None:
        voice = self._load_voice()
        for chunk in chunks:
            if self._stop_event.is_set():
                break
            buffer = io.BytesIO()
            with wave.open(buffer, "wb") as wav_file:
                voice.synthesize_wav(chunk, wav_file)
            buffer.seek(0)
            with wave.open(buffer, "rb") as wav_file:
                channels = wav_file.getnchannels()
                rate = wav_file.getframerate()
                width = wav_file.getsampwidth()
                frames = wav_file.readframes(wav_file.getnframes())
            if width == 2:
                audio = numpy.frombuffer(frames, dtype=numpy.int16)
            elif width == 4:
                audio = numpy.frombuffer(frames, dtype=numpy.int32)
            else:
                raise SpeechOutputError(f"Неподдерживаемый формат аудио Piper: {width * 8} бит.")
            if channels > 1:
                audio = audio.reshape(-1, channels)
            sounddevice.play(audio, samplerate=rate)
            sounddevice.wait()
        self.last_backend = "Piper · CPU"

    def stop(self) -> None:
        self._stop_event.set()
        with self._sapi_lock:
            process = self._active_sapi_process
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
        try:
            import numpy as np
            import sounddevice as sd
        except ImportError as exc:
            raise SpeechOutputError(
                "Для воспроизведения речи не установлен sounddevice. Запусти install_voice.bat."
            ) from exc
        self._stop_event.clear()
        chunks = self._chunks(cleaned)
        try:
            self._speak_rhvoice(chunks, sd, np)
        except SpeechOutputError:
            raise
        except Exception as exc:
            raise SpeechOutputError(f"Ошибка синтеза или воспроизведения речи: {exc}") from exc
