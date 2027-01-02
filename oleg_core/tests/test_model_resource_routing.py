import pytest

from oleg_core.model_runtime import (
    ChatMessage,
    GenerationRequest,
    ModelProfile,
    ModelRouter,
    OllamaProvider,
)
from oleg_core.resource_manager import ResourceBudget, ResourceManager, ResourceRequest


@pytest.mark.asyncio
async def test_model_router_reserves_and_releases_resources():
    manager = ResourceManager(ResourceBudget(ram_mb=4096, vram_mb=2048, cpu_slots=2))
    seen_during_call = []

    async def get_transport(url, timeout):
        assert url.endswith("/api/tags")
        return {"models": [{"name": "local-model"}]}

    async def transport(url, payload, timeout):
        seen_during_call.append(manager.snapshot())
        return {"message": {"content": "ok"}}

    profile = ModelProfile(
        "local",
        "local-model",
        frozenset({"chat"}),
        resources=ResourceRequest(ram_mb=2048, vram_mb=1024, cpu_slots=1),
    )
    router = ModelRouter(OllamaProvider(transport=transport, get_transport=get_transport), (profile,), manager)
    result = await router.generate(GenerationRequest("chat", (ChatMessage("user", "hi"),)))
    assert result.text == "ok"
    assert seen_during_call == [{"ram_mb": 2048, "vram_mb": 1024, "cpu_slots": 1}]
    assert manager.snapshot() == {"ram_mb": 4096, "vram_mb": 2048, "cpu_slots": 2}


@pytest.mark.asyncio
async def test_model_router_releases_resources_when_provider_fails():
    manager = ResourceManager(ResourceBudget(ram_mb=4096, vram_mb=2048, cpu_slots=2))

    async def get_transport(url, timeout):
        assert url.endswith("/api/tags")
        return {"models": [{"name": "local-model"}]}

    async def transport(url, payload, timeout):
        raise RuntimeError("simulated provider crash")

    profile = ModelProfile(
        "local",
        "local-model",
        frozenset({"chat"}),
        resources=ResourceRequest(ram_mb=1024, vram_mb=512),
    )
    router = ModelRouter(OllamaProvider(transport=transport, get_transport=get_transport), (profile,), manager)
    with pytest.raises(Exception, match="All candidate models failed"):
        await router.generate(GenerationRequest("chat", (ChatMessage("user", "hi"),)))
    assert manager.snapshot() == {"ram_mb": 4096, "vram_mb": 2048, "cpu_slots": 2}


@pytest.mark.asyncio
async def test_model_router_rejects_profile_that_exceeds_live_budget():
    manager = ResourceManager(ResourceBudget(ram_mb=512, vram_mb=256, cpu_slots=1))

    async def get_transport(url, timeout):
        assert url.endswith("/api/tags")
        return {"models": [{"name": "local-model"}]}

    async def transport(url, payload, timeout):
        pytest.fail("model call must not start without a reservation")

    profile = ModelProfile(
        "large",
        "local-model",
        frozenset({"chat"}),
        resources=ResourceRequest(ram_mb=1024, vram_mb=512),
    )
    router = ModelRouter(OllamaProvider(transport=transport, get_transport=get_transport), (profile,), manager)
    with pytest.raises(Exception, match="All candidate models failed"):
        await router.generate(GenerationRequest("chat", (ChatMessage("user", "hi"),)))
    assert manager.snapshot() == {"ram_mb": 512, "vram_mb": 256, "cpu_slots": 1}


@pytest.mark.asyncio
async def test_router_falls_back_to_model_that_fits_current_resource_budget():
    manager = ResourceManager(ResourceBudget(ram_mb=1024, vram_mb=512, cpu_slots=1))
    calls = []

    async def get_transport(url, timeout):
        assert url.endswith("/api/tags")
        return {"models": [{"name": "large-model"}, {"name": "small-model"}]}

    async def transport(url, payload, timeout):
        calls.append(payload["model"])
        return {"message": {"content": payload["model"]}}

    large = ModelProfile(
        "large",
        "large-model",
        frozenset({"chat"}),
        priority=1,
        resources=ResourceRequest(ram_mb=2048, vram_mb=1024),
    )
    small = ModelProfile(
        "small",
        "small-model",
        frozenset({"chat"}),
        priority=2,
        resources=ResourceRequest(ram_mb=512, vram_mb=256),
    )
    router = ModelRouter(OllamaProvider(transport=transport, get_transport=get_transport), (large, small), manager)
    result = await router.generate(GenerationRequest("chat", (ChatMessage("user", "hello"),)))
    assert result.model == "small-model"
    assert calls == ["small-model"]
    assert manager.snapshot() == {"ram_mb": 1024, "vram_mb": 512, "cpu_slots": 1}


@pytest.mark.asyncio
async def test_router_releases_queue_and_falls_back_after_generation_failure():
    calls = []

    async def get_transport(url, timeout):
        assert url.endswith("/api/tags")
        return {"models": [{"name": "primary-model"}, {"name": "fallback-model"}]}

    async def transport(url, payload, timeout):
        calls.append(payload["model"])
        if payload["model"] == "primary-model":
            raise TimeoutError("primary model timed out during load")
        return {"message": {"content": "fallback answer"}}

    profiles = (
        ModelProfile("primary", "primary-model", frozenset({"chat"}), priority=1),
        ModelProfile("fallback", "fallback-model", frozenset({"chat"}), priority=2),
    )
    router = ModelRouter(OllamaProvider(transport=transport, get_transport=get_transport), profiles)

    result = await router.generate(
        GenerationRequest("chat", (ChatMessage("user", "hello"),))
    )

    assert result.model == "fallback-model"
    assert result.text == "fallback answer"
    assert calls == ["primary-model", "fallback-model"]
    assert router.active_models == frozenset()
    assert router.activity_registry.active_model is None
    assert router.activity_registry.queue_depth == 0