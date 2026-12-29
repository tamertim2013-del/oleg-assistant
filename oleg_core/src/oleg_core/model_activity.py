from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager


class ModelQueueTimeout(TimeoutError):
    """Raised when a model request cannot enter the execution queue in time."""


class ModelActivityRegistry:
    """Shared activity registry and priority queue for model execution."""

    def __init__(self, *, max_parallel_per_model: int = 1) -> None:
        if max_parallel_per_model < 1:
            raise ValueError("max_parallel_per_model must be positive")
        self.max_parallel_per_model = max_parallel_per_model
        self._counts: dict[str, int] = {}
        self._condition = asyncio.Condition()
        self._waiters: list[tuple[int, int, object, str]] = []
        self._sequence = 0
        self._active_model: str | None = None
        self._active_slots = 0
        self.lifecycle_lock = asyncio.Lock()

    @property
    def active_models(self) -> frozenset[str]:
        return frozenset(name for name, count in self._counts.items() if count > 0)

    @property
    def active_model(self) -> str | None:
        return self._active_model

    @property
    def queue_depth(self) -> int:
        return len(self._waiters)

    def active_count(self, model: str) -> int:
        return self._counts.get(model, 0)

    @asynccontextmanager
    async def track(self, model: str) -> AsyncIterator[None]:
        if not model.strip():
            raise ValueError("model name cannot be empty")
        async with self._condition:
            self._counts[model] = self._counts.get(model, 0) + 1
        try:
            yield
        finally:
            async with self._condition:
                count = self._counts.get(model, 0) - 1
                if count <= 0:
                    self._counts.pop(model, None)
                else:
                    self._counts[model] = count
                self._condition.notify_all()

    @asynccontextmanager
    async def schedule(
        self,
        model: str,
        *,
        priority: int = 0,
        timeout_seconds: float | None = None,
    ) -> AsyncIterator[None]:
        if not model.strip():
            raise ValueError("model name cannot be empty")
        if not isinstance(priority, int):
            raise TypeError("priority must be an integer")
        if timeout_seconds is not None and timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")

        ticket = object()
        async with self._condition:
            self._sequence += 1
            self._waiters.append((priority, self._sequence, ticket, model))
            self._waiters.sort(key=lambda item: (-item[0], item[1]))

            def can_enter() -> bool:
                return (
                    bool(self._waiters)
                    and self._waiters[0][2] is ticket
                    and self._active_slots < self.max_parallel_per_model
                    and self._active_model in {None, model}
                )

            try:
                if timeout_seconds is None:
                    await self._condition.wait_for(can_enter)
                else:
                    await asyncio.wait_for(self._condition.wait_for(can_enter), timeout_seconds)
            except TimeoutError as exc:
                self._waiters = [item for item in self._waiters if item[2] is not ticket]
                self._condition.notify_all()
                raise ModelQueueTimeout(
                    f"Timed out waiting to run model {model}"
                ) from exc
            except BaseException:
                self._waiters = [item for item in self._waiters if item[2] is not ticket]
                self._condition.notify_all()
                raise

            self._waiters = [item for item in self._waiters if item[2] is not ticket]
            if self._active_model is None:
                self._active_model = model
            self._active_slots += 1
            self._counts[model] = self._counts.get(model, 0) + 1
            self._condition.notify_all()

        try:
            yield
        finally:
            async with self._condition:
                count = self._counts.get(model, 0) - 1
                if count <= 0:
                    self._counts.pop(model, None)
                else:
                    self._counts[model] = count
                self._active_slots -= 1
                if self._active_slots == 0:
                    self._active_model = None
                self._condition.notify_all()