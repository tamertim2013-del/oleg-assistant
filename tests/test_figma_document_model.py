import pytest

from app.agents.figma.document_model import (
    DocumentAsset, DocumentLayer, EditableDocument, EffectKind, LayerEffect,
    LayerKind, LayerMask, Transform,
)


def sample_document():
    asset = DocumentAsset("asset-photo", "assets/product.png", "image/png")
    mask = LayerMask("mask-photo", asset_id="asset-photo")
    group = DocumentLayer("group-main", "Main group", LayerKind.GROUP)
    photo = DocumentLayer(
        "layer-photo", "Product photo", LayerKind.IMAGE,
        transform=Transform(20, 30, 600, 500), parent_id="group-main",
        asset_id="asset-photo", mask_ids=("mask-photo",),
        effects=(LayerEffect("shadow-1", EffectKind.DROP_SHADOW, parameters={"blur": 12}),),
    )
    title = DocumentLayer("layer-title", "Title", LayerKind.TEXT, text="Термокружка")
    return EditableDocument(
        "doc-1", "Product card", 1080, 1350,
        (group, photo, title), (asset,), (mask,),
    )


def test_document_json_round_trip_preserves_layer_graph_and_effects():
    original = sample_document()
    restored = EditableDocument.from_json(original.to_json())
    assert restored == original
    assert restored.layers[1].parent_id == "group-main"
    assert restored.layers[1].mask_ids == ("mask-photo",)
    assert restored.layers[1].effects[0].parameters == {"blur": 12}


def test_rejects_duplicate_layer_ids():
    with pytest.raises(ValueError, match="layer ids"):
        EditableDocument("doc", "Doc", 10, 10, (
            DocumentLayer("same", "A", LayerKind.GROUP),
            DocumentLayer("same", "B", LayerKind.GROUP),
        ))


def test_rejects_unknown_asset_reference():
    with pytest.raises(ValueError, match="unknown asset"):
        EditableDocument("doc", "Doc", 10, 10, (
            DocumentLayer("photo", "Photo", LayerKind.IMAGE, asset_id="missing"),
        ))


def test_rejects_parent_cycle():
    with pytest.raises(ValueError, match="cycle"):
        EditableDocument("doc", "Doc", 10, 10, (
            DocumentLayer("a", "A", LayerKind.GROUP, parent_id="b"),
            DocumentLayer("b", "B", LayerKind.GROUP, parent_id="a"),
        ))


def test_rejects_invalid_opacity_and_transform():
    with pytest.raises(ValueError, match="opacity"):
        DocumentLayer("a", "A", LayerKind.SHAPE, opacity=1.5)
    with pytest.raises(ValueError, match="finite"):
        Transform(x=float("nan"))


def test_text_and_image_layers_require_content_references():
    with pytest.raises(ValueError, match="contain text"):
        DocumentLayer("text", "Text", LayerKind.TEXT)
    with pytest.raises(ValueError, match="reference an asset"):
        DocumentLayer("image", "Image", LayerKind.IMAGE)


def test_json_metadata_must_be_serializable():
    with pytest.raises(ValueError, match="JSON-compatible"):
        DocumentLayer("shape", "Shape", LayerKind.SHAPE, metadata={"bad": object()})
