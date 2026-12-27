from datetime import datetime, timezone
from threading import Event

import pytest

from app.core.engine_contracts import EngineHealth, EngineManifest, EngineState
from app.core.engine_manager import EngineManager
from app.core.event_bus import EventBus


class FakeEngine:
    def __init__(
        self, name="fake", *, fail_start=False, fail_stop=False,
        stop_blocked=False, health_state=EngineState.RUNNING,
    ):
        self.manifest = EngineManifest(name=name, version="0.1.0", capabilities=("demo",))
        self.fail_start = fail_start
        self.fail_stop = fail_stop
        self.stop_blocked = stop_blocked
        self.health_state = health_state
        self.started = False
        self.stopped = False
        self.stop_entered = Event()
        self.release_stop = Event()

    def start(self):
        if self.fail_start:
            raise RuntimeError("boot failed")
        self.started = True
        self.stopped = False

    def stop(self):
        self.stop_entered.set()
        if self.stop_blocked:
            assert self.release_stop.wait(3)
        if self.fail_stop:
            raise RuntimeError("shutdown failed")
        self.stopped = True

    def health(self):
        state = self.health_state
        if self.stopped:
            state = EngineState.STOPPED
        return EngineHealth(
            state=state,
            checked_at=datetime.now(timezone.utc).isoformat(),
        )


def test_engine_manager_register_start_health_stop():
    manager = EngineManager()
    engine = FakeEngine()
    manager.register(engine)
    assert manager.start("fake") is True
    assert manager.health("fake")["state"] == "running"
    assert manager.stop("fake") is True
    assert manager.health("fake")["state"] == "stopped"


def test_engine_manager_rejects_duplicate_and_unknown():
    manager = EngineManager()
    manager.register(FakeEngine())
    with pytest.raises(ValueError):
        manager.register(FakeEngine())
    with pytest.raises(KeyError):
        manager.start("missing")


def test_engine_failure_is_contained_and_reported():
    bus = EventBus()
    events = []
    bus.subscribe("*", events.append)
    manager = EngineManager(bus)
    manager.register(FakeEngine("broken", fail_start=True))
    manager.register(FakeEngine("healthy"))
    result = manager.start_all()
    assert result == {"broken": False, "healthy": True}
    assert manager.health("broken")["state"] == "degraded"
    assert any(event.event_type == "engine.failed" for event in events)


def test_engine_contract_defaults_to_manifest_api_1_1():
    assert EngineManifest(name="current", version="1.0.0").api_version == "1.1"


def test_engine_contract_rejects_unsupported_api():
    with pytest.raises(ValueError, match="Unsupported engine API"):
        EngineManifest(name="bad", version="1", api_version="99")


def test_engine_manager_stop_all_is_reverse_registration_order():
    manager = EngineManager()
    first, second = FakeEngine("first"), FakeEngine("second")
    manager.register(first)
    manager.register(second)
    manager.start_all()
    assert manager.stop_all() == {"second": True, "first": True}


def test_start_is_idempotent_for_running_engine():
    manager = EngineManager()
    engine = FakeEngine()
    manager.register(engine)
    assert manager.start("fake") is True
    assert manager.start("fake") is True
    assert engine.started is True


def test_optional_engine_health_failure_is_degraded():
    manager = EngineManager()
    engine = FakeEngine("optional", health_state=EngineState.DEGRADED)
    manager.register(engine)
    assert manager.start("optional") is False
    assert manager.health("optional")["state"] == "degraded"


def test_stop_timeout_keeps_engine_stopping_until_worker_finishes():
    manager = EngineManager()
    engine = FakeEngine("slow", stop_blocked=True)
    manager.register(engine)
    assert manager.start("slow") is True
    assert manager.stop("slow", timeout=0.01) is False
    assert engine.stop_entered.is_set()
    assert manager.health("slow")["state"] == "stopping"
    engine.release_stop.set()
    assert manager.stop("slow", timeout=1.0) is True
    assert manager.health("slow")["state"] == "stopped"


def test_stop_failure_does_not_claim_engine_stopped():
    manager = EngineManager()
    engine = FakeEngine("broken-stop", fail_stop=True)
    manager.register(engine)
    assert manager.start("broken-stop") is True
    assert manager.stop("broken-stop") is False
    assert manager.health("broken-stop")["state"] == "degraded"


def test_engine_stop_events_are_published_in_lifecycle_order():
    bus = EventBus()
    events = []
    bus.subscribe("*", events.append)
    manager = EngineManager(bus)
    manager.register(FakeEngine("ordered"))
    assert manager.start("ordered") is True
    assert manager.stop("ordered", timeout=1) is True

    lifecycle = [
        event.event_type for event in events
        if event.event_type in {"engine.starting", "engine.started", "engine.stopping", "engine.stopped"}
    ]
    assert lifecycle == [
        "engine.starting", "engine.started", "engine.stopping", "engine.stopped",
    ]


def test_start_async_returns_without_blocking_the_caller():
    entered = Event()
    release = Event()

    class SlowStartEngine(FakeEngine):
        def start(self):
            entered.set()
            assert release.wait(3)
            super().start()

    manager = EngineManager()
    manager.register(SlowStartEngine("slow-start"))
    worker = manager.start_async("slow-start")

    assert worker is not None
    assert entered.wait(1)
    assert manager.health("slow-start")["state"] == "starting"
    assert manager.stop("slow-start", timeout=0.01) is False
    release.set()
    worker.join(2)
    assert not worker.is_alive()
    assert manager.health("slow-start")["state"] == "running"
