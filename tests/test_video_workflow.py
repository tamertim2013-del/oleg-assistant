from pathlib import Path

import pytest

from app.agents.video.models import SceneSpec
from app.agents.video.planning import ScenarioOption, TopicAnalysis, TopicScenarioPlan
from app.agents.video.workflow import prepare_selected_video
from app.agents.video.visual_style import AspectRatio, Resolution, VideoOutputSettings


def sample_plan() -> TopicScenarioPlan:
    analysis = TopicAnalysis(
        theme="Тема ролика",
        objective="Объяснить тему",
        audience="Широкая аудитория",
        key_message="Главная мысль",
        tone="Дружелюбный",
        visual_style="Минималистичная графика",
        suggested_duration_seconds=30,
    )
    options = tuple(
        ScenarioOption(
            title=f"Сценарий {index}",
            premise="Краткая идея",
            creative_direction=f"Направление {index}",
            audience="Широкая аудитория",
            scenes=(SceneSpec("Вступление", "Абстрактная сцена", "Текст диктора.", 5),),
        )
        for index in range(3)
    )
    return TopicScenarioPlan(analysis=analysis, options=options)


def test_selected_storyboard_compiles_to_source_and_manifest(tmp_path: Path):
    project, files = prepare_selected_video(sample_plan(), 1, tmp_path / "out")
    assert project.selected_variant.title == "Сценарий 1"
    assert files["source"].is_file()
    assert files["subtitles"].is_file()
    assert files["manifest"].is_file()
    manifest = __import__("json").loads(files["manifest"].read_text(encoding="utf-8"))
    assert manifest["production_status"] == "source_prepared"
    assert manifest["voiceover_status"] == "not_generated"
    assert manifest["render_status"] == "not_rendered"
    assert len(manifest["artifacts"]["source"]["sha256"]) == 64
    assert manifest["render_segments"] == [
        {"index": 1, "start_seconds": 0.0, "end_seconds": 5.0, "duration_seconds": 5.0}
    ]


def test_selection_rejects_missing_option_and_boolean(tmp_path: Path):
    with pytest.raises(IndexError):
        prepare_selected_video(sample_plan(), 3, tmp_path / "missing")
    with pytest.raises(TypeError):
        prepare_selected_video(sample_plan(), True, tmp_path / "boolean")  # type: ignore[arg-type]


def test_manifest_rejects_artifact_outside_project_directory(tmp_path: Path):
    from app.agents.video.workflow import build_artifact_manifest
    from app.agents.video.models import VideoProject

    project = VideoProject(theme="Тема", selected_variant=sample_plan().options[0].to_storyboard_variant())
    outside = tmp_path / "outside.txt"
    outside.write_text("not inside", encoding="utf-8")
    with pytest.raises(ValueError, match="escapes"):
        build_artifact_manifest(project, {"outside": outside}, tmp_path / "project")


def test_selected_video_uses_user_output_settings_and_visual_style(tmp_path: Path):
    settings = VideoOutputSettings(AspectRatio.PORTRAIT, Resolution.FULL_HD, fps=30)
    project, files = prepare_selected_video(
        sample_plan(), 0, tmp_path / "vertical",
        output_settings=settings, visual_style_id="hand_drawn_2d",
    )
    assert (project.width, project.height) == (1080, 1920)
    assert project.visual_style_id == "hand_drawn_2d"
    import json
    manifest = json.loads(files["manifest"].read_text(encoding="utf-8"))
    assert manifest["aspect_ratio"] == "9:16"
    assert manifest["visual_style_id"] == "hand_drawn_2d"
