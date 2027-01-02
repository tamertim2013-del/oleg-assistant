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


def plugin(name="sample_plugin", **overrides):
    data = {
        "kind": "plugin", "name": name, "version": "1.0.0",
        "description": "Sample declarative connector", "provider": "Sample Service",
        "entrypoint": "declarative", "tools": ["sample_plugin_run"],
        "permissions": ["network"], "enabled": True,
    }
    data.update(overrides)
    return data


def test_skill_registry_rejects_duplicate_json_manifest_keys(tmp_path):
    root = tmp_path / "skills"
    folder = root / "duplicate_skill"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(
        '{"name":"duplicate_skill","name":"duplicate_skill",'
        '"version":"1.0.0","description":"Ambiguous manifest",'
        '"tools":["sample_run"],"tools":["other_run"],'
        '"permissions":[],"enabled":false}',
        encoding="utf-8",
    )

    registry = SkillRegistry(root, Settings())

    assert registry.list_skills()["count"] == 0
    errors = registry.list_skills()["discovery_errors"]
    assert any("повторяющийся JSON-ключ" in error for error in errors)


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
    assert settings.values["extension_enabled:sample"] == "0"


def test_legacy_skill_enablement_setting_remains_compatible(tmp_path):
    root = tmp_path / "skills"
    folder = root / "sample"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps(manifest()), encoding="utf-8")
    settings = Settings()
    settings.values["skill_enabled:sample"] = "0"
    registry = SkillRegistry(root, settings)

    assert registry.is_enabled("sample") is False
    registry.set_enabled("sample", True)
    assert registry.is_enabled("sample") is True
    assert settings.values["extension_enabled:sample"] == "1"


def test_skill_registry_rejects_unknown_permissions_and_mismatched_names(tmp_path):
    root = tmp_path / "skills"
    folder = root / "sample"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(
        json.dumps(manifest(permissions=["run_shell"])), encoding="utf-8"
    )
    registry = SkillRegistry(root, Settings())
    assert registry.list_skills()["count"] == 0
    assert registry.list_skills()["discovery_errors"]


def test_skill_registry_rejects_duplicate_tool_ownership(tmp_path):
    root = tmp_path / "skills"
    for name in ("alpha", "beta"):
        folder = root / name
        folder.mkdir(parents=True)
        (folder / "manifest.json").write_text(
            json.dumps(manifest(name, tools=["shared_tool"])), encoding="utf-8"
        )
    registry = SkillRegistry(root, Settings())
    assert registry.list_skills()["count"] < 2


def test_user_manifests_must_be_declarative_and_enabled_must_be_boolean(tmp_path):
    builtin = tmp_path / "builtin"
    builtin.mkdir()
    user_skills = tmp_path / "user_skills"
    user_skill = user_skills / "unsafe_skill"
    user_skill.mkdir(parents=True)
    (user_skill / "manifest.json").write_text(
        json.dumps(manifest("unsafe_skill", entrypoint="app.skills.unsafe.Engine")),
        encoding="utf-8",
    )
    registry = SkillRegistry(
        builtin, Settings(), plugins_dir=tmp_path / "plugins",
        user_skills_dir=user_skills,
    )
    assert registry.list_skills()["count"] == 0
    assert any("declarative entrypoint" in error for error in registry.list_extensions()["discovery_errors"])

    safe_skill = builtin / "bad_enabled"
    safe_skill.mkdir()
    (safe_skill / "manifest.json").write_text(
        json.dumps(manifest("bad_enabled", enabled="true")), encoding="utf-8"
    )
    registry.refresh()
    assert registry.list_skills()["count"] == 0
    assert any("enabled должно быть boolean" in error for error in registry.list_extensions()["discovery_errors"])


