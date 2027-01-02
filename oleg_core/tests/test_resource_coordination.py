import asyncio
import sqlite3

import pytest

from oleg_core.resource_coordination import (
    CoordinatedResourceManager,
    SharedResourceStore,
)
from oleg_core.resource_manager import (
    ResourceBudget,
    ResourceManager,
    ResourceRequest,
    ResourceRequestTooLarge,
    ResourceWaitTimeout,
)


def make_manager(database, *, ttl=1.0):
    local = ResourceManager(ResourceBudget(ram_mb=100, vram_mb=80, cpu_slots=2))
    return CoordinatedResourceManager(
        local,
        SharedResourceStore(database),
        lease_ttl_seconds=ttl,
    )


@pytest.mark.asyncio
async def test_shared_budget_prevents_cross_process_overcommit(tmp_path):
    database = tmp_path / "shared-budget.sqlite3"
    first = make_manager(database)
    second = make_manager(database)

    held = await first.acquire(ResourceRequest(ram_mb=80, vram_mb=50, cpu_slots=1))
    assert second.snapshot() == {"ram_mb": 20, "vram_mb": 30, "cpu_slots": 1}

    with pytest.raises(ResourceWaitTimeout):
        await second.acquire(
            ResourceRequest(ram_mb=30, vram_mb=1), timeout_seconds=0.05
        )

    await held.release()
    assert second.snapshot() == {"ram_mb": 100, "vram_mb": 80, "cpu_slots": 2}
    next_lease = await second.acquire(ResourceRequest(ram_mb=30, vram_mb=20))
    assert second.snapshot() == {"ram_mb": 70, "vram_mb": 60, "cpu_slots": 1}
    await next_lease.release()


@pytest.mark.asyncio
async def test_shared_waiters_preserve_priority_and_fifo(tmp_path):
    database = tmp_path / "shared-priority.sqlite3"
    holder = make_manager(database)
    low = make_manager(database)
    high = make_manager(database)
    held = await holder.acquire(ResourceRequest(ram_mb=100, cpu_slots=1))
    order = []

    async def wait(manager, label, priority):
        async with await manager.acquire(
            ResourceRequest(ram_mb=100, cpu_slots=1),
            priority=priority,
            timeout_seconds=2,
        ):
            order.append(label)

    low_task = asyncio.create_task(wait(low, "low", 0))
    high_task = asyncio.create_task(wait(high, "high", 50))

    # Synchronize on durable waiter registration, not scheduler-dependent sleeps.
    # Otherwise a loaded CI runner may release the holder before the high-priority
    # waiter has committed its ticket, making the test nondeterministic.
    deadline = asyncio.get_running_loop().time() + 3.0
    while True:
        with sqlite3.connect(database, timeout=2) as connection:
            waiter_count = connection.execute(
                "SELECT COUNT(*) FROM shared_resource_waiters"
            ).fetchone()[0]
        if waiter_count == 2:
            break
        if asyncio.get_running_loop().time() >= deadline:
            pytest.fail("both priority waiters did not register before releasing the holder")
        await asyncio.sleep(0.01)

    await held.release()
    await asyncio.gather(low_task, high_task)
    assert order == ["high", "low"]


@pytest.mark.asyncio
async def test_shared_reservation_heartbeat_survives_long_operation(tmp_path):
    database = tmp_path / "shared-heartbeat.sqlite3"
    first = make_manager(database, ttl=1.0)
    observer = make_manager(database, ttl=1.0)
    held = await first.acquire(ResourceRequest(ram_mb=75))
    with sqlite3.connect(database) as connection:
        initial_expiry = connection.execute(
            "SELECT expires_at FROM shared_resource_reservations WHERE lease_id=?",
            (held._shared_lease_id,),
        ).fetchone()[0]

    # Exceed the five-second minimum TTL so this test proves renewal rather
    # than merely observing an unexpired initial reservation.
    await asyncio.sleep(6.5)

    with sqlite3.connect(database) as connection:
        renewed_expiry = connection.execute(
            "SELECT expires_at FROM shared_resource_reservations WHERE lease_id=?",
            (held._shared_lease_id,),
        ).fetchone()[0]

    assert renewed_expiry > initial_expiry + 1.0
    assert observer.snapshot()["ram_mb"] == 25
    await held.release()
    assert observer.snapshot()["ram_mb"] == 100


@pytest.mark.asyncio
async def test_cancelled_shared_waiter_does_not_block_following_requests(tmp_path):
    database = tmp_path / "shared-cancel.sqlite3"
    holder = make_manager(database)
    cancelled = make_manager(database)
    next_manager = make_manager(database)
    held = await holder.acquire(ResourceRequest(ram_mb=100))
    waiting = asyncio.create_task(
        cancelled.acquire(ResourceRequest(ram_mb=100), timeout_seconds=2)
    )
    await asyncio.sleep(0.08)
    waiting.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiting

    await held.release()
    next_lease = await next_manager.acquire(
        ResourceRequest(ram_mb=100), timeout_seconds=0.5
    )
    await next_lease.release()


@pytest.mark.asyncio
async def test_shared_budget_updates_are_visible_to_all_processes(tmp_path):
    database = tmp_path / "shared-update.sqlite3"
    first = make_manager(database)
    second = make_manager(database)

    await first.update_budget(ResourceBudget(ram_mb=60, vram_mb=40, cpu_slots=1))
    assert second.snapshot() == {"ram_mb": 60, "vram_mb": 40, "cpu_slots": 1}


@pytest.mark.asyncio
async def test_exception_releases_both_local_and_shared_reservations(tmp_path):
    database = tmp_path / "shared-exception.sqlite3"
    first = make_manager(database)
    observer = make_manager(database)

    with pytest.raises(RuntimeError):
        async with await first.acquire(ResourceRequest(ram_mb=40)):
            raise RuntimeError("simulated workload failure")

    assert observer.snapshot() == {"ram_mb": 100, "vram_mb": 80, "cpu_slots": 2}


@pytest.mark.asyncio
async def test_shared_request_larger_than_budget_fails_fast(tmp_path):
    manager = make_manager(tmp_path / "shared-large.sqlite3")
    with pytest.raises(ResourceRequestTooLarge):
        await manager.acquire(ResourceRequest(ram_mb=101), timeout_seconds=0.5)



@pytest.mark.asyncio
async def test_shared_lease_heartbeat_runs_while_local_capacity_is_pending(tmp_path):
    database = tmp_path / "shared-local-wait.sqlite3"
    local = ResourceManager(ResourceBudget(ram_mb=100, vram_mb=80, cpu_slots=2))
    manager = CoordinatedResourceManager(
        local,
        SharedResourceStore(database),
        lease_ttl_seconds=1.0,
    )
    observer = make_manager(database, ttl=1.0)
    local_hold = await local.acquire(ResourceRequest(ram_mb=100))
    waiting = asyncio.create_task(
        manager.acquire(ResourceRequest(ram_mb=50), timeout_seconds=4)
    )
    await asyncio.sleep(0.45)

    assert observer.snapshot()["ram_mb"] == 50
    await local_hold.release()
    acquired = await waiting
    await acquired.release()
    assert observer.snapshot()["ram_mb"] == 100
