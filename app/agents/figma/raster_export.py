from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory

from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

from app.agents.figma.product_card import ProductCardSpec, render_product_card_svg


_QT_APPLICATION: QGuiApplication | None = None


def _ensure_qt_application() -> None:
    """Initialize Qt's GUI services for headless SVG/font rendering when needed."""
    global _QT_APPLICATION
    if QGuiApplication.instance() is None:
        _QT_APPLICATION = QGuiApplication([])


def render_product_card_raster(
    spec: ProductCardSpec,
    output_path: Path,
    *,
    image_format: str,
    jpeg_quality: int = 95,
) -> Path:
    """Render a product card to PNG or JPEG using Qt's SVG renderer."""
    normalized = image_format.upper()
    if normalized not in {"PNG", "JPEG"}:
        raise ValueError("image_format must be PNG or JPEG")
    if not 1 <= jpeg_quality <= 100:
        raise ValueError("jpeg_quality must be between 1 and 100")
    if normalized == "JPEG" and spec.transparent_background:
        raise ValueError("JPEG does not support a transparent background")
    allowed = {".png"} if normalized == "PNG" else {".jpg", ".jpeg"}
    if output_path.suffix.lower() not in allowed:
        raise ValueError("output extension does not match requested raster format")
    if not spec.image_path.is_file():
        raise FileNotFoundError(f"Product photo does not exist: {spec.image_path}")

    with TemporaryDirectory(prefix="oleg-figma-raster-") as temp_dir:
        temp_root = Path(temp_dir)
        photo_copy = temp_root / spec.image_path.name
        copy2(spec.image_path, photo_copy)
        svg_path = temp_root / "render-source.svg"
        render_product_card_svg(replace(spec, image_path=photo_copy), svg_path)
        _ensure_qt_application()
        renderer = QSvgRenderer(str(svg_path))
        if not renderer.isValid():
            raise ValueError("Generated product-card SVG is invalid")

        # Transparent PNG starts with an alpha-zero canvas; SVG background is omitted.
        image = QImage(spec.width, spec.height, QImage.Format.Format_ARGB32)
        image.fill(0x00000000 if spec.transparent_background else 0xFFFFFFFF)
        painter = QPainter(image)
        try:
            renderer.render(painter)
        finally:
            painter.end()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if normalized == "JPEG":
        saved = image.convertToFormat(QImage.Format.Format_RGB32).save(
            str(output_path), "JPEG", jpeg_quality
        )
    else:
        saved = image.save(str(output_path), "PNG")
    if not saved:
        raise OSError(f"Could not write {normalized} export: {output_path}")
    return output_path


def render_product_card_png(spec: ProductCardSpec, output_path: Path) -> Path:
    return render_product_card_raster(spec, output_path, image_format="PNG")


def render_product_card_jpeg(
    spec: ProductCardSpec, output_path: Path, *, quality: int = 95
) -> Path:
    return render_product_card_raster(
        spec, output_path, image_format="JPEG", jpeg_quality=quality
    )
