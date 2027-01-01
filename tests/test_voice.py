from __future__ import annotations

import sys
import types
import wave
from pathlib import Path

from app.core.voice import MicrophoneRecorder, SpeechToText, VoiceService


def test_gigaam_v4_is_primary_cpu_int8_backend(tmp_path, monkeypatch):
    captured = {}

    class FakeGigaAM:
        def recognize(self, audio_path):
            captured["audio_path"] = audio_path
            return "Привет, Олег. Проверка GigaAM."

    def fake_load_model(model_id, **kwargs):
        captured["model_id"] = model_id
        captured.update(kwargs)
        return FakeGigaAM()

    monkeypatch.setitem(sys.modules, "onnx_asr", types.SimpleNamespace(load_model=fake_load_model))
    audio_file = tmp_path / "sample.wav"
    with wave.open(str(audio_file), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(44100)
        wav_file.writeframes(b"\x01\x00" * 441)

    recognizer = SpeechToText(tmp_path / "models")
    result = recognizer.transcribe(audio_file)

    assert result == "Привет, Олег. Проверка GigaAM."
    assert captured["model_id"] == "gigaam-v4-e2e-ctc"
    assert captured["quantization"] == "int8"
    assert captured["providers"] == ["CPUExecutionProvider"]
    assert captured["path"].endswith("gigaam-v4-e2e-ctc")
    assert recognizer.last_info["backend"] == "GigaAM v4 E2E CTC INT8"
    assert recognizer.last_info["fallback_used"] is False
    assert recognizer.last_info["source_sample_rate"] == 44100


def test_gigaam_failure_automatically_falls_back_to_whisper_small(tmp_path, monkeypatch):
    captured = {}

    class BrokenGigaAM:
        def recognize(self, audio_path):
            raise RuntimeError("mock GigaAM inference failure")

    def fake_load_model(model_id, **kwargs):
        return BrokenGigaAM()

    class FakeSegment:
        text = " Резервное распознавание Whisper. "

    class FakeWhisper:
        def __init__(self, model_name, **kwargs):
            captured["whisper_model"] = model_name
            captured.update(kwargs)

        def transcribe(self, audio_path, **kwargs):
            captured["whisper_kwargs"] = kwargs
            return iter([FakeSegment()]), types.SimpleNamespace(language="ru", language_probability=0.99)

    monkeypatch.setitem(sys.modules, "onnx_asr", types.SimpleNamespace(load_model=fake_load_model))
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=FakeWhisper))
    monkeypatch.setitem(sys.modules, "av", types.SimpleNamespace(__version__="18.1.1"))

    audio_file = tmp_path / "sample.wav"
    with wave.open(str(audio_file), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(48000)
        wav_file.writeframes(b"\x01\x00" * 480)

    recognizer = SpeechToText(tmp_path / "models")
    result = recognizer.transcribe(audio_file, "gigaam")

    assert result == "Резервное распознавание Whisper."
    assert captured["whisper_model"] == "small"
    assert captured["device"] == "cpu"
    assert captured["compute_type"] == "int8"
    assert captured["whisper_kwargs"]["language"] == "ru"
    assert captured["whisper_kwargs"]["vad_filter"] is True
    assert captured["whisper_kwargs"]["vad_parameters"]["min_silence_duration_ms"] == 450
    assert "Олег" in captured["whisper_kwargs"]["hotwords"]
    assert "Figma" in captured["whisper_kwargs"]["hotwords"]
    assert recognizer.last_info["fallback_used"] is True
    assert "mock GigaAM inference failure" in recognizer.last_info["fallback_reason"]
    assert recognizer.last_info["backend"] == "Whisper Small"


def test_manual_whisper_selection_works(tmp_path, monkeypatch):
    captured = {}

    class FakeSegment:
        text = "  Проверка Whisper вручную.  "

    class FakeWhisper:
        def __init__(self, model_name, **kwargs):
            captured["model_name"] = model_name
            captured.update(kwargs)

        def transcribe(self, audio_path, **kwargs):
            captured["transcribe_kwargs"] = kwargs
            return iter([FakeSegment()]), types.SimpleNamespace(language="ru", language_probability=0.98)

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=FakeWhisper))
    monkeypatch.setitem(sys.modules, "av", types.SimpleNamespace(__version__="18.1.1"))
    audio_file = tmp_path / "sample.wav"
    with wave.open(str(audio_file), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(44100)
        wav_file.writeframes(b"\x01\x00" * 441)

    recognizer = SpeechToText(tmp_path / "models")
    result = recognizer.transcribe(audio_file, "whisper-small")

    assert result == "Проверка Whisper вручную."
    assert captured["model_name"] == "small"
    assert captured["device"] == "cpu"
    assert captured["compute_type"] == "int8"
    assert captured["transcribe_kwargs"]["language"] == "ru"
    assert recognizer.last_info["fallback_used"] is False
    assert recognizer.last_info["requested_backend"] == "whisper"


def test_microphone_recorder_stop_writes_pcm_wav(tmp_path):
    class FakeStream:
        def stop(self):
            return None

        def close(self):
            return None

    recorder = MicrophoneRecorder(tmp_path)
    recorder._stream = FakeStream()
    recorder._chunks = [b"\x01\x00" * 441]
    recorder._frame_count = 441
    recorder._input_sample_rate = 44100

    output = recorder.stop()
    assert output.exists()
    with wave.open(str(output), "rb") as wav_file:
        assert wav_file.getnchannels() == 1
        assert wav_file.getsampwidth() == 2
        assert wav_file.getframerate() == 44100
        assert wav_file.getnframes() == 441
    assert recorder.last_recording_info["sample_rate"] == 44100
    assert recorder.last_recording_info["duration_seconds"] == 0.01


def test_voice_service_deletes_temporary_audio_even_if_transcription_fails(tmp_path, monkeypatch):
    class FailingStt:
        def transcribe(self, path, model_name):
            raise RuntimeError("expected test failure")

    service = VoiceService(tmp_path)
    service.stt = FailingStt()
    audio_file = tmp_path / "temporary.wav"
    audio_file.write_bytes(b"audio")

    try:
        service.transcribe(audio_file)
    except RuntimeError:
        pass
    else:
        raise AssertionError("Expected transcription failure")

    assert not audio_file.exists()


def test_speech_to_text_reports_pyav_19_incompatibility(tmp_path, monkeypatch):
    from app.core.voice import VoiceError

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=object))
    monkeypatch.setitem(sys.modules, "av", types.SimpleNamespace(__version__="19.0.2"))
    recognizer = SpeechToText(tmp_path / "models")

    try:
        recognizer.transcribe(tmp_path / "sample.wav", "whisper-small")
    except VoiceError as exc:
        assert "PyAV 19.0.2" in str(exc)
        assert "install_voice.bat" in str(exc)
    else:
        raise AssertionError("Expected PyAV compatibility error")



