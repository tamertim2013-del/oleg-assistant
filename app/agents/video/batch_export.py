from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
import re
from typing import Sequence

from app.agents.video.models import VideoProject
from app.agents.video.visual_style import VideoOutputSettings


@dataclass(frozen=True, slots=True)
class BatchExportProfile:
    """One requested delivery variant derived from the same approved video project."""

    profile_id: str
    label: str
    settings: VideoOutputSettings

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", self.profile_id):
            raise ValueError("profile_id must be a short lowercase slug")
        if not self.label.strip():
            raise ValueError("profile label must not be empty")


@dataclass(frozen=True, slots=True)
class BatchExportJob:
    profile: BatchExportProfile
    project: VideoProject
    output_dir: Path


@dataclass(frozen=True, slots=True)
class BatchExportPlan:
    source_project_id: str
    jobs: tuple[BatchExportJob, ...]

    @property
    def output_count(self) -> int:
        return len(self.jobs)


def build_batch_export_plan(
    project: VideoProject,
    profiles: Sequence[BatchExportProfile],
    output_root: Path,
    *,
    max_outputs: int = 12,
) -> BatchExportPlan:
    """Create deterministic per-profile projects without rendering or mutating the source.

    Each job reuses the approved storyboard, narration, language and visual style.
    Only output dimensions and frame rate vary. A downstream renderer is responsible
    for layout-aware scene reflow; this planner does not crop or render media.
    """
    if not profiles:
        raise ValueError("at least one export profile is required")
    if len(profiles) > max_outputs:
        raise ValueError(f"no more than {max_outputs} export profiles are allowed")
    ids = [profile.profile_id for profile in profiles]
    if len(ids) != len(set(ids)):
        raise ValueError("export profile IDs must be unique")
    output_root = Path(output_root)
    jobs: list[BatchExportJob] = []
    for profile in profiles:
        settings = profile.settings
        variant_project = replace(
            project,
            fps=settings.fps,
            output_container=settings.container.value,
            quality_preset=settings.quality_preset.value,
            width=settings.width,
            height=settings.height,
            output_resolution=settings.resolution.value,
        )
        jobs.append(BatchExportJob(
            profile=profile,
            project=variant_project,
            output_dir=output_root / profile.profile_id,
        ))
    return BatchExportPlan(source_project_id=project.project_id, jobs=tuple(jobs))


def standard_export_profiles() -> tuple[BatchExportProfile, ...]:
    """Common platform-neutral delivery presets; users may select any subset."""
    from app.agents.video.visual_style import AspectRatio, Resolution

    return (
        BatchExportProfile(
            "youtube_4k",
            "YouTube · 16:9 · 4K · 30 FPS",
            VideoOutputSettings(AspectRatio.LANDSCAPE, Resolution.UHD_4K, 30),
        ),
        BatchExportProfile(
            "short_vertical",
            "Shorts / Reels / TikTok · 9:16 · 1080p · 30 FPS",
            VideoOutputSettings(AspectRatio.PORTRAIT, Resolution.FULL_HD, 30),
        ),
        BatchExportProfile(
            "square_social",
            "VK / Telegram · 1:1 · 1080p · 30 FPS",
            VideoOutputSettings(AspectRatio.SQUARE, Resolution.FULL_HD, 30),
        ),
        BatchExportProfile(
            "lightweight",
            "Lightweight · 16:9 · 720p · 25 FPS",
            VideoOutputSettings(AspectRatio.LANDSCAPE, Resolution.HD, 25),
        ),
    )
