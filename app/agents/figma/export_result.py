from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from app.agents.figma.export_selection import ExportSelection, ProductCardExportFormat
from app.agents.figma.product_card import ProductCardSpec, render_product_card_svg
from app.agents.figma.raster_export import render_product_card_jpeg, render_product_card_png


def export_selected_product_card(
    spec: ProductCardSpec, output_path: Path, selection: ExportSelection
) -> Path:
    """Export a card in the selected format or fail explicitly if unavailable."""
    if selection.format == ProductCardExportFormat.PNG:
        png_spec = replace(spec, transparent_background=selection.transparent_background)
        return render_product_card_png(png_spec, output_path)
    if selection.format == ProductCardExportFormat.JPEG:
        return render_product_card_jpeg(spec, output_path)
    if selection.format == ProductCardExportFormat.FIGMA:
        raise NotImplementedError(
            "Native Figma project export requires the authorized Figma API adapter"
        )
    if selection.format == ProductCardExportFormat.PSD:
        raise NotImplementedError(
            "Layered PSD export is not connected; no flattened substitute will be created"
        )
    raise ValueError(f"Unsupported export format: {selection.format}")


def export_editable_svg_source(spec: ProductCardSpec, output_path: Path) -> Path:
    """Write the editable SVG source used by the current Figma import workflow."""
    return render_product_card_svg(spec, output_path)
