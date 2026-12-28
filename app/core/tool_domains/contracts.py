"""Typed, dependency-light contracts for the future modular tool gateway.

These contracts are intentionally not wired into ToolRegistry yet. The Core
execution gateway remains the only owner of authorization, approvals,
idempotency and invocation auditing.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Protocol, TypeAlias


ToolArguments: TypeAlias = Mapping[str, Any]
ToolResult: TypeAlias = dict[str, Any]
ToolDefinition: TypeAlias = Mapping[str, Any]


class CancellationPort(Protocol):
    """Cooperative cancellation signal exposed to a single tool invocation."""

    def is_cancelled(self) -> bool:
        """Return whether the current invocation has been cancelled."""


class DomainEventPublisher(Protocol):
    """Narrow event publishing capability for domain events (not security audit)."""

    def publish(self, event_type: str, payload: Mapping[str, Any]) -> None:
        """Publish a domain event."""


@dataclass(frozen=True, slots=True)
class ToolCall:
    """Immutable metadata and arguments for one requested tool invocation."""

    name: str
    arguments: ToolArguments
    correlation_id: str
    call_index: int


@dataclass(frozen=True, slots=True)
class ToolContext:
    """Per-invocation metadata; deliberately not a service locator.

    Domain dependencies belong to handler construction through narrow,
    domain-specific ports. SecurityManager, approval storage, global database
    handles, credentials and the ToolRegistry are never part of this context.
    """

    correlation_id: str
    call_index: int
    call_fingerprint: str
    cancellation: CancellationPort | None = None
    deadline_monotonic: float | None = None
    events: DomainEventPublisher | None = None


class ToolHandler(Protocol):
    """Synchronous domain operation invoked only by the Core gateway."""

    def execute(
        self,
        arguments: ToolArguments,
        context: ToolContext,
    ) -> ToolResult:
        """Execute one domain operation and return a JSON-compatible result."""


class ToolDomain(Protocol):
    """Declarative provider of one domain's schemas and handler mapping."""

    def definitions(self) -> tuple[ToolDefinition, ...]:
        """Return schemas in deterministic order."""

    def handlers(self) -> Mapping[str, ToolHandler]:
        """Return the explicit tool-name-to-handler mapping."""
