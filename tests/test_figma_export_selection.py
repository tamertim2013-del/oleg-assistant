from app.agents.figma.export_selection import ExportSelection, ProductCardExportFormat


def test_figma_and_psd_require_editable_layer_fidelity():
    for fmt in (ProductCardExportFormat.FIGMA, ProductCardExportFormat.PSD):
        selection = ExportSelection(fmt)
        assert selection.editable_project
        assert selection.preserve_layers
        assert selection.preserve_effects
        assert selection.preserve_masks
        assert selection.preserve_transparency


def test_raster_formats_are_not_misrepresented_as_layered_projects():
    jpeg = ExportSelection(ProductCardExportFormat.JPEG)
    png = ExportSelection(ProductCardExportFormat.PNG)
    assert not jpeg.editable_project
    assert not jpeg.preserve_layers
    assert not jpeg.preserve_effects
    assert not jpeg.preserve_transparency
    assert not png.editable_project
    assert not png.preserve_layers
    assert png.preserve_transparency


def test_every_format_has_a_user_facing_description():
    for fmt in ProductCardExportFormat:
        assert ExportSelection(fmt).description.strip()
