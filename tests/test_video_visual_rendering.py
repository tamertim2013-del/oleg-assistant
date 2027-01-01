from app.agents.video.models import SceneSpec, StoryboardVariant, VideoProject
from app.agents.video.production import render_remotion_source
from app.agents.video.visual_rendering import build_visual_render_config
from app.agents.video.visual_style import DEFAULT_VISUAL_STYLES


def _project(style_id: str = "cinematic_3d", width: int = 1920, height: int = 1080) -> VideoProject:
    storyboard = StoryboardVariant(
        title="A small story",
        creative_direction="Explainer",
        audience="General",
        target_duration_seconds=5,
        scenes=(
            SceneSpec(
                title="Opening",
                visual_description="A sunrise over a quiet town",
                narration="A new day begins.",
                duration_seconds=5,
                on_screen_text="A new day",
                composition="Wide establishing shot",
                action="The sun rises",
                camera="Slow push in",
                shot_type="Establishing",
            ),
        ),
    )
    return VideoProject(
        theme="A new day",
        selected_variant=storyboard,
        visual_style_id=style_id,
        width=width,
        height=height,
    )


def test_every_builtin_visual_style_has_a_distinct_render_treatment() -> None:
    configs = [build_visual_render_config(_project(style.style_id)) for style in DEFAULT_VISUAL_STYLES]
    assert len({config["background"] for config in configs}) == len(DEFAULT_VISUAL_STYLES)
    assert len({config["font_family"] for config in configs}) >= 4
    assert {config["style_id"] for config in configs} == {
        "cinematic_3d", "stylized_3d", "hand_drawn_2d",
        "photoreal", "isometric", "motion_design", "animated_explainer",
    }


def test_canvas_layout_adapts_safe_areas_and_orientation() -> None:
    landscape = build_visual_render_config(_project(width=1920, height=1080))
    portrait = build_visual_render_config(_project(width=1080, height=1920))
    square = build_visual_render_config(_project(width=1080, height=1080))

    assert landscape["orientation"] == "landscape"
    assert portrait["orientation"] == "portrait"
    assert portrait["verticalLayout"] is True
    assert portrait["safeMargin"] == round(1080 * 0.075)
    assert landscape["safeMargin"] == round(1080 * 0.085)
    assert square["orientation"] == "square"
    assert square["verticalLayout"] is False


def test_remotion_source_embeds_style_tokens_and_portrait_safe_layout() -> None:
    source = render_remotion_source(_project("motion_design", 1080, 1920))

    assert '"style_id":"motion_design"' in source
    assert '"orientation":"portrait"' in source
    assert "visualStyle.verticalLayout" in source
    assert "visualStyle.safeMargin" in source
    assert "width: 1080, height: 1920" in source
    assert "visualStyle.panel_background" in source


def test_unknown_style_fails_before_source_generation() -> None:
    project = _project("unregistered_style")
    try:
        render_remotion_source(project)
    except ValueError as exc:
        assert "unsupported visual style" in str(exc)
    else:
        raise AssertionError("unknown visual style must be rejected")


def test_animated_explainer_has_its_own_palette_and_infographic_layer() -> None:
    config = build_visual_render_config(_project("animated_explainer", 1080, 1920))
    assert config["accent"] == "#f15b3a"
    assert config["background"] == "#fff8ec"
    assert config["orientation"] == "portrait"
    source = render_remotion_source(_project("animated_explainer", 1080, 1920))
    assert 'visualStyle.style_id === "animated_explainer"' in source
    assert "АНАЛИЗ" in source and "РЕШЕНИЕ" in source