def test_user_skill_install_update_and_uninstall_lifecycle(tmp_path):
    builtin_skills = tmp_path / "builtin_skills"
    builtin_skills.mkdir()
    user_skills = tmp_path / "user_skills"
    settings = Settings()
    registry = SkillRegistry(
        builtin_skills, settings, plugins_dir=tmp_path / "plugins",
        user_skills_dir=user_skills,
    )
    registry.set_available_tools({"sample_run", "second_run"})

    installed = registry.install_skill(manifest("custom_skill"))
    assert installed == {"success": True, "name": "custom_skill", "enabled": False}
    assert registry.skill_for_tool("sample_run") == "custom_skill"
    assert registry.is_enabled("custom_skill") is False
    assert registry.list_skills()["skills"][0]["origin"] == "user"

    registry.set_enabled("custom_skill", True)
    updated = registry.update_skill(
        "custom_skill",
        manifest("custom_skill", version="2.0.0", tools=["second_run"]),
    )
    assert updated == {
        "success": True, "name": "custom_skill", "version": "2.0.0", "enabled": False
    }
    assert registry.skill_for_tool("sample_run") is None
    assert registry.skill_for_tool("second_run") == "custom_skill"
    assert registry.is_enabled("custom_skill") is False

    removed = registry.uninstall_skill("custom_skill")
    assert removed == {"success": True, "name": "custom_skill", "removed": True}
    assert registry.skill_for_tool("second_run") is None


def test_user_skill_reinstall_ignores_stale_legacy_enabled_setting(tmp_path):
    builtin = tmp_path / "builtin"
    builtin.mkdir()
    settings = Settings()
    settings.values["skill_enabled:reinstall_skill"] = "1"
    registry = SkillRegistry(
        builtin, settings, plugins_dir=tmp_path / "plugins",
        user_skills_dir=tmp_path / "user_skills",
    )
    registry.set_available_tools({"sample_run"})

    first = registry.install_skill(manifest("reinstall_skill"))
    assert first["enabled"] is False
    assert settings.values["extension_enabled:reinstall_skill"] == "0"

    registry.uninstall_skill("reinstall_skill")
    assert settings.values["extension_enabled:reinstall_skill"] == "0"

    second = registry.install_skill(manifest("reinstall_skill", version="2.0.0"))
    assert second["enabled"] is False
    assert registry.is_enabled("reinstall_skill") is False


def test_user_skill_accepts_bounded_declarative_tool_chain(tmp_path):
    builtin = tmp_path / "builtin"
    builtin.mkdir()
    registry = SkillRegistry(
        builtin, Settings(), plugins_dir=tmp_path / "plugins",
        user_skills_dir=tmp_path / "user_skills",
    )
    registry.set_available_tools({"sample_run"})
    chain = [
        {"tool": "sample_run", "arguments": {"query": "hello"}, "label": "Search"},
        {"tool": "sample_run", "arguments": {"query": "world"}, "label": "Follow-up"},
    ]

    registry.install_skill(manifest("chain_skill", steps=chain))
    installed = registry.list_skills()["skills"][0]
    assert installed["steps"] == chain
    assert installed["enabled"] is False


def test_skill_chain_manifest_rejects_embedded_credentials(tmp_path):
    builtin = tmp_path / "builtin"
    builtin.mkdir()
    registry = SkillRegistry(
        builtin, Settings(), plugins_dir=tmp_path / "plugins",
        user_skills_dir=tmp_path / "user_skills",
    )
    registry.set_available_tools({"sample_run"})
    with pytest.raises(SkillRegistryError, match="credentials нельзя хранить"):
        registry.install_skill(manifest(
            "secret_chain",
            steps=[{
                "tool": "sample_run",
                "arguments": {"options": {"api_key": "do-not-store"}},
            }],
        ))


def test_user_skill_rejects_steps_outside_owned_tools_and_more_than_twenty_steps(tmp_path):
    builtin = tmp_path / "builtin"
    builtin.mkdir()
    registry = SkillRegistry(
        builtin, Settings(), plugins_dir=tmp_path / "plugins",
        user_skills_dir=tmp_path / "user_skills",
    )
    registry.set_available_tools({"sample_run", "other_run"})

    with pytest.raises(SkillRegistryError, match="входить в список tools"):
        registry.install_skill(manifest(
            "bad_chain", steps=[{"tool": "other_run", "arguments": {}}],
        ))
    with pytest.raises(SkillRegistryError, match="не более чем из 20"):
        registry.install_skill(manifest(
            "long_chain",
            steps=[{"tool": "sample_run", "arguments": {}} for _ in range(21)],
        ))


def test_plugins_cannot_embed_skill_execution_steps(tmp_path):
    skills = tmp_path / "skills"
    skills.mkdir()
    registry = SkillRegistry(skills, Settings(), plugins_dir=tmp_path / "plugins")
    registry.set_available_tools({"sample_plugin_run"})
    with pytest.raises(SkillRegistryError, match="не могут содержать"):
        registry.install_plugin(plugin(
            steps=[{"tool": "sample_plugin_run", "arguments": {}}],
        ))


