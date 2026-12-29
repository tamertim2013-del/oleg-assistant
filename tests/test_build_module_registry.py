from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _registry() -> dict:
    return json.loads((ROOT / "build-modules.json").read_text(encoding="utf-8"))


def test_build_registry_declares_existing_python_extras() -> None:
    registry = _registry()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    declared = project["project"]["optional-dependencies"]

    assert registry["schema_version"] == 2
    assert registry["product"] == "Oleg"
    assert registry["python_version"] == "3.12"
    assert registry["python_extras"]
    assert set(registry["python_extras"]) <= set(declared)


def test_enabled_build_modules_have_unique_safe_ids_and_paths() -> None:
    modules = [item for item in _registry()["modules"] if item.get("enabled") is True and item["kind"] == "pyinstaller_spec"]
    assert modules

    ids: set[str] = set()
    executable_paths: set[str] = set()
    for module in modules:
        module_id = module["id"]
        assert re.fullmatch(r"[a-z0-9][a-z0-9-]*", module_id)
        assert module_id not in ids
        ids.add(module_id)

        assert module["kind"] == "pyinstaller_spec"
        for key in ("spec", "expected_executable"):
            value = Path(module[key])
            assert not value.is_absolute()
            assert ".." not in value.parts
            assert value.parts

        spec_path = ROOT / module["spec"]
        assert spec_path.is_file()
        expected = module["expected_executable"].replace("\\", "/")
        assert expected not in executable_paths
        executable_paths.add(expected)

        spec_text = spec_path.read_text(encoding="utf-8")
        declared_name = re.search(r'name\s*=\s*"([^"]+)"', spec_text)
        assert declared_name is not None
        assert Path(expected).stem == declared_name.group(1)


def test_current_registry_covers_core_and_video_agent_worker() -> None:
    modules = {item["id"]: item for item in _registry()["modules"]}
    assert modules["core"]["expected_executable"] == "Олег/Олег.exe"
    assert modules["video-agent-worker"]["expected_executable"] == (
        "video-agent-worker/video-agent-worker.exe"
    )


def test_video_worker_is_built_before_core_and_staged_into_core_bundle() -> None:
    modules = {item["id"]: item for item in _registry()["modules"]}
    worker = modules["video-agent-worker"]
    core = modules["core"]

    assert worker["build_order"] < core["build_order"]
    assert worker["bundle_into_core"] == "tools/video-agent-worker"
    bundle_path = Path(worker["bundle_into_core"])
    assert not bundle_path.is_absolute()
    assert ".." not in bundle_path.parts


def test_core_spec_collects_the_worker_bundle_from_registry_target() -> None:
    core_spec = (ROOT / "oleg.spec").read_text(encoding="utf-8")
    assert 'ROOT / "tools" / "video-agent-worker"' in core_spec
    assert '("tools" / "video-agent-worker", "tools/video-agent-worker")' in core_spec


def test_core_spec_collects_pinned_deskdive_runtime_when_provisioned() -> None:
    core_spec = (ROOT / "oleg.spec").read_text(encoding="utf-8")
    assert 'ROOT / "tools" / "deskdive"' in core_spec
    assert '(deskdive_runtime / "deskdive.exe").is_file()' in core_spec


def test_worker_spec_bundles_voice_pipeline_as_runtime_data() -> None:
    worker_spec = (ROOT / "video_agent_worker.spec").read_text(encoding="utf-8")
    script = (ROOT / "Build-Oleg.ps1").read_text(encoding="utf-8")
    assert 'ROOT / "app" / "skills" / "video_agent" / "voice_pipeline.py"' in worker_spec
    assert '"app/skills/video_agent"' in worker_spec
    assert '"app/agents/video"' in worker_spec
    assert "collect_submodules(\"app.agents.video\")" in worker_spec
    assert "function New-CandidateManifest" in script
    assert "candidate-manifest.json" in script
    assert "tools\\build_candidate_manifest.py" in script


def test_build_orchestrator_provisions_and_smoke_tests_uiax() -> None:
    script = (ROOT / "Build-Oleg.ps1").read_text(encoding="utf-8")
    assert "function Invoke-VideoAgentRuntimeSmoke" in script
    assert "video_agent_render_smoke.py" in script
    assert "video_agent_sound_smoke.py" in script
    assert (ROOT / "scripts" / "video_agent_sound_smoke.py").is_file()
    assert "Invoke-VideoAgentRuntimeSmoke -Root $buildRoot" in script
    assert "video_runtime_smoke_status" in script
    assert chr(8) not in script
    assert "function Invoke-UIAXProvisioning" in script
    assert "Invoke-UIAXProvisioning -Root $Root" in script
    assert "uiax_runtime_status = $script:UIAXProvisioningStatus" in script
    assert "Packaged UIA-X MCP smoke test" in script


