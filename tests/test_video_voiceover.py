import json
from pathlib import Path

import pytest

from app.agents.video.models import SceneSpec, StoryboardVariant, VideoProject
from app.agents.video.voiceover import generate_voiceover_assets


class FakeVoice:
    def synthesize(self, text: str, output_path: Path, *, voice_name: str, language: str) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(("audio:" + text).encode("utf-8"))
        return output_path


class EscapingVoice:
    def __init__(self, outside: Path):
        self.outside = outside

    def synthesize(self, text: str, output_path: Path, *, voice_name: str, language: str) -> Path:
        self.outside.parent.mkdir(parents=True, exist_ok=True)
        self.outside.write_bytes(b"audio")
        return self.outside


def project() -> VideoProject:
    return VideoProject(
        theme="Тема",
        selected_variant=StoryboardVariant(
            title="Сценарий",
            creative_direction="Документальный",
            audience="Все",
            target_duration_seconds=5,
            scenes=(
                SceneSpec("Кадр 1", "Визуал 1", "Первая фраза.", 2),
                SceneSpec("Кадр 2", "Визуал 2", "Вторая фраза.", 3),
            ),
        ),
    )


def test_voiceover_generates_scene_assets_and_manifest(tmp_path: Path):
    assets = generate_voiceover_assets(project(), FakeVoice(), tmp_path / "project")
    assert assets["scene_001"].is_file()
    assert assets["scene_002"].is_file()
    data = json.loads(assets["manifest"].read_text(encoding="utf-8"))
    assert data["synchronization_status"] == "not_measured"
    assert data["scenes"][1]["start_seconds"] == 2
    assert len(data["scenes"][0]["sha256"]) == 64


def test_voiceover_rejects_provider_path_outside_project(tmp_path: Path):
    outside = tmp_path / "outside" / "escape.wav"
    with pytest.raises(ValueError, match="outside project"):
        generate_voiceover_assets(project(), EscapingVoice(outside), tmp_path / "project")


def test_voiceover_rejects_unsupported_audio_extension(tmp_path: Path):
    class BadFormat:
        def synthesize(self, text, output_path, *, voice_name, language):
            bad = output_path.with_suffix(".exe")
            bad.parent.mkdir(parents=True, exist_ok=True)
            bad.write_bytes(b"not audio")
            return bad

    with pytest.raises(ValueError, match="unsupported voiceover format"):
        generate_voiceover_assets(project(), BadFormat(), tmp_path / "project")



def test_prepare_selected_video_injects_voiceover_and_emits_render_assets(tmp_path: Path):
    from app.agents.video.planning import ScenarioOption, TopicAnalysis, TopicScenarioPlan
    from app.agents.video.workflow import prepare_selected_video

    scene_specs = (
        SceneSpec("Кадр 1", "Визуал 1", "Первая фраза.", 2),
        SceneSpec("Кадр 2", "Визуал 2", "Вторая фраза.", 3),
    )
    options = tuple(
        ScenarioOption(
            title=title,
            premise=f"Идея {title}",
            creative_direction=direction,
            audience="Все",
            script=f"Сценарий {title}",
            narration="Полная озвучка.",
            target_duration_seconds=5,
            scenes=scene_specs,
        )
        for title, direction in (
            ("Документальный", "documentary"),
            ("Кинематографичный", "cinematic"),
            ("Объясняющий", "motion graphics"),
        )
    )
    plan = TopicScenarioPlan(
        TopicAnalysis("Тема", "Объяснить", "Все", "Главная мысль", "Ясно", "cinematic", 5),
        options,
        selected_option_index=0,
    )

    compiled, files = prepare_selected_video(
        plan, output_dir=tmp_path / "prepared", voiceover_provider=FakeVoice()
    )

    assert compiled.selected_variant.title == "Документальный"
    assert files["audio_001"].is_file()
    assert files["audio_002"].is_file()
    assert files["voiceover_manifest"].is_file()
    source = files["source"].read_text(encoding="utf-8")
    assert "audio/scene_001.wav" in source
    assert "audio/scene_002.wav" in source
    assert "Audio src={staticFile(scene.voiceoverSrc)}" in source


