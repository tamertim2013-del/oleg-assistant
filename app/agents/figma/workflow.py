from __future__ import annotations

import shutil
from typing import Any
from dataclasses import replace
from pathlib import Path

from app.agents.figma.photo_intake import ProductPhotoAnalysis, ProductPhotoAnalyzer, inspect_product_photo
from app.agents.figma.product_card import ProductCardSpec, render_product_card_png, render_product_card_svg


def create_product_card_from_photo(
    image_path: Path,
    analyzer: ProductPhotoAnalyzer,
    output_dir: Path,
    *,
    export_png: bool = False,
) -> tuple[ProductPhotoAnalysis, ProductCardSpec, dict[str, Path]]:
    """Turn one supplied product photo into a portable editable card package.

    The original image is copied beside the SVG because SVG image references
    are relative. PNG export is optional and requires the application's Qt
    runtime; no Figma API call is implied by this local export.
    """
    analysis, initial_spec = inspect_product_photo(image_path, analyzer)
    output_dir.mkdir(parents=True, exist_ok=True)
    source_copy = output_dir / f"product_source{initial_spec.image_path.suffix.lower()}"
    if initial_spec.image_path.resolve() != source_copy.resolve():
        shutil.copy2(initial_spec.image_path, source_copy)
    spec = replace(initial_spec, image_path=source_copy)
    svg_path = output_dir / "product_card.svg"
    files: dict[str, Path] = {"source_photo": source_copy}
    if export_png:
        png_path = output_dir / "product_card.png"
        render_product_card_png(spec, png_path)
        files["svg"] = png_path.with_suffix(".svg")
        files["png"] = png_path
    else:
        files["svg"] = render_product_card_svg(spec, svg_path)
    return analysis, spec, files


def create_product_card_with_local_ollama(
    image_path: Path,
    model: str,
    output_dir: Path,
    *,
    export_png: bool = False,
    client: Any | None = None,
) -> tuple[ProductPhotoAnalysis, ProductCardSpec, dict[str, Path]]:
    """Convenience photo-only workflow using a local Ollama vision model."""
    from app.agents.figma.ollama_vision import OllamaProductPhotoAnalyzer

    return create_product_card_from_photo(
        image_path,
        OllamaProductPhotoAnalyzer(model, client=client),
        output_dir,
        export_png=export_png,
    )
