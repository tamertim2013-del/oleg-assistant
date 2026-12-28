import pytest

from app.agents.video.models import SceneSpec, StoryboardVariant
from app.agents.video.visual_style import (
    AspectRatio,
    DEFAULT_VISUAL_STYLES,
    Resolution,
    VideoOutputSettings,
    build_all_style_preview_boards,
    build_style_preview_board,
)


def storyboard():
    scenes = tuple(
        SceneSpec(
            f"Scene {i}", f"Visual {i}", f"Narration {i}", 5,
            composition="wide shot", action="character walks",
            camera="slow dolly", asset_prompt="medieval village at dawn",
        )
        for i in range(1, 7)
    )
    return StoryboardVariant("The journey", "cinematic", "general", 30, scenes)


@pytest.mark.parametrize(
    "ratio,resolution,expected",
    [
        (AspectRatio.LANDSCAPE, Resolution.FULL_HD, (1920, 1080)),
        (AspectRatio.PORTRAIT, Resolution.FULL_HD, (1080, 1920)),
        (AspectRatio.SQUARE, Resolution.FULL_HD, (1080, 1080)),
        (AspectRatio.LANDSCAPE, Resolution.UHD_4K, (3840, 2160)),
        (AspectRatio.PORTRAIT, Resolution.HD, (720, 1280)),
    ],
)
def test_output_settings_resolve_dimensions(ratio, resolution, expected):
    settings = VideoOutputSettings(ratio, resolution)
    assert (settings.width, settings.height) == expected
    assert settings.to_dict()["aspect_ratio"] == ratio.value


def test_output_settings_reject_unsupported_fps():
    with pytest.raises(ValueError, match="fps"):
        VideoOutputSettings(fps=29)


def test_style_preview_uses_same_representative_storyboard_scenes():
    boards = build_all_style_preview_boards(storyboard())
    assert len(boards) == len(DEFAULT_VISUAL_STYLES)
    assert [frame.scene_index for frame in boards[0].frames] == [1, 4, 6]
    assert [frame.scene_index for frame in boards[1].frames] == [1, 4, 6]
    assert boards[0].frames[0].visual_description == boards[1].frames[0].visual_description
    assert boards[0].frames[0].generation_prompt != boards[1].frames[0].generation_prompt
    assert "same characters" in boards[0].frames[0].generation_prompt


def test_style_preview_can_show_all_scenes_for_short_storyboard():
    short = StoryboardVariant("Short", "direction", "audience", 10, (
        SceneSpec("One", "Visual", "Words", 5),
        SceneSpec("Two", "Visual", "Words", 5),
    ))
    board = build_style_preview_board(short, DEFAULT_VISUAL_STYLES[0], max_frames=3)
    assert [frame.scene_index for frame in board.frames] == [1, 2]


def test_style_preview_rejects_invalid_frame_count():
    with pytest.raises(ValueError, match="max_frames"):
        build_style_preview_board(storyboard(), DEFAULT_VISUAL_STYLES[0], max_frames=0)


def test_style_preview_supports_single_representative_frame():
    board = build_style_preview_board(storyboard(), DEFAULT_VISUAL_STYLES[0], max_frames=1)
    assert len(board.frames) == 1
    assert board.frames[0].scene_index == 4


def test_generate_style_preview_assets_calls_provider_for_each_style_and_scene(tmp_path):
    from app.agents.video.visual_style import generate_style_preview_assets

    class FakeImageProvider:
        def generate_image(self, prompt, output_path):
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(b"fake-png")
            return output_path

    styles = DEFAULT_VISUAL_STYLES[:2]
    assets = generate_style_preview_assets(
        storyboard(), styles, FakeImageProvider(), tmp_path, frames_per_style=2
    )
    assert len(assets) == 4
    assert {asset.style_id for asset in assets} == {style.style_id for style in styles}
    assert len({asset.scene_index for asset in assets if asset.style_id == styles[0].style_id}) == 2
    assert all(asset.image_path.is_file() for asset in assets)


def test_generate_style_preview_assets_rejects_provider_path_escape(tmp_path):
    from app.agents.video.visual_style import generate_style_preview_assets

    outside = tmp_path.parent / "outside.png"

    class EscapingProvider:
        def generate_image(self, prompt, output_path):
            outside.write_bytes(b"fake")
            return outside

    with pytest.raises(ValueError, match="outside output directory"):
        generate_style_preview_assets(storyboard(), DEFAULT_VISUAL_STYLES[:1], EscapingProvider(), tmp_path)


def test_animated_explainer_style_is_available_and_descriptive():
    style = next(style for style in DEFAULT_VISUAL_STYLES if style.style_id == "animated_explainer")
    assert style.name_en == "Animated explainer"
    assert "маскот" in style.description_ru
    assert "interface cards" in style.prompt_suffix
    board = build_style_preview_board(storyboard(), style, max_frames=2)
    assert len(board.frames) == 2
    assert all("animated explainer illustration" in frame.generation_prompt for frame in board.frames)



@pytest.mark.parametrize(
    "ratio,expected",
    [
        (AspectRatio.PORTRAIT_4_5, (1080, 1350)),
        (AspectRatio.LANDSCAPE_3_2, (1620, 1080)),
        (AspectRatio.PORTRAIT_2_3, (1080, 1620)),
        (AspectRatio.LANDSCAPE_4_3, (1440, 1080)),
        (AspectRatio.PORTRAIT_3_4, (1080, 1440)),
    ],
)
def test_social_aspect_ratios_resolve_against_resolution_short_edge(ratio, expected):
    settings = VideoOutputSettings(aspect_ratio=ratio, resolution=Resolution.FULL_HD)
    assert (settings.width, settings.height) == expected


def test_output_settings_serialize_container_and_quality():
    from app.agents.video.visual_style import QualityPreset, VideoContainer

    settings = VideoOutputSettings(
        container=VideoContainer.WEBM,
        quality_preset=QualityPreset.MAXIMUM,
    )
    assert settings.to_dict()["container"] == "webm"
    assert settings.to_dict()["quality_preset"] == "maximum"


def test_output_settings_support_validated_custom_dimensions():
    from app.agents.video.visual_style import VideoContainer

    settings = VideoOutputSettings(
        aspect_ratio=AspectRatio.CUSTOM,
        resolution=Resolution.CUSTOM,
        container=VideoContainer.MOV,
        custom_width=1600,
        custom_height=900,
    )
    assert (settings.width, settings.height) == (1600, 900)
    assert settings.to_dict()["container"] == "mov"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"aspect_ratio": AspectRatio.CUSTOM},
        {"resolution": Resolution.CUSTOM},
        {"custom_width": 1600},
        {"aspect_ratio": AspectRatio.PORTRAIT_4_5, "custom_width": 1600, "custom_height": 900},
        {"aspect_ratio": AspectRatio.CUSTOM, "resolution": Resolution.CUSTOM, "custom_width": 1599, "custom_height": 900},
    ],
)
def test_output_settings_reject_incomplete_or_incompatible_custom_dimensions(kwargs):
    with pytest.raises(ValueError):
        VideoOutputSettings(**kwargs)


def test_builtin_style_library_covers_major_visual_families():
    style_ids = {style.style_id for style in DEFAULT_VISUAL_STYLES}
    assert {
        "cinematic_3d", "photoreal", "anime_original", "documentary",
        "paper_cutout", "clay_stop_motion", "miniature_world", "whiteboard",
    }.issubset(style_ids)
    boards = build_all_style_preview_boards(storyboard())
    assert len(boards) == len(style_ids)
    assert all(board.frames and board.style.style_id in style_ids for board in boards)