def test_voiceover_duration_probe_records_measured_sync_and_rejects_overrun(tmp_path: Path):
    measured = generate_voiceover_assets(
        project(), FakeVoice(), tmp_path / "measured",
        duration_probe=lambda path: 1.8 if "001" in path.name else 2.9,
    )
    manifest = json.loads(measured["manifest"].read_text(encoding="utf-8"))
    assert manifest["synchronization_status"] == "measured_within_tolerance"
    assert manifest["scenes"][0]["audio_duration_seconds"] == 1.8
    assert manifest["scenes"][0]["audio_status"] == "measured"

    with pytest.raises(ValueError, match="exceeds storyboard duration"):
        generate_voiceover_assets(
            project(), FakeVoice(), tmp_path / "too-long",
            duration_probe=lambda path: 2.5 if "001" in path.name else 2.9,
        )


def test_voiceover_duration_probe_rejects_invalid_measurements(tmp_path: Path):
    with pytest.raises(ValueError, match="invalid duration"):
        generate_voiceover_assets(
            project(), FakeVoice(), tmp_path / "invalid",
            duration_probe=lambda path: float("nan"),
        )


def test_generated_voiceover_is_copied_into_remotion_public_assets(tmp_path: Path):
    from app.agents.video.production import write_video_project

    project_value = project()
    assets = generate_voiceover_assets(project_value, FakeVoice(), tmp_path / "voice")
    audio_by_scene = {1: assets["scene_001"], 2: assets["scene_002"]}
    files = write_video_project(project_value, tmp_path / "render-project", audio_by_scene)
    source = files["source"].read_text(encoding="utf-8")
    assert "Audio" in source
    assert 'audio/scene_001.wav' in source
    assert files["audio_001"].is_file()
    assert files["audio_002"].is_file()
    assert files["audio_001"].parent.name == "audio"



def test_ffprobe_audio_duration_uses_first_audio_stream_and_parses_json(tmp_path: Path):
    from subprocess import CompletedProcess
    from app.agents.video.voiceover import probe_audio_duration

    audio = tmp_path / "voice.wav"
    audio.write_bytes(b"fake-audio")
    calls = []

    def runner(command, **kwargs):
        calls.append((command, kwargs))
        return CompletedProcess(command, 0, '{"streams":[{"duration":"2.375"}],"format":{"duration":"2.4"}}', "")

    assert probe_audio_duration(audio, runner=runner) == 2.375
    assert calls[0][0][1:5] == ["-v", "error", "-select_streams", "a:0"]


def test_ffprobe_audio_duration_fails_closed_on_missing_or_invalid_metadata(tmp_path: Path):
    from subprocess import CompletedProcess
    from app.agents.video.voiceover import VoiceoverProbeError, probe_audio_duration

    audio = tmp_path / "voice.wav"
    audio.write_bytes(b"fake-audio")
    with pytest.raises(VoiceoverProbeError, match="invalid audio metadata"):
        probe_audio_duration(
            audio,
            runner=lambda command, **kwargs: CompletedProcess(command, 0, '{"streams":[],"format":{}}', ""),
        )


def test_ffprobe_audio_duration_reports_process_failure(tmp_path: Path):
    from subprocess import CompletedProcess
    from app.agents.video.voiceover import VoiceoverProbeError, probe_audio_duration

    audio = tmp_path / "voice.wav"
    audio.write_bytes(b"fake-audio")
    with pytest.raises(VoiceoverProbeError, match="ffprobe failed"):
        probe_audio_duration(
            audio,
            runner=lambda command, **kwargs: CompletedProcess(command, 1, "", "bad media"),
        )
