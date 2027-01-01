from __future__ import annotations

import json
from dataclasses import dataclass

from app.core.first_run_setup import FirstRunSetupCoordinator, SetupStage


@dataclass
class Check:
    name: str
    available: bool | None


@dataclass
class Report:
    checks: tuple[Check, ...]
    ready_for_chat: bool


@dataclass
class Progress:
    status: str
    completed: int
    total: int


def report(ollama=True, model=True):
    return Report(
        checks=(
            Check("Ollama", ollama),
            Check("Модель", model if ollama else None),
        ),
        ready_for_chat=ollama and model,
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
            on_progress(Progress("downloading", 50, 100))
            on_progress(Progress("success", 100, 100))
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
        [report(True, False), report(True, False), report(True, True)],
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

def test_ambiguous_installer_launch_is_checkpointed_before_side_effect(tmp_path):
    class AmbiguousInstaller(FakeInstaller):
        def launch(self, artifact, *, approved):
            self.launched += 1
            raise OSError("process start result unavailable")

    installer = AmbiguousInstaller()
    setup = coordinator(tmp_path, [report(False, False)], installer=installer)

    result = setup.run("qwen3.5:4b", install_ollama_approved=True)

    assert result.stage == SetupStage.INSTALLER_LAUNCHING
    assert setup.load_checkpoint()["stage"] == "installer_launching"
    assert installer.launched == 1


def test_checkpoint_rejects_unknown_stage_and_invalid_fields(tmp_path):
    setup = coordinator(tmp_path, [report()])
    path = tmp_path / "setup-state.json"

    path.write_text(
        json.dumps({"stage": "unknown", "selected_model": "qwen3.5:4b", "message": "x"}),
        encoding="utf-8",
    )
    assert setup.load_checkpoint() is None

    path.write_text(
        json.dumps({"stage": "ready", "selected_model": 42, "message": "x"}),
        encoding="utf-8",
    )
    assert setup.load_checkpoint() is None



def test_recovery_status_explains_ambiguous_installer_launch_without_retry():
    from app.core.first_run_setup import setup_recovery_status

    status = setup_recovery_status({
        "stage": "installer_launching",
        "selected_model": "qwen3.5:4b",
        "message": "launch uncertain",
    })

    assert status["stage"] == SetupStage.INSTALLER_LAUNCHING.value
    assert "не удалось подтвердить" in status["message"]
    assert "автоматически" in status["message"]


def test_recovery_status_preserves_known_installer_handoff():
    from app.core.first_run_setup import setup_recovery_status

    status = setup_recovery_status({"stage": "installer_launched"})

    assert status["stage"] == SetupStage.INSTALLER_LAUNCHED.value
    assert "Заверши установку" in status["message"]


def test_recovery_status_ignores_unknown_or_invalid_checkpoint():
    from app.core.first_run_setup import setup_recovery_status

    assert setup_recovery_status(None) is None
    assert setup_recovery_status({"stage": "unknown"}) is None
