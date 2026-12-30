from pathlib import Path

import pytest
from PySide6.QtGui import QGuiApplication, QImage

from app.agents.figma.export_result import export_selected_product_card
from app.agents.figma.export_selection import ExportSelection, ProductCardExportFormat
from app.agents.figma.product_card import ProductCardSpec


@pytest.fixture(scope="session", autouse=True)
def qt_application():
    # QImage/QPainter rasterization must run with a persistent Qt GUI application
    # in headless CI; the workflow selects the offscreen platform plugin.
    app = QGuiApplication.instance() or QGuiApplication([])
    yield app


PNG_1X1 = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000b49444154789c636000020000050001a5f645400000000049454e44ae426082"
)


@pytest.fixture
def card_spec(tmp_path: Path) -> ProductCardSpec:
    photo = tmp_path / "source.png"
    photo.write_bytes(PNG_1X1)
    return ProductCardSpec("Термокружка", photo, benefits=("Стальная колба",))


def test_selected_png_export_creates_png_without_svg_intermediate(card_spec, tmp_path):
    output = tmp_path / "result.png"
    result = export_selected_product_card(
        card_spec, output, ExportSelection(ProductCardExportFormat.PNG)
    )
    assert result == output
    assert output.read_bytes().startswith(bytes.fromhex("89504e470d0a1a0a"))
    assert not output.with_suffix(".svg").exists()


def test_png_can_preserve_transparent_canvas(card_spec, tmp_path):
    output = tmp_path / "transparent.png"
    selection = ExportSelection(
        ProductCardExportFormat.PNG, transparent_background=True
    )
    export_selected_product_card(card_spec, output, selection)
    rendered = QImage(str(output))
    assert not rendered.isNull()
    assert rendered.pixelColor(0, 0).alpha() == 0


def test_default_png_keeps_solid_background(card_spec, tmp_path):
    output = tmp_path / "opaque.png"
    export_selected_product_card(
        card_spec, output, ExportSelection(ProductCardExportFormat.PNG)
    )
    rendered = QImage(str(output))
    assert rendered.pixelColor(0, 0).alpha() == 255


def test_selected_jpeg_export_creates_jpeg(card_spec, tmp_path):
    output = tmp_path / "result.jpg"
    result = export_selected_product_card(
        card_spec, output, ExportSelection(ProductCardExportFormat.JPEG)
    )
    assert result == output
    assert output.read_bytes().startswith(bytes.fromhex("ffd8ff"))


@pytest.mark.parametrize(
    "export_format, suffix",
    [(ProductCardExportFormat.PNG, ".jpg"), (ProductCardExportFormat.JPEG, ".png")],
)
def test_raster_export_rejects_mismatched_extension(card_spec, tmp_path, export_format, suffix):
    with pytest.raises(ValueError, match="extension"):
        export_selected_product_card(
            card_spec, tmp_path / ("wrong" + suffix), ExportSelection(export_format)
        )


def test_jpeg_rejects_transparent_background_selection():
    with pytest.raises(ValueError, match="only for PNG"):
        ExportSelection(ProductCardExportFormat.JPEG, transparent_background=True)


@pytest.mark.parametrize("export_format", [ProductCardExportFormat.FIGMA, ProductCardExportFormat.PSD])
def test_unimplemented_editable_formats_fail_without_flattened_fallback(
    card_spec, tmp_path, export_format
):
    with pytest.raises(NotImplementedError):
        export_selected_product_card(
            card_spec, tmp_path / "must-not-be-created.png", ExportSelection(export_format)
        )
    assert not (tmp_path / "must-not-be-created.png").exists()