def test_microphone_rms_maps_speech_to_visual_level_and_gates_noise():
    from app.core.voice import normalize_microphone_rms

    assert normalize_microphone_rms(0.0) == 0.0
    assert normalize_microphone_rms(0.004) == 0.0
    assert 0.0 < normalize_microphone_rms(0.03) < 1.0
    assert normalize_microphone_rms(0.5) == 1.0
    assert normalize_microphone_rms(float("nan")) == 0.0


def test_voice_visual_is_particle_cloud_and_does_not_reference_face_asset():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    cloud = (root / "app" / "ui" / "particle_cloud.py").read_text(encoding="utf-8")
    voice_page = (root / "app" / "ui" / "voice_page.py").read_text(encoding="utf-8")
    assert "class ParticleCloudWidget" in cloud
    assert "set_audio_level" in cloud
    assert "ParticleCloudWidget" in voice_page
    assert "ParticleHeadWidget" not in voice_page
    assert not (root / "app" / "assets" / "oleg_male_hologram.png").exists()


def test_assistant_reply_tts_is_optional_and_separate_from_stt():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    main_window = (root / "app" / "ui" / "main_window.py").read_text(encoding="utf-8")
    voice_page = (root / "app" / "ui" / "voice_page.py").read_text(encoding="utf-8")
    voice_core = (root / "app" / "core" / "voice.py").read_text(encoding="utf-8")
    requirements = (root / "requirements-voice.txt").read_text(encoding="utf-8")
    assert "_speak_assistant_reply" not in main_window
    assert "voice_output_checkbox" not in voice_page
    assert "voice_test_requested" not in voice_page
    assert "class PiperTextToSpeech" not in voice_core
    speech_output = (root / "app" / "core" / "speech_output.py").read_text(encoding="utf-8")
    assert "piper-tts" in requirements
    assert "class SpeechOutput" in speech_output
    assert "def stop(self)" in speech_output


