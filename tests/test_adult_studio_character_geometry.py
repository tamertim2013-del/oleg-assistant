from pathlib import Path
import pytest
from app.agents.adult_studio import (
    AdultCreativeProject, BlenderRenderRequest, CharacterGeometrySpec,
    CharacterProfile, SceneBrief, build_blender_scene_script,
    build_character_geometry_script,
)

def make_project(tmp_path: Path):
    persona = CharacterProfile("persona-01", "Fictional adult", 25, True)
    scene = SceneBrief("scene-01", "Editorial portrait", "Studio")
    return AdultCreativeProject("p1", "Character blockout", (persona,), (scene,), tmp_path)

def test_geometry_script_builds_clothed_character_parts():
    script = build_character_geometry_script()
    assert "Persona Jacket" in script
    assert "Persona Trousers" in script
    assert "Persona Head" in script
    assert "Persona Hair Cap" in script

def test_geometry_spec_rejects_unreasonable_height():
    with pytest.raises(ValueError, match="height_m"):
        CharacterGeometrySpec(height_m=2.5)

def test_geometry_spec_rejects_invalid_palette():
    with pytest.raises(ValueError, match="RGB palette"):
        CharacterGeometrySpec(skin_rgb=(1.2, 0.2, 0.2))

def test_custom_geometry_changes_script_proportions():
    script = build_character_geometry_script(CharacterGeometrySpec(height_m=1.9))
    assert "_height = 1.9" in script

def test_blender_scene_integrates_character_blockout(tmp_path):
    project = make_project(tmp_path)
    script = build_blender_scene_script(project, BlenderRenderRequest(tmp_path / "preview.png"))
    assert "Persona Jacket" in script
    assert "Persona Trousers" in script
    assert "Studio Camera" in script
    assert "Abstract Hero Form" not in script
