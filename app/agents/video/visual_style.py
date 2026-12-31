from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
import re
from typing import Protocol, Sequence

from app.agents.video.models import StoryboardVariant


class AspectRatio(str, Enum):
    LANDSCAPE = "16:9"
    PORTRAIT = "9:16"
    SQUARE = "1:1"


class Resolution(str, Enum):
    HD = "720p"
    FULL_HD = "1080p"
    QHD = "1440p"
    UHD_4K = "2160p"


_RESOLUTION_DIMENSIONS = {
    Resolution.HD: (1280, 720),
    Resolution.FULL_HD: (1920, 1080),
    Resolution.QHD: (2560, 1440),
    Resolution.UHD_4K: (3840, 2160),
}


@dataclass(frozen=True, slots=True)
class VideoOutputSettings:
    aspect_ratio: AspectRatio = AspectRatio.LANDSCAPE
    resolution: Resolution = Resolution.FULL_HD
    fps: int = 30

    def __post_init__(self) -> None:
        if self.fps not in {24, 25, 30, 50, 60}:
            raise ValueError("fps must be one of 24, 25, 30, 50, 60")

    @property
    def width(self) -> int:
        long_side, short_side = _RESOLUTION_DIMENSIONS[self.resolution]
        if self.aspect_ratio == AspectRatio.LANDSCAPE:
            return long_side
        if self.aspect_ratio == AspectRatio.PORTRAIT:
            return short_side
        return short_side

    @property
    def height(self) -> int:
        long_side, short_side = _RESOLUTION_DIMENSIONS[self.resolution]
        if self.aspect_ratio == AspectRatio.LANDSCAPE:
            return short_side
        if self.aspect_ratio == AspectRatio.PORTRAIT:
            return long_side
        return short_side

    def to_dict(self) -> dict[str, object]:
        return {
            "aspect_ratio": self.aspect_ratio.value,
            "resolution": self.resolution.value,
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
        }


@dataclass(frozen=True, slots=True)
class VisualStylePreset:
    style_id: str
    name_ru: str
    name_en: str
    description_ru: str
    description_en: str
    rendering_direction: str
    prompt_suffix: str


DEFAULT_VISUAL_STYLES: tuple[VisualStylePreset, ...] = (
    VisualStylePreset("cinematic_3d", "Кинематографичный 3D", "Cinematic 3D", "Объёмные сцены, выразительный свет и кинематографическая камера.", "Volumetric scenes, expressive lighting and cinematic camera language.", "cinematic 3D animation", "high-end cinematic 3D render, physically based materials, volumetric lighting"),
    VisualStylePreset("stylized_3d", "Стилизованный 3D-мультфильм", "Stylized 3D animation", "Выразительные персонажи, мягкие формы и насыщенная анимационная подача.", "Expressive characters, soft shapes and rich animated-film presentation.", "stylized 3D animated feature", "stylized 3D animated film frame, appealing shapes, expressive character design"),
    VisualStylePreset("hand_drawn_2d", "Рисованная 2D-анимация", "Hand-drawn 2D", "Иллюстративная рисованная эстетика с живой линией и фактурой.", "Illustrated hand-drawn aesthetic with lively linework and texture.", "hand-drawn 2D animation", "hand-painted 2D animation frame, expressive linework, textured backgrounds"),
    VisualStylePreset("photoreal", "Фотореализм", "Photorealistic", "Реалистичные материалы, естественный свет и документальная камера.", "Realistic materials, natural lighting and documentary camera language.", "photorealistic live-action look", "photorealistic cinematic still, natural lighting, realistic materials and lens"),
    VisualStylePreset("isometric", "Изометрическая 3D-графика", "Isometric 3D", "Чёткие объёмные композиции, удобные для объяснения процессов и систем.", "Clear dimensional compositions suited to explaining processes and systems.", "isometric 3D illustration", "isometric 3D scene, clean geometry, legible visual hierarchy"),
    VisualStylePreset("motion_design", "Motion Design", "Motion design", "Графика, типографика, диаграммы и процедурная анимация.", "Graphic shapes, typography, diagrams and procedural animation.", "2D motion graphics", "premium motion-design frame, clean typography, geometric animation, crisp vector shapes"),
    VisualStylePreset("animated_explainer", "Динамичная 2D-инфографика", "Animated explainer", "Наглядные объясняющие ролики: геометрические маскоты, крупная типографика, интерфейсы, схемы, выноски и быстрые переходы.", "Clear explanatory videos with geometric mascots, bold typography, interface mockups, diagrams, callouts and brisk transitions.", "animated 2D infographic explainer", "animated explainer illustration, flat 2D and subtle 2.5D vector graphics, friendly geometric mascot, bold editorial typography, simplified app interface cards, labeled diagrams, connector lines, orange cream navy and teal palette, crisp cutout shapes, playful educational storytelling"),
)