def test_plugin_reinstall_is_disabled_even_with_stale_extension_setting(tmp_path):
    skills = tmp_path / "skills"
    skills.mkdir()
    settings = Settings()
    settings.values["extension_enabled:sample_plugin"] = "1"
    registry = SkillRegistry(skills, settings, plugins_dir=tmp_path / "plugins")
    registry.set_available_tools({"sample_plugin_run"})

    first = registry.install_plugin(plugin())
    assert first["enabled"] is False
    assert settings.values["extension_enabled:sample_plugin"] == "0"

    registry.set_enabled("sample_plugin", True)
    registry.uninstall_plugin("sample_plugin")
    assert settings.values["extension_enabled:sample_plugin"] == "0"

    second = registry.install_plugin(plugin(version="2.0.0"))
    assert second["enabled"] is False
    assert registry.is_enabled("sample_plugin") is False


def test_plugin_install_is_disabled_by_default_and_maps_existing_tool(tmp_path):
    skills = tmp_path / "skills"
    skills.mkdir()
    plugins = tmp_path / "plugins"
    settings = Settings()
    registry = SkillRegistry(skills, settings, plugins_dir=plugins)
    registry.set_available_tools({"sample_plugin_run"})

    result = registry.install_plugin(plugin())
    assert result == {"success": True, "name": "sample_plugin", "enabled": False}
    assert registry.skill_for_tool("sample_plugin_run") == "sample_plugin"
    assert registry.is_enabled("sample_plugin") is False
    assert registry.list_plugins()["count"] == 1
    assert registry.list_plugins()["plugins"][0]["origin"] == "user"

    registry.set_enabled("sample_plugin", True)
    assert registry.is_enabled("sample_plugin") is True


def test_plugin_install_rejects_tools_outside_core_allowlist(tmp_path):
    skills = tmp_path / "skills"
    skills.mkdir()
    registry = SkillRegistry(skills, Settings(), plugins_dir=tmp_path / "plugins")
    registry.set_available_tools({"known_tool"})
    with pytest.raises(SkillRegistryError, match="незарегистрированные"):
        registry.install_plugin(plugin(tools=["unknown_tool"]))
    assert registry.list_plugins()["count"] == 0


def test_plugin_install_rejects_duplicate_tool_owner(tmp_path):
    skills = tmp_path / "skills"
    builtin = skills / "sample"
    builtin.mkdir(parents=True)
    (builtin / "manifest.json").write_text(
        json.dumps(manifest(tools=["shared_tool"])), encoding="utf-8"
    )
    registry = SkillRegistry(skills, Settings(), plugins_dir=tmp_path / "plugins")
    with pytest.raises(SkillRegistryError, match="принадлежат"):
        registry.install_plugin(plugin(tools=["shared_tool"]))
    assert registry.list_plugins()["count"] == 0


def test_plugin_install_rejects_invalid_permission_and_empty_tools(tmp_path):
    skills = tmp_path / "skills"
    skills.mkdir()
    registry = SkillRegistry(skills, Settings(), plugins_dir=tmp_path / "plugins")
    with pytest.raises(SkillRegistryError, match="permissions"):
        registry.install_plugin(plugin(permissions=["shell"]))
    with pytest.raises(SkillRegistryError, match="хотя бы к одному"):
        registry.install_plugin(plugin(tools=[]))


def test_plugin_rejects_executable_entrypoint_unknown_fields_and_reserved_tools(tmp_path):
    skills = tmp_path / "skills"
    skills.mkdir()
    registry = SkillRegistry(skills, Settings(), plugins_dir=tmp_path / "plugins")
    registry.set_available_tools({"sample_plugin_run", "list_skills", "create_agent_plan"})

    with pytest.raises(SkillRegistryError, match="исполняемый код запрещён"):
        registry.install_plugin(plugin(entrypoint="app.plugins.sample.run"))
    with pytest.raises(SkillRegistryError, match="неизвестные поля"):
        registry.install_plugin(plugin(post_install="python setup.py"))
    with pytest.raises(SkillRegistryError, match="системными инструментами"):
        registry.install_plugin(plugin(tools=["list_skills"]))
    with pytest.raises(SkillRegistryError, match="системными инструментами"):
        registry.install_plugin(plugin(tools=["create_agent_plan"]))


