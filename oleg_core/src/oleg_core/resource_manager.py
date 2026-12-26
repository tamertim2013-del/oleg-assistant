from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Self


class ResourceError(RuntimeError):
    """Base error for resource scheduling failures."""


class ResourceRequestTooLarge(ResourceError):
    """Raised when a request can never fit the configured budget."""


class ResourceWaitTimeout(ResourceError):
    """Raised when a request cannot obtain resources before its deadline."""


@dataclass(frozen=True, slots=True)
class ResourceBudget:
    ram_mb: int
    vram_mb: int
    cpu_slots: int = 1

    def __post_init__(self) -> None:
        if self.ram_mb < 0 or self.vram_mb < 0 or self.cpu_slots < 1:
            raise ValueError("RAM/VRAM must be non-negative and cpu_slots must be positive")


@dataclass(frozen=True, slots=True)
class ResourceRequest:
    ram_mb: int = 0
    vram_mb: int = 0
    cpu_slots: int = 1

    def __post_init__(self) -> None:
        if self.ram_mb < 0 or self.vram_mb < 0 or self.cpu_slots < 1:
            raise ValueError("RAM/VRAM must be non-negative and cpu_slots must be positive")


class ResourceLease:
    """An idempotently releasable reservation."""

    def __init__(self, manager: ResourceManager, request: ResourceRequest) -> None:
        self._manager = manager
        self.request = request
        self._released = False
        self._release_lock = asyncio.Lock()

    async def release(self) -> None:
        async with self._release_lock:
            if not self._released:
                await self._manager._release(self.request)
                self._released = True

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, exc_type: object, exc: object, traceback: object) -> None:
        await self.release()


class ResourceManager:
    """Priority scheduler; higher priorities run first, FIFO is preserved within a priority."""

    def __init__(self, budget: ResourceBudget) -> None:
        self.budget = budget
        self._used = {"ram_mb": 0, "vram_mb": 0, "cpu_slots": 0}
        self._available = {key: getattr(budget, key) for key in self._used}
        self._condition = asyncio.Condition()
        self._waiters: list[tuple[int, int, object]] = []
        self._sequence = 0

    def _validate(self, request: ResourceRequest) -> None:
        for key in self._used:
            if getattr(request, key) > getattr(self.budget, key):
                raise ResourceRequestTooLarge(
                    f"Requested {key}={getattr(request, key)} exceeds budget "
                    f"{getattr(self.budget, key)}"
                )

    def snapshot(self) -> dict[str, int]:
        """Return free capacity; values may be negative after a budget shrink."""
        return dict(self._available)

    async def update_budget(self, budget: ResourceBudget) -> None:
        """Apply a new measured budget without invalidating existing reservations."""
        async with self._condition:
            self.budget = budget
            self._available = {key: getattr(budget, key) - self._used[key] for key in self._used}
            self._condition.notify_all()

    async def acquire(
        self,
        request: ResourceRequest,
        *,
        timeout_seconds: float | None = None,
        priority: int = 0,
    ) -> ResourceLease:
        if timeout_seconds is not None and timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if not isinstance(priority, int):
            raise TypeError("priority must be an integer")
        ticket = object()
        async with self._condition:
            self._validate(request)
            self._sequence += 1
            self._waiters.append((priority, self._sequence, ticket))
            self._waiters.sort(key=lambda item: (-item[0], item[1]))
            try:

                async def wait_until_available() -> None:
                    await self._condition.wait_for(
                        lambda: (
                            self._waiters[0][2] is ticket
                            and (
                                any(
                                    getattr(request, key) > getattr(self.budget, key)
                                    for key in self._available
                                )
                                or all(
                                    self._available[key] >= getattr(request, key)
                                    for key in self._available
                                )
                            )
                        )
                    )

                try:
                    if timeout_seconds is None:
                        await wait_until_available()
                    else:
                        await asyncio.wait_for(wait_until_available(), timeout_seconds)
                except TimeoutError as exc:
                    raise ResourceWaitTimeout("Timed out waiting for local resources") from exc

                self._validate(request)
                self._waiters = [item for item in self._waiters if item[2] is not ticket]
                for key in self._available:
                    amount = getattr(request, key)
                    self._available[key] -= amount
                    self._used[key] += amount
                self._condition.notify_all()
                return ResourceLease(self, request)
            except BaseException:
                self._waiters = [item for item in self._waiters if item[2] is not ticket]
                self._condition.notify_all()
                raise

    async def _release(self, request: ResourceRequest) -> None:
        async with self._condition:
            for key in self._used:
                amount = getattr(request, key)
                if amount > self._used[key]:
                    raise RuntimeError(f"Resource accounting underflow: {key}")
                self._used[key] -= amount
                self._available[key] += amount
            self._condition.notify_all()