def test_core_spec_collects_uiax_sidecar_runtime() -> None:
    core_spec = (ROOT / "oleg.spec").read_text(encoding="utf-8")
    assert 'ROOT / "tools" / "uiax"' in core_spec
    assert '("tools" / "uiax", "tools/uiax")' in core_spec


def test_build_registry_includes_windows_uia_dependency_profile() -> None:
    registry = _registry()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "desktop_uia" in project["project"]["optional-dependencies"]
    assert "desktop_uia" in registry["python_extras"]


def test_uiax_provisioner_uses_build_python_without_editable_install() -> None:
    setup = (ROOT / "scripts" / "setup_uiax.ps1").read_text(encoding="utf-8")
    assert "$PythonPath -m pip install" in setup
    assert '-e ".[build,desktop_uia]"' not in setup


def test_core_spec_collects_oleg_core_package_explicitly() -> None:
    core_spec = (ROOT / "oleg.spec").read_text(encoding="utf-8")
    assert 'collect_data_files("oleg_core")' in core_spec
    assert 'collect_submodules("oleg_core")' in core_spec
    assert "could not be collected" in core_spec.lower()


def test_cumulative_builder_uses_isolated_reusable_git_worktree() -> None:
    script = (ROOT / "Build-Oleg.ps1").read_text(encoding="utf-8")
    helper = (ROOT / "scripts" / "windows" / "Build-Oleg.Workspace.ps1").read_text(encoding="utf-8")
    assert "Build-Oleg.Workspace.ps1" in script
    assert ". $workspaceHelper" in script
    assert "New-OlegBuildWorkspace -SourceRoot $repoRoot" in script
    assert "Invoke-FullBuild -Root $buildRoot" in script
    assert "source_branch = $script:SourceBranch" in script
    assert "git worktree add --detach" in helper
    assert r"OlegAssistant\source-workspaces" in helper
    assert "known pinned Video Agent patch" in helper
    assert "worktree status" in helper.lower() or "status --porcelain" in helper


def test_all_runtime_provisioning_runs_against_build_workspace() -> None:
    script = (ROOT / "Build-Oleg.ps1").read_text(encoding="utf-8")
    assert "Invoke-RegisteredRuntimeProvisioning -Root $buildRoot" in script
    assert '"video" { Invoke-VideoRuntimeProvisioning -Root $Root }' in script
    assert '"deskdive" { Invoke-DeskDiveProvisioning -Root $Root }' in script
    assert '"uiax" { Invoke-UIAXProvisioning -Root $Root }' in script
    assert "Invoke-FullBuild -Root $buildRoot" in script
    assert "Invoke-FullBuild -Root $repoRoot" not in script


def test_oleg_core_build_install_is_non_editable() -> None:
    script = (ROOT / "Build-Oleg.ps1").read_text(encoding="utf-8")
    assert '& $python -m pip install --disable-pip-version-check $packageSpec' in script
    assert '& $python -m pip install --disable-pip-version-check -e $packageSpec' not in script


def test_registry_covers_runtime_packages_and_in_process_agents() -> None:
    modules = {item["id"]: item for item in _registry()["modules"]}
    assert modules["oleg-core-package"]["kind"] == "python_package"
    assert modules["oleg-core-package"]["path"] == "oleg_core"
    assert modules["video-runtime"]["handler"] == "video"
    assert modules["deskdive-runtime"]["handler"] == "deskdive"
    assert modules["uiax-runtime"]["handler"] == "uiax"
    assert modules["figma-agent"]["kind"] == "in_process"
    assert modules["photoshop-agent"]["kind"] == "in_process"
    assert modules["adult-creative-studio"]["kind"] == "in_process"
    assert modules["knowledge-and-task-engine"]["kind"] == "in_process"
    assert modules["android-companion"]["kind"] == "android_gradle"
    assert modules["android-companion"]["enabled"] is False
    assert "declared-but-disabled-pending-gradle-target" in (ROOT / "Build-Oleg.ps1").read_text(encoding="utf-8")


def test_registry_runtime_handlers_are_dispatched_by_build_orchestrator() -> None:
    script = (ROOT / "Build-Oleg.ps1").read_text(encoding="utf-8")
    assert "function Invoke-RegisteredRuntimeProvisioning" in script
    assert '"video" { Invoke-VideoRuntimeProvisioning -Root $Root }' in script
    assert '"deskdive" { Invoke-DeskDiveProvisioning -Root $Root }' in script
    assert '"uiax" { Invoke-UIAXProvisioning -Root $Root }' in script
    assert "Invoke-RegisteredRuntimeProvisioning -Root $buildRoot" in script
    assert 'registry.windows_build_order | Where-Object { $_.kind -eq "pyinstaller_spec" }' in script


