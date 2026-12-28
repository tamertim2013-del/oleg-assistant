from pathlib import Path

import pytest

from app.agents.figma.photo_intake import ProductPhotoAnalysis, inspect_product_photo


class FakeVision:
    def analyze(self, image_path: Path):
        return ProductPhotoAnalysis(
            product_label="Керамическая кружка",
            visual_summary="Белая кружка с синей ручкой на нейтральном фоне.",
            confidence=0.93,
        )


def test_photo_only_intake_creates_safe_card_brief_without_unverified_claims(tmp_path):
    photo = tmp_path / "product.jpg"
    photo.write_bytes(b"image-bytes")
    analysis, spec = inspect_product_photo(photo, FakeVision())
    assert analysis.confidence == 0.93
    assert spec.product_name == "Керамическая кружка"
    assert spec.image_path == photo
    assert spec.benefits == ()


def test_photo_intake_rejects_missing_or_unsupported_files(tmp_path):
    with pytest.raises(FileNotFoundError):
        inspect_product_photo(tmp_path / "missing.jpg", FakeVision())
    unsupported = tmp_path / "product.gif"
    unsupported.write_bytes(b"gif")
    with pytest.raises(ValueError, match="JPG, PNG and WEBP"):
        inspect_product_photo(unsupported, FakeVision())
