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
