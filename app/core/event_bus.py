from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable
from uuid import uuid4
from threading import Condition, get_ident


@dataclass(slots=True)
class AppEvent:
    event_type: str
    source: str
    payload: dict[str, Any] = field(default_factory=dict)
    priority: str = "normal"
    correlation_id: str = field(default_factory=lambda: str(uuid4()))
    event_id: str = field(default_factory=lambda: str(uuid4()))
    occurred_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class EventBus:
    """Простая внутрипроцессная шина событий с защитой от повторной доставки."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[Callable[[AppEvent], None]]] = {}
        self._seen: set[str] = set()
        # event_id -> publishing thread. In-flight IDs are not acknowledged as delivered.
        self._in_flight: dict[str, int] = {}
        self._condition = Condition()

    def subscribe(self, event_type: str, handler: Callable[[AppEvent], None]) -> None:
        with self._condition:
            self._handlers.setdefault(event_type, []).append(handler)

    def publish(self, event: AppEvent) -> bool:
        """Publish once; concurrent duplicates wait for the first attempt to settle.

        Returns False only after a successful prior delivery (or for a recursive
        same-thread publication), never merely because another thread is handling it.
        If that attempt fails, one waiting publisher takes over and retries delivery.
        """
        publisher_thread = get_ident()
        with self._condition:
            while event.event_id in self._in_flight:
                # Avoid deadlocking if a subscriber recursively republishes its own event.
                if self._in_flight[event.event_id] == publisher_thread:
                    return False
                self._condition.wait()
            if event.event_id in self._seen:
                return False
            self._in_flight[event.event_id] = publisher_thread
            specific_handlers = list(self._handlers.get(event.event_type, []))
            wildcard_handlers = list(self._handlers.get("*", []))
        try:
            for handler in specific_handlers:
                handler(event)
            for handler in wildcard_handlers:
                handler(event)
        except Exception:
            # Release the claim so a waiting durable producer can retry the event.
            with self._condition:
                self._in_flight.pop(event.event_id, None)
                self._condition.notify_all()
            raise
        with self._condition:
            self._in_flight.pop(event.event_id, None)
            self._seen.add(event.event_id)
            self._condition.notify_all()
        return True
