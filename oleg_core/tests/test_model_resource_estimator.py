import pytest

from oleg_core.hardware_monitor import HardwareSnapshot, MemoryReading
from oleg_core.model_lifecycle import ModelLifecycleManager
from oleg_core.model_resource_estimator import ModelResourceEstimator
from oleg_core.model_runtime import RunningModel
from oleg_core.resource_manager import ResourceBudget, ResourceManager, ResourceRequest


def test_estimator_uses_measured_footprint_with_configurable_headroom(tmp_path):
    path = tmp_path / "calibration.json"
    estimator = ModelResourceEstimator(overhead_ratio=1.1, calibration_path=path)
    estimator.observe_running_models(
        [RunningModel("model-a", size_bytes=1024 * 1024**2, size_vram_bytes=512 * 1024**2)]
    )

    estimate = estimator.estimate_load("model-a", ResourceRequest(100, 100, 2))

    assert estimate == ResourceRequest(564, 564, 2)
    assert path.exists()

    restored = ModelResourceEstimator(overhead_ratio=1.1, calibration_path=path)
    assert restored.estimate_load("model-a", ResourceRequest(100, 100, 2)) == estimate
    assert restored.get_observation("model-a").samples == 1


def test_estimator_keeps_conservative_high_water_mark_and_fallback_floor():
    estimator = ModelResourceEstimator(overhead_ratio=1.0)
    estimator.observe_running_models([RunningModel("model-a", 1000, 400)])
    estimator.observe_running_models([RunningModel("model-a", 800, 300)])

    estimate = estimator.estimate_load("model-a", ResourceRequest(1, 1, 3))

    assert estimate == ResourceRequest(1, 1, 3)
    observation = estimator.get_observation("model-a")
    assert observation.ram_bytes == 600
    assert observation.vram_bytes == 400
    assert observation.samples == 2


def test_estimator_rejects_invalid_overhead_ratio():
    with pytest.raises(ValueError, match="overhead_ratio"):
        ModelResourceEstimator(overhead_ratio=0.9)


class _Provider:
    def __init__(self):
        self.models = [RunningModel("idle-model", size_bytes=100, size_vram_bytes=50)]
        self.unloaded = []
        self.freed_ram = 0
        self.freed_vram = 0

    async def list_running_models(self):
        return tuple(self.models)

    async def unload_model(self, name):
        self.unloaded.append(name)
        self.models = [model for model in self.models if model.name != name]
        self.freed_ram += 1_000
        self.freed_vram += 1_000
        return {"done": True}


class _Monitor:
    def __init__(self, ram_free, vram_free):
        self.ram_free = ram_free
        self.vram_free = vram_free
        self.resource_manager = ResourceManager(ResourceBudget(ram_free, vram_free, 4))
        self.provider = None

    async def refresh(self):
        if self.provider is not None:
            self.ram_free += self.provider.freed_ram
            self.vram_free += self.provider.freed_vram
            self.provider.freed_ram = 0
            self.provider.freed_vram = 0
        await self.resource_manager.update_budget(
            ResourceBudget(self.ram_free, self.vram_free, 4)
        )
        return HardwareSnapshot(
            MemoryReading(16_000, self.ram_free),
            MemoryReading(6_000, self.vram_free),
            12,
            10,
        )


@pytest.mark.asyncio
async def test_lifecycle_uses_calibrated_load_estimate_to_decide_eviction():
    provider = _Provider()
    monitor = _Monitor(600, 600)
    monitor.provider = provider
    estimator = ModelResourceEstimator(overhead_ratio=1.0)
    estimator.observe_running_models(
        [RunningModel("target-model", size_bytes=2_000 * 1024**2, size_vram_bytes=1_000 * 1024**2)]
    )
    manager = ModelLifecycleManager(provider, monitor, estimator)

    result = await manager.prepare_for(
        "target-model",
        ResourceRequest(100, 100),
        ResourceRequest(50, 50),
        active_models=frozenset(),
    )

    assert result.enough_resources is True
    assert result.unloaded_models == ("idle-model",)
    assert provider.unloaded == ["idle-model"]

@pytest.mark.asyncio
async def test_router_calibrates_first_load_after_generation():
    from oleg_core.model_runtime import (
        ChatMessage,
        GenerationRequest,
        ModelProfile,
        ModelRouter,
        OllamaProvider,
    )

    ps_calls = 0

    async def transport(url, payload, timeout):
        return {"message": {"content": "ok"}}

    async def get_transport(url, timeout):
        if url.endswith("/api/tags"):
            return {"models": [{"name": "target-model"}]}
        assert url.endswith("/api/ps")
        nonlocal ps_calls
        ps_calls += 1
        if ps_calls == 1:
            return {"models": []}
        return {
            "models": [
                {
                    "name": "target-model",
                    "size": 2_000 * 1024**2,
                    "size_vram": 1_000 * 1024**2,
                }
            ]
        }

    provider = OllamaProvider(transport=transport, get_transport=get_transport)
    monitor = _Monitor(5_000, 5_000)
    estimator = ModelResourceEstimator(overhead_ratio=1.0)
    lifecycle = ModelLifecycleManager(provider, monitor, estimator)
    resources = ResourceRequest(1, 1)
    profile = ModelProfile(
        "target", "target-model", frozenset({"chat"}),
        resources=resources, inference_resources=resources,
    )
    router = ModelRouter(
        provider, (profile,), monitor.resource_manager, lifecycle
    )

    result = await router.generate(
        GenerationRequest("chat", (ChatMessage("user", "hello"),))
    )

    assert result.text == "ok"
    assert ps_calls == 2
    assert estimator.get_observation("target-model").ram_bytes == 1_000 * 1024**2
    assert estimator.get_observation("target-model").vram_bytes == 1_000 * 1024**2