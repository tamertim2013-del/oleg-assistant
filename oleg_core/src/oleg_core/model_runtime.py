from __future__ import annotations

import asyncio
import json
import urllib.error
import urllib.request
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from .resource_manager import ResourceError, ResourceManager, ResourceRequest


class ModelRuntimeError(RuntimeError):
    pass


class ModelUnavailableError(ModelRuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class ChatMessage:
    role: str
    content: str


@dataclass(frozen=True, slots=True)
class ModelProfile:
    name: str
    model: str
    capabilities: frozenset[str]
    priority: int = 100
    context_window: int = 8192
    max_output_tokens: int = 1024
    temperature: float = 0.2
    resources: ResourceRequest = field(default_factory=ResourceRequest)

    def __post_init__(self) -> None:
        if not self.name.strip() or not self.model.strip() or not self.capabilities:
            raise ValueError("Model profile needs a name, model and at least one capability")
        if self.context_window < 1 or self.max_output_tokens < 1:
            raise ValueError("Model token limits must be positive")
        if not 0 <= self.temperature <= 2:
            raise ValueError("temperature must be between 0 and 2")


@dataclass(frozen=True, slots=True)
class GenerationRequest:
    capability: str
    messages: tuple[ChatMessage, ...]
    max_output_tokens: int | None = None
    temperature: float | None = None
    timeout_seconds: float = 90.0
    resource_priority: int = 50

    def __post_init__(self) -> None:
        if not self.capability.strip() or not self.messages:
            raise ValueError("Generation request needs a capability and at least one message")
        if self.max_output_tokens is not None and self.max_output_tokens < 1:
            raise ValueError("max_output_tokens must be positive")
        if self.temperature is not None and not 0 <= self.temperature <= 2:
            raise ValueError("temperature must be between 0 and 2")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if not isinstance(self.resource_priority, int):
            raise ValueError("resource_priority must be an integer")


@dataclass(frozen=True, slots=True)
class GenerationResult:
    text: str
    model: str
    provider: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    raw: Mapping[str, Any] = field(default_factory=dict)


Transport = Callable[[str, Mapping[str, Any], float], Awaitable[Mapping[str, Any]]]


class OllamaProvider:
    """Local Ollama HTTP adapter. By default it only permits loopback endpoints."""

    def __init__(self, base_url: str = "http://127.0.0.1:11434", transport: Transport | None = None) -> None:
        parsed = urlparse(base_url)
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("Ollama endpoint must be an HTTP loopback address")
        self.base_url = base_url.rstrip("/")
        self._transport = transport or self._urllib_transport

    @staticmethod
    async def _urllib_transport(url: str, payload: Mapping[str, Any], timeout: float) -> Mapping[str, Any]:
        def request() -> Mapping[str, Any]:
            body = json.dumps(payload).encode("utf-8") if payload else None
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=timeout) as response:
                    decoded = json.loads(response.read().decode("utf-8"))
            except urllib.error.URLError as exc:
                raise ModelUnavailableError(f"Ollama request failed: {exc}") from exc
            except (TimeoutError, json.JSONDecodeError) as exc:
                raise ModelRuntimeError(f"Invalid or timed-out Ollama response: {exc}") from exc
            if not isinstance(decoded, dict):
                raise ModelRuntimeError("Ollama returned a non-object response")
            return decoded
        return await asyncio.to_thread(request)

    async def _post(self, path: str, payload: Mapping[str, Any], timeout: float = 10.0) -> Mapping[str, Any]:
        try:
            return await self._transport(f"{self.base_url}{path}", payload, timeout)
        except ModelRuntimeError:
            raise
        except Exception as exc:  # noqa: BLE001 - normalize transport failures
            raise ModelUnavailableError(str(exc)) from exc

    async def list_models(self) -> tuple[str, ...]:
        response = await self._post("/api/tags", {}, timeout=10.0)
        models = response.get("models", [])
        if not isinstance(models, list):
            raise ModelRuntimeError("Ollama /api/tags response has an invalid models field")
        names = []
        for item in models:
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                names.append(item["name"])
        return tuple(names)

    async def health(self) -> bool:
        await self.list_models()
        return True

    async def generate(self, model: str, request: GenerationRequest, profile: ModelProfile) -> GenerationResult:
        payload = {
            "model": model,
            "messages": [{"role": item.role, "content": item.content} for item in request.messages],
            "stream": False,
            "options": {
                "num_ctx": profile.context_window,
                "num_predict": request.max_output_tokens or profile.max_output_tokens,
                "temperature": profile.temperature if request.temperature is None else request.temperature,
            },
        }
        response = await self._post("/api/chat", payload, timeout=request.timeout_seconds)
        message = response.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise ModelRuntimeError("Ollama /api/chat response is missing message.content")
        return GenerationResult(
            text=message["content"], model=model, provider="ollama",
            prompt_tokens=response.get("prompt_eval_count"),
            completion_tokens=response.get("eval_count"), raw=response,
        )


class ModelRouter:
    """Capability-based model selection with ordered fallback profiles."""

    def __init__(
        self, provider: OllamaProvider, profiles: tuple[ModelProfile, ...],
        resource_manager: ResourceManager | None = None,
    ) -> None:
        self.provider = provider
        self.resource_manager = resource_manager
        self.profiles = tuple(sorted(profiles, key=lambda item: item.priority))
        if len({profile.name for profile in self.profiles}) != len(self.profiles):
            raise ValueError("Model profile names must be unique")

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        candidates = [profile for profile in self.profiles if request.capability in profile.capabilities]
        if not candidates:
            raise ModelUnavailableError(f"No model profile supports capability: {request.capability}")
        available = set(await self.provider.list_models())
        errors: list[str] = []
        for profile in candidates:
            if profile.model not in available:
                errors.append(f"{profile.name}: model {profile.model} is not installed")
                continue
            try:
                if self.resource_manager is None:
                    return await self.provider.generate(profile.model, request, profile)
                async with await self.resource_manager.acquire(
                    profile.resources, timeout_seconds=request.timeout_seconds,
                    priority=request.resource_priority,
                ):
                    return await self.provider.generate(profile.model, request, profile)
            except (ModelRuntimeError, ResourceError) as exc:
                errors.append(f"{profile.name}: {exc}")
        raise ModelUnavailableError("All candidate models failed: " + "; ".join(errors))
