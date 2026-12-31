from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Protocol, Sequence

from app.agents.video.models import StoryboardVariant


class AspectRatio(str, Enum):
    LANDSCAPE = "16:9"
    PORTRAIT = "9:16"
    SQUARE = "1:1"
    PORTRAIT_4_5 = "4:5"
    LANDSCAPE_3_2 = "3:2"
    PORTRAIT_2_3 = "2:3"
    LANDSCAPE_4_3 = "4:3"
    PORTRAIT_3_4 = "3:4"
    CUSTOM = "custom"


class Resolution(str, Enum):
    SD = "480p"
    HD = "720p"
    FULL_HD = "1080p"
    QHD = "1440p"
    UHD_4K = "2160p"
    CUSTOM = "custom"


class VideoContainer(str, Enum):
    MP4 = "mp4"
    WEBM = "webm"
    MOV = "mov"


class QualityPreset(str, Enum):
    DRAFT = "draft"
    STANDARD = "standard"
    HIGH = "high"
    MAXIMUM = "maximum"


_RESOLUTION_DIMENSIONS = {
    Resolution.SD: (854, 480),
    Resolution.HD: (1280, 720),
    Resolution.FULL_HD: (1920, 1080),
    Resolution.QHD: (2560, 1440),
    Resolution.UHD_4K: (3840, 2160),
}


