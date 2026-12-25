from app.core.event_bus import AppEvent, EventBus


def test_event_bus_delivers_once():
    bus = EventBus()
    received = []
    bus.subscribe("demo", received.append)
    event = AppEvent("demo", "test")
    assert bus.publish(event) is True
    assert bus.publish(event) is False
    assert received == [event]