def test_python_packages_are_installed_from_registry_without_editable_mode() -> None:
    script = (ROOT / "Build-Oleg.ps1").read_text(encoding="utf-8")
    assert 'Where-Object { $_.kind -eq "python_package" }' in script
    assert 'Python package installation for ' in script
    assert 'pip install --disable-pip-version-check -e $coreSpec' not in script


def test_build_manifest_records_all_registered_component_kinds() -> None:
    script = (ROOT / "Build-Oleg.ps1").read_text(encoding="utf-8")
    assert "$registeredComponents = @(" in script
    assert "registered_components = @($registeredComponents)" in script
    assert '"included-in-core-source"' in script
    assert '"declared-but-disabled-pending-gradle-target"' in script


def test_registry_dependency_graph_is_acyclic_and_core_is_last() -> None:
    modules = {
        item["id"]: item
        for item in _registry()["modules"]
        if item.get("enabled") is True and "windows" in item.get("platforms", [])
    }
    indegree = {module_id: 0 for module_id in modules}
    dependents = {module_id: [] for module_id in modules}
    for module_id, module in modules.items():
        for dependency in module.get("depends_on", []):
            assert dependency in modules
            indegree[module_id] += 1
            dependents[dependency].append(module_id)

    ready = [module_id for module_id, degree in indegree.items() if degree == 0]
    ordered = []
    while ready:
        current = sorted(ready)[0]
        ready.remove(current)
        ordered.append(current)
        for child in dependents[current]:
            indegree[child] -= 1
            if indegree[child] == 0:
                ready.append(child)

    assert len(ordered) == len(modules), "registry dependency graph contains a cycle"
    assert ordered.index("video-agent-worker") < ordered.index("core")
    assert ordered.index("oleg-core-package") < ordered.index("core")


def test_build_script_topologically_orders_registry_components() -> None:
    script = (ROOT / "Build-Oleg.ps1").read_text(encoding="utf-8")
    assert "Build dependency cycle detected" in script
    assert "windows_build_order" in script
    assert "dependency_order = @($registry.windows_build_order" in script


def test_all_registered_component_source_paths_exist() -> None:
    for module in _registry()["modules"]:
        if module["kind"] == "in_process":
            for source in module["source_paths"]:
                assert (ROOT / source).exists(), (module["id"], source)
        elif module["kind"] == "python_package":
            assert (ROOT / module["path"] / "pyproject.toml").is_file()
        elif module["kind"] == "android_gradle":
            assert (ROOT / module["project_dir"]).is_dir()


def test_cumulative_builder_exposes_transactional_deploy_and_rollback() -> None:
    script = (ROOT / "Build-Oleg.ps1").read_text(encoding="utf-8")
    assert '"Deploy", "Rollback"' in script
    assert "function Test-OlegBuildCandidate" in script
    assert "function Invoke-OlegDeploy" in script
    assert "function Invoke-OlegRollback" in script
    assert 'Invoke-OlegDeploy -BuildRoot $script:BuildRoot -DestinationRoot $InstallPath' in script
    assert r"OlegAssistant\install-backups" in script
    assert "User data under AppData was not modified." in script


def test_registry_covers_visual_knowledge_graph_extractor_sources() -> None:
    modules = {item["id"]: item for item in _registry()["modules"]}
    paths = set(modules["knowledge-and-task-engine"]["source_paths"])
    assert "app/core/database.py" in paths
    assert "app/core/knowledge_graph.py" in paths
    assert "app/core/semantic_knowledge_extractor.py" in paths


def test_deploy_action_runs_the_test_gate() -> None:
    script = (ROOT / "Build-Oleg.ps1").read_text(encoding="utf-8")
    assert 'if ($Action -eq "FullBuild" -or $Action -eq "Update" -or $Action -eq "Deploy")' in script
    assert "InstallPath must be a dedicated directory outside the source checkout and build workspace." in script
    assert '$metadata.state = "installed"' in script


def test_update_with_install_path_runs_full_deploy() -> None:
    script = (ROOT / "Build-Oleg.ps1").read_text(encoding="utf-8")
    assert 'if ($Action -eq "Update") {' in script
    assert 'Invoke-GitUpdate -Root $repoRoot' in script
    assert 'if ($Action -eq "Deploy" -or ($Action -eq "Update" -and -not [string]::IsNullOrWhiteSpace($InstallPath)))' in script
