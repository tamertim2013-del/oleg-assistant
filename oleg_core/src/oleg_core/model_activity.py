from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager


class ModelActivityRegistry:
    """Shared, reference-counted activity registry for Ollama model generations."""

    def __init__(self) -> None:
        self._counts: dict[str, int] = {}
        self._lock = asyncio.Lock()
        self.lifecycle_lock = asyncio.Lock()

    @property
    def active_models(self) -> frozenset[str]:
        return frozenset(name for name, count in self._counts.items() if count > 0)

    def active_count(self, model: str) -> int:
        return self._counts.get(model, 0)

    @asynccontextmanager
    async def track(self, model: str) -> AsyncIterator[None]:
        if not model.strip():
            raise ValueError("model name cannot be empty")
        async with self._lock:
            self._counts[model] = self._counts.get(model, 0) + 1
        try:
            yield
        finally:
            async with self._lock:
                count = self._counts.get(model, 0) - 1
                if count <= 0:
                    self._counts.pop(model, None)
                else:
                    self._counts[model] = count