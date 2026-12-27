from app.core.shutdown_coordinator import ShutdownCoordinator


class FakeDispatcher:
    def __init__(self, stopped=True):
        self.stopped = stopped
        self.calls = []

    def stop(self, timeout=2.0):
        self.calls.append(timeout)
        return self.stopped


class FakeEngineManager:
    def __init__(self, results=None):
        self.results = results or {}
        self.calls = []

    def stop_all(self, timeout=2.0):
        self.calls.append(timeout)
        return self.results


class FakeToolRegistry:
    def __init__(self):
        self.calls = 0

    def shutdown(self):
        self.calls += 1


def test_shutdown_does_not_close_dependencies_while_dispatcher_is_active():
    dispatcher = FakeDispatcher(stopped=False)
    engines = FakeEngineManager({"video": True})
    registry = FakeToolRegistry()

    result = ShutdownCoordinator(dispatcher, engines, registry).shutdown()

    assert result["ready"] is False
    assert result["stage"] == "dispatcher"
    assert engines.calls == []
    assert registry.calls == 0


def test_shutdown_does_not_close_tool_registry_while_engine_is_pending():
    dispatcher = FakeDispatcher(stopped=True)
    engines = FakeEngineManager({"desktop": False, "video": True})
    registry = FakeToolRegistry()

    result = ShutdownCoordinator(dispatcher, engines, registry).shutdown()

    assert result["ready"] is False
    assert result["stage"] == "engines"
    assert result["pending_engines"] == ["desktop"]
    assert registry.calls == 0


def test_shutdown_closes_tool_registry_only_after_all_workers_and_engines_stop():
    dispatcher = FakeDispatcher(stopped=True)
    engines = FakeEngineManager({"desktop": True, "video": True})
    registry = FakeToolRegistry()

    result = ShutdownCoordinator(dispatcher, engines, registry).shutdown(timeout=3)

    assert result["ready"] is True
    assert result["stage"] == "complete"
    assert registry.calls == 1
