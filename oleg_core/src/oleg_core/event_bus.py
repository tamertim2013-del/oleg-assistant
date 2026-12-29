from __future__ import annotations
import asyncio
from collections import defaultdict
from collections.abc import AsyncIterator
from .models import Event

class EventSubscription:
    def __init__(self, queue: asyncio.Queue[Event | None], on_close) -> None:
        self._queue = queue
        self._on_close = on_close
        self._closed = False

    def __aiter__(self) -> AsyncIterator[Event]:
        return self

    async def __anext__(self) -> Event:
        item = await self._queue.get()
        if item is None:
            self._closed = True
            raise StopAsyncIteration
        return item

    async def close(self) -> None:
        if not self._closed:
            self._closed = True
            self._on_close()
            await self._queue.put(None)

class EventBus:
    """In-process async pub/sub with explicit subscription lifecycle."""
    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[Event | None]]] = defaultdict(set)
        self._closed = False

    def subscribe(self, event_type: str = "*", *, max_queue_size: int = 0) -> EventSubscription:
        if self._closed:
            raise RuntimeError("EventBus is closed")
        queue: asyncio.Queue[Event | None] = asyncio.Queue(maxsize=max_queue_size)
        self._subscribers[event_type].add(queue)
        return EventSubscription(queue, lambda: self._subscribers[event_type].discard(queue))

    async def publish(self, event: Event) -> int:
        if self._closed:
            raise RuntimeError("EventBus is closed")
        targets = set(self._subscribers.get(event.event_type, set()))
        targets.update(self._subscribers.get("*", set()))
        for queue in targets:
            await queue.put(event)
        return len(targets)

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        queues = {queue for group in self._subscribers.values() for queue in group}
        self._subscribers.clear()
        for queue in queues:
            await queue.put(None)
