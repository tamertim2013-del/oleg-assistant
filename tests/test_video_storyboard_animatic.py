from pathlib import Path
import json

import pytest

from app.agents.video.storyboard_animatic import (
    build_storyboard_animatic_module,
    validate_scenario_payload,
)
from app.skills.video_agent.engine import VideoEngine, VideoEngineError


def sample_scenario():
    return {
        "theme": "История умного города",
        "title": "Город будущего",
        "premise": "Показать, как технологии помогают городу.",
        "creative_direction": "Кинематографичная инфографика с динамичной типографикой",
        "audience": "Широкая аудитория",
        "music_direction": "Оригинальная атмосферная электроника",
        "sound_design": "Мягкие интерфейсные сигналы",
        "scenes": [
            {
                "title": "Пробуждение города",
                "visual_description": "Город просыпается на рассвете, свет включается в окнах.",
                "narration": "Каждый день город начинает новую историю.",
                "duration_seconds": 6,
                "color_palette": ["#101b2b", "#e8b65a", "#f4f1e8"],
            },
            {
                "title": "Связанные системы",
                "visual_description": "Транспорт, энергия и здания обмениваются данными.",
                "narration": "Системы объединяются в единую сеть.",
                "duration_seconds": 7,
                "color_palette": ["#142b32", "#63b7a5", "#f2f0df"],
            },
            {
                "title": "Комфортная жизнь",
                "visual_description": "Жители пользуются удобной городской средой.",
                "narration": "Технологии освобождают время для людей.",
                "duration_seconds": 7,
                "color_palette": ["#29233d", "#e6a85c", "#fff4df"],
            },
        ],
    }


def make_engine(tmp_path: Path) -> VideoEngine:
    root = Path(__file__).resolve().parents[1]
    return VideoEngine(tmp_path / "workspace", tmp_path / "data", root)


def test_scenario_payload_is_validated_and_converted_to_typed_scenes():
    scenario = validate_scenario_payload(sample_scenario())
    assert scenario.title == "Город будущего"
    assert len(scenario.scenes) == 3
    assert scenario.scenes[0].color_palette == ("#101b2b", "#e8b65a", "#f4f1e8")
    assert scenario.target_duration_seconds == 20
    assert scenario.narration == (
        "Каждый день город начинает новую историю.\\n"
        "Системы объединяются в единую сеть.\\n"
        "Технологии освобождают время для людей."
    )
    assert scenario.script.startswith("Пробуждение города:")
    assert scenario.has_storyboard is True


def test_scenario_payload_rejects_unexpected_scene_fields():
    payload = sample_scenario()
    payload["scenes"][0]["javascript"] = "process.exit(1)"
    with pytest.raises(ValueError, match="unsupported"):
        validate_scenario_payload(payload)


def test_scenario_payload_rejects_malformed_palette_and_oversized_scene_text():
    payload = sample_scenario()
    payload["scenes"][0]["color_palette"] = [42]
    with pytest.raises(ValueError, match="color_palette"):
        validate_scenario_payload(payload)
    payload = sample_scenario()
    payload["scenes"][0]["visual_description"] = "x" * 1801
    with pytest.raises(ValueError, match="visual_description"):
        validate_scenario_payload(payload)


def test_storyboard_module_contains_validated_content_not_executable_model_code():
    payload = sample_scenario()
    payload["scenes"][0]["title"] = '"); process.exit(1); //'
    scenario = validate_scenario_payload(payload)
    module = build_storyboard_animatic_module(scenario)
    marker = "const STORYBOARD = "
    payload_start = module.index(marker) + len(marker)
    payload_end = module.index(";\n\nexport default", payload_start)
    embedded = json.loads(module[payload_start:payload_end])
    assert embedded["scenes"][0]["title"] == '"); process.exit(1); //'
    assert "export default k =>" in module
    assert "k.caption(t)" in module
    assert "process.exit(1)" not in module[payload_end:]


def test_engine_creates_project_from_storyboard_and_persists_animatic(tmp_path):
    engine = make_engine(tmp_path)
    result = engine.create_project_from_scenario(
        "Smart city",
        sample_scenario(),
        aspect_ratio="16:9",
        resolution="720p",
        fps=30,
        quality_preset="standard",
    )
    project = Path(result["project_path"])
    storyboard = json.loads((project / "storyboard.json").read_text(encoding="utf-8"))
    score = json.loads((project / "score.json").read_text(encoding="utf-8"))
    module = (project / "film.mjs").read_text(encoding="utf-8")
    assert result["scene_count"] == 3
    assert result["animation_mode"] == "procedural_storyboard_animatic"
    assert storyboard["scenario"]["title"] == "Город будущего"
    assert [line["text"] for line in score["lines"]] == [
        "Каждый день город начинает новую историю.",
        "Системы объединяются в единую сеть.",
        "Технологии освобождают время для людей.",
    ]
    assert score["oleg_output"]["width"] == 1280
    assert "Пробуждение города" in module
    assert "Связанные системы" in module
    assert "Comfort" not in module
    assert (project / "render_plan.json").is_file()
    inspected = engine.inspect_project(result["project_id"])
    assert inspected["storyboard"]["title"] == "Город будущего"
    assert inspected["storyboard"]["scene_count"] == 3
    assert inspected["storyboard"]["animation_mode"] == "procedural_storyboard_animatic"


def test_engine_rejects_invalid_storyboard_before_creating_project(tmp_path):
    engine = make_engine(tmp_path)
    invalid = sample_scenario()
    invalid["scenes"] = invalid["scenes"][:2]
    with pytest.raises(VideoEngineError, match="Раскадровка"):
        engine.create_project_from_scenario("Invalid", invalid)
    assert not engine.projects_dir.exists()
