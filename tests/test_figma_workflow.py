from pathlib import Path

from app.agents.figma.photo_intake import ProductPhotoAnalysis
from app.agents.figma.workflow import create_product_card_from_photo


class FakeAnalyzer:
    def analyze(self, image_path: Path) -> ProductPhotoAnalysis:
        assert image_path.is_file()
        return ProductPhotoAnalysis(
            product_label="Керамическая кружка",
            visual_summary="Светлая керамическая кружка с ручкой",
            confidence=0.91,
        )


def test_photo_workflow_copies_source_and_creates_portable_svg(tmp_path: Path):
    source = tmp_path / "input" / "photo.webp"
    source.parent.mkdir()
    source.write_bytes(b"fake-webp-content")
    analysis, spec, files = create_product_card_from_photo(
        source, FakeAnalyzer(), tmp_path / "output"
    )
    assert analysis.confidence == 0.91
    assert spec.product_name == "Керамическая кружка"
    assert files["source_photo"].read_bytes() == source.read_bytes()
    svg = files["svg"].read_text(encoding="utf-8")
    assert 'xlink:href="product_source.webp"' in svg
    assert files["svg"].parent == files["source_photo"].parent


def test_photo_workflow_does_not_invent_product_benefits(tmp_path: Path):
    source = tmp_path / "photo.jpg"
    source.write_bytes(b"fake-jpeg")
    _, spec, _ = create_product_card_from_photo(
        source, FakeAnalyzer(), tmp_path / "out"
    )
    assert spec.benefits == ()
