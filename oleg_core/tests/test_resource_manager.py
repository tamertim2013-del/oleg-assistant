import asyncio

import pytest

from oleg_core.resource_manager import (
    ResourceBudget, ResourceManager, ResourceRequest,
    ResourceRequestTooLarge, ResourceWaitTimeout,
)


@pytest.mark.asyncio
async def test_acquire_and_release_restores_full_budget():
    manager = ResourceManager(ResourceBudget(ram_mb=8000, vram_mb=6000, cpu_slots=2))
    lease = await manager.acquire(ResourceRequest(ram_mb=3000, vram_mb=2000))
    assert manager.snapshot() == {"ram_mb": 5000, "vram_mb": 4000, "cpu_slots": 1}
    await lease.release()
    await lease.release()
    assert manager.snapshot() == {"ram_mb": 8000, "vram_mb": 6000, "cpu_slots": 2}


@pytest.mark.asyncio
async def test_context_manager_releases_on_exception():
    manager = ResourceManager(ResourceBudget(ram_mb=1024, vram_mb=512))
    with pytest.raises(RuntimeError):
        async with await manager.acquire(ResourceRequest(ram_mb=512)):
            raise RuntimeError("simulated failure")
    assert manager.snapshot()["ram_mb"] == 1024


@pytest.mark.asyncio
async def test_fifo_waiter_gets_resources_before_later_waiter():
    manager = ResourceManager(ResourceBudget(ram_mb=100, vram_mb=0, cpu_slots=1))
    first = await manager.acquire(ResourceRequest(ram_mb=100))
    order = []

    async def waiter(label):
        async with await manager.acquire(ResourceRequest(ram_mb=100)):
            order.append(label)

    a = asyncio.create_task(waiter("A"))
    await asyncio.sleep(0)
    b = asyncio.create_task(waiter("B"))
    await asyncio.sleep(0)
    await first.release()
    await asyncio.gather(a, b)
    assert order == ["A", "B"]


@pytest.mark.asyncio
async def test_oversized_request_fails_without_waiting():
    manager = ResourceManager(ResourceBudget(ram_mb=1000, vram_mb=500))
    with pytest.raises(ResourceRequestTooLarge):
        await manager.acquire(ResourceRequest(ram_mb=1001))


@pytest.mark.asyncio
async def test_wait_timeout_does_not_leak_waiter_or_capacity():
    manager = ResourceManager(ResourceBudget(ram_mb=100, vram_mb=0))
    held = await manager.acquire(ResourceRequest(ram_mb=100))
    with pytest.raises(ResourceWaitTimeout):
        await manager.acquire(ResourceRequest(ram_mb=50), timeout_seconds=0.01)
    assert manager.snapshot()["ram_mb"] == 0
    await held.release()
    assert manager.snapshot()["ram_mb"] == 100


@pytest.mark.asyncio
async def test_cancelled_waiter_is_removed():
    manager = ResourceManager(ResourceBudget(ram_mb=100, vram_mb=0))
    held = await manager.acquire(ResourceRequest(ram_mb=100))
    task = asyncio.create_task(manager.acquire(ResourceRequest(ram_mb=50)))
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await held.release()
    lease = await manager.acquire(ResourceRequest(ram_mb=100), timeout_seconds=0.1)
    await lease.release()


def test_invalid_budgets_and_requests_are_rejected():
    with pytest.raises(ValueError):
        ResourceBudget(ram_mb=-1, vram_mb=0)
    with pytest.raises(ValueError):
        ResourceRequest(cpu_slots=0)


@pytest.mark.asyncio
async def test_budget_shrink_rejects_waiter_that_can_no_longer_fit():
    manager = ResourceManager(ResourceBudget(ram_mb=1024, vram_mb=0, cpu_slots=1))
    held = await manager.acquire(ResourceRequest(ram_mb=1024))
    waiting = asyncio.create_task(manager.acquire(ResourceRequest(ram_mb=512)))
    await asyncio.sleep(0)
    await manager.update_budget(ResourceBudget(ram_mb=256, vram_mb=0, cpu_slots=1))
    with pytest.raises(ResourceRequestTooLarge):
        await waiting
    await held.release()
    assert manager.snapshot()["ram_mb"] == 256
