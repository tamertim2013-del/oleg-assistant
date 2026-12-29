from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any
from uuid import uuid4

from app.agents.video.duration_policy import validate_video_duration


@dataclass(frozen=True, slots=True)
class SceneSpec:
    """One storyboard shot with visual direction, camera, sound and timing."""
    title: str
    visual_description: str
    narration: str
    duration_seconds: float = 5.0
    on_screen_text: str = ""
    motion: str = "slow zoom"
    transition: str = "cut"
    asset_name: str = ""
    composition: str = ""
    action: str = ""
    camera: str = ""
    shot_type: str = ""
    lighting: str = ""
    color_palette: tuple[str, ...] = ()
    sound_effects: tuple[str, ...] = ()
    music_cue: str = ""
    asset_prompt: str = ""

    def __post_init__(self) -> None:
        for name in ("title", "visual_description", "narration"):
            if not getattr(self, name).strip():
                raise ValueError(f"{name} must not be empty")
        if not 0.5 <= float(self.duration_seconds) <= 120:
            raise ValueError("scene duration must be between 0.5 and 120 seconds")
        if self.transition not in {"cut", "fade", "wipe"}:
            raise ValueError("unsupported transition")
        if len(self.color_palette) > 8 or any(not item.strip() for item in self.color_palette):
            raise ValueError("color_palette must contain at most eight non-empty entries")
        if len(self.sound_effects) > 12 or any(not item.strip() for item in self.sound_effects):
            raise ValueError("sound_effects must contain at most twelve non-empty entries")


@dataclass(frozen=True, slots=True)
class StoryboardVariant:
    title: str
    creative_direction: str
    audience: str
    target_duration_seconds: int
    scenes: tuple[SceneSpec, ...]
    variant_id: str = field(default_factory=lambda: str(uuid4()))
    music_mood: str = "off"

    def __post_init__(self) -> None:
        if not self.title.strip() or not self.creative_direction.strip():
            raise ValueError("variant title and creative direction are required")
        if not self.scenes or len(self.scenes) > 120:
            raise ValueError("a storyboard must contain between 1 and 120 scenes")
        validate_video_duration(self.target_duration_seconds)
        validate_video_duration(sum(scene.duration_seconds for scene in self.scenes))
        if self.music_mood not in {"off", "calm", "bright", "pulse", "cinematic"}:
            raise ValueError("unsupported storyboard music mood")


@dataclass(frozen=True, slots=True)
class VideoProject:
    theme: str
    selected_variant: StoryboardVariant
    language: str = "ru"
    fps: int = 30
    width: int = 1920
    height: int = 1080
    project_id: str = field(default_factory=lambda: str(uuid4()))
    voice_name: str = "default"
    music_asset: str = ""
    visual_style_id: str = "cinematic_3d"
    output_resolution: str = "1080p"
    output_container: str = "mp4"
    quality_preset: str = "high"

    def __post_init__(self) -> None:
        if not self.theme.strip():
            raise ValueError("theme must not be empty")
        if self.fps not in {24, 25, 30, 50, 60}:
            raise ValueError("fps must be one of 24, 25, 30, 50, 60")
        if not 320 <= self.width <= 3840 or not 320 <= self.height <= 3840:
            raise ValueError("video dimensions are outside supported bounds")
        if self.output_container not in {"mp4", "webm", "mov"}:
            raise ValueError("output_container must be mp4, webm or mov")
        if self.quality_preset not in {"draft", "standard", "high", "maximum"}:
            raise ValueError("quality_preset must be draft, standard, high or maximum")
        validate_video_duration(self.duration_seconds)

    @property
    def duration_seconds(self) -> float:
        return sum(scene.duration_seconds for scene in self.selected_variant.scenes)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