def test_plugin_enablement_survives_registry_restart(tmp_path):
    skills = tmp_path / "skills"
    skills.mkdir()
    plugins = tmp_path / "plugins"
    settings = Settings()
    first = SkillRegistry(skills, settings, plugins_dir=plugins)
    first.install_plugin(plugin())
    first.set_enabled("sample_plugin", True)

    second = SkillRegistry(skills, settings, plugins_dir=plugins)
    assert second.is_enabled("sample_plugin") is True
    assert second.skill_for_tool("sample_plugin_run") == "sample_plugin"


def test_plugin_uninstall_removes_only_user_manifest_and_mapping(tmp_path):
    skills = tmp_path / "skills"
    skills.mkdir()
    plugins = tmp_path / "plugins"
    registry = SkillRegistry(skills, Settings(), plugins_dir=plugins)
    registry.install_plugin(plugin())
    result = registry.uninstall_plugin("sample_plugin")

    assert result == {"success": True, "name": "sample_plugin", "removed": True}
    assert not (plugins / "sample_plugin").exists()
    assert registry.skill_for_tool("sample_plugin_run") is None


def test_plugin_update_replaces_manifest_and_disables_until_reapproved(tmp_path):
    skills = tmp_path / "skills"
    skills.mkdir()
    plugins = tmp_path / "plugins"
    settings = Settings()
    registry = SkillRegistry(skills, settings, plugins_dir=plugins)
    registry.set_available_tools({"sample_plugin_run", "second_plugin_run"})
    registry.install_plugin(plugin())
    registry.set_enabled("sample_plugin", True)

    updated = registry.update_plugin(
        "sample_plugin",
        plugin(version="2.0.0", description="Updated connector", tools=["second_plugin_run"]),
    )

    assert updated == {
        "success": True, "name": "sample_plugin", "version": "2.0.0", "enabled": False
    }
    assert registry.is_enabled("sample_plugin") is False
    assert registry.skill_for_tool("sample_plugin_run") is None
    assert registry.skill_for_tool("second_plugin_run") == "sample_plugin"


def test_plugin_update_rejects_tool_owned_by_another_extension(tmp_path):
    skills = tmp_path / "skills"
    skills.mkdir()
    plugins = tmp_path / "plugins"
    settings = Settings()
    registry = SkillRegistry(skills, settings, plugins_dir=plugins)
    registry.set_available_tools({"first_tool", "second_tool"})
    registry.install_plugin(plugin(tools=["first_tool"]))
    registry.install_plugin(plugin("another_plugin", tools=["second_tool"]))

    with pytest.raises(SkillRegistryError, match="принадлежат"):
        registry.update_plugin("sample_plugin", plugin(tools=["second_tool"]))


def test_plugin_uninstall_refuses_to_delete_unmanaged_files(tmp_path):
    skills = tmp_path / "skills"
    skills.mkdir()
    plugins = tmp_path / "plugins"
    registry = SkillRegistry(skills, Settings(), plugins_dir=plugins)
    registry.install_plugin(plugin())
    (plugins / "sample_plugin" / "unexpected.txt").write_text("keep", encoding="utf-8")

    with pytest.raises(SkillRegistryError, match="дополнительные файлы"):
        registry.uninstall_plugin("sample_plugin")
    assert (plugins / "sample_plugin" / "unexpected.txt").read_text(encoding="utf-8") == "keep"


def test_builtin_skill_cannot_be_removed_as_user_plugin(tmp_path):
    skills = tmp_path / "skills"
    builtin = skills / "builtin_skill"
    builtin.mkdir(parents=True)
    (builtin / "manifest.json").write_text(
        json.dumps(manifest("builtin_skill")), encoding="utf-8"
    )
    registry = SkillRegistry(skills, Settings(), plugins_dir=tmp_path / "plugins")

    with pytest.raises(SkillRegistryError, match="не найдено"):
        registry.uninstall_plugin("builtin_skill")


def test_plugin_root_symlink_is_rejected(tmp_path):
    skills = tmp_path / "skills"
    skills.mkdir()
    actual = tmp_path / "actual_plugins"
    actual.mkdir()
    link = tmp_path / "plugins"
    try:
        link.symlink_to(actual, target_is_directory=True)
    except OSError:
        pytest.skip("Symlinks are unavailable on this platform")
    registry = SkillRegistry(skills, Settings(), plugins_dir=link)
    assert registry.list_plugins()["count"] == 0
    assert any("символической ссылкой" in error for error in registry.list_extensions()["discovery_errors"])