@dataclass(frozen=True, slots=True)
class StylePreviewFrame:
    scene_index: int
    scene_title: str
    visual_description: str
    composition: str
    action: str
    camera: str
    asset_prompt: str
    style_id: str
    generation_prompt: str


@dataclass(frozen=True, slots=True)
class StylePreviewBoard:
    storyboard_title: str
    style: VisualStylePreset
    frames: tuple[StylePreviewFrame, ...]


def build_style_preview_board(
    storyboard: StoryboardVariant,
    style: VisualStylePreset,
    *,
    max_frames: int = 3,
) -> StylePreviewBoard:
    """Create image-generation briefs for representative frames, not the final video."""
    if not 1 <= max_frames <= 6:
        raise ValueError("max_frames must be between 1 and 6")
    scenes = storyboard.scenes
    if len(scenes) <= max_frames:
        chosen = list(enumerate(scenes, start=1))
    else:
        # Evenly sample opening, middle and ending beats while preserving story identity.
        indices = (
            [len(scenes) // 2]
            if max_frames == 1
            else sorted({round(i * (len(scenes) - 1) / (max_frames - 1)) for i in range(max_frames)})
        )
        chosen = [(index + 1, scenes[index]) for index in indices]
    frames: list[StylePreviewFrame] = []
    for index, scene in chosen:
        continuity = (
            f"Storyboard: {storyboard.title}. Keep the same characters, clothing, props, "
            "location, time of day and story continuity as the selected storyboard. "
            "Do not change the depicted action or composition between style alternatives."
        )
        prompt = " ".join(part for part in (
            continuity,
            f"Scene: {scene.title}.",
            f"Visual: {scene.visual_description}.",
            f"Composition: {scene.composition}.",
            f"Action: {scene.action}.",
            f"Camera: {scene.camera}.",
            scene.asset_prompt,
            f"Visual treatment: {style.prompt_suffix}.",
            "Single clean cinematic storyboard frame, no collage, no labels, no watermark."
        ) if part and not part.endswith(": ."))
        frames.append(StylePreviewFrame(
            scene_index=index,
            scene_title=scene.title,
            visual_description=scene.visual_description,
            composition=scene.composition,
            action=scene.action,
            camera=scene.camera,
            asset_prompt=scene.asset_prompt,
            style_id=style.style_id,
            generation_prompt=prompt,
        ))
    return StylePreviewBoard(storyboard.title, style, tuple(frames))


def build_all_style_preview_boards(
    storyboard: StoryboardVariant,
    styles: Sequence[VisualStylePreset] = DEFAULT_VISUAL_STYLES,
    *,
    max_frames: int = 3,
) -> tuple[StylePreviewBoard, ...]:
    if not styles:
        raise ValueError("at least one visual style must be provided")
    if len({style.style_id for style in styles}) != len(styles):
        raise ValueError("visual style IDs must be unique")
    return tuple(build_style_preview_board(storyboard, style, max_frames=max_frames) for style in styles)


@dataclass(frozen=True, slots=True)
class StylePreviewAsset:
    style_id: str
    scene_index: int
    scene_title: str
    image_path: Path


class StyleImageProvider(Protocol):
    def generate_image(self, prompt: str, output_path: Path) -> str | Path: ...


def generate_style_preview_assets(
    storyboard: StoryboardVariant,
    styles: Sequence[VisualStylePreset],
    provider: StyleImageProvider,
    output_dir: str | Path,
    *,
    frames_per_style: int = 3,
) -> tuple[StylePreviewAsset, ...]:
    """Generate bounded preview images and reject provider paths escaping output_dir."""
    root = Path(output_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    boards = build_all_style_preview_boards(
        storyboard, styles, max_frames=frames_per_style,
    )
    assets: list[StylePreviewAsset] = []
    for board in boards:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", board.style.style_id):
            raise ValueError("style_id must contain only letters, digits, underscore or hyphen")
        style_dir = (root / board.style.style_id).resolve()
        if style_dir != root and root not in style_dir.parents:
            raise ValueError("style output directory escapes the configured output directory")
        style_dir.mkdir(parents=True, exist_ok=True)
        for frame in board.frames:
            target = style_dir / f"scene-{frame.scene_index:02d}.png"
            if target.is_symlink():
                raise ValueError("preview target must not be a symlink")
            generated = provider.generate_image(frame.generation_prompt, target)
            if not isinstance(generated, (str, Path)):
                raise ValueError("image provider must return an output path")
            returned = Path(generated).expanduser()
            if returned.is_symlink():
                raise ValueError("image provider output must not be a symlink")
            resolved = returned.resolve()
            if resolved != root and root not in resolved.parents:
                raise ValueError("image provider returned a path outside output directory")
            if not resolved.is_file():
                raise ValueError("image provider did not create the requested preview asset")
            assets.append(StylePreviewAsset(
                style_id=board.style.style_id,
                scene_index=frame.scene_index,
                scene_title=frame.scene_title,
                image_path=resolved,
            ))
    return tuple(assets)
