from __future__ import annotations

import json
import sys
import wave
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

import app.skills.video_agent.voice_pipeline as voice_pipeline
from app.skills.video_agent.voice_pipeline import VoicePipelineError, build_voice


class FakePiperVoice:
    @classmethod
    def load(cls, path: str):
        return cls()

    def synthesize_wav(self, text: str, writer) -> None:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(22050)
        writer.writeframes(b"\x01\x00" * 11025)


class FakeWhisperModel:
    token_sets: list[list[str]] = []
    prompt_token_sets: list[list[str]] | None = None
    timestamp_sets: list[list[tuple[float, float]]] | None = None
    last_initial_prompt: str | None = None

    def __init__(self, model_path: str, *, device: str, compute_type: str):
        assert Path(model_path).is_dir()
        assert device == "cpu"
        assert compute_type == "int8"
        self.call_index = 0

    def transcribe(self, audio_path: str, **kwargs):
        assert Path(audio_path).is_file()
        assert kwargs["language"] == "ru"
        assert kwargs["word_timestamps"] is True
        prompted = "initial_prompt" in kwargs
        line_index = self.call_index - 1 if prompted else self.call_index
        type(self).last_initial_prompt = kwargs.get("initial_prompt")
        if prompted and self.prompt_token_sets is not None:
            tokens = self.prompt_token_sets[line_index]
        else:
            tokens = self.token_sets[line_index]
        if not prompted:
            self.call_index += 1
        times = self.timestamp_sets[line_index] if self.timestamp_sets is not None else None
        words = [
            SimpleNamespace(
                word=token,
                start=times[index][0] if times is not None else index * 0.25,
                end=times[index][1] if times is not None else (index + 1) * 0.25,
            )
            for index, token in enumerate(tokens)
        ]
        return [SimpleNamespace(text=" ".join(tokens), words=words)], None


@pytest.fixture
def fake_voice_runtime(tmp_path: Path, monkeypatch):
    piper_dir = tmp_path / "models" / "piper"
    piper_dir.mkdir(parents=True)
    (piper_dir / "ru_RU-dmitri-medium.onnx").write_bytes(b"fixture")
    (piper_dir / "ru_RU-dmitri-medium.onnx.json").write_text("{}", encoding="utf-8")
    whisper_dir = tmp_path / "models" / "whisper" / "models--Systran--faster-whisper-small" / "snapshots" / "fixture"
    whisper_dir.mkdir(parents=True)
    piper_module = ModuleType("piper_tts")
    piper_module.PiperVoice = FakePiperVoice
    whisper_module = ModuleType("faster_whisper")
    whisper_module.WhisperModel = FakeWhisperModel
    monkeypatch.setitem(sys.modules, "piper_tts", piper_module)
    monkeypatch.setitem(sys.modules, "faster_whisper", whisper_module)
    return tmp_path / "models"


def make_project(root: Path, *, lines=None, say=None) -> Path:
    project = root / "project"
    project.mkdir()
    score = {
        "lines": lines if lines is not None else [
            {"text": "Привет, мир!", "gap": 0.2},
            {"text": "Олег готов.", "gap": 0},
        ],
        "say": say if say is not None else [[r"Олег", "Агент"]],
        "lead": 0.1,
        "tail": 0.1,
        "voice": {"name": "ru_RU-dmitri-medium", "speed": 1.0},
    }
    (project / "score.json").write_text(json.dumps(score, ensure_ascii=False), encoding="utf-8")
    return project


