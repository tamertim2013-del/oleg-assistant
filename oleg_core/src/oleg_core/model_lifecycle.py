from __future__ import annotations

from dataclasses import dataclass

from .hardware_monitor import HardwareMonitor, HardwareSnapshot
from .model_activity import ModelActivityRegistry
from .model_runtime import OllamaProvider
from .resource_manager import ResourceRequest


@dataclass(frozen=True, slots=True)
class ModelPreparation:
    model_was_loaded: bool
    enough_resources: bool
    unloaded_models: tuple[str, ...]
    snapshot: HardwareSnapshot


class ModelLifecycleManager:
    """Evicts idle Ollama models only when a requested model needs more headroom."""

    def __init__(self, provider: OllamaProvider, monitor: HardwareMonitor) -> None:
        self.provider = provider
        self.monitor = monitor
        registry = getattr(provider, "activity_registry", None)
        self.activity_registry = registry or ModelActivityRegistry()
        self._lock = self.activity_registry.lifecycle_lock

    @staticmethod
    def _fits(available: dict[str, int], request: ResourceRequest) -> bool:
        return (
            available["ram_mb"] >= request.ram_mb
            and available["vram_mb"] >= request.vram_mb
            and available["cpu_slots"] >= request.cpu_slots
        )

    async def prepare_for(
        self,
        model: str,
        load_resources: ResourceRequest,
        inference_resources: ResourceRequest,
        active_models: frozenset[str],
    ) -> ModelPreparation:
        async with self._lock:
            snapshot = await self.monitor.refresh()
            running = await self.provider.list_running_models()
            loaded_names = {item.name for item in running}
            model_was_loaded = model in loaded_names
            required = inference_resources if model_was_loaded else load_resources
            available = self.monitor.resource_manager.snapshot()

            if self._fits(available, required):
                return ModelPreparation(model_was_loaded, True, (), snapshot)

            protected_models = active_models | self.activity_registry.active_models
            candidates = sorted(
                (item for item in running if item.name != model and item.name not in protected_models),
                key=lambda item: item.expires_at or "",
            )
            unloaded: list[str] = []
            for candidate in candidates:
                await self.provider.unload_model(candidate.name)
                unloaded.append(candidate.name)
                snapshot = await self.monitor.refresh()
                available = self.monitor.resource_manager.snapshot()
                if self._fits(available, required):
                    return ModelPreparation(model_was_loaded, True, tuple(unloaded), snapshot)

            return ModelPreparation(model_was_loaded, False, tuple(unloaded), snapshot)