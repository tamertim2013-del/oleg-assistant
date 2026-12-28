from __future__ import annotations

from dataclasses import dataclass
from html import escape
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ProductCardSpec:
    product_name: str
    image_path: Path
    headline: str = "Продумано до мелочей"
    benefits: tuple[str, ...] = ()
    brand_name: str = ""
    accent_color: str = "#F4A340"
    background_color: str = "#F5F1E9"
    width: int = 1080
    height: int = 1350

    def __post_init__(self) -> None:
        if not self.product_name.strip():
            raise ValueError("product_name must not be empty")
        if len(self.benefits) > 4:
            raise ValueError("at most four benefits can be displayed")
        if self.width < 600 or self.height < 600:
            raise ValueError("card dimensions are too small")
        for color in (self.accent_color, self.background_color):
            if len(color) != 7 or not color.startswith("#") or any(c not in "0123456789abcdefABCDEF" for c in color[1:]):
                raise ValueError("colors must be #RRGGBB hex values")


def render_product_card_svg(spec: ProductCardSpec, output_path: Path) -> Path:
    """Create an editable SVG product-card composition for Figma import.

    The source photograph is referenced by basename; callers should copy the
    original photo beside the SVG. Claims are explicit inputs, never invented.
    """
    if not spec.image_path.is_file():
        raise FileNotFoundError(f"Product photo does not exist: {spec.image_path}")
    image_name = escape(spec.image_path.name, quote=True)
    title, headline, brand = escape(spec.product_name), escape(spec.headline), escape(spec.brand_name)
    scale = min(spec.width / 1080, spec.height / 1350)
    offset_x = (spec.width - 1080 * scale) / 2
    offset_y = (spec.height - 1350 * scale) / 2
    benefit_nodes = []
    for index, benefit in enumerate(spec.benefits):
        y = 1100 + index * 58
        benefit_nodes.append(
            f'<circle cx="105" cy="{y - 12}" r="10" fill="{spec.accent_color}"/>'
            f'<text x="135" y="{y}" class="benefit">{escape(benefit)}</text>'
        )
    brand_node = f'<text x="88" y="92" class="brand">{brand}</text>' if brand else ""
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{spec.width}" height="{spec.height}" viewBox="0 0 {spec.width} {spec.height}">
  <defs><clipPath id="photo"><rect x="70" y="155" width="940" height="760" rx="42"/></clipPath></defs>
  <rect width="100%" height="100%" fill="{spec.background_color}"/>
  <g transform="translate({offset_x:.3f} {offset_y:.3f}) scale({scale:.6f})">
  <rect x="0" y="0" width="1080" height="18" fill="{spec.accent_color}"/>
  {brand_node}
  <text x="88" y="145" class="headline" textLength="900" lengthAdjust="spacingAndGlyphs">{headline}</text>
  <g clip-path="url(#photo)"><image x="70" y="155" width="940" height="760" preserveAspectRatio="xMidYMid meet" xlink:href="{image_name}"/></g>
  <rect x="70" y="940" width="940" height="3" fill="{spec.accent_color}"/>
  <text x="88" y="1005" class="product" textLength="900" lengthAdjust="spacingAndGlyphs">{title}</text>
  {"".join(benefit_nodes)}
  </g>
  <style>
    .brand {{ font: 700 28px Arial, sans-serif; fill: #252525; letter-spacing: 2px; }}
    .headline {{ font: 700 42px Arial, sans-serif; fill: #252525; }}
    .product {{ font: 700 54px Arial, sans-serif; fill: #252525; }}
    .benefit {{ font: 400 30px Arial, sans-serif; fill: #353535; }}
  </style>
</svg>'''
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(svg, encoding="utf-8")
    return output_path



def render_product_card_png(spec: ProductCardSpec, output_path: Path) -> Path:
    """Rasterize the editable SVG to PNG using the application's Qt runtime."""
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    output_path.parent.mkdir(parents=True, exist_ok=True)
    svg_path = output_path.with_suffix(".svg")
    render_product_card_svg(spec, svg_path)
    renderer = QSvgRenderer(str(svg_path))
    if not renderer.isValid():
        raise ValueError("Generated product-card SVG is invalid")
    image = QImage(spec.width, spec.height, QImage.Format_ARGB32)
    image.fill(0xFFFFFFFF)
    painter = QPainter(image)
    try:
        renderer.render(painter)
    finally:
        painter.end()
    if not image.save(str(output_path), "PNG"):
        raise OSError(f"Could not write product-card PNG: {output_path}")
    return output_path
