from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable
from uuid import uuid4
from threading import Lock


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
        self._lock = Lock()

    def subscribe(self, event_type: str, handler: Callable[[AppEvent], None]) -> None:
        self._handlers.setdefault(event_type, []).append(handler)

    def publish(self, event: AppEvent) -> bool:
        with self._lock:
            if event.event_id in self._seen:
                return False
            self._seen.add(event.event_id)
            specific_handlers = list(self._handlers.get(event.event_type, []))
            wildcard_handlers = list(self._handlers.get("*", []))
        try:
            for handler in specific_handlers:
                handler(event)
            for handler in wildcard_handlers:
                handler(event)
        except Exception:
            # A failed subscriber must not poison the event ID: durable producers may retry.
            with self._lock:
                self._seen.discard(event.event_id)
            raise
        return True
