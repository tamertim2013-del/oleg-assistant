from pathlib import Path
import pytest
from app.agents.adult_studio import (
    AdultCreativeProject, BlenderBackend, BlenderRenderRequest, CharacterProfile,
    CharacterSource, SceneBrief, VisualFormat, build_blender_scene_script, validate_project,
)

def make_project(tmp_path: Path, source=CharacterSource.FICTIONAL, consent=False):
    persona = CharacterProfile("persona-01", "Fictional adult persona", 25, True,
                               source=source, reference_consent_confirmed=consent)
    scene = SceneBrief("scene-01", "Editorial studio portrait", "Minimalist photo studio",
                       wardrobe_notes="formal evening outfit")
    return AdultCreativeProject("project-01", "Studio portrait", (persona,), (scene,),
                                tmp_path, VisualFormat.PORTRAIT)

def test_character_requires_adult_age():
    with pytest.raises(ValueError, match="18 or older"):
        CharacterProfile("x", "Persona", 17, True)

def test_character_requires_age_verification():
    with pytest.raises(ValueError, match="explicitly verified"):
        CharacterProfile("x", "Persona", 24, False)

def test_real_person_reference_requires_consent():
    with pytest.raises(ValueError, match="confirmed consent"):
        CharacterProfile("x", "Reference subject", 30, True,
                         source=CharacterSource.CONSENTED_REFERENCE)

def test_valid_fictional_project_passes_policy(tmp_path):
    validate_project(make_project(tmp_path))

def test_scene_rejects_explicit_scope():
    with pytest.raises(ValueError, match="non-explicit"):
        SceneBrief("s", "Scene", "Studio", non_explicit=False)

def test_consented_reference_project_passes_policy(tmp_path):
    validate_project(make_project(tmp_path, CharacterSource.CONSENTED_REFERENCE, True))

def test_blender_script_has_expected_scene_and_dimensions(tmp_path):
    project = make_project(tmp_path)
    script = build_blender_scene_script(project, BlenderRenderRequest(tmp_path / "preview.png"))
    assert "scene.render.resolution_x = 1080" in script
    assert "scene.render.resolution_y = 1920" in script
    assert "Studio Camera" in script
    # The current generator emits a fully clothed procedural blockout, not the
    # retired abstract placeholder. Assert representative geometry objects.
    assert 'Persona Head' in script
    assert 'Persona Jacket' in script
    assert 'Persona Trousers' in script
    assert "write_still=True" in script

def test_missing_blender_is_reported(tmp_path):
    backend = BlenderBackend(executable="/definitely/missing/blender")
    assert not backend.available
    with pytest.raises(RuntimeError, match="Blender was not found"):
        backend.render_still(make_project(tmp_path), BlenderRenderRequest(tmp_path / "preview.png"))

def test_render_rejects_output_path_escape(tmp_path):
    backend = BlenderBackend(executable="blender")
    with pytest.raises(ValueError, match="inside the project output"):
        backend.render_still(make_project(tmp_path), BlenderRenderRequest(tmp_path.parent / "escape.png"))