def test_skill_registry_rejects_oversized_manifest_before_loading(tmp_path):
    root = tmp_path / "skills"
    folder = root / "oversized_skill"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(" " * 32_001, encoding="utf-8")

    registry = SkillRegistry(root, Settings())

    result = registry.list_skills()
    assert result["count"] == 0
    assert any("не должен превышать 32 КБ" in error for error in result["discovery_errors"])



@pytest.mark.parametrize("extension_kind", ["skill", "plugin"])
def test_discovered_user_extensions_ignore_legacy_skill_enabled_setting(tmp_path, extension_kind):
    skills = tmp_path / "builtin"
    skills.mkdir()
    user_skills = tmp_path / "user_skills"
    plugins = tmp_path / "plugins"
    settings = Settings()

    if extension_kind == "skill":
        name = "manual_skill"
        folder = user_skills / name
        folder.mkdir(parents=True)
        (folder / "manifest.json").write_text(
            json.dumps(manifest(name, enabled=True, entrypoint="declarative")),
            encoding="utf-8",
        )
        available_tools = {"sample_run"}
    else:
        name = "manual_plugin"
        folder = plugins / name
        folder.mkdir(parents=True)
        (folder / "manifest.json").write_text(
            json.dumps(plugin(name, enabled=True)),
            encoding="utf-8",
        )
        available_tools = {"sample_plugin_run"}

    # Legacy enablement is migration-only for shipped built-in Skills.
    # A user-supplied manifest must stay disabled until extension_enabled is explicit.
    settings.values[f"skill_enabled:{name}"] = "1"
    registry = SkillRegistry(
        skills, settings, plugins_dir=plugins, user_skills_dir=user_skills,
    )
    registry.set_available_tools(available_tools)

    assert registry.is_enabled(name) is False


def test_discovered_user_extensions_ignore_manifest_enabled_true(tmp_path):
    skills = tmp_path / "builtin"
    skills.mkdir()
    user_skills = tmp_path / "user_skills"
    user_skill_dir = user_skills / "manual_skill"
    user_skill_dir.mkdir(parents=True)
    (user_skill_dir / "manifest.json").write_text(
        json.dumps(manifest("manual_skill", enabled=True, entrypoint="declarative")), encoding="utf-8"
    )
    plugins = tmp_path / "plugins"
    plugin_dir = plugins / "manual_plugin"
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "manifest.json").write_text(
        json.dumps(plugin("manual_plugin", enabled=True)), encoding="utf-8"
    )

    registry = SkillRegistry(
        skills, Settings(), plugins_dir=plugins, user_skills_dir=user_skills,
    )
    registry.set_available_tools({"sample_run", "sample_plugin_run"})

    assert registry.is_enabled("manual_skill") is False
    assert registry.is_enabled("manual_plugin") is False
    assert registry.list_extensions()["count"] == 2



@pytest.mark.parametrize("extension_kind", ["skill", "plugin"])
def test_update_disables_extension_before_manifest_replacement(tmp_path, monkeypatch, extension_kind):
    skills = tmp_path / "skills"
    skills.mkdir()
    plugins = tmp_path / "plugins"
    settings = Settings()
    registry = SkillRegistry(skills, settings, plugins_dir=plugins)
    if extension_kind == "skill":
        registry.set_available_tools({"sample_run"})
        registry.install_skill(manifest())
        registry.set_enabled("sample", True)
        target_manifest = registry.user_skills_dir / "sample" / "manifest.json"
        update = lambda: registry.update_skill("sample", manifest(version="2.0.0"))
    else:
        registry.set_available_tools({"sample_plugin_run"})
        registry.install_plugin(plugin())
        registry.set_enabled("sample_plugin", True)
        target_manifest = plugins / "sample_plugin" / "manifest.json"
        update = lambda: registry.update_plugin("sample_plugin", plugin(version="2.0.0"))

    path_type = type(target_manifest)
    original_replace = path_type.replace
    observed = []

    def guarded_replace(path, destination):
        if destination == target_manifest:
            key = "extension_enabled:sample" if extension_kind == "skill" else "extension_enabled:sample_plugin"
            observed.append(settings.get_setting(key))
        return original_replace(path, destination)

    monkeypatch.setattr(path_type, "replace", guarded_replace)
    update()

    assert observed == ["0"]
    assert registry.is_enabled("sample" if extension_kind == "skill" else "sample_plugin") is False


