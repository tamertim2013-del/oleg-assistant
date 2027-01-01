from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Callable, Protocol


class SetupStage(StrEnum):
    CHECKING = "checking"
    NEEDS_OLLAMA_APPROVAL = "needs_ollama_approval"
    INSTALLER_LAUNCHING = "installer_launching"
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
    report: object | None = None
    model_progress: object | None = None
    error: str | None = None


class _DependencyManager(Protocol):
    def inspect(self, selected_model: str): ...


class _Installer(Protocol):
    def download(self, *, approved: bool): ...
    def launch(self, artifact, *, approved: bool): ...


class _Provisioner(Protocol):
    def pull(self, model: str, *, approved: bool, on_progress=None): ...


def setup_recovery_status(checkpoint: dict | None) -> dict | None:
    """Return a safe, user-facing status for an interrupted first-run setup."""
    if not isinstance(checkpoint, dict):
        return None
    stage = checkpoint.get("stage")
    if stage == SetupStage.INSTALLER_LAUNCHING.value:
        return {
            "stage": SetupStage.INSTALLER_LAUNCHING.value,
            "message": (
                "Предыдущий запуск установщика не удалось подтвердить. "
                "Проверь процессы Windows и наличие Ollama перед повторной попыткой. "
                "Олег не будет запускать установщик автоматически."
            ),
        }
    if stage == SetupStage.INSTALLER_LAUNCHED.value:
        return {
            "stage": SetupStage.INSTALLER_LAUNCHED.value,
            "message": (
                "Предыдущий запуск установщика Ollama завершён передачей управления. "
                "Заверши установку и проверь среду снова."
            ),
        }
    if stage == SetupStage.DOWNLOADING_MODEL.value:
        return {
            "stage": SetupStage.FAILED.value,
            "message": (
                "Предыдущая загрузка модели была прервана перезапуском. "
                "Сначала проверь наличие модели; повторная загрузка не запускается автоматически."
            ),
        }
    if stage == SetupStage.READY.value:
        return {
            "stage": SetupStage.READY.value,
            "message": "Предыдущая проверка подтвердила готовность локальной среды. Выполняется новая диагностика.",
        }
    return None


class FirstRunSetupCoordinator:
    """Resumable first-run orchestration; UI owns confirmation and threading.

    Dependencies are structural protocols so this module can be tested and
    reviewed independently of the PRs that supply concrete implementations.
    Each call performs one safe pass. An installer launch is a hand-off: the
    caller should wait for installation to finish and call run() again.
    Approval flags are never persisted; checkpoints contain no secrets.
    """

    def __init__(
        self,
        *,
        dependency_manager: _DependencyManager,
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
        try:
            SetupStage(payload["stage"])
        except (KeyError, ValueError, TypeError):
            return None
        if not isinstance(payload.get("selected_model"), str):
            return None
        if not isinstance(payload.get("message"), str):
            return None
        if payload.get("error") is not None and not isinstance(payload["error"], str):
            return None
        return payload

    def _snapshot(
        self,
        stage: SetupStage,
        model: str,
        message: str,
        *,
        report=None,
        progress=None,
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
        on_progress: Callable[[object], None] | None = None,
    ) -> SetupSnapshot:
        model = selected_model.strip() if isinstance(selected_model, str) else ""
        if not model:
            return self._snapshot(
                SetupStage.FAILED, model, "Сначала выберите локальную модель.",
                error="selected_model is required",
            )

        try:
            report = self._dependencies.inspect(model)
            checks = {check.name: check for check in report.checks}
            ollama_check = checks.get("Ollama")
            model_check = checks.get("Модель")

            if ollama_check is None or ollama_check.available is not True:
                installed_check = checks.get("Ollama installation")
                if installed_check is not None and installed_check.available is True:
                    return self._snapshot(
                        SetupStage.FAILED,
                        model,
                        "Ollama уже установлена, но локальный сервис недоступен. Запустите Ollama из меню «Пуск» и повторите проверку.",
                        report=report,
                        error="Ollama executable exists but the local API is unavailable",
                    )
                if not install_ollama_approved:
                    previous = self.load_checkpoint()
                    ambiguous_launch = bool(
                        previous
                        and previous.get("stage") == SetupStage.INSTALLER_LAUNCHING.value
                    )
                    message = (
                        "Предыдущий запуск установщика завершился неоднозначно. "
                        "Сначала проверьте процессы Windows и наличие Ollama; "
                        "повторный запуск требует отдельного подтверждения."
                        if ambiguous_launch
                        else "Ollama не обнаружена. Требуется подтверждение загрузки официального установщика."
                    )
                    return self._snapshot(
                        SetupStage.NEEDS_OLLAMA_APPROVAL,
                        model,
                        message,
                        report=report,
                    )
                if self._installer is None:
                    return self._snapshot(
                        SetupStage.FAILED, model,
                        "Установка Ollama недоступна на этой платформе.",
                        report=report, error="installer is not configured",
                    )
                artifact = self._installer.download(approved=True)
                self._snapshot(
                    SetupStage.INSTALLER_LAUNCHING,
                    model,
                    "Подготовлен запуск установщика Ollama. Проверяется результат запуска.",
                    report=report,
                )
                try:
                    self._installer.launch(artifact, approved=True)
                except Exception as launch_error:
                    # Keep INSTALLER_LAUNCHING on disk: the process may have
                    # started even if the caller did not receive confirmation.
                    return SetupSnapshot(
                        SetupStage.INSTALLER_LAUNCHING,
                        model,
                        "Не удалось подтвердить запуск установщика. Проверьте процессы Windows и установку Ollama перед повторной попыткой.",
                        report=report,
                        error=f"{type(launch_error).__name__}: {launch_error}",
                    )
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

                def forward(progress: object) -> None:
                    self._snapshot(
                        SetupStage.DOWNLOADING_MODEL,
                        model,
                        str(getattr(progress, "status", "Загрузка модели")),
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