def test_build_voice_creates_word_aligned_audio_and_metadata(tmp_path: Path, fake_voice_runtime: Path):
    FakeWhisperModel.token_sets = [["Привет,", "мир!"], ["Агент", "готов."]]
    project = make_project(tmp_path)
    result = build_voice(project, fake_voice_runtime)

    assert result["success"] is True
    assert result["words"] == 4
    assert result["duration"] == 1.4
    assert Path(result["audio_path"]).is_file()
    assert not list((project / "audio").glob("*.tmp"))

    metadata = json.loads((project / "audio" / "words.json").read_text(encoding="utf-8"))
    assert [word["w"] for word in metadata["words"]] == ["Привет,", "мир!", "Олег", "готов."]
    assert metadata["words"][0]["start"] == 0.1
    assert metadata["words"][2]["start"] == 0.8
    assert metadata["voice"] == "piper/ru_RU-dmitri-medium"
    with wave.open(result["audio_path"], "rb") as reader:
        assert reader.getframerate() == 22050
        assert reader.getnchannels() == 1


def test_build_voice_retries_whisper_with_script_context_for_short_word(tmp_path: Path, fake_voice_runtime: Path):
    phrase = "Привет! Сегодня мы проверяем синхронизацию русской речи в видео."
    FakeWhisperModel.token_sets = [[
        "Привет!", "Сегодня", "мы", "проверяем", "синхронизацию", "русской", "речи", "видео."
    ]]
    FakeWhisperModel.prompt_token_sets = [[
        "Привет!", "Сегодня", "мы", "проверяем", "синхронизацию", "русской", "речи", "в", "видео."
    ]]
    FakeWhisperModel.timestamp_sets = [[(i * 0.05, (i + 1) * 0.05) for i in range(9)]]
    project = make_project(tmp_path, lines=[{"text": phrase, "gap": 0}], say=[])

    try:
        result = build_voice(project, fake_voice_runtime)
        assert result["success"] is True
        assert result["words"] == 9
        assert FakeWhisperModel.last_initial_prompt == phrase
        metadata = json.loads((project / "audio" / "words.json").read_text(encoding="utf-8"))
        assert [word["w"] for word in metadata["words"]] == phrase.split()
    finally:
        FakeWhisperModel.prompt_token_sets = None
        FakeWhisperModel.timestamp_sets = None


def test_build_voice_rejects_whisper_word_mismatch(tmp_path: Path, fake_voice_runtime: Path):
    FakeWhisperModel.token_sets = [["Привет,", "друг!"], ["Агент", "готов."]]
    project = make_project(tmp_path)
    with pytest.raises(VoicePipelineError, match="Не удалось точно совместить"):
        build_voice(project, fake_voice_runtime)
    assert not (project / "audio" / "voice.wav").exists()
    assert not list((project / "audio").glob("*.tmp"))


def test_build_voice_rejects_say_rules_that_change_word_count(tmp_path: Path, fake_voice_runtime: Path):
    FakeWhisperModel.token_sets = []
    project = make_project(tmp_path, lines=[{"text": "Олег готов."}], say=[[r"Олег готов", "Агент уже готов"]])
    with pytest.raises(VoicePipelineError, match="изменило число слов"):
        build_voice(project, fake_voice_runtime)


def test_build_voice_without_narration_does_not_require_models(tmp_path: Path):
    project = make_project(tmp_path, lines=[])
    audio_dir = project / "audio"
    audio_dir.mkdir()
    (audio_dir / "voice.wav").write_bytes(b"stale narration")
    (audio_dir / "words.json").write_text('{"words":[{"w":"stale"}]}', encoding="utf-8")
    result = build_voice(project, tmp_path / "missing-models")
    assert result["success"] is True
    assert result["voice"] is None
    assert result["words"] == 0
    assert not (audio_dir / "voice.wav").exists()
    assert not (audio_dir / "words.json").exists()


def test_build_voice_without_narration_fails_closed_on_symlinked_audio_artifact(tmp_path: Path):
    project = make_project(tmp_path, lines=[])
    audio_dir = project / "audio"
    audio_dir.mkdir()
    outside = tmp_path / "outside-voice.wav"
    outside.write_bytes(b"keep")
    try:
        (audio_dir / "voice.wav").symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("file symlinks are unavailable on this platform")
    with pytest.raises(VoicePipelineError, match="не может быть символической ссылкой"):
        build_voice(project, tmp_path / "missing-models")
    assert outside.read_bytes() == b"keep"


