import pytest

from oleg_core.hardware_monitor import HardwareSnapshot, MemoryReading
from oleg_core.model_lifecycle import ModelLifecycleManager
from oleg_core.model_runtime import RunningModel
from oleg_core.resource_manager import ResourceBudget, ResourceManager, ResourceRequest


class FakeProvider:
    def __init__(self, models, release_by_model=None):
        self.models = list(models)
        self.release_by_model = release_by_model or {}
        self.unloaded = []
        self.freed_ram = 0
        self.freed_vram = 0

    async def list_running_models(self):
        return tuple(self.models)

    async def unload_model(self, model):
        self.unloaded.append(model)
        self.models = [item for item in self.models if item.name != model]
        freed = self.release_by_model.get(model, (0, 0))
        self.freed_ram += freed[0]
        self.freed_vram += freed[1]
        return {"done": True, "done_reason": "unload"}


class FakeMonitor:
    def __init__(self, provider, ram_free, vram_free):
        self.provider = provider
        self.ram_free = ram_free
        self.vram_free = vram_free
        self.resource_manager = ResourceManager(ResourceBudget(ram_free, vram_free, cpu_slots=4))

    async def refresh(self):
        self.ram_free += self.provider.freed_ram
        self.vram_free += self.provider.freed_vram
        self.provider.freed_ram = 0
        self.provider.freed_vram = 0
        await self.resource_manager.update_budget(
            ResourceBudget(self.ram_free, self.vram_free, cpu_slots=4)
        )
        return HardwareSnapshot(
            MemoryReading(16_000, self.ram_free),
            MemoryReading(6_000, self.vram_free),
            cpu_count=12,
            cpu_usage_percent=10,
        )


@pytest.mark.asyncio
async def test_manager_evicts_idle_models_by_expiry_until_request_fits():
    old = RunningModel("idle-old", expires_at="2026-12-26T12:00:00Z")
    new = RunningModel("idle-new", expires_at="2026-12-26T13:00:00Z")
    active = RunningModel("busy-model", expires_at="2026-12-26T11:00:00Z")
    provider = FakeProvider(
        [new, active, old],
        release_by_model={
            "idle-old": (100, 100),
            "idle-new": (100, 100),
        },
    )
    monitor = FakeMonitor(provider, ram_free=200, vram_free=100)
    manager = ModelLifecycleManager(provider, monitor)

    result = await manager.prepare_for(
        "target-model",
        ResourceRequest(ram_mb=350, vram_mb=250),
        ResourceRequest(ram_mb=100, vram_mb=50),
        active_models=frozenset({"busy-model"}),
    )

    assert result.model_was_loaded is False
    assert result.enough_resources is True
    assert result.unloaded_models == ("idle-old", "idle-new")
    assert provider.unloaded == ["idle-old", "idle-new"]
    assert "busy-model" in {item.name for item in provider.models}


@pytest.mark.asyncio
async def test_loaded_target_uses_incremental_inference_budget_without_eviction():
    target = RunningModel("target-model", expires_at="2026-12-26T12:00:00Z")
    idle = RunningModel("idle-model", expires_at="2026-12-26T13:00:00Z")
    provider = FakeProvider([target, idle])
    monitor = FakeMonitor(provider, ram_free=200, vram_free=100)
    manager = ModelLifecycleManager(provider, monitor)

    result = await manager.prepare_for(
        "target-model",
        ResourceRequest(ram_mb=900, vram_mb=700),
        ResourceRequest(ram_mb=100, vram_mb=50),
        active_models=frozenset(),
    )

    assert result.model_was_loaded is True
    assert result.enough_resources is True
    assert result.unloaded_models == ()
    assert provider.unloaded == []


@pytest.mark.asyncio
async def test_manager_never_evicts_active_or_requested_model():
    target = RunningModel("target-model")
    active = RunningModel("active-model")
    provider = FakeProvider([target, active])
    monitor = FakeMonitor(provider, ram_free=10, vram_free=10)
    manager = ModelLifecycleManager(provider, monitor)

    result = await manager.prepare_for(
        "target-model",
        ResourceRequest(ram_mb=500, vram_mb=400),
        ResourceRequest(ram_mb=300, vram_mb=200),
        active_models=frozenset({"active-model"}),
    )

    assert result.model_was_loaded is True
    assert result.enough_resources is False
    assert result.unloaded_models == ()
    assert provider.unloaded == []


