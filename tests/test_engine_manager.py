from datetime import datetime, timezone

import pytest

from app.core.engine_contracts import EngineHealth, EngineManifest, EngineState
from app.core.engine_manager import EngineManager
from app.core.event_bus import EventBus


class FakeEngine:
    def __init__(self, name="fake", *, fail_start=False, fail_stop=False):
        self.manifest = EngineManifest(name=name, version="0.1.0", capabilities=("demo",))
        self.fail_start = fail_start
        self.fail_stop = fail_stop
        self.started = False
        self.stopped = False

    def start(self):
        if self.fail_start:
            raise RuntimeError("boot failed")
        self.started = True

    def stop(self):
        if self.fail_stop:
            raise RuntimeError("shutdown failed")
        self.stopped = True

    def health(self):
        return EngineHealth(
            state=EngineState.RUNNING if self.started and not self.stopped else EngineState.STOPPED,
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
    assert manager.health("broken")["state"] == "failed"
    assert any(event.event_type == "engine.failed" for event in events)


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
