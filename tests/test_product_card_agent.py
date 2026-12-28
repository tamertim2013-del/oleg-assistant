from pathlib import Path

import pytest

from app.agents.figma.product_card import ProductCardSpec, render_product_card_svg


def test_product_card_svg_is_editable_and_escapes_user_text(tmp_path: Path):
    spec = ProductCardSpec(
        product_name="Кружка <Сталь>",
        image_path=tmp_path / "товар & фото.jpg",
        benefits=("Нержавеющая сталь", "Удобная крышка"),
        brand_name="Мастерская",
    )
    spec.image_path.write_bytes(b"test-image-placeholder")
    output = render_product_card_svg(spec, tmp_path / "card.svg")
    content = output.read_text(encoding="utf-8")
    assert "<svg " in content
    assert "Кружка &lt;Сталь&gt;" in content
    assert "товар &amp; фото.jpg" in content
    assert "Нержавеющая сталь" in content
    assert "<image" in content


def test_product_card_rejects_invalid_colors_and_too_many_benefits(tmp_path: Path):
    with pytest.raises(ValueError, match="colors"):
        ProductCardSpec("Товар", tmp_path / "photo.jpg", accent_color="red")
    with pytest.raises(ValueError, match="four benefits"):
        ProductCardSpec("Товар", tmp_path / "photo.jpg", benefits=("1", "2", "3", "4", "5"))



def test_product_card_can_export_png_when_qt_svg_is_available(tmp_path: Path):
    pytest.importorskip("PySide6.QtSvg")
    from PySide6.QtGui import QImage
    from app.agents.figma.product_card import render_product_card_png

    photo = tmp_path / "source.png"
    source = QImage(16, 16, QImage.Format_ARGB32)
    source.fill(0xFF336699)
    assert source.save(str(photo), "PNG")
    spec = ProductCardSpec(product_name="Товар", image_path=photo)
    output = render_product_card_png(spec, tmp_path / "card.png")
    assert output.exists()
    assert output.read_bytes().startswith(bytes([137, 80, 78, 71, 13, 10, 26, 10]))
