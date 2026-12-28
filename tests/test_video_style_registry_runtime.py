import json

from app.skills.video_agent.runtime import VideoAgentEngine


def test_runtime_exposes_builtin_styles_and_capabilities(tmp_path):
    engine = VideoAgentEngine(
        install_root=tmp_path / "install",
        workspace_dir=tmp_path / "workspace",
        data_dir=tmp_path / "data",
    )
    result = engine.list_styles(category="built-in")
    assert result["success"] is True
    assert any(item["style_id"] == "cinematic_3d" for item in result["styles"])
    assert "video.styles.list" in engine.manifest.capabilities
    assert "video.styles.install" in engine.manifest.capabilities


def test_runtime_installs_reads_and_removes_style_pack(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "manifest.json").write_text(json.dumps({
        "schema_version": 1,
        "style_id": "runtime_test_style",
        "version": "1.0.0",
        "category": "test",
        "name_ru": "Тестовый стиль",
        "name_en": "Runtime test style",
        "description_ru": "Тест.",
        "description_en": "Test.",
        "rendering_direction": "test direction",
        "prompt_suffix": "test prompt",
        "license": "CC0",
        "provenance": "Automated test",
    }), encoding="utf-8")
    engine = VideoAgentEngine(
        install_root=tmp_path / "install",
        workspace_dir=tmp_path / "workspace",
        data_dir=tmp_path / "data",
    )

    installed = engine.install_style_pack(source)
    assert installed["style"]["style_id"] == "runtime_test_style"
    assert engine.get_style("runtime_test_style", "1.0.0")["prompt_suffix"] == "test prompt"
    assert engine.remove_style_pack("runtime_test_style")["removed"] is True


def test_runtime_applies_selected_style_pack_to_new_project(tmp_path):
    engine = VideoAgentEngine(
        install_root=tmp_path / "install",
        workspace_dir=tmp_path / "workspace",
        data_dir=tmp_path / "data",
    )
    result = engine.create_project(
        "Style selection smoke",
        style_id="paper_cutout",
        style_version="1.0.0",
        target_duration=8,
    )
    assert result["selected_style"]["style_id"] == "paper_cutout"
    project_doc = (tmp_path / "workspace" / "videos" / result["project_id"] / "PROJECT.md")
    text = project_doc.read_text(encoding="utf-8")
    assert "Selected style pack" in text
    assert "paper_cutout" in text
    assert "layered paper" in text
