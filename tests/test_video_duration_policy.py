import pytest

from app.agents.video.duration_policy import (
    MAX_VIDEO_DURATION_SECONDS,
    MIN_VIDEO_DURATION_SECONDS,
    build_render_segments,
    validate_video_duration,
)
from app.agents.video.models import SceneSpec, StoryboardVariant, VideoProject


def test_supported_video_duration_starts_at_five_seconds_and_reaches_one_hour():
    assert validate_video_duration(MIN_VIDEO_DURATION_SECONDS) == 5
    assert validate_video_duration(MAX_VIDEO_DURATION_SECONDS) == 3600


@pytest.mark.parametrize("duration", [0, 4.99, 3600.01, 7200])
def test_video_duration_outside_supported_range_is_rejected(duration):
    with pytest.raises(ValueError, match="between 5 and 3600"):
        validate_video_duration(duration)


def test_long_video_is_split_into_five_minute_render_chunks():
    segments = build_render_segments(901)
    assert [segment.duration_seconds for segment in segments] == [300, 300, 300, 1]
    assert segments[0].start_seconds == 0
    assert segments[-1].end_seconds == 901
    assert sum(segment.duration_seconds for segment in segments) == 901


def test_render_segment_size_must_be_positive():
    with pytest.raises(ValueError, match="positive"):
        build_render_segments(30, segment_seconds=0)


def test_video_project_accepts_five_seconds_and_sixty_minutes():
    short_scene = SceneSpec("Кадр", "Описание", "Озвучка", 5)
    short_variant = StoryboardVariant("Короткий", "Графика", "Все", 5, (short_scene,))
    assert VideoProject("Тема", short_variant).duration_seconds == 5

    long_scenes = tuple(
        SceneSpec(f"Кадр {index}", "Описание", "Озвучка", 120)
        for index in range(30)
    )
    long_variant = StoryboardVariant("Длинный", "Документальный", "Все", 3600, long_scenes)
    assert VideoProject("Тема", long_variant).duration_seconds == 3600


def test_storyboard_rejects_total_duration_over_sixty_minutes():
    scenes = tuple(
        SceneSpec(f"Кадр {index}", "Описание", "Озвучка", 120)
        for index in range(30)
    ) + (SceneSpec("Финал", "Описание", "Озвучка", 1),)
    with pytest.raises(ValueError, match="between 5 and 3600"):
        StoryboardVariant("Слишком длинный", "Документальный", "Все", 3600, scenes)
