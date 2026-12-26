from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class HookContext:
    event: str
    tool_name: str
    arguments: Mapping[str, Any]
    correlation_id: str


@dataclass(frozen=True, slots=True)
class HookDecision:
    allowed: bool = True
    reason: str = ""


HookCallback = Callable[[HookContext], Awaitable[HookDecision | None]]


class HookRegistry:
    """In-process trusted hooks; workspace files are never auto-imported as executable hooks."""

    EVENTS = frozenset({"before_tool", "after_tool"})

    def __init__(self) -> None:
        self._hooks: dict[str, list[HookCallback]] = {event: [] for event in self.EVENTS}
        self._lock = asyncio.Lock()

    def register(self, event: str, callback: HookCallback) -> None:
        if event not in self.EVENTS:
            raise ValueError(f"Unsupported hook event: {event}")
        if not callable(callback):
            raise TypeError("Hook callback must be callable")
        self._hooks[event].append(callback)

    async def before(self, context: HookContext) -> HookDecision:
        async with self._lock:
            callbacks = tuple(self._hooks["before_tool"])
        for callback in callbacks:
            try:
                decision = await callback(context)
            except Exception as exc:  # noqa: BLE001 - hooks fail closed
                return HookDecision(False, f"before_tool hook failed: {type(exc).__name__}")
            if decision is not None and not decision.allowed:
                return decision
        return HookDecision()

    async def after(self, context: HookContext) -> list[str]:
        async with self._lock:
            callbacks = tuple(self._hooks["after_tool"])
        errors: list[str] = []
        for callback in callbacks:
            try:
                await callback(context)
            except Exception as exc:  # noqa: BLE001 - after hooks cannot undo completed tools
                errors.append(f"{type(exc).__name__}: {exc}")
        return errors
