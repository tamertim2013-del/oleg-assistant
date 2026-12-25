from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable


ENGINE_API_VERSION = "1.0"


class EngineState(StrEnum):
    REGISTERED = "registered"
    STARTING = "starting"
    RUNNING = "running"
    DEGRADED = "degraded"
    STOPPING = "stopping"
    STOPPED = "stopped"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class EngineManifest:
    """Stable metadata shared by Python, Rust and out-of-process engines."""

    name: str
    version: str
    runtime: str = "python"
    api_version: str = ENGINE_API_VERSION
    capabilities: tuple[str, ...] = ()
    optional: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("Engine name must not be empty")
        if not self.version.strip():
            raise ValueError("Engine version must not be empty")
        if self.api_version != ENGINE_API_VERSION:
            raise ValueError(f"Unsupported engine API version: {self.api_version}")
        if self.runtime not in {"python", "rust", "go", "process"}:
            raise ValueError(f"Unsupported engine runtime: {self.runtime}")

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["capabilities"] = list(self.capabilities)
        return result


@dataclass(frozen=True, slots=True)
class EngineHealth:
    state: EngineState
    checked_at: str
    message: str = ""
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state.value,
            "checked_at": self.checked_at,
            "message": self.message,
            "details": dict(self.details),
        }


@runtime_checkable
class Engine(Protocol):
    """Lifecycle contract. Engines must not perform privileged work in start()."""

    manifest: EngineManifest

    def start(self) -> None: ...

    def stop(self) -> None: ...

    def health(self) -> EngineHealth: ...
