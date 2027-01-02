from __future__ import annotations

import asyncio
import json
import math
import urllib.error
import urllib.request
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import urlparse

from .model_activity import ModelActivityRegistry, ModelQueueTimeout
from .model_coordination import ModelCoordinationBusy
from .model_performance import ModelPerformanceTracker
from .resource_manager import ResourceError, ResourceManager, ResourceRequest


class ModelRuntimeError(RuntimeError):
    pass


class ModelUnavailableError(ModelRuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class ChatMessage:
    role: str
    content: str
    metadata: Mapping[str, Any] = field(default_factory=dict)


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
    inference_resources: ResourceRequest = field(default_factory=ResourceRequest)
    keep_alive: str | int | None = "5m"
    think: bool | str | None = None
    quality_score: float = 0.5
    speed_score: float = 0.5

    def __post_init__(self) -> None:
        if not self.name.strip() or not self.model.strip() or not self.capabilities:
            raise ValueError("Model profile needs a name, model and at least one capability")
        if self.context_window < 1 or self.max_output_tokens < 1:
            raise ValueError("Model token limits must be positive")
        if not 0 <= self.temperature <= 2:
            raise ValueError("temperature must be between 0 and 2")
        if any(not math.isfinite(score) or not 0 <= score <= 1 for score in (self.quality_score, self.speed_score)):
            raise ValueError("quality_score and speed_score must be between 0 and 1")
        if self.keep_alive is not None and not isinstance(self.keep_alive, (str, int)):
            raise TypeError("keep_alive must be a string, integer, or None")
        if isinstance(self.keep_alive, str) and not self.keep_alive.strip():
            raise ValueError("keep_alive cannot be an empty string")
        if self.think is not None and not isinstance(self.think, (bool, str)):
            raise TypeError("think must be a boolean, level string, or None")
        if isinstance(self.think, str) and self.think not in {"low", "medium", "high", "max"}:
            raise ValueError("think level must be low, medium, high, or max")


@dataclass(frozen=True, slots=True)
class GenerationRequest:
    capability: str
    messages: tuple[ChatMessage, ...]
    max_output_tokens: int | None = None
    temperature: float | None = None
    timeout_seconds: float = 90.0
    resource_priority: int = 50
    required_context_tokens: int | None = None
    options: Mapping[str, Any] = field(default_factory=dict)
    tools: tuple[Mapping[str, Any], ...] = ()
    think: bool | str | None = None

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
            raise TypeError("resource_priority must be an integer")
        if self.required_context_tokens is not None and self.required_context_tokens < 1:
            raise ValueError("required_context_tokens must be positive")


@dataclass(frozen=True, slots=True)
class GenerationResult:
    text: str
    model: str
    provider: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    raw: Mapping[str, Any] = field(default_factory=dict)


Transport = Callable[[str, Mapping[str, Any], float], Awaitable[Mapping[str, Any]]]
GetTransport = Callable[[str, float], Awaitable[Mapping[str, Any]]]


@dataclass(frozen=True, slots=True)
class RunningModel:
    name: str
    size_bytes: int = 0
    size_vram_bytes: int = 0
    expires_at: str | None = None


class ModelLifecycle(Protocol):
    async def prepare_for(
        self,
        model: str,
        load_resources: ResourceRequest,
        inference_resources: ResourceRequest,
        active_models: frozenset[str],
    ) -> Any: ...


class OllamaProvider:
    """Local Ollama HTTP adapter. By default it only permits loopback endpoints."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        transport: Transport | None = None,
        get_transport: GetTransport | None = None,
        activity_registry: ModelActivityRegistry | None = None,
    ) -> None:
        parsed = urlparse(base_url)
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("Ollama endpoint must be an HTTP loopback address")
        self.base_url = base_url.rstrip("/")
        self._transport = transport or self._urllib_transport
        self._get_transport = get_transport or self._urllib_get_transport
        self.activity_registry = activity_registry or ModelActivityRegistry()

    @staticmethod
    async def _urllib_transport(
        url: str, payload: Mapping[str, Any], timeout: float
    ) -> Mapping[str, Any]:
        def request() -> Mapping[str, Any]:
            body = json.dumps(payload).encode("utf-8") if payload else None
            req = urllib.request.Request(
                url, data=body, headers={"Content-Type": "application/json"}
            )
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

    @staticmethod
    async def _urllib_get_transport(url: str, timeout: float) -> Mapping[str, Any]:
        def request() -> Mapping[str, Any]:
            req = urllib.request.Request(url, headers={"Accept": "application/json"}, method="GET")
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

    async def _get(self, path: str, timeout: float = 10.0) -> Mapping[str, Any]:
        try:
            return await self._get_transport(f"{self.base_url}{path}", timeout)
        except ModelRuntimeError:
            raise
        except Exception as exc:
            raise ModelUnavailableError(str(exc)) from exc

    async def _post(
        self, path: str, payload: Mapping[str, Any], timeout: float = 10.0
    ) -> Mapping[str, Any]:
        try:
            return await self._transport(f"{self.base_url}{path}", payload, timeout)
        except ModelRuntimeError:
            raise
        except Exception as exc:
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

    async def list_running_models(self) -> tuple[RunningModel, ...]:
        response = await self._get("/api/ps", timeout=10.0)
        models = response.get("models", [])
        if not isinstance(models, list):
            raise ModelRuntimeError("Ollama /api/ps response has an invalid models field")
        running: list[RunningModel] = []
        for item in models:
            if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                continue
            try:
                size = int(item.get("size", 0) or 0)
                size_vram = int(item.get("size_vram", 0) or 0)
            except (TypeError, ValueError) as exc:
                raise ModelRuntimeError("Ollama /api/ps returned invalid model sizes") from exc
            expires_at = item.get("expires_at")
            running.append(
                RunningModel(
                    name=item["name"],
                    size_bytes=size,
                    size_vram_bytes=size_vram,
                    expires_at=expires_at if isinstance(expires_at, str) else None,
                )
            )
        return tuple(running)

    async def unload_model(self, model: str) -> Mapping[str, Any]:
        if not model.strip():
            raise ValueError("model name cannot be empty")
        response = await self._post(
            "/api/chat",
            {"model": model, "messages": [], "keep_alive": 0, "stream": False},
            timeout=30.0,
        )
        if response.get("done") is False:
            raise ModelRuntimeError(f"Ollama did not confirm unloading model {model}")
        return response

    async def health(self) -> bool:
        await self.list_models()
        return True

    async def generate(
        self, model: str, request: GenerationRequest, profile: ModelProfile
    ) -> GenerationResult:
        options: dict[str, Any] = {
            "num_ctx": profile.context_window,
            "num_predict": request.max_output_tokens or profile.max_output_tokens,
            "temperature": profile.temperature
            if request.temperature is None
            else request.temperature,
        }
        options.update(dict(request.options))
        payload: dict[str, Any] = {
            "model": model,
            "messages": [
                {**dict(item.metadata), "role": item.role, "content": item.content}
                for item in request.messages
            ],
            "stream": False,
            "options": options,
        }
        if request.tools:
            payload["tools"] = [dict(tool) for tool in request.tools]
        if profile.keep_alive is not None:
            payload["keep_alive"] = profile.keep_alive
        think = profile.think if request.think is None else request.think
        if think is not None:
            payload["think"] = think
        response = await self._post("/api/chat", payload, timeout=request.timeout_seconds)
        message = response.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise ModelRuntimeError("Ollama /api/chat response is missing message.content")
        return GenerationResult(
            text=message["content"],
            model=model,
            provider="ollama",
            prompt_tokens=response.get("prompt_eval_count"),
            completion_tokens=response.get("eval_count"),
            raw=response,
        )


class ModelRouter:
    """Capability-based model selection with ordered fallback profiles."""

    def __init__(
        self,
        provider: OllamaProvider,
        profiles: tuple[ModelProfile, ...],
        resource_manager: ResourceManager | None = None,
        lifecycle_manager: ModelLifecycle | None = None,
        performance_tracker: ModelPerformanceTracker | None = None,
    ) -> None:
        self.provider = provider
        self.resource_manager = resource_manager
        self.lifecycle_manager = lifecycle_manager
        if lifecycle_manager is not None and resource_manager is None:
            raise ValueError("lifecycle_manager requires a resource_manager")
        self.activity_registry = provider.activity_registry
        self.performance_tracker = performance_tracker or ModelPerformanceTracker()
        self.profiles = tuple(sorted(profiles, key=lambda item: item.priority))
        if len({profile.name for profile in self.profiles}) != len(self.profiles):
            raise ValueError("Model profile names must be unique")

    @property
    def active_models(self) -> frozenset[str]:
        return self.activity_registry.active_models

    def _selection_score(
        self, profile: ModelProfile, request: GenerationRequest
    ) -> float:
        context_score = (
            0.5
            if request.required_context_tokens is None
            else min(request.required_context_tokens / profile.context_window, 1.0)
        )
        speed_score = self.performance_tracker.speed_score(profile.model, profile.speed_score)
        return (
            0.60 * profile.quality_score
            + 0.25 * speed_score
            + 0.15 * context_score
        )

    async def _generate_and_observe(
        self, model: str, request: GenerationRequest, profile: ModelProfile
    ) -> GenerationResult:
        try:
            result = await self.provider.generate(model, request, profile)
            self.performance_tracker.observe(result)
            return result
        finally:
            observer = getattr(self.lifecycle_manager, "record_observations", None)
            if callable(observer):
                await observer()

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        candidates = [
            profile for profile in self.profiles if request.capability in profile.capabilities
        ]
        if not candidates:
            raise ModelUnavailableError(
                f"No model profile supports capability: {request.capability}"
            )
        if request.required_context_tokens is not None:
            candidates = [
                profile for profile in candidates
                if profile.context_window >= request.required_context_tokens
            ]
            if not candidates:
                raise ModelUnavailableError(
                    f"No model profile has sufficient context for "
                    f"{request.required_context_tokens} tokens"
                )
        available = set(await self.provider.list_models())
        candidates = sorted(
            candidates,
            key=lambda profile: (
                -self._selection_score(profile, request),
                profile.priority,
                profile.name,
            ),
        )
        errors: list[str] = []
        for profile in candidates:
            if profile.model not in available:
                errors.append(f"{profile.name}: model {profile.model} is not installed")
                continue
            try:
                async with self.activity_registry.schedule(
                    profile.model,
                    priority=request.resource_priority,
                    timeout_seconds=request.timeout_seconds,
                ):
                    resources = profile.resources
                    if self.lifecycle_manager is not None:
                        preparation = await self.lifecycle_manager.prepare_for(
                            profile.model,
                            profile.resources,
                            profile.inference_resources,
                            self.active_models,
                        )
                        if not preparation.enough_resources:
                            raise ResourceError(
                                f"Insufficient resources for model {profile.model}"
                            )
                        if preparation.model_was_loaded:
                            resources = profile.inference_resources

                    if self.resource_manager is None:
                        return await self._generate_and_observe(profile.model, request, profile)

                    async with await self.resource_manager.acquire(
                        resources,
                        timeout_seconds=request.timeout_seconds,
                        priority=request.resource_priority,
                    ):
                        return await self._generate_and_observe(profile.model, request, profile)
            except (
                ModelRuntimeError,
                ResourceError,
                ModelQueueTimeout,
                ModelCoordinationBusy,
            ) as exc:
                errors.append(f"{profile.name}: {exc}")
        raise ModelUnavailableError("All candidate models failed: " + "; ".join(errors))