from app.core.event_bus import AppEvent, EventBus


def test_event_bus_delivers_once():
    bus = EventBus()
    received = []
    bus.subscribe("demo", received.append)
    event = AppEvent("demo", "test")
    assert bus.publish(event) is True
    assert bus.publish(event) is False
    assert received == [event]


def test_event_bus_allows_retry_after_handler_failure():
    bus = EventBus()
    received = []
    attempts = {"count": 0}

    def flaky_handler(event):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise RuntimeError("temporary failure")
        received.append(event)

    bus.subscribe("demo", flaky_handler)
    event = AppEvent("demo", "test")

    import pytest
    with pytest.raises(RuntimeError, match="temporary failure"):
        bus.publish(event)

    assert bus.publish(event) is True
    assert received == [event]