@pytest.mark.parametrize("extension_kind", ["skill", "plugin"])
def test_uninstall_quarantines_extension_before_cleanup_and_fails_closed(tmp_path, monkeypatch, extension_kind):
    skills = tmp_path / "skills"
    skills.mkdir()
    plugins = tmp_path / "plugins"
    settings = Settings()
    registry = SkillRegistry(skills, settings, plugins_dir=plugins)

    if extension_kind == "skill":
        registry.install_skill(manifest())
        registry.set_enabled("sample", True)
        name = "sample"
        root = registry.user_skills_dir
        tool = "sample_run"
    else:
        registry.set_available_tools({"sample_plugin_run"})
        registry.install_plugin(plugin())
        registry.set_enabled("sample_plugin", True)
        name = "sample_plugin"
        root = plugins
        tool = "sample_plugin_run"

    def fail_cleanup(path):
        raise PermissionError("simulated cleanup failure")

    monkeypatch.setattr("app.core.skill_registry.shutil.rmtree", fail_cleanup)
    with pytest.raises(SkillRegistryError, match="отключён и изолирован"):
        if extension_kind == "skill":
            registry.uninstall_skill(name)
        else:
            registry.uninstall_plugin(name)

    assert settings.get_setting(f"extension_enabled:{name}") == "0"
    assert registry.skill_for_tool(tool) is None
    assert registry.list_extensions()["count"] == 0
    quarantined = list(tmp_path.glob(f".oleg-uninstall-{root.name}-{name}-*"))
    assert len(quarantined) == 1
    assert (quarantined[0] / "manifest.json").is_file()


@pytest.mark.parametrize("extension_kind", ["skill", "plugin"])
def test_install_closes_stale_enablement_gate_before_manifest_discovery(tmp_path, monkeypatch, extension_kind):
    skills = tmp_path / "skills"
    skills.mkdir()
    plugins = tmp_path / "plugins"
    settings = Settings()
    name = "sample" if extension_kind == "skill" else "sample_plugin"
    settings.set_setting(f"extension_enabled:{name}", "1")
    if extension_kind == "skill":
        settings.set_setting(f"skill_enabled:{name}", "1")
    registry = SkillRegistry(skills, settings, plugins_dir=plugins)
    root = registry.user_skills_dir if extension_kind == "skill" else plugins
    target_manifest = root / name / "manifest.json"
    path_type = type(target_manifest)
    original_replace = path_type.replace
    observed = []

    def guarded_replace(path, destination):
        if destination == target_manifest:
            observed.append(settings.get_setting(f"extension_enabled:{name}"))
        return original_replace(path, destination)

    monkeypatch.setattr(path_type, "replace", guarded_replace)
    if extension_kind == "skill":
        registry.install_skill(manifest(name))
    else:
        registry.set_available_tools({"sample_plugin_run"})
        registry.install_plugin(plugin(name))

    assert observed == ["0"]
    assert settings.get_setting(f"extension_enabled:{name}") == "0"
    assert registry.is_enabled(name) is False


@pytest.mark.parametrize("extension_kind", ["skill", "plugin"])
def test_failed_update_rollback_reports_error_and_keeps_extension_disabled(tmp_path, monkeypatch, extension_kind):
    skills = tmp_path / "skills"
    skills.mkdir()
    plugins = tmp_path / "plugins"
    settings = Settings()
    registry = SkillRegistry(skills, settings, plugins_dir=plugins)
    if extension_kind == "skill":
        registry.install_skill(manifest())
        registry.set_enabled("sample", True)
        name = "sample"
        target = registry.user_skills_dir / name
        update = lambda: registry.update_skill(name, manifest(version="2.0.0"))
    else:
        registry.set_available_tools({"sample_plugin_run"})
        registry.install_plugin(plugin())
        registry.set_enabled("sample_plugin", True)
        name = "sample_plugin"
        target = plugins / name
        update = lambda: registry.update_plugin(name, plugin(version="2.0.0"))

    path_type = type(target / "manifest.json")
    original_replace = path_type.replace

    def fail_restore(path, destination):
        if path.name == ".manifest.json.restore":
            raise PermissionError("simulated restore failure")
        return original_replace(path, destination)

    monkeypatch.setattr(path_type, "replace", fail_restore)
    original_refresh = registry.refresh
    refresh_calls = 0

    def fail_after_manifest_swap_once():
        nonlocal refresh_calls
        refresh_calls += 1
        if refresh_calls == 1:
            raise RuntimeError("simulated post-swap validation failure")
        return original_refresh()

    monkeypatch.setattr(registry, "refresh", fail_after_manifest_swap_once)
    with pytest.raises(SkillRegistryError, match="расширение оставлено отключённым"):
        update()

    assert settings.get_setting(f"extension_enabled:{name}") == "0"
    assert registry.is_enabled(name) is False
    saved = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
    assert saved["version"] == "2.0.0"

