from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.agents.figma.product_card import ProductCardSpec


MAX_PRODUCT_PHOTO_BYTES = 20 * 1024 * 1024
ALLOWED_PHOTO_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}


@dataclass(frozen=True, slots=True)
class ProductPhotoAnalysis:
    product_label: str
    visual_summary: str
    confidence: float
    suggested_accent_color: str = "#F4A340"

    def __post_init__(self) -> None:
        if not self.visual_summary.strip():
            raise ValueError("visual summary must not be empty")
        if not 0 <= self.confidence <= 1:
            raise ValueError("confidence must be between 0 and 1")


class ProductPhotoAnalyzer(Protocol):
    """Vision provider contract; implementation may use a local multimodal model."""

    def analyze(self, image_path: Path) -> ProductPhotoAnalysis: ...


def inspect_product_photo(image_path: Path, analyzer: ProductPhotoAnalyzer) -> tuple[ProductPhotoAnalysis, ProductCardSpec]:
    """Accept one photo and prepare a safe first card brief without invented claims."""
    path = image_path.expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"Product photo does not exist: {path}")
    if path.suffix.lower() not in ALLOWED_PHOTO_SUFFIXES:
        raise ValueError("supported product photos are JPG, PNG and WEBP")
    if path.stat().st_size <= 0 or path.stat().st_size > MAX_PRODUCT_PHOTO_BYTES:
        raise ValueError("product photo must be between 1 byte and 20 MB")
    analysis = analyzer.analyze(path)
    label = analysis.product_label.strip() or "Товар"
    spec = ProductCardSpec(
        product_name=label,
        image_path=path,
        headline="Знакомьтесь",
        benefits=(),
        accent_color=analysis.suggested_accent_color,
    )
    return analysis, spec
