import asyncio
import time

import pytest

from oleg_core.model_activity import ModelActivityRegistry
from oleg_core.model_coordination import ModelCoordinationBusy, ModelCoordinationStore


@pytest.mark.asyncio
async def test_activity_is_shared_between_registry_instances(tmp_path):
    database = tmp_path / "shared-models.sqlite3"
    first_store = ModelCoordinationStore(database)
    second_store = ModelCoordinationStore(database)
    first = ModelActivityRegistry(
        coordination_store=first_store, lease_ttl_seconds=1
    )
    second = ModelActivityRegistry(
        coordination_store=second_store, lease_ttl_seconds=1
    )
    entered = asyncio.Event()
    release = asyncio.Event()

    async def run_first():
        async with first.schedule("qwen3.5:4b"):
            entered.set()
            await release.wait()

    task = asyncio.create_task(run_first())
    await entered.wait()

    assert second.active_models == frozenset({"qwen3.5:4b"})
    assert second.active_count("qwen3.5:4b") == 1

    release.set()
    await task
    assert second.active_models == frozenset()


@pytest.mark.asyncio
async def test_lease_heartbeat_prevents_expiry_during_long_request(tmp_path):
    database = tmp_path / "heartbeat.sqlite3"
    first = ModelActivityRegistry(
        coordination_store=ModelCoordinationStore(database),
        lease_ttl_seconds=0.3,
    )
    observer = ModelActivityRegistry(
        coordination_store=ModelCoordinationStore(database),
        lease_ttl_seconds=0.3,
    )
    assert first.lease_ttl_seconds == 1.0
    entered = asyncio.Event()
    release = asyncio.Event()

    async def hold_model():
        async with first.track("long-running-model"):
            entered.set()
            await release.wait()

    task = asyncio.create_task(hold_model())
    await entered.wait()
    await asyncio.sleep(0.75)

    assert observer.active_models == frozenset({"long-running-model"})
    release.set()
    await task
    assert observer.active_models == frozenset()


@pytest.mark.asyncio
async def test_cancelled_request_releases_cross_process_lease(tmp_path):
    database = tmp_path / "cancel.sqlite3"
    first = ModelActivityRegistry(coordination_store=ModelCoordinationStore(database))
    observer = ModelActivityRegistry(coordination_store=ModelCoordinationStore(database))
    entered = asyncio.Event()

    async def hold_model():
        async with first.schedule("cancel-me"):
            entered.set()
            await asyncio.Event().wait()

    task = asyncio.create_task(hold_model())
    await entered.wait()
    assert observer.active_models == frozenset({"cancel-me"})

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert observer.active_models == frozenset()


def test_expired_lease_is_pruned_and_cannot_be_renewed(tmp_path):
    store = ModelCoordinationStore(tmp_path / "expiry.sqlite3")
    store.acquire("stale-model", "lease-1", "owner-1", 0.01)
    time.sleep(0.03)

    assert store.active_models() == frozenset()
    assert store.renew("lease-1", "owner-1", 1) is False


def test_release_requires_matching_owner(tmp_path):
    store = ModelCoordinationStore(tmp_path / "owner.sqlite3")
    store.acquire("protected-model", "lease-1", "owner-1", 30)

    assert store.release("lease-1", "owner-2") is False
    assert store.active_models() == frozenset({"protected-model"})
    assert store.release("lease-1", "owner-1") is True
    assert store.active_models() == frozenset()


@pytest.mark.asyncio
async def test_active_lease_prevents_eviction_guard(tmp_path):
    database = tmp_path / "active-lease.sqlite3"
    active = ModelActivityRegistry(coordination_store=ModelCoordinationStore(database))
    evictor = ModelActivityRegistry(coordination_store=ModelCoordinationStore(database))

    async with active.track("busy-model"):
        async with evictor.eviction_guard("busy-model") as acquired:
            assert acquired is False


@pytest.mark.asyncio
async def test_eviction_guard_blocks_new_shared_leases_until_release(tmp_path):
    database = tmp_path / "eviction-fence.sqlite3"
    evictor = ModelActivityRegistry(
        coordination_store=ModelCoordinationStore(database),
        lease_ttl_seconds=1,
    )
    requester = ModelActivityRegistry(
        coordination_store=ModelCoordinationStore(database),
        lease_ttl_seconds=1,
    )
    started = asyncio.Event()
    release_request = asyncio.Event()

    async def request_model():
        async with requester.track("model-under-eviction"):
            started.set()
            await release_request.wait()

    async with evictor.eviction_guard("model-under-eviction") as acquired:
        assert acquired is True
        task = asyncio.create_task(request_model())
        await asyncio.sleep(0.08)
        assert not started.is_set()

    await asyncio.wait_for(started.wait(), timeout=1)
    release_request.set()
    await task
    assert requester.active_models == frozenset()


def test_eviction_fence_rejects_new_lease_until_released(tmp_path):
    store = ModelCoordinationStore(tmp_path / "fence.sqlite3")
    assert store.acquire_eviction("model-a", "eviction-1", "owner-a", 30) is True

    with pytest.raises(ModelCoordinationBusy):
        store.acquire("model-a", "request-1", "owner-b", 30, wait_timeout_seconds=0)

    assert store.release_eviction("eviction-1", "owner-a") is True
    store.acquire("model-a", "request-1", "owner-b", 30, wait_timeout_seconds=0)
    assert store.active_models() == frozenset({"model-a"})


@pytest.mark.asyncio
async def test_schedule_timeout_applies_while_waiting_for_eviction_fence(tmp_path):
    database = tmp_path / "schedule-timeout.sqlite3"
    evictor = ModelActivityRegistry(coordination_store=ModelCoordinationStore(database))
    requester = ModelActivityRegistry(coordination_store=ModelCoordinationStore(database))

    async with evictor.eviction_guard("locked-model") as acquired:
        assert acquired is True
        with pytest.raises(ModelCoordinationBusy):
            async with requester.schedule("locked-model", timeout_seconds=0.01):
                pytest.fail("request must wait for the eviction fence")
