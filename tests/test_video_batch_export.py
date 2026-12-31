from pathlib import Path

import pytest

from app.agents.video.batch_export import (
    BatchExportProfile,
    build_batch_export_plan,
    standard_export_profiles,
)
from app.agents.video.models import SceneSpec, StoryboardVariant, VideoProject
from app.agents.video.visual_style import AspectRatio, QualityPreset, Resolution, VideoContainer, VideoOutputSettings


def _project() -> VideoProject:
    storyboard = StoryboardVariant(
        title="Demo",
        creative_direction="Explainer",
        audience="General",
        target_duration_seconds=10,
        scenes=(
            SceneSpec("Opening", "A calm opening shot", "Hello", duration_seconds=5),
            SceneSpec("Ending", "A closing shot", "Goodbye", duration_seconds=5),
        ),
    )
    return VideoProject(theme="Demo topic", selected_variant=storyboard)


def test_standard_profiles_cover_landscape_portrait_square_and_lightweight() -> None:
    profiles = standard_export_profiles()
    assert len(profiles) == 4
    assert {profile.settings.aspect_ratio for profile in profiles} == {
        AspectRatio.LANDSCAPE,
        AspectRatio.PORTRAIT,
        AspectRatio.SQUARE,
    }
    assert profiles[0].settings.width == 3840
    assert profiles[0].settings.height == 2160
    assert profiles[1].settings.width == 1080
    assert profiles[1].settings.height == 1920
    assert profiles[2].settings.width == profiles[2].settings.height == 1080


def test_batch_plan_reuses_storyboard_and_style_but_changes_output_profile(tmp_path: Path) -> None:
    source = _project()
    profiles = standard_export_profiles()[:3]
    plan = build_batch_export_plan(source, profiles, tmp_path)

    assert plan.source_project_id == source.project_id
    assert plan.output_count == 3
    assert [job.output_dir for job in plan.jobs] == [
        tmp_path / "youtube_4k",
        tmp_path / "short_vertical",
        tmp_path / "square_social",
    ]
    assert all(job.project.selected_variant == source.selected_variant for job in plan.jobs)
    assert all(job.project.visual_style_id == source.visual_style_id for job in plan.jobs)
    assert [(job.project.width, job.project.height) for job in plan.jobs] == [
        (3840, 2160),
        (1080, 1920),
        (1080, 1080),
    ]
    assert source.width == 1920 and source.height == 1080


def test_batch_plan_rejects_empty_duplicate_and_excessive_profiles(tmp_path: Path) -> None:
    source = _project()
    profile = BatchExportProfile(
        "custom",
        "Custom",
        VideoOutputSettings(AspectRatio.LANDSCAPE, Resolution.HD, 24),
    )
    with pytest.raises(ValueError, match="at least one"):
        build_batch_export_plan(source, (), tmp_path)
    with pytest.raises(ValueError, match="unique"):
        build_batch_export_plan(source, (profile, profile), tmp_path)
    with pytest.raises(ValueError, match="no more than"):
        build_batch_export_plan(source, standard_export_profiles() * 4, tmp_path)


def test_batch_profile_requires_safe_slug_and_label() -> None:
    settings = VideoOutputSettings()
    with pytest.raises(ValueError, match="slug"):
        BatchExportProfile("../escape", "Bad", settings)
    with pytest.raises(ValueError, match="label"):
        BatchExportProfile("valid", "  ", settings)



def test_batch_plan_preserves_container_quality_and_custom_profile(tmp_path: Path) -> None:
    from app.agents.video.visual_style import QualityPreset, VideoContainer

    source = _project()
    profile = BatchExportProfile(
        "custom_webm",
        "Custom WebM export",
        VideoOutputSettings(
            aspect_ratio=AspectRatio.PORTRAIT_4_5,
            resolution=Resolution.FULL_HD,
            fps=50,
            container=VideoContainer.WEBM,
            quality_preset=QualityPreset.MAXIMUM,
        ),
    )
    job = build_batch_export_plan(source, (profile,), tmp_path).jobs[0]
    assert (job.project.width, job.project.height, job.project.fps) == (1080, 1350, 50)
    assert job.project.output_container == "webm"
    assert job.project.quality_preset == "maximum"
    assert source.output_container == "mp4"
    assert source.quality_preset == "high"


@pytest.mark.parametrize("container", ["avi", "mkv", ""])
def test_video_project_rejects_unsupported_output_container(container: str) -> None:
    from dataclasses import replace

    with pytest.raises(ValueError, match="output_container"):
        replace(_project(), output_container=container)


@pytest.mark.parametrize("quality", ["ultra", "best", ""])
def test_video_project_rejects_unknown_quality_preset(quality: str) -> None:
    from dataclasses import replace

    with pytest.raises(ValueError, match="quality_preset"):
        replace(_project(), quality_preset=quality)
