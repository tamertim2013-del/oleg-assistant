from __future__ import annotations

from datetime import datetime, timezone
from threading import RLock
from typing import Any

from app.core.engine_contracts import Engine, EngineHealth, EngineState
from app.core.event_bus import AppEvent, EventBus


class EngineManager:
    """Owns optional engine lifecycles and isolates failures between engines."""

    def __init__(self, event_bus: EventBus | None = None) -> None:
        self.event_bus = event_bus or EventBus()
        self._engines: dict[str, Engine] = {}
        self._states: dict[str, EngineState] = {}
        self._errors: dict[str, str] = {}
        self._lock = RLock()

    def register(self, engine: Engine) -> None:
        name = engine.manifest.name
        with self._lock:
            if name in self._engines:
                raise ValueError(f"Engine already registered: {name}")
            self._engines[name] = engine
            self._states[name] = EngineState.REGISTERED
        self._emit("engine.registered", name, {"manifest": engine.manifest.to_dict()})

    def start(self, name: str) -> bool:
        with self._lock:
            engine = self._require(name)
            state = self._states[name]
            if state == EngineState.RUNNING:
                return True
            if state in {EngineState.STARTING, EngineState.STOPPING}:
                return False
            self._states[name] = EngineState.STARTING
            self._errors.pop(name, None)
        self._emit("engine.starting", name)
        try:
            engine.start()
            health = engine.health()
            if health.state not in {EngineState.RUNNING, EngineState.DEGRADED}:
                raise RuntimeError(health.message or f"Engine health is {health.state.value}")
            with self._lock:
                self._states[name] = health.state
            self._emit("engine.started", name, {"health": health.to_dict()})
            return True
        except Exception as exc:  # engine boundary: failure must not crash the host
            message = f"{type(exc).__name__}: {exc}"
            with self._lock:
                self._states[name] = EngineState.FAILED
                self._errors[name] = message
            self._emit("engine.failed", name, {"error": message}, priority="high")
            return False

    def start_all(self) -> dict[str, bool]:
        with self._lock:
            names = list(self._engines)
        return {name: self.start(name) for name in names}

    def stop(self, name: str) -> bool:
        with self._lock:
            engine = self._require(name)
            if self._states[name] in {EngineState.REGISTERED, EngineState.STOPPED}:
                self._states[name] = EngineState.STOPPED
                return True
            self._states[name] = EngineState.STOPPING
        self._emit("engine.stopping", name)
        try:
            engine.stop()
            with self._lock:
                self._states[name] = EngineState.STOPPED
                self._errors.pop(name, None)
            self._emit("engine.stopped", name)
            return True
        except Exception as exc:
            message = f"{type(exc).__name__}: {exc}"
            with self._lock:
                self._states[name] = EngineState.FAILED
                self._errors[name] = message
            self._emit("engine.failed", name, {"error": message}, priority="high")
            return False

    def stop_all(self) -> dict[str, bool]:
        with self._lock:
            names = list(reversed(self._engines))
        return {name: self.stop(name) for name in names}

    def health(self, name: str) -> dict[str, Any]:
        with self._lock:
            engine = self._require(name)
            state = self._states[name]
            error = self._errors.get(name, "")
        checked_at = datetime.now(timezone.utc).isoformat()
        try:
            live = engine.health()
            if state in {EngineState.RUNNING, EngineState.DEGRADED}:
                state = live.state
            message = live.message or error
            details = live.to_dict()["details"]
        except Exception as exc:
            state = EngineState.FAILED
            message = f"Health check failed: {type(exc).__name__}: {exc}"
            details = {}
        return {
            "manifest": engine.manifest.to_dict(),
            "state": state.value,
            "checked_at": checked_at,
            "message": message,
            "details": details,
        }

    def snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            names = list(self._engines)
        return [self.health(name) for name in names]

    def _require(self, name: str) -> Engine:
        try:
            return self._engines[name]
        except KeyError as exc:
            raise KeyError(f"Unknown engine: {name}") from exc

    def _emit(
        self, event_type: str, name: str, payload: dict[str, Any] | None = None,
        *, priority: str = "normal",
    ) -> None:
        self.event_bus.publish(AppEvent(
            event_type=event_type,
            source="engine_manager",
            payload={"engine": name, **(payload or {})},
            priority=priority,
        ))
