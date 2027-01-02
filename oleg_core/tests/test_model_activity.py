import asyncio

import pytest

from oleg_core.model_activity import ModelActivityRegistry, ModelQueueTimeout
from oleg_core.model_runtime import (
    ChatMessage,
    GenerationRequest,
    ModelProfile,
    ModelRouter,
    OllamaProvider,
)


@pytest.mark.asyncio
async def test_registry_reference_counts_concurrent_users():
    registry = ModelActivityRegistry()
    entered = asyncio.Event()
    release = asyncio.Event()

    async def use_model():
        async with registry.track("shared-model"):
            entered.set()
            await release.wait()

    first = asyncio.create_task(use_model())
    second = asyncio.create_task(use_model())
    await entered.wait()
    await asyncio.sleep(0)

    assert registry.active_models == frozenset({"shared-model"})
    assert registry.active_count("shared-model") == 2

    first.cancel()
    with pytest.raises(asyncio.CancelledError):
        await first
    assert registry.active_count("shared-model") == 1

    release.set()
    await second
    assert registry.active_models == frozenset()


@pytest.mark.asyncio
async def test_routers_sharing_provider_see_each_others_active_models():
    entered = 0
    both_entered = asyncio.Event()
    release = asyncio.Event()

    async def get_transport(url, timeout):
        assert url.endswith("/api/tags")
        return {"models": [{"name": "shared-model"}]}

    async def transport(url, payload, timeout):
        nonlocal entered
        entered += 1
        if entered == 2:
            both_entered.set()
        await release.wait()
        return {"message": {"content": "ok"}}

    provider = OllamaProvider(
        transport=transport,
        get_transport=get_transport,
        activity_registry=ModelActivityRegistry(max_parallel_per_model=2),
    )
    profile = ModelProfile("shared", "shared-model", frozenset({"chat"}))
    first = ModelRouter(provider, (profile,))
    second = ModelRouter(provider, (profile,))
    request = GenerationRequest("chat", (ChatMessage("user", "hello"),))

    tasks = [
        asyncio.create_task(first.generate(request)),
        asyncio.create_task(second.generate(request)),
    ]
    await asyncio.wait_for(both_entered.wait(), timeout=2)

    assert first.active_models == frozenset({"shared-model"})
    assert second.active_models == frozenset({"shared-model"})
    assert provider.activity_registry.active_count("shared-model") == 2

    release.set()
    results = await asyncio.gather(*tasks)
    assert [result.text for result in results] == ["ok", "ok"]
    assert provider.activity_registry.active_models == frozenset()

@pytest.mark.asyncio
async def test_model_queue_runs_high_priority_switch_before_lower_priority_waiters():
    registry = ModelActivityRegistry()
    first_entered = asyncio.Event()
    release_first = asyncio.Event()
    events = []

    async def hold_current_model():
        async with registry.schedule("current-model", priority=1):
            events.append("current-start")
            first_entered.set()
            await release_first.wait()
            events.append("current-end")

    async def run_model(model, priority):
        async with registry.schedule(model, priority=priority):
            events.append(model)

    first = asyncio.create_task(hold_current_model())
    await first_entered.wait()
    medium = asyncio.create_task(run_model("medium-model", 5))
    high = asyncio.create_task(run_model("high-model", 10))
    await asyncio.sleep(0)
    await asyncio.sleep(0)

    assert registry.queue_depth == 2
    release_first.set()
    await asyncio.gather(first, medium, high)

    assert events == [
        "current-start",
        "current-end",
        "high-model",
        "medium-model",
    ]
    assert registry.active_model is None
    assert registry.queue_depth == 0


@pytest.mark.asyncio
async def test_model_queue_timeout_removes_waiter_without_leaking_activity():
    registry = ModelActivityRegistry()
    entered = asyncio.Event()
    release = asyncio.Event()

    async def hold():
        async with registry.schedule("busy-model"):
            entered.set()
            await release.wait()

    first = asyncio.create_task(hold())
    await entered.wait()

    with pytest.raises(ModelQueueTimeout, match="other-model"):
        async with registry.schedule("other-model", timeout_seconds=0.01):
            pytest.fail("timed-out model request must not enter the queue")

    assert registry.queue_depth == 0
    assert registry.active_models == frozenset({"busy-model"})

    release.set()
    await first
    assert registry.active_models == frozenset()
    assert registry.active_model is None

@pytest.mark.asyncio
async def test_cancelled_model_queue_waiter_is_removed():
    registry = ModelActivityRegistry()
    entered = asyncio.Event()
    release = asyncio.Event()

    async def hold():
        async with registry.schedule("active-model"):
            entered.set()
            await release.wait()

    async def wait_for_other():
        async with registry.schedule("queued-model"):
            pytest.fail("cancelled waiter must never enter")

    active = asyncio.create_task(hold())
    await entered.wait()
    queued = asyncio.create_task(wait_for_other())
    await asyncio.sleep(0)
    assert registry.queue_depth == 1

    queued.cancel()
    with pytest.raises(asyncio.CancelledError):
        await queued

    assert registry.queue_depth == 0
    assert registry.active_models == frozenset({"active-model"})
    release.set()
    await active
    assert registry.active_models == frozenset()