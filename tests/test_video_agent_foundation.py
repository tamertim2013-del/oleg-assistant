from pathlib import Path

import pytest

from app.agents.video.models import SceneSpec, StoryboardVariant, VideoProject
from app.agents.video.production import build_srt, render_remotion_source, write_video_project


def sample_project() -> VideoProject:
    variant = StoryboardVariant(
        title="Объясняющий ролик",
        creative_direction="Современная документальная анимация",
        audience="Широкая аудитория",
        target_duration_seconds=8,
        scenes=(
            SceneSpec("Проблема", "Строительная площадка", "Строительство меняется.", 3, "Новый этап"),
            SceneSpec("Решение", "Цифровая модель здания", "Искусственный интеллект помогает командам.", 5),
        ),
    )
    return VideoProject(theme="ИИ в строительстве", selected_variant=variant)


def test_video_project_duration_and_srt_are_scene_aligned():
    project = sample_project()
    subtitles = build_srt(project)
    assert project.duration_seconds == 8
    assert "00:00:00,000 --> 00:00:03,000" in subtitles
    assert "00:00:03,000 --> 00:00:08,000" in subtitles
    assert "Искусственный интеллект помогает командам." in subtitles


def test_remotion_source_serializes_storyboard_as_data_not_executable_input():
    source = render_remotion_source(sample_project())
    assert "export const Video" in source
    assert "<Sequence" in source
    assert "scene.voiceoverSrc ? <Audio" in source
    assert "staticFile(scene.voiceoverSrc)" in source
    assert "Строительная площадка" in source


def test_video_project_writes_source_subtitles_and_voiceover_script(tmp_path: Path):
    files = write_video_project(sample_project(), tmp_path / "project")
    assert set(files) == {"project", "source", "root", "entry", "package", "subtitles", "voiceover_script"}
    assert all(path.exists() for path in files.values())
    assert "Строительство меняется." in files["voiceover_script"].read_text(encoding="utf-8")
    assert "registerRoot(Root)" in files["entry"].read_text(encoding="utf-8")
    assert "remotion render" in files["package"].read_text(encoding="utf-8")


def test_scene_rejects_empty_narration_and_invalid_transition():
    with pytest.raises(ValueError, match="narration"):
        SceneSpec("Сцена", "Описание", " ")
    with pytest.raises(ValueError, match="transition"):
        SceneSpec("Сцена", "Описание", "Текст", transition="unknown")


def test_remotion_source_uses_storyboard_camera_palette_and_action():
    variant = StoryboardVariant(
        title="Детальная раскадровка",
        creative_direction="Кинематографичная графика",
        audience="Широкая аудитория",
        target_duration_seconds=6,
        scenes=(
            SceneSpec(
                "Город просыпается",
                "Исторический город на рассвете",
                "Начинается новый день.",
                6,
                camera="Медленный наезд",
                shot_type="Общий план",
                action="В окнах загорается свет",
                composition="Город в нижней трети кадра",
                color_palette=("#17243A", "#E6A85C", "#FFFFFF"),
                sound_effects=("Колокольный звон",),
                music_cue="Тихие струнные",
                asset_prompt="Панорама исторического города",
            ),
        ),
    )
    source = render_remotion_source(VideoProject(theme="Исторический город", selected_variant=variant))
    assert "Медленный наезд" in source
    assert "Общий план" in source
    assert "В окнах загорается свет" in source
    assert "#E6A85C" in source
    assert "scene.camera" in source
    assert "scene.palette" in source
