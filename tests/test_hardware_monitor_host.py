import asyncio

from app.core.hardware_monitor_host import HardwareMonitorHost


class FakeService:
    def __init__(self):
        self.started = False
        self.stopped = False

    async def run_once(self):
        return None

    async def start(self):
        self.started = True

    async def stop(self):
        self.stopped = True


def test_hardware_monitor_host_starts_and_stops_service_on_owned_loop():
    service = FakeService()
    host = HardwareMonitorHost(service)
    host.start()
    assert host.running
    assert service.started
    assert host.stop(timeout=2)
    assert service.stopped
    assert not host.running


def test_hardware_monitor_host_start_is_idempotent():
    service = FakeService()
    host = HardwareMonitorHost(service)
    host.start()
    thread = host._thread
    host.start()
    assert host._thread is thread
    assert host.stop(timeout=2)


def test_hardware_monitor_host_stop_before_start_is_safe():
    host = HardwareMonitorHost(FakeService())
    assert host.stop(timeout=0.1)


def test_stop_during_initial_sample_prevents_orphaned_monitor_thread():
    import threading

    class BlockingService(FakeService):
        def __init__(self):
            super().__init__()
            self.entered = threading.Event()
            self.release = threading.Event()

        async def run_once(self):
            self.entered.set()
            await asyncio.to_thread(self.release.wait, 2)

    service = BlockingService()
    host = HardwareMonitorHost(service, startup_timeout=2)
    errors = []

    def start_host():
        try:
            host.start()
        except RuntimeError as exc:
            errors.append(str(exc))

    starter = threading.Thread(target=start_host)
    starter.start()
    assert service.entered.wait(1)
    assert host.stop(timeout=0.05) is False
    service.release.set()
    starter.join(timeout=2)
    assert not starter.is_alive()
    assert errors
    assert host.stop(timeout=2) is True
    assert service.stopped
    assert not host.running
