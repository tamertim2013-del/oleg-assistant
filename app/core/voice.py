from __future__ import annotations

import math
import threading
import time
import wave
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4



class VoiceError(RuntimeError):
    """User-facing error from the local voice subsystem."""


def normalize_microphone_rms(rms: float) -> float:
    """Convert normalized int16 RMS (0..1) to a noise-gated visual level (0..1)."""
    try:
        value = float(rms)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(value) or value <= 0.006:
        return 0.0
    return max(0.0, min(1.0, (value - 0.006) / 0.115))


class MicrophoneRecorder:
    """Small push-to-talk recorder. Audio remains local and is written to a temp WAV."""

    SAMPLE_RATE = 16_000
    CHANNELS = 1
    MAX_SECONDS = 180

    def __init__(self, audio_dir: Path, level_callback: Callable[[float], None] | None = None) -> None:
        self.audio_dir = audio_dir
        # Called from PortAudio's callback thread. In the GUI, pass a Qt signal's emit method.
        self.level_callback = level_callback
        self._stream: Any | None = None
        self._sounddevice: Any | None = None
        self._input_sample_rate = self.SAMPLE_RATE
        self._chunks: list[bytes] = []
        self._lock = threading.Lock()
        self._frame_count = 0
        self._limit_reached = False
        self._recording_started_at = 0.0
        self._speech_started_at: float | None = None
        self._last_voice_activity_at: float | None = None
        self.last_recording_info: dict[str, float | int] = {}

    @property
    def is_recording(self) -> bool:
        return self._stream is not None

    @property
    def limit_reached(self) -> bool:
        return self._limit_reached

    def should_auto_stop_after_silence(
        self, silence_seconds: float = 1.25, minimum_speech_seconds: float = 0.45,
    ) -> bool:
        """Return true after a detected utterance followed by a quiet pause."""
        if not self.is_recording or self._speech_started_at is None or self._last_voice_activity_at is None:
            return False
        now = time.monotonic()
        voiced_for = self._last_voice_activity_at - self._speech_started_at
        return voiced_for >= minimum_speech_seconds and (now - self._last_voice_activity_at) >= silence_seconds

    def start(self) -> None:
        if self.is_recording:
            raise VoiceError("Запись уже выполняется.")
        try:
            import sounddevice as sd
        except ImportError as exc:
            raise VoiceError(
                "Не установлен аудиомодуль. Закрой Олега и запусти install_voice.bat."
            ) from exc

        self._sounddevice = sd
        self._chunks = []
        self._frame_count = 0
        self._limit_reached = False
        self._recording_started_at = time.monotonic()
        self._speech_started_at = None
        self._last_voice_activity_at = None
        self.audio_dir.mkdir(parents=True, exist_ok=True)
        try:
            device_info = sd.query_devices(kind="input")
            self._input_sample_rate = int(device_info.get("default_samplerate") or self.SAMPLE_RATE)
        except Exception:
            self._input_sample_rate = self.SAMPLE_RATE

        def callback(indata, frames, time_info, status) -> None:  # PortAudio callback signature
            raw = indata.tobytes()
            # Compute a lightweight RMS envelope for the visualizer. The value is normalized
            # and noise-gated; it never stores or transmits additional audio.
            try:
                import numpy as np
                samples = np.asarray(indata)[::4].astype(np.float32, copy=False)
                rms = float(np.sqrt(np.mean(samples * samples))) / 32768.0 if samples.size else 0.0
                level = normalize_microphone_rms(rms)
                if level >= 0.045:
                    now = time.monotonic()
                    if self._speech_started_at is None:
                        self._speech_started_at = now
                    self._last_voice_activity_at = now
                if self.level_callback is not None:
                    self.level_callback(level)
            except Exception:
                # Visualization must never interrupt audio capture.
                pass
            with self._lock:
                remaining = self._input_sample_rate * self.MAX_SECONDS - self._frame_count
                if remaining <= 0:
                    self._limit_reached = True
                    raise sd.CallbackStop
                accepted_frames = min(frames, remaining)
                bytes_per_frame = 2 * self.CHANNELS  # int16 PCM
                self._chunks.append(raw[: accepted_frames * bytes_per_frame])
                self._frame_count += accepted_frames
                if accepted_frames < frames or self._frame_count >= self._input_sample_rate * self.MAX_SECONDS:
                    self._limit_reached = True
                    raise sd.CallbackStop

        try:
            self._stream = sd.InputStream(
                samplerate=self._input_sample_rate,
                channels=self.CHANNELS,
                dtype="int16",
                callback=callback,
                blocksize=0,
            )
            self._stream.start()
        except Exception as exc:
            self._stream = None
            self._sounddevice = None
            raise VoiceError(
                "Не удалось открыть микрофон. Проверь разрешение Windows для микрофона "
                f"и устройство записи. Подробности: {exc}"
            ) from exc

    def stop(self) -> Path:
        if self._stream is None:
            raise VoiceError("Сейчас запись не выполняется.")
        stream = self._stream
        self._stream = None
        try:
            try:
                stream.stop()
            except Exception:
                # The maximum-duration callback may already have stopped PortAudio.
                pass
            stream.close()
        finally:
            with self._lock:
                chunks = list(self._chunks)
                self._chunks.clear()
            self._sounddevice = None

        if self.level_callback is not None:
            try:
                self.level_callback(0.0)
            except Exception:
                pass
        pcm = b"".join(chunks)
        if not pcm:
            raise VoiceError("Микрофон не записал звук. Проверь устройство ввода и попробуй ещё раз.")
        # Preserve the microphone's native sample rate. faster-whisper/PyAV
        # performs the final high-quality resampling to 16 kHz while decoding.
        # The previous audioop.ratecv path downsampled first with a simple
        # interpolator and then PyAV decoded the already-resampled WAV again.
        output = self.audio_dir / f"recording-{uuid4().hex}.wav"
        try:
            with wave.open(str(output), "wb") as wav_file:
                wav_file.setnchannels(self.CHANNELS)
                wav_file.setsampwidth(2)
                wav_file.setframerate(self._input_sample_rate)
                wav_file.writeframes(pcm)
            self.last_recording_info = {
                "sample_rate": self._input_sample_rate,
                "frames": self._frame_count,
                "duration_seconds": self._frame_count / self._input_sample_rate,
            }
        except Exception:
            output.unlink(missing_ok=True)
            raise
        return output

    def abort(self) -> None:
        if self._stream is None:
            return
        stream = self._stream
        self._stream = None
        try:
            stream.stop()
        except Exception:
            pass
        try:
            stream.close()
        except Exception:
            pass
        self._sounddevice = None
        if self.level_callback is not None:
            try:
                self.level_callback(0.0)
            except Exception:
                pass
        with self._lock:
            self._chunks.clear()
            self._frame_count = 0
        self._speech_started_at = None
        self._last_voice_activity_at = None