@pytest.mark.parametrize("extension_kind", ["skill", "plugin"])
def test_failed_install_quarantines_partial_tree_before_cleanup(tmp_path, monkeypatch, extension_kind):
    skills = tmp_path / "skills"
    skills.mkdir()
    plugins = tmp_path / "plugins"
    settings = Settings()
    registry = SkillRegistry(skills, settings, plugins_dir=plugins)
    if extension_kind == "skill":
        registry.set_available_tools({"sample_run"})
        name = "sample"
        root = registry.user_skills_dir
        install = lambda: registry.install_skill(manifest(name))
    else:
        registry.set_available_tools({"sample_plugin_run"})
        name = "sample_plugin"
        root = plugins
        install = lambda: registry.install_plugin(plugin(name))

    original_refresh = registry.refresh
    refresh_calls = 0

    def fail_after_manifest_once():
        nonlocal refresh_calls
        refresh_calls += 1
        if refresh_calls == 1:
            raise RuntimeError("simulated post-install validation failure")
        return original_refresh()

    monkeypatch.setattr(registry, "refresh", fail_after_manifest_once)
    monkeypatch.setattr(
        "app.core.skill_registry.shutil.rmtree",
        lambda path: (_ for _ in ()).throw(PermissionError("simulated cleanup failure")),
    )

    with pytest.raises(SkillRegistryError, match="изолирован вне discovery root"):
        install()

    assert settings.get_setting(f"extension_enabled:{name}") == "0"
    assert not (root / name).exists()
    assert registry.list_extensions()["count"] == 0
    quarantined = list(tmp_path.glob(f".oleg-install-failed-{root.name}-{name}-*"))
    assert len(quarantined) == 1
    assert (quarantined[0] / "manifest.json").is_file()


def test_manifest_json_parser_rejects_duplicate_keys_at_every_nesting_level():
    with pytest.raises(SkillRegistryError, match="повторяющийся JSON-ключ"):
        SkillRegistry.parse_manifest_json(
            '{"name":"safe","steps":[{"tool":"sample_run","arguments":{"query":"a","query":"b"}}]}'
        )



def test_skill_registry_reads_wait_until_refresh_publishes_complete_tool_map(tmp_path, monkeypatch):
    from threading import Event, Thread

    skills = tmp_path / "skills"
    skills.mkdir()
    registry = SkillRegistry(skills, Settings(), user_skills_dir=tmp_path / "user_skills")
    registry.set_available_tools({"sample_run"})
    registry.install_skill(manifest())

    refresh_entered = Event()
    release_refresh = Event()
    reader_finished = Event()
    result = []
    original_validate = SkillRegistry._validate_manifest

    def blocking_validate(raw, directory_name, default_kind):
        refresh_entered.set()
        assert release_refresh.wait(timeout=3)
        return original_validate(raw, directory_name, default_kind)

    monkeypatch.setattr(
        SkillRegistry, "_validate_manifest", staticmethod(blocking_validate),
    )
    refresh_thread = Thread(target=registry.refresh)
    refresh_thread.start()
    assert refresh_entered.wait(timeout=2)

    def read_owner():
        result.append(registry.skill_for_tool("sample_run"))
        reader_finished.set()

    reader_thread = Thread(target=read_owner)
    reader_thread.start()
    assert not reader_finished.wait(timeout=0.1)

    release_refresh.set()
    refresh_thread.join(timeout=2)
    reader_thread.join(timeout=2)
    assert not refresh_thread.is_alive()
    assert not reader_thread.is_alive()
    assert result == ["sample"]
