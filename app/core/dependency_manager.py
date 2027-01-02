from __future__ import annotations

import importlib.util
import ipaddress
import os
from pathlib import Path
import json
import shutil
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable
from urllib.parse import urlparse


@dataclass(frozen=True, slots=True)
class DependencyCheck:
    name: str
    available: bool | None
    required: bool
    details: str
    remediation: str = ""


@dataclass(frozen=True, slots=True)
class DependencyReport:
    ollama_url: str
    ollama_version: str | None
    installed_models: tuple[str, ...]
    selected_model: str
    checks: tuple[DependencyCheck, ...]

    @property
    def ready_for_chat(self) -> bool:
        return all(check.available for check in self.checks if check.required)

    @property
    def missing_required(self) -> tuple[DependencyCheck, ...]:
        return tuple(check for check in self.checks if check.required and check.available is False)


class DependencyManager:
    """Read-only discovery of local runtime dependencies.

    Discovery never installs software, downloads model weights, or contacts a
    cloud provider. Provisioning must be a separate, explicitly approved action.
    """

    def __init__(
        self,
        ollama_url: str = "http://127.0.0.1:11434",
        timeout_seconds: float = 2.5,
        opener: Callable = urllib.request.urlopen,
    ) -> None:
        parsed = urlparse(ollama_url)
        hostname = (parsed.hostname or "").lower()
        is_loopback_name = hostname == "localhost"
        try:
            is_loopback_ip = ipaddress.ip_address(hostname).is_loopback
        except ValueError:
            is_loopback_ip = False
        if (
            parsed.scheme != "http"
            or not (is_loopback_name or is_loopback_ip)
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Ollama dependency discovery is restricted to a loopback HTTP endpoint")
        self.ollama_url = ollama_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._opener = opener

    def _get_json(self, endpoint: str) -> dict:
        request = urllib.request.Request(
            f"{self.ollama_url}{endpoint}",
            headers={"Accept": "application/json"},
        )
        with self._opener(request, timeout=self.timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Ollama returned a non-object JSON response")
        return payload

    @staticmethod
    def _model_matches(selected: str, installed: str) -> bool:
        selected = selected.strip().lower()
        installed = installed.strip().lower()
        if not selected or not installed:
            return False
        return selected == installed

    def inspect(self, selected_model: str) -> DependencyReport:
        checks: list[DependencyCheck] = []
        version: str | None = None
        models: tuple[str, ...] = ()
        ollama_available = False
        selected_model = selected_model.strip()

        try:
            version_payload = self._get_json("/api/version")
            version = str(version_payload.get("version") or "unknown")
            tags_payload = self._get_json("/api/tags")
            raw_models = tags_payload.get("models", [])
            if not isinstance(raw_models, list):
                raise ValueError("Ollama model list has an invalid format")
            models = tuple(
                str(item.get("name", "")).strip()
                for item in raw_models
                if isinstance(item, dict) and str(item.get("name", "")).strip()
            )
            ollama_available = True
            checks.append(DependencyCheck(
                name="Ollama",
                available=True,
                required=True,
                details=f"Сервис доступен; версия {version}.",
            ))
        except (OSError, TimeoutError, ValueError, json.JSONDecodeError, urllib.error.URLError) as exc:
            checks.append(DependencyCheck(
                name="Ollama",
                available=False,
                required=True,
                details=f"Локальный API недоступен: {exc}",
                remediation="Запустите установленную Ollama или выберите установку Ollama в мастере настройки.",
            ))

        executable = shutil.which("ollama")
        if executable is None and os.name == "nt":
            local_app_data = os.environ.get("LOCALAPPDATA")
            program_files = os.environ.get("ProgramFiles")
            candidates = []
            if local_app_data:
                candidates.append(Path(local_app_data) / "Programs" / "Ollama" / "ollama.exe")
            if program_files:
                candidates.append(Path(program_files) / "Ollama" / "ollama.exe")
            executable = next((str(path) for path in candidates if path.is_file()), None)
        checks.append(DependencyCheck(
            name="Ollama installation",
            available=executable is not None,
            required=False,
            details=f"Исполняемый файл найден: {executable}." if executable else "Исполняемый файл Ollama не найден.",
            remediation="Запустите установленную Ollama и повторите проверку." if executable and not ollama_available else "",
        ))

        model_ready = any(self._model_matches(selected_model, name) for name in models)
        checks.append(DependencyCheck(
            name="Модель",
            available=model_ready if ollama_available else None,
            required=True,
            details=(
                f"Модель {selected_model} найдена."
                if model_ready
                else (
                    f"Модель {selected_model or '(не выбрана)'} не найдена в локальной Ollama."
                    if ollama_available
                    else "Проверка модели невозможна, пока локальная Ollama недоступна."
                )
            ),
            remediation=(
                "" if model_ready or not ollama_available else
                "Проверьте выбранное имя модели. Загрузка модели должна запускаться только после явного подтверждения."
            ),
        ))

        gigaam_available = importlib.util.find_spec("onnx_asr") is not None
        whisper_available = importlib.util.find_spec("faster_whisper") is not None
        checks.append(DependencyCheck(
            name="GigaAM v4",
            available=gigaam_available,
            required=False,
            details="Пакет onnx-asr обнаружен." if gigaam_available else "Пакет onnx-asr не обнаружен.",
            remediation="Установите voice extra или настройте резервный Whisper." if not gigaam_available else "",
        ))
        checks.append(DependencyCheck(
            name="Whisper fallback",
            available=whisper_available,
            required=False,
            details="Пакет faster-whisper обнаружен." if whisper_available else "Пакет faster-whisper не обнаружен.",
            remediation="Установите voice extra для резервного распознавания." if not whisper_available else "",
        ))
        piper_package = (
            importlib.util.find_spec("piper_tts") is not None
            or importlib.util.find_spec("piper") is not None
        )
        data_root = (
            Path(os.environ["LOCALAPPDATA"]) / "OlegAssistant"
            if os.environ.get("LOCALAPPDATA")
            else Path.home() / ".oleg_assistant"
        )
        piper_model = data_root / "models" / "piper" / "ru_RU-dmitri-medium.onnx"
        piper_config = piper_model.with_suffix(".onnx.json")
        piper_model_ready = piper_model.is_file() and piper_config.is_file()
        piper_ready = piper_package and piper_model_ready
        if piper_ready:
            piper_details = "Piper Python runtime and Russian Dmitri voice model are available."
            piper_remediation = ""
        else:
            missing = []
            if not piper_package:
                missing.append("Piper Python package")
            if not piper_model_ready:
                missing.append("Russian Dmitri ONNX model/config")
            piper_details = "Piper is incomplete; missing: " + ", ".join(missing) + "."
            piper_remediation = "Run the optional local voice setup and recheck; no downloads are started by discovery."
        checks.append(DependencyCheck(
            name="Piper TTS",
            available=piper_ready,
            required=False,
            details=piper_details,
            remediation=piper_remediation,
        ))

        return DependencyReport(
            ollama_url=self.ollama_url,
            ollama_version=version,
            installed_models=models,
            selected_model=selected_model,
            checks=tuple(checks),
        )
