from app.agents.video.remotion_root import render_entry_source, render_package_manifest, render_root_source


def test_remotion_scaffold_has_root_registration_and_render_command():
    assert "Composition" in render_root_source()
    assert "registerRoot(Root)" in render_entry_source()
    assert "remotion render" in render_package_manifest()
