import json

import pytest

from app.skills.video_agent.engine import VideoEngineError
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
    assert "video.output.configure" in engine.manifest.capabilities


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


def test_runtime_enforces_installed_style_output_capabilities(tmp_path):
    source = tmp_path / "limited-style"
    source.mkdir()
    (source / "manifest.json").write_text(json.dumps({
        "schema_version": 1,
        "style_id": "limited_style",
        "version": "1.0.0",
        "category": "test",
        "name_ru": "Ограниченный стиль",
        "name_en": "Limited style",
        "description_ru": "Тест ограничений.",
        "description_en": "Capability constraint test.",
        "rendering_direction": "clean test direction",
        "prompt_suffix": "test style",
        "supported_aspect_ratios": ["16:9"],
        "supported_resolutions": ["720p"],
        "supported_fps": [24, 30],
        "license": "CC0",
        "provenance": "Automated test",
    }), encoding="utf-8")
    engine = VideoAgentEngine(
        install_root=tmp_path / "install",
        workspace_dir=tmp_path / "workspace",
        data_dir=tmp_path / "data",
    )
    engine.install_style_pack(source)

    with pytest.raises(VideoEngineError, match="не поддерживает формат"):
        engine.create_project(
            "Unsupported ratio", style_id="limited_style", aspect_ratio="9:16",
            narration="", target_duration=5,
        )

    project = engine.create_project(
        "Supported profile", style_id="limited_style", aspect_ratio="16:9",
        narration="", target_duration=5,
    )
    with pytest.raises(VideoEngineError, match="не поддерживает разрешение"):
        engine.configure_output_settings(project["project_id"], aspect_ratio="16:9", resolution="1080p", fps=30)
    with pytest.raises(VideoEngineError, match="не поддерживает 50 FPS"):
        engine.configure_output_settings(project["project_id"], aspect_ratio="16:9", resolution="720p", fps=50)

    applied = engine.configure_output_settings(
        project["project_id"], aspect_ratio="16:9", resolution="720p", fps=30,
    )
    assert applied["success"] is True
    assert applied["output_settings"]["width"] == 1280
    assert applied["output_settings"]["height"] == 720
