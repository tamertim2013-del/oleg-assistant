from __future__ import annotations

import shutil
from dataclasses import dataclass, replace
from pathlib import Path

from app.agents.figma.product_card import ProductCardSpec, render_product_card_svg


@dataclass(frozen=True, slots=True)
class ProductCardExportProfile:
    profile_id: str
    label: str
    width: int
    height: int

    def __post_init__(self) -> None:
        if not self.profile_id or any(ch not in "abcdefghijklmnopqrstuvwxyz0123456789-_" for ch in self.profile_id):
            raise ValueError("profile_id must be a lowercase slug")
        if not self.label.strip():
            raise ValueError("profile label must not be empty")
        if self.width < 600 or self.height < 600:
            raise ValueError("export dimensions must be at least 600 pixels")


DEFAULT_PRODUCT_CARD_PROFILES = (
    ProductCardExportProfile("marketplace-4x5", "Marketplace portrait 4:5", 1080, 1350),
    ProductCardExportProfile("square-1x1", "Square social 1:1", 1080, 1080),
    ProductCardExportProfile("story-9x16", "Vertical story 9:16", 1080, 1920),
    ProductCardExportProfile("landscape-16x9", "Landscape 16:9", 1920, 1080),
)


def export_product_card_variants(
    spec: ProductCardSpec,
    output_dir: Path,
    *,
    profiles: tuple[ProductCardExportProfile, ...] = DEFAULT_PRODUCT_CARD_PROFILES,
) -> dict[str, Path]:
    """Export one approved card design into several editable SVG canvases.

    The original photo is copied once beside all SVGs so their relative image
    references remain portable when the export folder is moved or imported.
    """
    if not profiles:
        raise ValueError("at least one export profile is required")
    ids = [profile.profile_id for profile in profiles]
    if len(ids) != len(set(ids)):
        raise ValueError("export profile IDs must be unique")
    if not spec.image_path.is_file():
        raise FileNotFoundError(f"Product photo does not exist: {spec.image_path}")
    root = Path(output_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    photo_copy = root / f"product_source{spec.image_path.suffix.lower()}"
    if spec.image_path.resolve() != photo_copy.resolve():
        shutil.copy2(spec.image_path, photo_copy)
    portable_spec = replace(spec, image_path=photo_copy)
    results: dict[str, Path] = {"source_photo": photo_copy}
    for profile in profiles:
        destination = (root / f"{profile.profile_id}.svg").resolve()
        try:
            destination.relative_to(root)
        except ValueError as exc:
            raise ValueError("export path escapes output directory") from exc
        variant = replace(portable_spec, width=profile.width, height=profile.height)
        results[profile.profile_id] = render_product_card_svg(variant, destination)
    return results