class SpeechToText:
    """GigaAM v4 primary recognizer with Whisper Small as an automatic fallback."""

    PRIMARY_BACKEND = "gigaam"
    FALLBACK_BACKEND = "whisper-small"
    GIGAAM_MODEL_ID = "gigaam-v4-e2e-ctc"
    # Vocabulary hints improve recognition of names and product/tool terms in the
    # Whisper fallback. GigaAM's current ONNX wrapper does not expose hotwords.
    HOTWORDS = ("Олег", "Фигма", "Figma", "Ollama", "OpenJarvis", "yt-dlp", "AutoClip", "Postiz")

    def __init__(self, model_dir: Path) -> None:
        # Keep each recognizer in its own stable directory under the user's data folder.
        self.model_dir = model_dir
        self.gigaam_dir = model_dir / "gigaam-v4-e2e-ctc"
        self.whisper_dir = model_dir / "whisper"
        self._gigaam_model = None
        self._whisper_model = None
        self._whisper_model_name: str | None = None
        self._lock = threading.Lock()
        self.last_info: dict[str, Any] = {}

    @staticmethod
    def _audio_info(wav_path: Path) -> dict[str, Any]:
        with wave.open(str(wav_path), "rb") as audio_file:
            sample_rate = audio_file.getframerate()
            frames = audio_file.getnframes()
            duration = frames / max(1, sample_rate)
        return {
            "source_sample_rate": sample_rate,
            "duration_seconds": duration,
            "language": "ru",
        }

    @staticmethod
    def _normalize_gigaam_result(result: Any) -> str:
        """Normalize onnx-asr's string or result-object response to plain text."""
        if result is None:
            return ""
        if isinstance(result, str):
            return result.strip()
        if hasattr(result, "text"):
            return str(result.text or "").strip()
        if isinstance(result, (list, tuple)):
            fragments: list[str] = []
            for item in result:
                if isinstance(item, str):
                    value = item
                else:
                    value = getattr(item, "text", item)
                value = str(value or "").strip()
                if value:
                    fragments.append(value)
            return " ".join(fragments).strip()
        return str(result).strip()

    def _load_gigaam(self):
        if self._gigaam_model is not None:
            return self._gigaam_model
        try:
            import onnx_asr
        except ImportError as exc:
            raise VoiceError(
                "Не установлен onnx-asr для GigaAM v4. Закрой Олега и запусти install_voice.bat."
            ) from exc

        self.model_dir.mkdir(parents=True, exist_ok=True)
        # onnx-asr downloads the quantized model to this path on first use and
        # loads it from the same directory on subsequent runs.
        try:
            self._gigaam_model = onnx_asr.load_model(
                self.GIGAAM_MODEL_ID,
                path=str(self.gigaam_dir),
                quantization="int8",
                providers=["CPUExecutionProvider"],
            )
        except Exception as exc:
            raise VoiceError(
                "Не удалось загрузить GigaAM v4. При первом запуске требуется интернет "
                "для загрузки модели из Hugging Face; после загрузки распознавание локальное. "
                f"Подробности: {exc}"
            ) from exc
        return self._gigaam_model

    def _transcribe_gigaam(self, wav_path: Path) -> str:
        model = self._load_gigaam()
        try:
            result = model.recognize(str(wav_path))
            text = self._normalize_gigaam_result(result)
        except Exception as exc:
            raise VoiceError(f"Ошибка GigaAM v4: {exc}") from exc
        if not text:
            raise VoiceError("GigaAM v4 не вернул распознанный текст.")
        self.last_info = {
            **self._audio_info(wav_path),
            "backend": "GigaAM v4 E2E CTC INT8",
            "model": self.GIGAAM_MODEL_ID,
            "fallback_used": False,
            "fallback_reason": None,
        }
        return text

    def _transcribe_whisper(self, wav_path: Path, model_name: str = "small") -> str:
        model_name = model_name if model_name in {"tiny", "base", "small"} else "small"
        try:
            from faster_whisper import WhisperModel
            import av
        except ImportError as exc:
            raise VoiceError(
                "Не установлен faster-whisper или PyAV. Закрой Олега и запусти install_voice.bat."
            ) from exc

        try:
            av_major = int(str(av.__version__).split(".", 1)[0])
        except (AttributeError, TypeError, ValueError) as exc:
            raise VoiceError(
                "Не удалось определить версию PyAV. Запусти install_voice.bat для проверки голосовых компонентов."
            ) from exc
        if av_major >= 19:
            raise VoiceError(
                f"Обнаружен несовместимый PyAV {av.__version__}. "
                "Для текущей версии faster-whisper нужна PyAV 18.x. "
                "Закрой Олега и повторно запусти install_voice.bat."
            )

        with self._lock:
            if self._whisper_model is None or self._whisper_model_name != model_name:
                self.whisper_dir.mkdir(parents=True, exist_ok=True)
                try:
                    self._whisper_model = WhisperModel(
                        model_name,
                        device="cpu",
                        compute_type="int8",
                        download_root=str(self.whisper_dir),
                    )
                except Exception as exc:
                    raise VoiceError(
                        "Не удалось загрузить резервную модель Whisper. При первом запуске "
                        "нужен интернет для скачивания; после загрузки она работает локально. "
                        f"Подробности: {exc}"
                    ) from exc
                self._whisper_model_name = model_name

            try:
                segments, info = self._whisper_model.transcribe(
                    str(wav_path),
                    language="ru",
                    beam_size=5,
                    temperature=0.0,
                    vad_filter=True,
                    vad_parameters={"min_silence_duration_ms": 450},
                    condition_on_previous_text=True,
                    hotwords=", ".join(self.HOTWORDS),
                    initial_prompt=(
                        "Это русская речь. Ассистента зовут Олег. Встречаются названия "
                        "Figma, Ollama, OpenJarvis, yt-dlp, AutoClip и Postiz. "
                        "Сохраняй русскую орфографию, имена собственные и пунктуацию."
                    ),
                )
                text = " ".join(segment.text.strip() for segment in segments).strip()
            except Exception as exc:
                raise VoiceError(f"Ошибка резервного распознавания Whisper: {exc}") from exc

        if not text:
            raise VoiceError("Резервная модель Whisper не смогла разобрать речь.")
        self.last_info = {
            **self._audio_info(wav_path),
            "backend": f"Whisper {model_name.title()}",
            "model": model_name,
            "language": getattr(info, "language", "ru"),
            "language_probability": getattr(info, "language_probability", None),
            "fallback_used": True,
        }
        return text

    def transcribe(self, wav_path: Path, model_name: str = "gigaam") -> str:
        """Run GigaAM by default; transparently use Whisper Small if GigaAM fails."""
        requested_backend = (model_name or self.PRIMARY_BACKEND).lower()
        if requested_backend in {"tiny", "base", "small", "whisper-small", "whisper-base", "whisper-tiny"}:
            explicit_whisper = requested_backend.replace("whisper-", "")
            text = self._transcribe_whisper(wav_path, explicit_whisper)
            self.last_info["fallback_used"] = False
            self.last_info["backend"] = f"Whisper {explicit_whisper.title()} · выбран вручную"
            self.last_info["requested_backend"] = "whisper"
            return text

        try:
            text = self._transcribe_gigaam(wav_path)
            self.last_info["requested_backend"] = "gigaam"
            return text
        except Exception as gigaam_error:
            # A failed primary backend should not block voice input when the
            # already-installed Whisper fallback remains usable.
            try:
                text = self._transcribe_whisper(wav_path, "small")
            except Exception as whisper_error:
                raise VoiceError(
                    "Не удалось распознать речь ни через основную модель GigaAM v4, "
                    "ни через резервную Whisper Small. "
                    f"GigaAM: {gigaam_error} Whisper: {whisper_error}"
                ) from whisper_error
            self.last_info["requested_backend"] = "gigaam"
            self.last_info["fallback_used"] = True
            self.last_info["fallback_reason"] = str(gigaam_error)[:500]
            return text


class VoiceService:
    """Facade for local speech-to-text. Assistant speech playback is disabled."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.audio_dir = data_dir / "voice" / "temporary_audio"
        self.stt = SpeechToText(data_dir / "models")

    def transcribe(self, audio_path: Path, model_name: str = "gigaam") -> str:
        try:
            return self.stt.transcribe(audio_path, model_name)
        finally:
            audio_path.unlink(missing_ok=True)
