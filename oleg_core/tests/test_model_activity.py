import asyncio

import pytest

from oleg_core.model_activity import ModelActivityRegistry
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

    async def transport(url, payload, timeout):
        nonlocal entered
        if url.endswith("/api/tags"):
            return {"models": [{"name": "shared-model"}]}
        entered += 1
        if entered == 2:
            both_entered.set()
        await release.wait()
        return {"message": {"content": "ok"}}

    provider = OllamaProvider(transport=transport)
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