from __future__ import annotations

from datetime import datetime, timezone
from threading import RLock, Thread
from typing import Any

from app.core.engine_contracts import Engine, EngineHealth, EngineState
from app.core.event_bus import AppEvent, EventBus


class EngineManager:
    """Owns explicitly registered engine lifecycles; never grants capabilities."""

    def __init__(self, event_bus: EventBus | None = None) -> None:
        self.event_bus = event_bus or EventBus()
        self._engines: dict[str, Engine] = {}
        self._states: dict[str, EngineState] = {}
        self._errors: dict[str, str] = {}
        self._stop_threads: dict[str, Thread] = {}
        self._start_threads: dict[str, Thread] = {}
        self._lock = RLock()

    def register(self, engine: Engine) -> None:
        manifest = engine.manifest
        name = manifest.name
        if not name or len(name) > 96:
            raise ValueError("Invalid engine name")
        with self._lock:
            if name in self._engines:
                raise ValueError(f"Engine already registered: {name}")
            self._engines[name] = engine
            self._states[name] = EngineState.REGISTERED
        self._emit("engine.registered", name, {"manifest": manifest.to_dict()})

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
        return self._start_registered_engine(name, engine)

    def start_async(self, name: str) -> Thread | None:
        """Start an engine off the caller thread; return its worker for joining.

        The caller (typically a Qt worker) must observe the returned thread and
        refresh UI state through a queued signal. This method never grants access.
        """
        with self._lock:
            engine = self._require(name)
            state = self._states[name]
            if state == EngineState.RUNNING:
                return None
            if state == EngineState.STARTING:
                return self._start_threads.get(name)
            if state == EngineState.STOPPING:
                return None
            self._states[name] = EngineState.STARTING
            self._errors.pop(name, None)
            worker = Thread(
                target=self._start_worker,
                args=(name, engine),
                name=f"oleg-engine-start-{name}",
                daemon=True,
            )
            self._start_threads[name] = worker
        self._emit("engine.starting", name)
        worker.start()
        return worker

    def _start_worker(self, name: str, engine: Engine) -> None:
        try:
            self._start_registered_engine(name, engine)
        finally:
            with self._lock:
                self._start_threads.pop(name, None)

    def _start_registered_engine(self, name: str, engine: Engine) -> bool:
        try:
            engine.start()
            health = engine.health()
            if health.state not in {EngineState.RUNNING, EngineState.DEGRADED}:
                raise RuntimeError(health.message or f"Engine health is {health.state.value}")
            with self._lock:
                self._states[name] = health.state
                if health.state == EngineState.DEGRADED:
                    self._errors[name] = health.message[:500] or "Engine started in degraded mode."
            self._emit(
                "engine.started" if health.state == EngineState.RUNNING else "engine.degraded",
                name, {"health": self._safe_health(health)},
                priority="high" if health.state == EngineState.DEGRADED else "normal",
            )
            return health.state == EngineState.RUNNING
        except Exception as exc:  # isolate adapter failure from the host application
            message = self._safe_error(exc)
            state = EngineState.DEGRADED if engine.manifest.optional else EngineState.FAILED
            with self._lock:
                self._states[name] = state
                self._errors[name] = message
            self._emit("engine.failed", name, {"error": message}, priority="high")
            return False

    def start_all(self) -> dict[str, bool]:
        with self._lock:
            names = list(self._engines)
        return {name: self.start(name) for name in names}

    def stop(self, name: str, timeout: float = 2.0) -> bool:
        """Request stop and wait at most timeout seconds.

        False means the adapter is still stopping or shutdown failed. The caller
        must not tear down resources used by that adapter until state is stopped.
        """
        timeout = max(0.0, min(float(timeout), 60.0))
        with self._lock:
            engine = self._require(name)
            state = self._states[name]
            if state in {EngineState.REGISTERED, EngineState.STOPPED}:
                self._states[name] = EngineState.STOPPED
                return True
            if state == EngineState.STARTING:
                return False
            if state == EngineState.STOPPING:
                worker = self._stop_threads.get(name)
                if worker is None:
                    return False
            else:
                self._states[name] = EngineState.STOPPING
                worker = Thread(
                    target=self._stop_worker,
                    args=(name, engine),
                    name=f"oleg-engine-stop-{name}",
                    daemon=True,
                )
                self._stop_threads[name] = worker
        if state != EngineState.STOPPING:
            self._emit("engine.stopping", name)
            # Publish the transition before the worker can publish engine.stopped.
            worker.start()
        worker.join(timeout)
        with self._lock:
            finished = self._states[name] == EngineState.STOPPED
            still_stopping = self._states[name] == EngineState.STOPPING
        if still_stopping:
            self._emit("engine.stop_pending", name, {"timeout_seconds": timeout}, priority="high")
        return finished

    def _stop_worker(self, name: str, engine: Engine) -> None:
        try:
            engine.stop()
            state, message = EngineState.STOPPED, ""
        except Exception as exc:
            message = self._safe_error(exc)
            state = EngineState.DEGRADED if engine.manifest.optional else EngineState.FAILED
        with self._lock:
            self._states[name] = state
            if message:
                self._errors[name] = message
            else:
                self._errors.pop(name, None)
            self._stop_threads.pop(name, None)
        event = "engine.stopped" if state == EngineState.STOPPED else "engine.failed"
        self._emit(event, name, {"error": message} if message else {}, priority="high" if message else "normal")

    def stop_all(self, timeout: float = 2.0) -> dict[str, bool]:
        with self._lock:
            names = list(reversed(self._engines))
        # The timeout is per engine. False must be treated as an outstanding
        # shutdown, not as permission to close dependent resources.
        return {name: self.stop(name, timeout=timeout) for name in names}

    def health(self, name: str) -> dict[str, Any]:
        with self._lock:
            engine = self._require(name)
            state = self._states[name]
            error = self._errors.get(name, "")
        checked_at = datetime.now(timezone.utc).isoformat()
        if state not in {EngineState.RUNNING, EngineState.DEGRADED}:
            return {
                "manifest": engine.manifest.to_dict(),
                "state": state.value,
                "checked_at": checked_at,
                "message": error,
                "details": {},
            }
        try:
            live = engine.health()
            message = live.message or error
            details = self._safe_health(live)["details"]
            with self._lock:
                # Do not let a late health result overwrite a concurrent stop.
                current = self._states[name]
                if current in {EngineState.RUNNING, EngineState.DEGRADED}:
                    # Health polling is observational. It may downgrade a running
                    # engine, but must not erase a lifecycle failure. Recovery is
                    # an explicit start(), not an incidental health response.
                    if live.state == EngineState.DEGRADED:
                        self._states[name] = EngineState.DEGRADED
                        self._errors[name] = message[:500] or "Engine health is degraded."
                    elif live.state == EngineState.RUNNING and current == EngineState.RUNNING:
                        self._states[name] = EngineState.RUNNING
                    elif live.state not in {EngineState.RUNNING, EngineState.DEGRADED}:
                        self._states[name] = EngineState.DEGRADED
                        self._errors[name] = message[:500] or f"Unexpected health state: {live.state.value}"
                    state = self._states[name]
                else:
                    state = current
            return {
                "manifest": engine.manifest.to_dict(),
                "state": state.value,
                "checked_at": checked_at,
                "message": message[:500],
                "details": details,
            }
        except Exception as exc:
            message = f"Health check failed: {self._safe_error(exc)}"
            with self._lock:
                if self._states[name] in {EngineState.RUNNING, EngineState.DEGRADED}:
                    self._states[name] = EngineState.DEGRADED
                    self._errors[name] = message
                state = self._states[name]
            return {
                "manifest": engine.manifest.to_dict(),
                "state": state.value,
                "checked_at": checked_at,
                "message": message,
                "details": {},
            }

    def snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            names = list(self._engines)
        return [self.health(name) for name in names]

    def get_engine(self, name: str) -> Engine:
        """Return a registered engine adapter for trusted Core gateways.

        Callers must still enforce SecurityManager authorization and the
        engine's declared capability manifest before invoking worker methods.
        """
        with self._lock:
            return self._require(name)

    def _require(self, name: str) -> Engine:
        try:
            return self._engines[name]
        except KeyError as exc:
            raise KeyError(f"Unknown engine: {name}") from exc

    @staticmethod
    def _safe_error(exc: BaseException) -> str:
        return f"{type(exc).__name__}: {exc}"[:500]

    @staticmethod
    def _safe_health(health: EngineHealth) -> dict[str, Any]:
        details: dict[str, Any] = {}
        for key, value in list(health.details.items())[:20]:
            key = str(key)[:80]
            if isinstance(value, (str, int, float, bool)) or value is None:
                details[key] = value[:500] if isinstance(value, str) else value
            else:
                details[key] = str(value)[:200]
        return {
            "state": health.state.value,
            "checked_at": health.checked_at[:64],
            "message": health.message[:500],
            "details": details,
        }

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