@pytest.mark.asyncio
async def test_router_uses_incremental_reservation_for_loaded_model_and_tracks_activity():
    from types import SimpleNamespace

    from oleg_core.model_runtime import (
        ChatMessage,
        GenerationRequest,
        ModelProfile,
        ModelRouter,
        OllamaProvider,
    )

    observed_active = []
    router = None

    async def get_transport(url, timeout):
        assert url.endswith("/api/tags")
        return {"models": [{"name": "target-model"}]}

    async def transport(url, payload, timeout):
        observed_active.append(router.active_models)
        return {"message": {"content": "ready"}}

    class AlreadyLoadedLifecycle:
        async def prepare_for(self, model, load_resources, inference_resources, active_models):
            assert model == "target-model"
            assert active_models == frozenset({"target-model"})
            return SimpleNamespace(model_was_loaded=True, enough_resources=True)

    manager = ResourceManager(ResourceBudget(150, 100, cpu_slots=1))
    profile = ModelProfile(
        "target",
        "target-model",
        frozenset({"chat"}),
        resources=ResourceRequest(ram_mb=900, vram_mb=700),
        inference_resources=ResourceRequest(ram_mb=100, vram_mb=50),
    )
    router = ModelRouter(
        OllamaProvider(transport=transport, get_transport=get_transport),
        (profile,),
        resource_manager=manager,
        lifecycle_manager=AlreadyLoadedLifecycle(),
    )

    result = await router.generate(GenerationRequest("chat", (ChatMessage("user", "hello"),)))

    assert result.text == "ready"
    assert observed_active == [frozenset({"target-model"})]
    assert router.active_models == frozenset()
    assert manager.snapshot() == {"ram_mb": 150, "vram_mb": 100, "cpu_slots": 1}


@pytest.mark.asyncio
async def test_lifecycle_protects_models_active_in_shared_registry():
    from oleg_core.model_activity import ModelActivityRegistry

    provider = FakeProvider(
        [RunningModel("target-model"), RunningModel("busy-in-other-router")]
    )
    provider.activity_registry = ModelActivityRegistry()
    monitor = FakeMonitor(provider, ram_free=10, vram_free=10)
    manager = ModelLifecycleManager(provider, monitor)

    async with provider.activity_registry.track("busy-in-other-router"):
        result = await manager.prepare_for(
            "target-model",
            ResourceRequest(ram_mb=500, vram_mb=400),
            ResourceRequest(ram_mb=300, vram_mb=200),
            active_models=frozenset(),
        )

    assert result.enough_resources is False
    assert provider.unloaded == []
    assert {item.name for item in provider.models} == {
        "target-model",
        "busy-in-other-router",
    }

@pytest.mark.asyncio
async def test_manager_recovers_from_unload_error_and_tries_next_candidate():
    class FlakyProvider(FakeProvider):
        async def unload_model(self, model):
            if model == "idle-old":
                self.unloaded.append(model)
                raise TimeoutError("simulated unload timeout")
            return await super().unload_model(model)

    old = RunningModel("idle-old", expires_at="2026-12-26T11:00:00Z")
    new = RunningModel("idle-new", expires_at="2026-12-26T12:00:00Z")
    provider = FlakyProvider(
        [new, old],
        release_by_model={"idle-new": (200, 200)},
    )
    monitor = FakeMonitor(provider, ram_free=200, vram_free=100)
    manager = ModelLifecycleManager(provider, monitor)

    result = await manager.prepare_for(
        "target-model",
        ResourceRequest(ram_mb=350, vram_mb=250),
        ResourceRequest(ram_mb=100, vram_mb=50),
        active_models=frozenset(),
    )

    assert result.enough_resources is True
    assert result.unloaded_models == ("idle-new",)
    assert len(result.unload_errors) == 1
    assert "idle-old" in result.unload_errors[0]
    assert {item.name for item in provider.models} == {"idle-old"}


@pytest.mark.asyncio
async def test_manager_does_not_trust_unload_ack_without_state_change():
    class NoOpUnloadProvider(FakeProvider):
        async def unload_model(self, model):
            self.unloaded.append(model)
            return {"done": True}

    provider = NoOpUnloadProvider([RunningModel("still-loaded")])
    monitor = FakeMonitor(provider, ram_free=10, vram_free=10)
    manager = ModelLifecycleManager(provider, monitor)

    result = await manager.prepare_for(
        "target-model",
        ResourceRequest(ram_mb=500, vram_mb=400),
        ResourceRequest(ram_mb=300, vram_mb=200),
        active_models=frozenset(),
    )

    assert result.enough_resources is False
    assert result.unloaded_models == ()
    assert "still-loaded" in result.unload_errors[0]
    assert {item.name for item in provider.models} == {"still-loaded"}


@pytest.mark.asyncio
async def test_manager_wraps_initial_telemetry_failure_as_lifecycle_error():
    from oleg_core.model_lifecycle import ModelLifecycleError

    class BrokenMonitor:
        def __init__(self):
            self.resource_manager = ResourceManager(
                ResourceBudget(ram_mb=1000, vram_mb=1000, cpu_slots=2)
            )

        async def refresh(self):
            raise OSError("telemetry device unavailable")

    provider = FakeProvider([])
    manager = ModelLifecycleManager(provider, BrokenMonitor())

    with pytest.raises(ModelLifecycleError, match="inspect running model state"):
        await manager.prepare_for(
            "target-model",
            ResourceRequest(ram_mb=100, vram_mb=100),
            ResourceRequest(ram_mb=50, vram_mb=50),
            active_models=frozenset(),
        )