def test_microphone_recorder_exposes_level_callback():
    import inspect
    from app.core.voice import MicrophoneRecorder

    source = inspect.getsource(MicrophoneRecorder)
    assert "level_callback" in source
    assert "normalize_microphone_rms" in source


def test_microphone_callback_emits_audio_level_to_visualizer(tmp_path, monkeypatch):
    import numpy as np

    captured = {}

    class FakeStream:
        def __init__(self, **kwargs):
            captured["callback"] = kwargs["callback"]

        def start(self):
            return None

        def stop(self):
            return None

        def close(self):
            return None

    fake_sounddevice = types.SimpleNamespace(
        query_devices=lambda **kwargs: {"default_samplerate": 16000},
        InputStream=lambda **kwargs: FakeStream(**kwargs),
        CallbackStop=type("CallbackStop", (Exception,), {}),
    )
    monkeypatch.setitem(sys.modules, "sounddevice", fake_sounddevice)
    levels = []
    recorder = MicrophoneRecorder(tmp_path, level_callback=levels.append)
    recorder.start()

    speech = np.full((1024, 1), 4200, dtype=np.int16)
    captured["callback"](speech, len(speech), None, None)
    assert levels and levels[-1] > 0.0

    silence = np.zeros((1024, 1), dtype=np.int16)
    captured["callback"](silence, len(silence), None, None)
    assert levels[-1] == 0.0
    recorder.stop()
    assert levels[-1] == 0.0


def test_voice_session_vad_waits_for_minimum_speech_and_pause(tmp_path, monkeypatch):
    import app.core.voice as voice_module

    recorder = MicrophoneRecorder(tmp_path)
    recorder._stream = object()
    recorder._speech_started_at = 10.0
    recorder._last_voice_activity_at = 10.7
    monkeypatch.setattr(voice_module.time, "monotonic", lambda: 11.2)
    assert recorder.should_auto_stop_after_silence(1.25, 0.45) is False

    monkeypatch.setattr(voice_module.time, "monotonic", lambda: 12.1)
    assert recorder.should_auto_stop_after_silence(1.25, 0.45) is True


def test_voice_session_vad_does_not_stop_without_detected_speech(tmp_path, monkeypatch):
    import app.core.voice as voice_module

    recorder = MicrophoneRecorder(tmp_path)
    recorder._stream = object()
    recorder._speech_started_at = None
    recorder._last_voice_activity_at = None
    monkeypatch.setattr(voice_module.time, "monotonic", lambda: 100.0)
    assert recorder.should_auto_stop_after_silence() is False

def test_voice_model_download_requires_explicit_session_consent():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    source = (root / "app" / "ui" / "main_window.py").read_text(encoding="utf-8")
    assert "self._voice_model_download_consent = False" in source
    consent = source.split("def _confirm_voice_model_downloads", 1)[1].split(
        "def toggle_voice_recording", 1
    )[0]
    assert "QMessageBox.question" in consent
    assert "GigaAM v4" in consent
    assert "Whisper Small" in consent
    assert "self._voice_model_download_consent = True" in consent
    assert "set_setting" not in consent

    recording = source.split("def toggle_voice_recording", 1)[1].split(
        "def _start_voice_listener", 1
    )[0]
    assert recording.index("if not self._confirm_voice_model_downloads()") < recording.index(
        "self.microphone_recorder.start()"
    )
