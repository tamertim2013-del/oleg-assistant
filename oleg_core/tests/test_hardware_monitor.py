import pytest

from oleg_core.hardware_monitor import (
    HardwareMonitor,
    HardwareProbeError,
    MemoryReading,
    NvidiaSmiProbe,
)
from oleg_core.resource_manager import ResourceBudget, ResourceManager, ResourceRequest


class FakeProbe:
    def __init__(self, reading):
        self.reading = reading

    def read(self):
        return self.reading


def test_budget_uses_free_memory_and_keeps_safety_reserves():
    manager = ResourceManager(ResourceBudget(1000, 500, 1))
    monitor = HardwareMonitor(
        manager,
        memory_probe=FakeProbe(MemoryReading(16000, 7000)),
        gpu_probe=FakeProbe(MemoryReading(6000, 4000)),
        ram_reserve_mb=2048,
        vram_reserve_mb=512,
        cpu_reserve=2,
    )
    budget = monitor.budget_for(monitor.sample())
    assert budget.ram_mb == 4952
    assert budget.vram_mb == 3488
    assert budget.cpu_slots >= 1


@pytest.mark.asyncio
async def test_refresh_updates_manager_without_losing_active_lease():
    manager = ResourceManager(ResourceBudget(8000, 6000, 4))
    lease = await manager.acquire(ResourceRequest(ram_mb=3000, vram_mb=2000))
    monitor = HardwareMonitor(
        manager,
        memory_probe=FakeProbe(MemoryReading(16000, 4096)),
        gpu_probe=FakeProbe(MemoryReading(6000, 1024)),
        ram_reserve_mb=1024,
        vram_reserve_mb=256,
    )
    await monitor.refresh()
    assert manager.snapshot()["ram_mb"] == 72
    assert manager.snapshot()["vram_mb"] == -1232
    await lease.release()
    assert manager.snapshot()["ram_mb"] == 3072
    assert manager.snapshot()["vram_mb"] == 768


def test_nvidia_smi_parses_selected_gpu(monkeypatch):
    class Result:
        stdout = "6144, 4096\n8192, 7000\n"

    def run(*args, **kwargs):
        assert kwargs["shell"] is False
        return Result()

    monkeypatch.setattr("oleg_core.hardware_monitor.subprocess.run", run)
    assert NvidiaSmiProbe(gpu_index=1).read() == MemoryReading(8192, 7000)


def test_nvidia_smi_rejects_missing_gpu(monkeypatch):
    class Result:
        stdout = "6144, 4096\n"

    monkeypatch.setattr("oleg_core.hardware_monitor.subprocess.run", lambda *a, **k: Result())
    with pytest.raises(HardwareProbeError, match="not found"):
        NvidiaSmiProbe(gpu_index=2).read()


def test_memory_reading_validates_available_memory():
    with pytest.raises(ValueError):
        MemoryReading(total_mb=100, available_mb=101)


@pytest.mark.asyncio
async def test_budget_shrink_blocks_new_requests_until_old_lease_released():
    manager = ResourceManager(ResourceBudget(4096, 2048, 2))
    held = await manager.acquire(ResourceRequest(ram_mb=3000, vram_mb=1500))
    await manager.update_budget(ResourceBudget(1024, 512, 1))
    assert manager.snapshot() == {"ram_mb": -1976, "vram_mb": -988, "cpu_slots": 0}
    await held.release()
    assert manager.snapshot() == {"ram_mb": 1024, "vram_mb": 512, "cpu_slots": 1}
    next_lease = await manager.acquire(ResourceRequest(ram_mb=512, vram_mb=256))
    await next_lease.release()


def test_high_cpu_pressure_reduces_available_scheduler_slots(monkeypatch):
    monkeypatch.setattr("oleg_core.hardware_monitor.os.cpu_count", lambda: 12)
    monitor = HardwareMonitor(
        ResourceManager(ResourceBudget(1000, 500, 1)),
        memory_probe=FakeProbe(MemoryReading(16000, 12000)),
        gpu_probe=FakeProbe(MemoryReading(6000, 5000)),
        cpu_probe=type("Cpu", (), {"read": lambda self: 92.0})(),
        ram_reserve_mb=1024,
        vram_reserve_mb=512,
        cpu_reserve=1,
    )
    assert monitor.budget_for(monitor.sample()).cpu_slots == 5


def test_critical_cpu_pressure_keeps_only_one_scheduler_slot():
    monitor = HardwareMonitor(
        ResourceManager(ResourceBudget(1000, 500, 1)),
        memory_probe=FakeProbe(MemoryReading(16000, 12000)),
        gpu_probe=FakeProbe(MemoryReading(6000, 5000)),
        cpu_probe=type("Cpu", (), {"read": lambda self: 98.0})(),
        ram_reserve_mb=1024,
        vram_reserve_mb=512,
        cpu_reserve=1,
    )
    assert monitor.budget_for(monitor.sample()).cpu_slots == 1
