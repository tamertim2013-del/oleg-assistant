import json
from pathlib import Path

import pytest

from app.agents.video.audio_sync import measure_voiceover_synchronization
from app.agents.video.models import SceneSpec, StoryboardVariant, VideoProject
from app.agents.video.voiceover import generate_voiceover_assets


class FakeVoice:
    def synthesize(self, text: str, output_path: Path, *, voice_name: str, language: str) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(("audio:" + text).encode("utf-8"))
        return output_path


class FakeProbe:
    def __init__(self, durations: dict[str, float]):
        self.durations = durations

    def duration_seconds(self, audio_path: Path) -> float:
        return self.durations[audio_path.name]


def sample_project() -> VideoProject:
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


def test_duration_measurement_marks_audio_within_tolerance(tmp_path: Path):
    assets = generate_voiceover_assets(sample_project(), FakeVoice(), tmp_path / "project")
    report = measure_voiceover_synchronization(
        assets["manifest"],
        FakeProbe({"scene_001.wav": 2.2, "scene_002.wav": 2.7}),
        tolerance_seconds=0.5,
    )
    manifest = json.loads(assets["manifest"].read_text(encoding="utf-8"))
    assert report["status"] == "within_tolerance"
    assert manifest["scenes"][0]["measured_audio_duration_seconds"] == 2.2
    assert manifest["scenes"][1]["synchronization_status"] == "within_tolerance"
    assert manifest["synchronization_measurement"] == "duration_only_no_audio_editing"


def test_duration_measurement_flags_scene_for_manual_review(tmp_path: Path):
    assets = generate_voiceover_assets(sample_project(), FakeVoice(), tmp_path / "project")
    report = measure_voiceover_synchronization(
        assets["manifest"],
        FakeProbe({"scene_001.wav": 4.1, "scene_002.wav": 3.0}),
        tolerance_seconds=0.5,
    )
    assert report["status"] == "review_required"


def test_duration_measurement_rejects_unsafe_manifest_path(tmp_path: Path):
    assets = generate_voiceover_assets(sample_project(), FakeVoice(), tmp_path / "project")
    manifest = json.loads(assets["manifest"].read_text(encoding="utf-8"))
    manifest["scenes"][0]["audio_path"] = "../outside.wav"
    assets["manifest"].write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="unsafe audio path"):
        measure_voiceover_synchronization(assets["manifest"], FakeProbe({}))
