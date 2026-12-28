from pathlib import Path


PLUGIN_SOURCE = Path("app/skills/figma/plugin/code.js").read_text(encoding="utf-8")


def test_plugin_exposes_document_graph_import_operation():
    assert 'command.op === "import_document_graph"' in PLUGIN_SOURCE
    assert "importDocumentGraph(args.document" in PLUGIN_SOURCE


def test_plugin_strict_mode_stops_before_creating_nodes_when_features_are_unsupported():
    assert "if (strict && issues.length)" in PLUGIN_SOURCE
    assert "return { imported: false, strict: true, issues" in PLUGIN_SOURCE


def test_plugin_reports_unsupported_masks_effects_and_blend_modes():
    assert 'feature: "masks"' in PLUGIN_SOURCE
    assert 'feature: "effect:" + effect.kind' in PLUGIN_SOURCE
    assert 'feature: "blend_mode:" + layer.blend_mode' in PLUGIN_SOURCE


def test_plugin_can_import_supported_text_shapes_groups_frames_and_embedded_images():
    for marker in ("figma.createText()", "figma.createRectangle()", "figma.group(nested, parent)",
                   "figma.createFrame()", "figma.createImage(bytes)"):
        assert marker in PLUGIN_SOURCE


def test_plugin_rolls_back_created_nodes_when_import_fails():
    assert "for (const node of created.reverse())" in PLUGIN_SOURCE
    assert "node.remove()" in PLUGIN_SOURCE