@dataclass(frozen=True, slots=True)
class VideoOutputSettings:
    """Validated, serializable output profile shared by preview and export flows."""

    aspect_ratio: AspectRatio = AspectRatio.LANDSCAPE
    resolution: Resolution = Resolution.FULL_HD
    fps: int = 30
    container: VideoContainer = VideoContainer.MP4
    quality_preset: QualityPreset = QualityPreset.HIGH
    custom_width: int | None = None
    custom_height: int | None = None

    def __post_init__(self) -> None:
        if self.fps not in {24, 25, 30, 50, 60}:
            raise ValueError("fps must be one of 24, 25, 30, 50, 60")
        if (self.custom_width is None) != (self.custom_height is None):
            raise ValueError("custom_width and custom_height must be provided together")
        if self.custom_width is not None:
            for name, value in (("custom_width", self.custom_width), ("custom_height", self.custom_height)):
                if isinstance(value, bool) or not isinstance(value, int) or value < 320 or value > 3840 or value % 2:
                    raise ValueError(f"{name} must be an even integer between 320 and 3840")
        if self.aspect_ratio == AspectRatio.CUSTOM and self.custom_width is None:
            raise ValueError("custom aspect ratio requires custom_width and custom_height")
        if self.resolution == Resolution.CUSTOM and self.custom_width is None:
            raise ValueError("custom resolution requires custom_width and custom_height")
        if self.custom_width is not None and self.aspect_ratio != AspectRatio.CUSTOM:
            expected = self._ratio_value(self.aspect_ratio)
            actual = self.custom_width / self.custom_height
            if abs(actual - expected) > 0.015:
                raise ValueError("custom dimensions do not match the selected aspect_ratio")

    @staticmethod
    def _ratio_value(ratio: AspectRatio) -> float:
        if ratio == AspectRatio.CUSTOM:
            raise ValueError("custom aspect ratio has no fixed numeric ratio")
        width, height = (int(part) for part in ratio.value.split(":"))
        return width / height

    @property
    def width(self) -> int:
        if self.custom_width is not None:
            return self.custom_width
        long_side, short_side = _RESOLUTION_DIMENSIONS[self.resolution]
        if self.aspect_ratio == AspectRatio.SQUARE:
            return short_side
        ratio = self._ratio_value(self.aspect_ratio)
        if ratio < 1:
            return short_side
        return round(short_side * ratio / 2) * 2

    @property
    def height(self) -> int:
        if self.custom_height is not None:
            return self.custom_height
        long_side, short_side = _RESOLUTION_DIMENSIONS[self.resolution]
        if self.aspect_ratio == AspectRatio.SQUARE:
            return short_side
        ratio = self._ratio_value(self.aspect_ratio)
        if ratio < 1:
            return round(short_side / ratio / 2) * 2
        return short_side

    def to_dict(self) -> dict[str, object]:
        return {
            "container": self.container.value,
            "aspect_ratio": self.aspect_ratio.value,
            "resolution": self.resolution.value,
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "quality_preset": self.quality_preset.value,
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
    VisualStylePreset("anime_original", "Оригинальная аниме-эстетика", "Original anime-inspired", "Выразительная авторская 2D/2.5D-анимация, динамичные позы и выразительная композиция без копирования конкретных произведений или художников.", "Original anime-inspired 2D/2.5D animation with expressive poses and dynamic composition, without imitating a specific work or artist.", "original anime-inspired animation", "original anime-inspired visual language, expressive character acting, dynamic cinematic composition, detailed painted backgrounds, original character designs"),
    VisualStylePreset("documentary", "Документальный реализм", "Documentary realism", "Наблюдательная камера, естественный свет, сдержанный монтаж и достоверная визуальная подача.", "Observational camera, natural light, restrained editing and grounded visual storytelling.", "documentary live-action cinematography", "documentary film still, natural available light, observational framing, authentic environments, restrained color grading"),
    VisualStylePreset("paper_cutout", "Бумажная аппликация", "Paper cutout", "Многослойные бумажные декорации, фактура волокон и мягкие тени.", "Layered paper scenery, tactile fibers and soft dimensional shadows.", "layered paper-craft animation", "layered paper cutout animation, visible paper fibers, handcrafted edges, dimensional soft shadows, miniature paper sets"),
    VisualStylePreset("clay_stop_motion", "Пластилиновый stop-motion", "Clay stop-motion", "Тактильные пластилиновые персонажи, отпечатки ручной лепки и покадровая пластика.", "Tactile clay characters, handmade fingerprints and frame-by-frame movement.", "clay stop-motion animation", "handmade claymation frame, tactile sculpted surfaces, subtle fingerprints, miniature practical sets, stop-motion imperfections"),
    VisualStylePreset("miniature_world", "Миниатюрный мир", "Miniature world", "Детализированные макеты, миниатюрные материалы и выразительная глубина резкости.", "Detailed miniature sets, scale materials and expressive depth of field.", "cinematic miniature diorama", "highly detailed miniature diorama, realistic scale materials, practical model-making details, tilt-shift depth of field"),
    VisualStylePreset("whiteboard", "Рисованная whiteboard-анимация", "Whiteboard explainer", "Пошаговое появление рисунков, схем и подписей на чистом фоне.", "Step-by-step drawing of illustrations, diagrams and labels on a clean background.", "whiteboard explainer animation", "clean whiteboard animation frame, hand-drawn black line art, selective accent colors, clear diagram hierarchy, progressive drawing sequence"),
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
            else sorted({int(i * (len(scenes) - 1) / (max_frames - 1) + 0.5) for i in range(max_frames)})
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
    """A generated still used to compare a style against the same storyboard beat."""

    style_id: str
    scene_index: int
    scene_title: str
    image_path: Path
    generation_prompt: str


class StyleImageProvider(Protocol):
    """Minimal image-provider contract; implementations must write to output_path."""

    def generate_image(self, prompt: str, output_path: Path) -> Path | str:
        ...


def generate_style_preview_assets(
    storyboard: StoryboardVariant,
    styles: Sequence[VisualStylePreset],
    provider: StyleImageProvider,
    output_dir: Path,
    *,
    frames_per_style: int = 3,
) -> tuple[StylePreviewAsset, ...]:
    """Generate comparable storyboard stills and reject provider path escapes.

    The provider receives a destination controlled by Oleg. Its returned path must
    resolve to that exact destination and remain inside the managed output folder.
    """
    import re

    if not styles:
        raise ValueError("at least one visual style must be provided")
    if len({style.style_id for style in styles}) != len(styles):
        raise ValueError("visual style IDs must be unique")
    if not 1 <= frames_per_style <= 6:
        raise ValueError("frames_per_style must be between 1 and 6")
    for style in styles:
        if not re.fullmatch(r"[a-z][a-z0-9_]{1,63}", style.style_id):
            raise ValueError("visual style ID is not a safe directory name")

    root = Path(output_dir)
    if root.is_symlink():
        raise ValueError("style preview output directory must not be a symbolic link")
    root.mkdir(parents=True, exist_ok=True)
    root = root.resolve(strict=True)

    assets: list[StylePreviewAsset] = []
    for board in build_all_style_preview_boards(
        storyboard, styles, max_frames=frames_per_style
    ):
        style_dir = root / board.style.style_id
        style_dir.mkdir(parents=True, exist_ok=True)
        if style_dir.is_symlink() or not style_dir.resolve(strict=True).is_relative_to(root):
            raise ValueError("style preview directory resolves outside output directory")

        for frame in board.frames:
            destination = style_dir / f"scene-{frame.scene_index:03d}.png"
            if destination.is_symlink():
                raise ValueError("style preview destination must not be a symbolic link")
            returned = provider.generate_image(frame.generation_prompt, destination)
            returned_path = Path(returned)
            if returned_path.is_symlink():
                raise ValueError("style preview provider returned a symbolic link")
            resolved = returned_path.resolve(strict=False)
            if not resolved.is_relative_to(root):
                raise ValueError("style preview provider returned a path outside output directory")
            if resolved != destination.resolve(strict=False):
                raise ValueError("style preview provider must write to the requested output path")
            if not destination.is_file():
                raise ValueError("style preview provider did not create an image file")
            assets.append(StylePreviewAsset(
                style_id=frame.style_id,
                scene_index=frame.scene_index,
                scene_title=frame.scene_title,
                image_path=destination,
                generation_prompt=frame.generation_prompt,
            ))
    return tuple(assets)
