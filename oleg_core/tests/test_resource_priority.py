import asyncio

import pytest

from oleg_core.resource_manager import ResourceBudget, ResourceManager, ResourceRequest


@pytest.mark.asyncio
async def test_higher_priority_waiter_precedes_older_background_waiter():
    manager = ResourceManager(ResourceBudget(ram_mb=100, vram_mb=0, cpu_slots=1))
    held = await manager.acquire(ResourceRequest(ram_mb=100))
    order = []

    async def waiter(label, priority):
        async with await manager.acquire(ResourceRequest(ram_mb=100), priority=priority):
            order.append(label)

    background = asyncio.create_task(waiter("background", 0))
    await asyncio.sleep(0)
    interactive = asyncio.create_task(waiter("interactive", 100))
    await asyncio.sleep(0)
    await held.release()
    await asyncio.gather(background, interactive)
    assert order == ["interactive", "background"]


@pytest.mark.asyncio
async def test_equal_priority_waiters_remain_fifo():
    manager = ResourceManager(ResourceBudget(ram_mb=100, vram_mb=0, cpu_slots=1))
    held = await manager.acquire(ResourceRequest(ram_mb=100))
    order = []

    async def waiter(label):
        async with await manager.acquire(ResourceRequest(ram_mb=100), priority=50):
            order.append(label)

    first = asyncio.create_task(waiter("first"))
    await asyncio.sleep(0)
    second = asyncio.create_task(waiter("second"))
    await asyncio.sleep(0)
    await held.release()
    await asyncio.gather(first, second)
    assert order == ["first", "second"]
