from pathlib import Path

import pytest

from app.agents.figma.format_export import (
    DEFAULT_PRODUCT_CARD_PROFILES,
    ProductCardExportProfile,
    export_product_card_variants,
)
from app.agents.figma.product_card import ProductCardSpec


def test_exports_portable_svg_variants_for_all_default_profiles(tmp_path: Path):
    photo = tmp_path / "source.png"
    photo.write_bytes(b"source-image")
    spec = ProductCardSpec("Термокружка", photo, benefits=("Стальная колба",))
    output = export_product_card_variants(spec, tmp_path / "exports")
    assert set(output) == {"source_photo", *(p.profile_id for p in DEFAULT_PRODUCT_CARD_PROFILES)}
    assert output["source_photo"].is_file()
    for profile in DEFAULT_PRODUCT_CARD_PROFILES:
        svg = output[profile.profile_id].read_text(encoding="utf-8")
        assert f'width="{profile.width}" height="{profile.height}"' in svg
        assert 'transform="translate(' in svg
        assert 'xlink:href="product_source.png"' in svg


def test_export_rejects_empty_or_duplicate_profiles(tmp_path: Path):
    photo = tmp_path / "source.jpg"
    photo.write_bytes(b"photo")
    spec = ProductCardSpec("Товар", photo)
    with pytest.raises(ValueError, match="at least one"):
        export_product_card_variants(spec, tmp_path / "empty", profiles=())
    duplicate = ProductCardExportProfile("same", "First", 1080, 1350)
    with pytest.raises(ValueError, match="unique"):
        export_product_card_variants(spec, tmp_path / "duplicate", profiles=(duplicate, duplicate))


def test_profile_validates_safe_slug_and_dimensions():
    with pytest.raises(ValueError, match="lowercase slug"):
        ProductCardExportProfile("../escape", "Bad", 1080, 1350)
    with pytest.raises(ValueError, match="600"):
        ProductCardExportProfile("tiny", "Tiny", 100, 100)
