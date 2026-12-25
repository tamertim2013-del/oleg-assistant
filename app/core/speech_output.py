from __future__ import annotations

import io
import re
import threading
import wave
from pathlib import Path


class SpeechOutputError(RuntimeError):
    """A recoverable local speech synthesis or playback error."""


class SpeechOutput:
    """Offline Piper speech synthesis with interruptible local playback."""

    def __init__(self, models_dir: Path) -> None:
        self.models_dir = Path(models_dir)
        self.model_path = self.models_dir / "ru_RU-dmitri-medium.onnx"
        self._voice = None
        self._stop_event = threading.Event()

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

    def stop(self) -> None:
        self._stop_event.set()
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
        voice = self._load_voice()
        try:
            for chunk in self._chunks(cleaned):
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
                    audio = np.frombuffer(frames, dtype=np.int16)
                elif width == 4:
                    audio = np.frombuffer(frames, dtype=np.int32)
                else:
                    raise SpeechOutputError(f"Неподдерживаемый формат аудио Piper: {width * 8} бит.")
                if channels > 1:
                    audio = audio.reshape(-1, channels)
                sd.play(audio, samplerate=rate)
                sd.wait()
        except SpeechOutputError:
            raise
        except Exception as exc:
            raise SpeechOutputError(f"Ошибка синтеза или воспроизведения речи: {exc}") from exc
