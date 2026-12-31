from __future__ import annotations

import asyncio
import math
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

from .model_coordination import ModelCoordinationStore


class ModelQueueTimeout(TimeoutError):
    """Raised when a model request cannot enter the execution queue in time."""


class ModelActivityRegistry:
    """In-process priority queue with optional cross-process model activity leases."""

    def __init__(
        self,
        *,
        max_parallel_per_model: int = 1,
        coordination_store: ModelCoordinationStore | None = None,
        lease_ttl_seconds: float = 120.0,
    ) -> None:
        if max_parallel_per_model < 1:
            raise ValueError("max_parallel_per_model must be positive")
        if not math.isfinite(lease_ttl_seconds) or lease_ttl_seconds <= 0:
            raise ValueError("lease_ttl_seconds must be positive")
        self.max_parallel_per_model = max_parallel_per_model
        self.coordination_store = coordination_store
        # Keep short requests safe from scheduler jitter and slow SQLite renewals.
        self.lease_ttl_seconds = max(float(lease_ttl_seconds), 1.0)
        self._owner_id = str(uuid4())
        self._counts: dict[str, int] = {}
        self._condition = asyncio.Condition()
        self._waiters: list[tuple[int, int, object, str]] = []
        self._sequence = 0
        self._active_model: str | None = None
        self._active_slots = 0
        self.lifecycle_lock = asyncio.Lock()

    @property
    def active_models(self) -> frozenset[str]:
        local = frozenset(name for name, count in self._counts.items() if count > 0)
        if self.coordination_store is None:
            return local
        # Coordination read failures propagate: lifecycle eviction must fail closed.
        return local | self.coordination_store.active_models()

    @property
    def active_model(self) -> str | None:
        return self._active_model

    @property
    def queue_depth(self) -> int:
        return len(self._waiters)

    def active_count(self, model: str) -> int:
        local = self._counts.get(model, 0)
        if self.coordination_store is None:
            return local
        return max(local, self.coordination_store.active_count(model))

    async def _acquire_lease(
        self, model: str, *, wait_timeout_seconds: float = 30.0
    ) -> tuple[str, asyncio.Task[None]] | None:
        if self.coordination_store is None:
            return None
        lease_id = str(uuid4())
        await asyncio.to_thread(
            self.coordination_store.acquire,
            model,
            lease_id,
            self._owner_id,
            self.lease_ttl_seconds,
            wait_timeout_seconds,
        )
        parent = asyncio.current_task()
        heartbeat = asyncio.create_task(self._renew_lease(lease_id, parent))
        return lease_id, heartbeat

    async def _renew_lease(
        self, lease_id: str, parent: asyncio.Task[object] | None
    ) -> None:
        failures = 0
        interval = max(0.005, self.lease_ttl_seconds / 4)
        while True:
            await asyncio.sleep(interval)
            try:
                renewed = await asyncio.to_thread(
                    self.coordination_store.renew,  # type: ignore[union-attr]
                    lease_id,
                    self._owner_id,
                    self.lease_ttl_seconds,
                )
            except Exception:  # noqa: BLE001 - retry briefly, then fail closed
                failures += 1
                if failures < 2:
                    continue
                if parent is not None:
                    parent.cancel()
                return
            if not renewed:
                if parent is not None:
                    parent.cancel()
                return
            failures = 0

    async def _release_lease(
        self, lease: tuple[str, asyncio.Task[None]] | None
    ) -> None:
        if lease is None:
            return
        lease_id, heartbeat = lease
        heartbeat.cancel()
        try:
            await heartbeat
        except asyncio.CancelledError:
            pass
        await asyncio.to_thread(
            self.coordination_store.release,  # type: ignore[union-attr]
            lease_id,
            self._owner_id,
        )

    async def _renew_eviction(
        self, lease_id: str, parent: asyncio.Task[object] | None
    ) -> None:
        failures = 0
        interval = max(0.001, self.lease_ttl_seconds / 3)
        while True:
            await asyncio.sleep(interval)
            try:
                renewed = await asyncio.to_thread(
                    self.coordination_store.renew_eviction,  # type: ignore[union-attr]
                    lease_id,
                    self._owner_id,
                    self.lease_ttl_seconds,
                )
            except Exception:  # noqa: BLE001 - fail closed after a bounded retry
                failures += 1
                if failures < 2:
                    continue
                if parent is not None:
                    parent.cancel()
                return
            if not renewed:
                if parent is not None:
                    parent.cancel()
                return
            failures = 0

    @asynccontextmanager
    async def eviction_guard(self, model: str) -> AsyncIterator[bool]:
        """Atomically fence new shared leases while a model is being evicted."""
        if not model.strip():
            raise ValueError("model name cannot be empty")
        if self.coordination_store is None:
            yield model not in self.active_models
            return

        lease_id = str(uuid4())
        acquired = await asyncio.to_thread(
            self.coordination_store.acquire_eviction,
            model,
            lease_id,
            self._owner_id,
            self.lease_ttl_seconds,
        )
        if not acquired:
            yield False
            return

        parent = asyncio.current_task()
        heartbeat = asyncio.create_task(self._renew_eviction(lease_id, parent))
        try:
            yield True
        finally:
            heartbeat.cancel()
            try:
                await heartbeat
            except asyncio.CancelledError:
                pass
            await asyncio.to_thread(
                self.coordination_store.release_eviction,
                lease_id,
                self._owner_id,
            )

    @asynccontextmanager
    async def track(self, model: str) -> AsyncIterator[None]:
        if not model.strip():
            raise ValueError("model name cannot be empty")
        lease = await self._acquire_lease(model)
        try:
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
        finally:
            await self._release_lease(lease)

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

        lease = await self._acquire_lease(
            model, wait_timeout_seconds=timeout_seconds or 30.0
        )
        try:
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
                        await asyncio.wait_for(
                            self._condition.wait_for(can_enter), timeout_seconds
                        )
                except TimeoutError as exc:
                    self._waiters = [
                        item for item in self._waiters if item[2] is not ticket
                    ]
                    self._condition.notify_all()
                    raise ModelQueueTimeout(
                        f"Timed out waiting to run model {model}"
                    ) from exc
                except BaseException:
                    self._waiters = [
                        item for item in self._waiters if item[2] is not ticket
                    ]
                    self._condition.notify_all()
                    raise

                self._waiters = [
                    item for item in self._waiters if item[2] is not ticket
                ]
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
        finally:
            await self._release_lease(lease)
