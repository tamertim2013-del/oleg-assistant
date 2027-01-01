from __future__ import annotations

import ipaddress
import json
import re
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable
from urllib.parse import urlparse


class OllamaProvisioningError(RuntimeError):
    """Raised when an explicitly requested local Ollama model pull fails."""


@dataclass(frozen=True, slots=True)
class ModelPullProgress:
    status: str
    completed: int | None = None
    total: int | None = None

    @property
    def fraction(self) -> float | None:
        if self.completed is None or self.total is None or self.total <= 0:
            return None
        return min(1.0, max(0.0, self.completed / self.total))


@dataclass(frozen=True, slots=True)
class ModelPullResult:
    model: str
    verified: bool
    progress_events: int


class OllamaModelProvisioner:
    """Pull and verify a model from a local Ollama instance only.

    The caller must pass approved=True after an explicit user confirmation.
    This class never installs Ollama, selects a model implicitly, or contacts
    a non-loopback endpoint. Closing a client-side stream is not treated as
    cancellation of Ollama's server-side pull.
    """

    _MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,254}$")

    def __init__(
        self,
        ollama_url: str = "http://127.0.0.1:11434",
        timeout_seconds: float = 30.0,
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
            raise ValueError("Ollama provisioning is restricted to a loopback HTTP endpoint")
        self.ollama_url = ollama_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._opener = opener

    @classmethod
    def _validate_model(cls, model: str) -> str:
        value = model.strip() if isinstance(model, str) else ""
        if not cls._MODEL_RE.fullmatch(value):
            raise ValueError("Invalid Ollama model tag")
        return value

    def _get_models(self) -> set[str]:
        request = urllib.request.Request(
            f"{self.ollama_url}/api/tags",
            headers={"Accept": "application/json"},
        )
        try:
            with self._opener(request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (OSError, TimeoutError, urllib.error.URLError, json.JSONDecodeError) as exc:
            raise OllamaProvisioningError(f"Unable to verify local Ollama models: {exc}") from exc
        models = payload.get("models") if isinstance(payload, dict) else None
        if not isinstance(models, list):
            raise OllamaProvisioningError("Ollama returned an invalid model list")
        return {
            str(item.get("name", "")).strip()
            for item in models
            if isinstance(item, dict) and str(item.get("name", "")).strip()
        }

    def pull(
        self,
        model: str,
        *,
        approved: bool,
        on_progress: Callable[[ModelPullProgress], None] | None = None,
    ) -> ModelPullResult:
        """Pull a named model after approval, stream progress, then verify it."""
        if approved is not True:
            raise PermissionError("Explicit user approval is required before downloading a model")
        model = self._validate_model(model)
        request = urllib.request.Request(
            f"{self.ollama_url}/api/pull",
            data=json.dumps({"name": model, "stream": True}).encode("utf-8"),
            headers={"Accept": "application/x-ndjson", "Content-Type": "application/json"},
            method="POST",
        )
        event_count = 0
        terminal_status = None
        try:
            with self._opener(request, timeout=self.timeout_seconds) as response:
                while True:
                    line = response.readline()
                    if not line:
                        break
                    try:
                        event = json.loads(line.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                        raise OllamaProvisioningError("Ollama returned malformed pull progress") from exc
                    if not isinstance(event, dict):
                        raise OllamaProvisioningError("Ollama returned an invalid pull event")
                    status = str(event.get("status", ""))
                    if not status:
                        raise OllamaProvisioningError("Ollama pull event has no status")
                    event_count += 1
                    if status.lower() == "error":
                        raise OllamaProvisioningError(str(event.get("error") or "Ollama model pull failed"))
                    if on_progress is not None:
                        on_progress(ModelPullProgress(
                            status=status,
                            completed=event.get("completed") if isinstance(event.get("completed"), int) else None,
                            total=event.get("total") if isinstance(event.get("total"), int) else None,
                        ))
                    if status.lower() == "success":
                        terminal_status = status
                        break
        except OllamaProvisioningError:
            raise
        except (OSError, TimeoutError, urllib.error.URLError) as exc:
            raise OllamaProvisioningError(f"Ollama model pull failed: {exc}") from exc

        if terminal_status is None:
            raise OllamaProvisioningError(
                "Ollama pull stream ended before success; the server-side operation may still be running"
            )
        if model not in self._get_models():
            raise OllamaProvisioningError(
                f"Ollama reported success, but model {model} was not found during verification"
            )
        return ModelPullResult(model=model, verified=True, progress_events=event_count)
