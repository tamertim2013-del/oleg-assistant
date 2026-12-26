from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from .audit_store import AuditStore
from .hooks import HookContext, HookRegistry
from .models import ToolSpec
from .policy import PolicyEngine, PolicyRequest


@dataclass(frozen=True, slots=True)
class ToolContext:
    correlation_id: str
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class BrokerResult:
    ok: bool
    output: Any = None
    error: str | None = None
    requires_approval: bool = False
    audit_id: str | None = None


ToolHandler = Callable[[Mapping[str, Any], ToolContext], Awaitable[Any]]


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, tuple[ToolSpec, ToolHandler]] = {}

    def register(self, spec: ToolSpec, handler: ToolHandler) -> None:
        if spec.name in self._tools:
            raise ValueError(f"Tool already registered: {spec.name}")
        self._tools[spec.name] = (spec, handler)

    def get(self, name: str) -> tuple[ToolSpec, ToolHandler] | None:
        return self._tools.get(name)

    def list_specs(self) -> tuple[ToolSpec, ...]:
        return tuple(spec for spec, _ in self._tools.values())


class ToolBroker:
    """The only execution gateway: registry -> policy -> handler -> audit."""

    def __init__(self, registry: ToolRegistry, policy: PolicyEngine, audit: AuditStore,
                 hooks: HookRegistry | None = None) -> None:
        self.registry = registry
        self.policy = policy
        self.audit = audit
        self.hooks = hooks or HookRegistry()

    async def execute(
        self, tool_name: str, arguments: Mapping[str, Any], *,
        granted_capabilities: frozenset[str], approval_granted: bool = False,
        workspace_only: bool = True, correlation_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> BrokerResult:
        correlation = correlation_id or str(uuid4())
        registered = self.registry.get(tool_name)
        if registered is None:
            audit_id = self.audit.record(tool_name, "denied", {"reason": "unknown tool"}, correlation)
            return BrokerResult(False, error=f"Unknown tool: {tool_name}", audit_id=audit_id)
        spec, handler = registered
        safe_args = self._redact(arguments)
        hook_context = HookContext("before_tool", tool_name, safe_args, correlation)
        hook_decision = await self.hooks.before(hook_context)
        if not hook_decision.allowed:
            audit_id = self.audit.record(tool_name, "hook_denied",
                                         {"args": safe_args, "reason": hook_decision.reason}, correlation)
            return BrokerResult(False, error=hook_decision.reason or "Blocked by before_tool hook",
                                audit_id=audit_id)
        verdict = self.policy.evaluate(PolicyRequest(
            tool=spec, granted_capabilities=granted_capabilities,
            approval_granted=approval_granted, workspace_only=workspace_only,
        ))
        if not verdict.allowed:
            audit_id = self.audit.record(tool_name, "approval_required" if verdict.requires_approval else "denied",
                                         {"args": safe_args, "reason": verdict.reason}, correlation)
            return BrokerResult(False, error=verdict.reason, requires_approval=verdict.requires_approval, audit_id=audit_id)

        audit_id = self.audit.record(tool_name, "started", {"args": safe_args}, correlation)
        context = ToolContext(correlation, idempotency_key or f"{correlation}:{tool_name}")
        try:
            output = await asyncio.wait_for(handler(dict(arguments), context), timeout=spec.timeout_seconds)
        except TimeoutError:
            self.audit.record(tool_name, "timeout", {"audit_id": audit_id}, correlation)
            await self.hooks.after(HookContext("after_tool", tool_name, safe_args, correlation))
            return BrokerResult(False, error=f"Tool timed out after {spec.timeout_seconds:g}s", audit_id=audit_id)
        except asyncio.CancelledError:
            self.audit.record(tool_name, "cancelled", {"audit_id": audit_id}, correlation)
            raise
        except Exception as exc:  # noqa: BLE001 - tool boundary normalizes failures
            self.audit.record(tool_name, "failed", {"audit_id": audit_id, "error_type": type(exc).__name__}, correlation)
            await self.hooks.after(HookContext("after_tool", tool_name, safe_args, correlation))
            return BrokerResult(False, error=f"Tool failed ({type(exc).__name__})", audit_id=audit_id)
        self.audit.record(tool_name, "completed", {"audit_id": audit_id}, correlation)
        hook_errors = await self.hooks.after(HookContext("after_tool", tool_name, safe_args, correlation))
        if hook_errors:
            self.audit.record(tool_name, "after_hook_errors", {"errors": hook_errors}, correlation)
        return BrokerResult(True, output=output, audit_id=audit_id)

    @classmethod
    def _redact(cls, value: Any) -> Any:
        sensitive = re.compile(r"(password|passwd|secret|token|api[_-]?key|authorization|cookie)", re.IGNORECASE)
        if isinstance(value, Mapping):
            return {str(key): "[REDACTED]" if sensitive.search(str(key)) else cls._redact(item)
                    for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [cls._redact(item) for item in value]
        if isinstance(value, (str, int, float, bool)) or value is None:
            return value
        return str(value)
