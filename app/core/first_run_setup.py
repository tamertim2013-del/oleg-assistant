from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path
from typing import Callable, Protocol

from app.core.dependency_manager import DependencyManager, DependencyReport
from app.core.ollama_provisioner import ModelPullProgress, OllamaModelProvisioner
from app.core.ollama_windows_installer import OllamaWindowsInstaller


class SetupStage(StrEnum):
    CHECKING = "checking"
    NEEDS_OLLAMA_APPROVAL = "needs_ollama_approval"
    INSTALLER_LAUNCHED = "installer_launched"
    NEEDS_MODEL_APPROVAL = "needs_model_approval"
    DOWNLOADING_MODEL = "downloading_model"
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class SetupSnapshot:
    stage: SetupStage
    selected_model: str
    message: str
    report: DependencyReport | None = None
    model_progress: ModelPullProgress | None = None
    error: str | None = None


class _Installer(Protocol):
    def download(self, *, approved: bool): ...
    def launch(self, artifact, *, approved: bool): ...


class _Provisioner(Protocol):
    def pull(self, model: str, *, approved: bool, on_progress=None): ...


class FirstRunSetupCoordinator:
    """Resumable first-run orchestration; UI owns confirmation and threading.

    Each call performs one safe pass. An Ollama installer launch is a hand-off:
    the caller should wait for the user to finish installation and call run()
    again. Approval flags are never persisted. Checkpoints contain no secrets.
    """

    def __init__(
        self,
        *,
        dependency_manager: DependencyManager,
        installer: _Installer | None,
        provisioner: _Provisioner,
        state_path: Path,
    ) -> None:
        self._dependencies = dependency_manager
        self._installer = installer
        self._provisioner = provisioner
        self._state_path = Path(state_path)

    def _save(self, snapshot: SetupSnapshot) -> None:
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "stage": snapshot.stage.value,
            "selected_model": snapshot.selected_model,
            "message": snapshot.message,
            "error": snapshot.error,
        }
        fd, temporary_name = tempfile.mkstemp(
            prefix=f".{self._state_path.name}.",
            suffix=".tmp",
            dir=str(self._state_path.parent),
        )
        temporary = Path(temporary_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self._state_path)
        finally:
            temporary.unlink(missing_ok=True)

    def load_checkpoint(self) -> dict | None:
        try:
            payload = json.loads(self._state_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(payload, dict):
            return None
        return payload

    def _snapshot(
        self,
        stage: SetupStage,
        model: str,
        message: str,
        *,
        report: DependencyReport | None = None,
        progress: ModelPullProgress | None = None,
        error: str | None = None,
    ) -> SetupSnapshot:
        snapshot = SetupSnapshot(stage, model, message, report, progress, error)
        self._save(snapshot)
        return snapshot

    def run(
        self,
        selected_model: str,
        *,
        install_ollama_approved: bool = False,
        model_download_approved: bool = False,
        on_progress: Callable[[ModelPullProgress], None] | None = None,
    ) -> SetupSnapshot:
        model = selected_model.strip() if isinstance(selected_model, str) else ""
        if not model:
            return self._snapshot(
                SetupStage.FAILED, model, "Сначала выберите локальную модель.",
                error="selected_model is required",
            )

        try:
            report = self._dependencies.inspect(model)
            ollama_check = next((c for c in report.checks if c.name == "Ollama"), None)
            model_check = next((c for c in report.checks if c.name == "Модель"), None)

            if ollama_check is None or ollama_check.available is not True:
                if not install_ollama_approved:
                    return self._snapshot(
                        SetupStage.NEEDS_OLLAMA_APPROVAL,
                        model,
                        "Ollama не обнаружена. Требуется подтверждение загрузки официального установщика.",
                        report=report,
                    )
                if self._installer is None:
                    return self._snapshot(
                        SetupStage.FAILED, model,
                        "Установка Ollama недоступна на этой платформе.",
                        report=report, error="installer is not configured",
                    )
                artifact = self._installer.download(approved=True)
                self._installer.launch(artifact, approved=True)
                return self._snapshot(
                    SetupStage.INSTALLER_LAUNCHED,
                    model,
                    "Установщик Ollama запущен. Завершите установку и повторите проверку.",
                    report=report,
                )

            if model_check is None or model_check.available is not True:
                if not model_download_approved:
                    return self._snapshot(
                        SetupStage.NEEDS_MODEL_APPROVAL,
                        model,
                        f"Модель {model} отсутствует. Требуется подтверждение загрузки.",
                        report=report,
                    )

                def forward(progress: ModelPullProgress) -> None:
                    self._snapshot(
                        SetupStage.DOWNLOADING_MODEL,
                        model,
                        progress.status,
                        report=report,
                        progress=progress,
                    )
                    if on_progress is not None:
                        on_progress(progress)

                self._provisioner.pull(model, approved=True, on_progress=forward)
                report = self._dependencies.inspect(model)

            if report.ready_for_chat:
                return self._snapshot(
                    SetupStage.READY,
                    model,
                    "Локальная среда готова к работе.",
                    report=report,
                )
            return self._snapshot(
                SetupStage.FAILED,
                model,
                "Проверка завершена, но обязательные зависимости не готовы.",
                report=report,
                error="required dependencies remain unavailable",
            )
        except Exception as exc:
            return self._snapshot(
                SetupStage.FAILED,
                model,
                "Настройка не завершена. Проверьте сообщение об ошибке и повторите после устранения причины.",
                error=f"{type(exc).__name__}: {exc}",
            )
