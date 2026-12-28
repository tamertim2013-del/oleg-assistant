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
