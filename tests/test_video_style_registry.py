import json
from pathlib import Path

import pytest

from app.agents.video.style_registry import StylePackError, StylePackRegistry, validate_style_manifest
from app.agents.video.visual_style import DEFAULT_VISUAL_STYLES


def manifest(**overrides):
    data = {
        "schema_version": 1,
        "style_id": "paper_cutout",
        "version": "1.2.0",
        "category": "illustration",
        "tags": ["paper", "2d"],
        "name_ru": "Бумажная аппликация",
        "name_en": "Paper cutout",
        "description_ru": "Слоистая бумажная анимация.",
        "description_en": "Layered paper animation.",
        "rendering_direction": "paper craft animation",
        "prompt_suffix": "layered paper shapes, tactile fibers, soft shadows",
        "preview": "previews/cover.png",
        "supported_aspect_ratios": ["16:9", "9:16", "1:1"],
        "supported_resolutions": ["720p", "1080p"],
        "supported_fps": [24, 30],
        "required_assets": ["paper-texture"],
        "required_models": [],
        "resource_estimate": "standard",
        "license": "CC0",
        "provenance": "Original Oleg style pack",
        "safety_notes": ["Check provider availability before rendering."],
    }
    data.update(overrides)
    return data


def write_pack(root: Path, data=None):
    root.mkdir(parents=True)
    (root / "previews").mkdir()
    (root / "previews" / "cover.png").write_bytes(b"png")
    (root / "manifest.json").write_text(json.dumps(data or manifest()), encoding="utf-8")
    return root


def test_registry_loads_builtins_and_lists_them(tmp_path):
    registry = StylePackRegistry(tmp_path / "styles")
    assert {item.style_id for item in registry.list_packs()} >= {
        item.style_id for item in DEFAULT_VISUAL_STYLES
    }
    assert registry.get_style("cinematic_3d") == DEFAULT_VISUAL_STYLES[0]


def test_manifest_validation_preserves_capability_metadata(tmp_path):
    root = write_pack(tmp_path / "pack")
    pack = validate_style_manifest(manifest(), pack_root=root)
    assert pack.version == "1.2.0"
    assert pack.preview == "previews/cover.png"
    assert pack.supported_fps == (24, 30)
    assert pack.required_assets == ("paper-texture",)


@pytest.mark.parametrize(
    "changes",
    [
        {"schema_version": 2},
        {"style_id": "../escape"},
        {"version": "latest"},
        {"unknown_executable": "run.py"},
        {"supported_fps": [24, 29]},
        {"supported_aspect_ratios": ["21:9"]},
        {"resource_estimate": "unlimited"},
        {"preview": "../outside.png"},
        {"prompt_suffix": ""},
    ],
)
def test_manifest_rejects_invalid_or_unsafe_fields(changes):
    with pytest.raises(StylePackError):
        validate_style_manifest(manifest(**changes))


@pytest.mark.parametrize("version", ["0.0.1", "1.2.3", "12.34.56", "1.2.3-beta.1", "1.2.3+build.7", "1.2.3-rc.1+build.7"])
def test_manifest_accepts_semver_versions(version):
    pack = validate_style_manifest(manifest(version=version))
    assert pack.version == version


@pytest.mark.parametrize("version", ["01.2.3", "1.02.3", "1.2", "v1.2.3", "latest"])
def test_manifest_rejects_non_semver_versions(version):
    with pytest.raises(StylePackError, match="semantic versioning"):
        validate_style_manifest(manifest(version=version))


def test_preview_rejects_windows_separator_for_portability():
    with pytest.raises(StylePackError, match="relative asset path"):
        validate_style_manifest(manifest(preview="..\\outside.png"))


@pytest.mark.parametrize("version", ["0.0.1", "1.2.3", "12.34.56", "1.2.3-beta.1", "1.2.3+build.7", "1.2.3-rc.1+build.7"])
def test_manifest_accepts_semver_versions(version):
    pack = validate_style_manifest(manifest(version=version))
    assert pack.version == version


@pytest.mark.parametrize("version", ["01.2.3", "1.02.3", "1.2", "v1.2.3", "latest"])
def test_manifest_rejects_non_semver_versions(version):
    with pytest.raises(StylePackError, match="semantic versioning"):
        validate_style_manifest(manifest(version=version))


def test_preview_rejects_windows_separator_for_portability():
    with pytest.raises(StylePackError, match="relative asset path"):
        validate_style_manifest(manifest(preview="..\\outside.png"))


def test_preview_must_exist_inside_pack_root(tmp_path):
    root = tmp_path / "pack"
    root.mkdir()
    with pytest.raises(StylePackError, match="preview asset"):
        validate_style_manifest(manifest(), pack_root=root)


def test_install_list_get_and_remove_user_pack(tmp_path):
    source = write_pack(tmp_path / "source")
    registry = StylePackRegistry(tmp_path / "installed")

    installed = registry.install_pack(source)
    assert installed.installed is True
    assert registry.get_pack("paper_cutout", "1.2.0").style.name_en == "Paper cutout"
    assert any(item.style_id == "paper_cutout" for item in registry.list_packs(category="illustration"))
    assert (tmp_path / "installed" / "paper_cutout" / "previews" / "cover.png").is_file()

    registry.remove_pack("paper_cutout")
    with pytest.raises(KeyError):
        registry.get_pack("paper_cutout")


def test_registry_rejects_duplicate_ids_and_protects_builtins(tmp_path):
    registry = StylePackRegistry(tmp_path / "installed")
    source = write_pack(tmp_path / "source", manifest(style_id="cinematic_3d"))
    with pytest.raises(StylePackError, match="already exists"):
        registry.install_pack(source)
    with pytest.raises(StylePackError, match="cannot be removed"):
        registry.remove_pack("cinematic_3d")


def test_install_rejects_symlinked_assets(tmp_path):
    source = write_pack(tmp_path / "source")
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"outside")
    try:
        (source / "linked.bin").symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are unavailable on this platform")
    registry = StylePackRegistry(tmp_path / "installed")
    with pytest.raises(StylePackError, match="symbolic links"):
        registry.install_pack(source)


def test_reload_skips_a_corrupt_optional_pack(tmp_path):
    root = tmp_path / "installed"
    bad = root / "bad"
    bad.mkdir(parents=True)
    (bad / "manifest.json").write_text("{broken", encoding="utf-8")
    registry = StylePackRegistry(root)
    assert registry.list_packs()
    assert all(item.style_id != "bad" for item in registry.list_packs())
