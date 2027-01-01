import pytest

from app.agents.video.models import SceneSpec


def test_scene_spec_captures_full_storyboard_direction():
    scene = SceneSpec(
        title="Общий план города",
        visual_description="Старинный город на рассвете",
        narration="Город просыпается.",
        duration_seconds=6,
        composition="Город занимает нижнюю треть кадра",
        action="Из окон постепенно загорается свет",
        camera="Медленный наезд с высоты",
        shot_type="Общий план",
        lighting="Холодный рассветный контровой свет",
        color_palette=("#17243A", "#E6A85C"),
        sound_effects=("Колокольный звон", "Шум пробуждающегося города"),
        music_cue="Тихие струнные нарастанием",
        asset_prompt="Панорамный исторический город без современных объектов",
    )
    assert scene.camera == "Медленный наезд с высоты"
    assert scene.color_palette == ("#17243A", "#E6A85C")
    assert scene.sound_effects[0] == "Колокольный звон"


def test_scene_spec_bounds_storyboard_metadata():
    with pytest.raises(ValueError, match="color_palette"):
        SceneSpec("Кадр", "Описание", "Текст", color_palette=("",))
    with pytest.raises(ValueError, match="sound_effects"):
        SceneSpec("Кадр", "Описание", "Текст", sound_effects=("",))
