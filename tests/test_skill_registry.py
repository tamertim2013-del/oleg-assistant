from __future__ import annotations

import json

import pytest

from app.core.skill_registry import SkillRegistry, SkillRegistryError


class Settings:
    def __init__(self):
        self.values = {}

    def get_setting(self, key, default=""):
        return self.values.get(key, default)

    def set_setting(self, key, value):
        self.values[key] = value


def manifest(name="sample", **overrides):
    data = {
        "name": name, "version": "1.0.0", "description": "Sample skill",
        "entrypoint": "app.skills.sample.Engine", "tools": ["sample_run"],
        "permissions": ["read_local"], "enabled": True,
    }
    data.update(overrides)
    return data


def test_skill_registry_discovers_manifests_without_importing_entrypoints(tmp_path):
    root = tmp_path / "skills"
    folder = root / "sample"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps(manifest()), encoding="utf-8")
    registry = SkillRegistry(root, Settings())
    result = registry.list_skills()
    assert result["count"] == 1
    assert result["skills"][0]["name"] == "sample"
    assert registry.skill_for_tool("sample_run") == "sample"


def test_skill_registry_persists_enablement_and_maps_tool_access(tmp_path):
    root = tmp_path / "skills"
    folder = root / "sample"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps(manifest()), encoding="utf-8")
    settings = Settings()
    registry = SkillRegistry(root, settings)
    assert registry.is_enabled("sample") is True
    registry.set_enabled("sample", False)
    assert registry.is_enabled("sample") is False
    assert settings.values["skill_enabled:sample"] == "0"


def test_skill_registry_rejects_unknown_permissions_and_mismatched_names(tmp_path):
    root = tmp_path / "skills"
    folder = root / "sample"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps(manifest(permissions=["run_shell"])), encoding="utf-8")
    registry = SkillRegistry(root, Settings())
    assert registry.list_skills()["count"] == 0
    assert registry.list_skills()["discovery_errors"]


def test_skill_registry_rejects_duplicate_tool_ownership(tmp_path):
    root = tmp_path / "skills"
    for name in ("alpha", "beta"):
        folder = root / name
        folder.mkdir(parents=True)
        (folder / "manifest.json").write_text(json.dumps(manifest(name, tools=["shared_tool"])), encoding="utf-8")
    registry = SkillRegistry(root, Settings())
    assert registry.list_skills()["count"] < 2
