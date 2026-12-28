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


def test_concurrent_duplicate_waits_and_retries_after_first_delivery_fails():
    from threading import Event, Thread

    bus = EventBus()
    event = AppEvent("demo", "test")
    first_handler_entered = Event()
    release_first_handler = Event()
    second_started = Event()
    second_finished = Event()
    attempts = {"count": 0}
    first_errors = []
    second_results = []

    def flaky_handler(received_event):
        attempts["count"] += 1
        if attempts["count"] == 1:
            first_handler_entered.set()
            assert release_first_handler.wait(timeout=2)
            raise RuntimeError("temporary subscriber failure")

    bus.subscribe("demo", flaky_handler)

    def first_publish():
        try:
            bus.publish(event)
        except Exception as exc:
            first_errors.append(exc)

    def second_publish():
        second_started.set()
        try:
            second_results.append(bus.publish(event))
        finally:
            second_finished.set()

    first = Thread(target=first_publish)
    first.start()
    assert first_handler_entered.wait(timeout=2)

    second = Thread(target=second_publish)
    second.start()
    assert second_started.wait(timeout=2)
    assert second_finished.wait(timeout=0.05) is False

    release_first_handler.set()
    first.join(timeout=2)
    second.join(timeout=2)

    assert not first.is_alive()
    assert not second.is_alive()
    assert len(first_errors) == 1
    assert isinstance(first_errors[0], RuntimeError)
    assert second_results == [True]
    assert attempts["count"] == 2
    assert bus.publish(event) is False


def test_event_bus_recursive_publish_of_same_event_does_not_deadlock():
    bus = EventBus()
    recursive_results = []
    event = AppEvent("demo", "test")

    def recursive_handler(received_event):
        recursive_results.append(bus.publish(received_event))

    bus.subscribe("demo", recursive_handler)
    assert bus.publish(event) is True
    assert recursive_results == [False]
