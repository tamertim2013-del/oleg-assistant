from __future__ import annotations

import json

from app.core.dependency_manager import DependencyCheck, DependencyReport
from app.core.first_run_setup import FirstRunSetupCoordinator, SetupStage
from app.core.ollama_provisioner import ModelPullProgress


def report(ollama=True, model=True):
    return DependencyReport(
        ollama_url="http://127.0.0.1:11434",
        ollama_version="0.5.0" if ollama else None,
        installed_models=("qwen3.5:4b",) if model else (),
        selected_model="qwen3.5:4b",
        checks=(
            DependencyCheck("Ollama", ollama, True, "ollama"),
            DependencyCheck("Модель", model if ollama else None, True, "model"),
        ),
    )


class FakeDependencies:
    def __init__(self, reports):
        self.reports = list(reports)
        self.calls = 0

    def inspect(self, model):
        self.calls += 1
        return self.reports[min(self.calls - 1, len(self.reports) - 1)]


class FakeInstaller:
    def __init__(self):
        self.downloaded = 0
        self.launched = 0

    def download(self, *, approved):
        assert approved is True
        self.downloaded += 1
        return "installer-artifact"

    def launch(self, artifact, *, approved):
        assert artifact == "installer-artifact"
        assert approved is True
        self.launched += 1


class FakeProvisioner:
    def __init__(self):
        self.calls = []

    def pull(self, model, *, approved, on_progress=None):
        self.calls.append((model, approved))
        if on_progress:
            on_progress(ModelPullProgress("downloading", 50, 100))
            on_progress(ModelPullProgress("success", 100, 100))
        return object()


def coordinator(tmp_path, reports, installer=None, provisioner=None):
    return FirstRunSetupCoordinator(
        dependency_manager=FakeDependencies(reports),
        installer=installer,
        provisioner=provisioner or FakeProvisioner(),
        state_path=tmp_path / "setup-state.json",
    )


def test_requires_approval_before_ollama_download(tmp_path):
    installer = FakeInstaller()
    setup = coordinator(tmp_path, [report(False, False)], installer=installer)

    result = setup.run("qwen3.5:4b")

    assert result.stage == SetupStage.NEEDS_OLLAMA_APPROVAL
    assert installer.downloaded == 0
    assert setup.load_checkpoint()["stage"] == "needs_ollama_approval"


def test_installer_is_launched_only_after_approval_and_requires_resume(tmp_path):
    installer = FakeInstaller()
    setup = coordinator(tmp_path, [report(False, False)], installer=installer)

    result = setup.run("qwen3.5:4b", install_ollama_approved=True)

    assert result.stage == SetupStage.INSTALLER_LAUNCHED
    assert installer.downloaded == installer.launched == 1
    assert setup.load_checkpoint()["stage"] == "installer_launched"


def test_model_pull_requires_approval_and_then_rechecks(tmp_path):
    provisioner = FakeProvisioner()
    setup = coordinator(
        tmp_path,
        [report(True, False), report(True, True)],
        provisioner=provisioner,
    )

    pending = setup.run("qwen3.5:4b")
    assert pending.stage == SetupStage.NEEDS_MODEL_APPROVAL
    assert provisioner.calls == []

    progress = []
    ready = setup.run(
        "qwen3.5:4b",
        model_download_approved=True,
        on_progress=progress.append,
    )

    assert ready.stage == SetupStage.READY
    assert provisioner.calls == [("qwen3.5:4b", True)]
    assert [item.status for item in progress] == ["downloading", "success"]


def test_ready_environment_does_not_download_anything(tmp_path):
    installer = FakeInstaller()
    provisioner = FakeProvisioner()
    setup = coordinator(tmp_path, [report()], installer=installer, provisioner=provisioner)

    result = setup.run("qwen3.5:4b")

    assert result.stage == SetupStage.READY
    assert installer.downloaded == 0
    assert provisioner.calls == []


def test_checkpoint_is_recoverable_and_contains_no_approval_flags(tmp_path):
    setup = coordinator(tmp_path, [report(False, False)], installer=FakeInstaller())

    setup.run("qwen3.5:4b", install_ollama_approved=True)
    checkpoint = json.loads((tmp_path / "setup-state.json").read_text(encoding="utf-8"))

    assert checkpoint["stage"] == "installer_launched"
    assert "install_ollama_approved" not in checkpoint
    assert "model_download_approved" not in checkpoint
