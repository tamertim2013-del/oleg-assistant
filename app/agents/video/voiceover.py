from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
import wave
from pathlib import Path
from typing import Callable, Protocol

from app.agents.video.models import VideoProject


VoiceoverCommandRunner = Callable[..., subprocess.CompletedProcess[str]]


class VoiceoverProbeError(RuntimeError):
    """ffprobe could not provide a valid audio duration."""


def probe_audio_duration(
    audio_path: Path,
    *,
    ffprobe_command: str = "ffprobe",
    timeout_seconds: int = 30,
    runner: VoiceoverCommandRunner = subprocess.run,
) -> float:
    """Return a positive audio duration in seconds using ffprobe JSON output."""
    path = Path(audio_path)
    if not path.is_file() or path.stat().st_size <= 0:
        raise FileNotFoundError(f"audio asset is missing or empty: {path}")
    if timeout_seconds < 1:
        raise ValueError("timeout_seconds must be positive")
    command = [
        ffprobe_command, "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=duration:format=duration", "-of", "json", str(path),
    ]
    try:
        result = runner(
            command, cwd=str(path.parent.resolve()), capture_output=True,
            text=True, timeout=timeout_seconds, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise VoiceoverProbeError(f"ffprobe timed out after {timeout_seconds}s") from exc
    except OSError as exc:
        raise VoiceoverProbeError(f"could not start ffprobe: {exc}") from exc
    if result.returncode != 0:
        details = (result.stderr or result.stdout or "no command output").strip()
        raise VoiceoverProbeError(f"ffprobe failed ({result.returncode}): {details[-2000:]}")
    try:
        data = json.loads(result.stdout)
        streams = data.get("streams", [])
        raw_duration = next(
            (item.get("duration") for item in streams if item.get("duration") not in (None, "N/A")),
            None,
        )
        if raw_duration is None:
            raw_duration = data.get("format", {}).get("duration")
        duration = float(raw_duration)
    except (AttributeError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise VoiceoverProbeError("ffprobe returned incomplete or invalid audio metadata") from exc
    if not math.isfinite(duration) or duration <= 0:
        raise VoiceoverProbeError("ffprobe reported a non-positive or non-finite audio duration")
    return duration


SUPPORTED_AUDIO_SUFFIXES = {".wav", ".mp3", ".m4a", ".aac", ".ogg"}


class PiperVoiceoverProvider:
    """Concrete local Piper TTS adapter using the isolated Video Agent runtime.

    The model path is explicit so the host application controls model storage.
    Piper is imported lazily: importing the Video Agent does not require the
    optional voice runtime until narration is actually requested.
    """

    def __init__(
        self,
        model_path: Path,
        *,
        voice_loader: Callable[[str], object] | None = None,
        python_executable: Path | str | None = None,
        runner: VoiceoverCommandRunner = subprocess.run,
    ):
        self.model_path = Path(model_path)
        self.voice_loader = voice_loader
        self.python_executable = Path(python_executable).expanduser() if python_executable else None
        self.runner = runner
        self._voice: object | None = None

    @classmethod
    def from_data_dir(
        cls,
        data_dir: Path,
        *,
        voice_loader: Callable[[str], object] | None = None,
        python_executable: Path | str | None = None,
        runner: VoiceoverCommandRunner = subprocess.run,
    ) -> "PiperVoiceoverProvider":
        """Resolve the shared Dmitri model and optionally use the isolated Video Agent Python."""
        root = Path(data_dir).expanduser().resolve()
        return cls(
            root / "models" / "piper" / "ru_RU-dmitri-medium.onnx",
            voice_loader=voice_loader,
            python_executable=python_executable,
            runner=runner,
        )

    def _load_voice(self) -> object:
        model = self.model_path
        if model.is_symlink() or not model.is_file():
            raise FileNotFoundError(f"Piper voice model is missing or unsafe: {model}")
        config = model.with_suffix(".onnx.json")
        if config.is_symlink() or not config.is_file():
            raise FileNotFoundError(f"Piper voice model config is missing or unsafe: {config}")
        if self.voice_loader is not None:
            return self.voice_loader(str(model))
        try:
            from piper_tts import PiperVoice
        except ImportError:
            try:
                from piper import PiperVoice
            except ImportError as exc:
                raise RuntimeError("Piper TTS is not installed in the Video Agent voice runtime") from exc
        return PiperVoice.load(str(model))

    def synthesize(
        self,
        text: str,
        output_path: Path,
        *,
        voice_name: str,
        language: str,
    ) -> Path:
        del voice_name, language  # The explicitly configured ONNX model defines the voice/language.
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Piper narration text must be a non-empty string")
        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.is_symlink() or destination.parent.is_symlink():
            raise ValueError("Piper output path cannot use a symbolic link")
        temporary = destination.with_name(f".{destination.stem}.piper-tmp.wav")
        if temporary.exists() or temporary.is_symlink():
            raise FileExistsError(f"Refusing to overwrite Piper temporary output: {temporary}")
        model = self.model_path
        if model.is_symlink() or not model.is_file():
            raise FileNotFoundError(f"Piper voice model is missing or unsafe: {model}")
        config = model.with_suffix(".onnx.json")
        if config.is_symlink() or not config.is_file():
            raise FileNotFoundError(f"Piper voice model config is missing or unsafe: {config}")
        try:
            use_isolated_python = (
                self.voice_loader is None
                and self.python_executable is not None
                and self.python_executable.resolve() != Path(__import__("sys").executable).resolve()
            )
            if use_isolated_python:
                if self.python_executable.is_symlink() or not self.python_executable.is_file():
                    raise FileNotFoundError(f"Video Agent voice Python is missing or unsafe: {self.python_executable}")
                script = (
                    "import sys, wave\n"
                    "try:\n from piper_tts import PiperVoice\n"
                    "except ImportError:\n from piper import PiperVoice\n"
                    "voice = PiperVoice.load(sys.argv[1])\n"
                    "with wave.open(sys.argv[3], 'wb') as writer:\n"
                    " voice.synthesize_wav(sys.argv[2], writer)\n"
                )
                result = self.runner(
                    [str(self.python_executable.resolve()), "-c", script, str(self.model_path), text.strip(), str(temporary)],
                    capture_output=True,
                    text=True,
                    timeout=300,
                    check=False,
                )
                if result.returncode != 0:
                    details = (result.stderr or result.stdout or "no diagnostic output").strip()
                    raise RuntimeError(f"Isolated Piper synthesis failed ({result.returncode}): {details[-2000:]}")
            else:
                voice = self._voice if self._voice is not None else self._load_voice()
                with wave.open(str(temporary), "wb") as writer:
                    voice.synthesize_wav(text.strip(), writer)
                self._voice = voice
            with wave.open(str(temporary), "rb") as reader:
                if reader.getnchannels() < 1 or reader.getsampwidth() < 1 or reader.getframerate() < 1 or reader.getnframes() < 1:
                    raise ValueError("Piper produced an empty or invalid WAV")
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
        return destination


class VoiceoverProvider(Protocol):
    """TTS adapter contract; implementations own model/runtime credentials."""

    def synthesize(
        self,
        text: str,
        output_path: Path,
        *,
        voice_name: str,
        language: str,
    ) -> Path: ...


def generate_voiceover_assets(
    project: VideoProject,
    provider: VoiceoverProvider,
    output_dir: Path,
    *,
    duration_probe: Callable[[Path], float] | None = None,
    duration_tolerance_seconds: float = 0.35,
) -> dict[str, Path]:
    """Generate one narration asset per scene and a verifiable manifest.

    The provider must write audio locally. This function validates the returned
    files and prevents paths escaping the selected project directory. It does
    not claim audio/video synchronization or final MP4 rendering.
    """
    if not math.isfinite(duration_tolerance_seconds) or duration_tolerance_seconds < 0:
        raise ValueError("duration_tolerance_seconds must be a finite non-negative number")
    if duration_probe is not None and not callable(duration_probe):
        raise TypeError("duration_probe must be callable")
    output_dir.mkdir(parents=True, exist_ok=True)
    audio_dir = output_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    root = output_dir.resolve()
    assets: dict[str, Path] = {}
    manifest_scenes: list[dict[str, object]] = []
    cursor = 0.0

    for index, scene in enumerate(project.selected_variant.scenes, start=1):
        expected = audio_dir / f"scene_{index:03d}.wav"
        result = provider.synthesize(
            scene.narration.strip(),
            expected,
            voice_name=project.voice_name,
            language=project.language,
        )
        audio_path = Path(result).resolve()
        try:
            relative = audio_path.relative_to(root)
        except ValueError as exc:
            raise ValueError(f"voiceover provider returned a path outside project: {result}") from exc
        if not audio_path.is_file() or audio_path.stat().st_size <= 0:
            raise FileNotFoundError(f"voiceover provider did not create a non-empty file: {result}")
        if audio_path.suffix.lower() not in SUPPORTED_AUDIO_SUFFIXES:
            raise ValueError(f"unsupported voiceover format: {audio_path.suffix}")
        digest = hashlib.sha256(audio_path.read_bytes()).hexdigest()
        assets[f"scene_{index:03d}"] = audio_path
        measured_duration = duration_probe(audio_path) if duration_probe is not None else None
        if measured_duration is not None and (
            not isinstance(measured_duration, (int, float))
            or isinstance(measured_duration, bool)
            or not math.isfinite(float(measured_duration))
            or measured_duration <= 0
        ):
            raise ValueError(f"duration probe returned an invalid duration for scene {index}")
        if measured_duration is not None and measured_duration > scene.duration_seconds + duration_tolerance_seconds:
            raise ValueError(
                f"voiceover for scene {index} exceeds storyboard duration: "
                f"{measured_duration:.3f}s > {scene.duration_seconds:.3f}s"
            )
        manifest_scenes.append({
            "scene_index": index,
            "scene_title": scene.title,
            "text": scene.narration.strip(),
            "start_seconds": round(cursor, 3),
            "storyboard_duration_seconds": scene.duration_seconds,
            "audio_path": relative.as_posix(),
            "sha256": digest,
            "audio_duration_seconds": round(float(measured_duration), 3) if measured_duration is not None else None,
            "audio_status": "measured" if measured_duration is not None else "generated_unmeasured",
        })
        cursor += scene.duration_seconds

    manifest_path = output_dir / "voiceover_manifest.json"
    manifest_path.write_text(json.dumps({
        "schema_version": 1,
        "project_id": project.project_id,
        "provider": type(provider).__name__,
        "voice_name": project.voice_name,
        "language": project.language,
        "synchronization_status": "measured_within_tolerance" if duration_probe is not None else "not_measured",
        "duration_tolerance_seconds": duration_tolerance_seconds,
        "scenes": manifest_scenes,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    assets["manifest"] = manifest_path
    return assets
