import asyncio

import pytest

from oleg_core.hardware_monitor import HardwareMonitor, MemoryReading
from oleg_core.hardware_monitor_service import HardwareMonitorService
from oleg_core.resource_manager import ResourceBudget, ResourceManager


class FakeProbe:
    def __init__(self, reading):
        self.reading = reading

    def read(self):
        return self.reading


class FakeCpuProbe:
    def __init__(self, value):
        self.value = value

    def read(self):
        return self.value


def make_monitor(ram_free=7000, vram_free=5000, cpu=20.0):
    manager = ResourceManager(ResourceBudget(8000, 6000, 4))
    monitor = HardwareMonitor(
        manager,
        memory_probe=FakeProbe(MemoryReading(16000, ram_free)),
        gpu_probe=FakeProbe(MemoryReading(6000, vram_free)),
        cpu_probe=FakeCpuProbe(cpu),
        ram_reserve_mb=0,
        vram_reserve_mb=0,
    )
    return manager, monitor


@pytest.mark.asyncio
async def test_run_once_reports_critical_memory_and_notifies_transition():
    _, monitor = make_monitor(ram_free=500, vram_free=300, cpu=97)
    alerts = []
    service = HardwareMonitorService(monitor, on_health_change=alerts.append)
    health = await service.run_once()
    assert health.status == "critical"
    assert "RAM" in health.message
    assert "VRAM" in health.message
    assert "CPU" in health.message
    assert alerts == [health]


@pytest.mark.asyncio
async def test_healthy_state_is_reported_and_duplicate_state_is_not_repeated():
    _, monitor = make_monitor()
    alerts = []
    service = HardwareMonitorService(monitor, on_health_change=alerts.append)
    first = await service.run_once()
    second = await service.run_once()
    assert first.status == second.status == "healthy"
    assert len(alerts) == 1


@pytest.mark.asyncio
async def test_probe_failure_preserves_last_known_budget_and_reports_degraded():
    manager, monitor = make_monitor()
    service = HardwareMonitorService(monitor)
    await service.run_once()
    before = manager.snapshot()
    monitor.memory_probe.read = lambda: (_ for _ in ()).throw(RuntimeError("probe offline"))
    health = await service.run_once()
    assert health.status == "degraded"
    assert "probe offline" in health.telemetry_error
    assert manager.snapshot() == before


@pytest.mark.asyncio
async def test_service_start_stop_is_idempotent_and_cancellable():
    _, monitor = make_monitor()
    service = HardwareMonitorService(monitor, interval_seconds=0.02)
    await service.start()
    await service.start()
    assert service.running
    await asyncio.sleep(0.04)
    await service.stop()
    await service.stop()
    assert not service.running
    assert service.last_snapshot is not None


@pytest.mark.asyncio
async def test_async_health_callback_is_supported():
    _, monitor = make_monitor(ram_free=500)
    alerts = []

    async def callback(health):
        alerts.append(health.status)

    service = HardwareMonitorService(monitor, on_health_change=callback)
    await service.run_once()
    assert alerts == ["critical"]


@pytest.mark.asyncio
async def test_alert_callback_failure_does_not_break_monitoring():
    _, monitor = make_monitor(ram_free=500)

    def broken_callback(_health):
        raise RuntimeError("notification offline")

    service = HardwareMonitorService(monitor, on_health_change=broken_callback)
    health = await service.run_once()
    assert health.status == "critical"
    assert service.last_notification_error == "notification offline"
    assert (await service.run_once()).status == "critical"


@pytest.mark.asyncio
async def test_sample_callback_runs_for_every_sample_even_without_health_transition():
    _, monitor = make_monitor()
    samples = []
    service = HardwareMonitorService(monitor, on_sample=samples.append)

    first = await service.run_once()
    second = await service.run_once()

    assert first.status == second.status == "healthy"
    assert len(samples) == 2
    assert samples[0].snapshot == samples[1].snapshot