def test_build_voice_rejects_invalid_say_rule_shape(tmp_path: Path, fake_voice_runtime: Path):
    FakeWhisperModel.token_sets = []
    project = make_project(tmp_path, lines=[{"text": "Олег готов."}], say=["not-a-pair"])
    with pytest.raises(VoicePipelineError, match="должно быть парой"):
        build_voice(project, fake_voice_runtime)


def test_build_voice_rejects_non_finite_or_boolean_timing(tmp_path: Path, fake_voice_runtime: Path):
    FakeWhisperModel.token_sets = []
    project = make_project(tmp_path, lines=[{"text": "Олег готов.", "gap": True}])
    with pytest.raises(VoicePipelineError, match="gap строки 1 должен быть числом"):
        build_voice(project, fake_voice_runtime)


def test_build_voice_rejects_malformed_line_before_loading_models(tmp_path: Path, fake_voice_runtime: Path):
    FakeWhisperModel.token_sets = []
    project = make_project(tmp_path, lines=[{"text": 42}])
    with pytest.raises(VoicePipelineError, match="Текст строки 1"):
        build_voice(project, fake_voice_runtime)


def test_build_voice_rejects_invalid_whisper_timestamps(tmp_path: Path, fake_voice_runtime: Path):
    FakeWhisperModel.token_sets = [["Привет,", "мир!"], ["Агент", "готов."]]
    FakeWhisperModel.timestamp_sets = [[(0.0, 0.25), (0.25, 99.0)], [(0.0, 0.25), (0.25, 0.5)]]
    project = make_project(tmp_path)
    try:
        with pytest.raises(VoicePipelineError, match="недопустимые или несогласованные временные метки"):
            build_voice(project, fake_voice_runtime)
        assert not (project / "audio" / "voice.wav").exists()
        assert not list((project / "audio").glob(".align-*.wav"))
    finally:
        FakeWhisperModel.timestamp_sets = None


def test_build_voice_rejects_invalid_lead_and_malformed_say(tmp_path: Path, fake_voice_runtime: Path):
    FakeWhisperModel.token_sets = []
    project = make_project(tmp_path, lines=[{"text": "Олег готов."}])
    score = json.loads((project / "score.json").read_text(encoding="utf-8"))
    score["lead"] = float("nan")
    (project / "score.json").write_text(json.dumps(score), encoding="utf-8")
    with pytest.raises(VoicePipelineError, match="lead должен находиться"):
        build_voice(project, fake_voice_runtime)


def test_atomic_wav_writer_cleans_temp_after_wave_error(tmp_path: Path, monkeypatch):
    target = tmp_path / "audio" / "voice.wav"
    target.parent.mkdir()

    def fail_wave_open(*args, **kwargs):
        raise wave.Error("simulated WAV writer failure")

    monkeypatch.setattr(voice_pipeline.wave, "open", fail_wave_open)
    with pytest.raises(wave.Error, match="simulated WAV writer failure"):
        voice_pipeline._atomic_write_wav(target, b"\x00\x00", 22050)
    assert not target.exists()
    assert not list(target.parent.glob("*.tmp"))


def test_atomic_text_writer_cleans_temp_after_unexpected_error(tmp_path: Path, monkeypatch):
    target = tmp_path / "audio" / "words.json"
    target.parent.mkdir()

    def fail_replace(*args, **kwargs):
        raise RuntimeError("simulated replace failure")

    monkeypatch.setattr(voice_pipeline.os, "replace", fail_replace)
    with pytest.raises(RuntimeError, match="simulated replace failure"):
        voice_pipeline._atomic_write_text(target, "{}")
    assert not target.exists()
    assert not list(target.parent.glob("*.tmp"))
