from __future__ import annotations

import asyncio
import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from oleg_core import (
    CoordinatedResourceManager,
    GenerationRequest,
    GenerationResult,
    HardwareMonitor,
    HardwareMonitorService,
    ModelCoordinationBusy,
    ModelCoordinationStore,
    ModelLifecycleManager,
    ModelProfile,
    ModelResourceEstimator,
    ModelRouter,
    OllamaProvider,
    ResourceBudget,
    ResourceManager,
    ResourceRequest,
    RunningModel,
    SharedResourceStore,
)


class CoordinatedOllamaProvider:
    """Ollama adapter that coordinates active model use and eviction across Oleg processes."""

    def __init__(
        self,
        provider: OllamaProvider,
        store: ModelCoordinationStore,
        *,
        lease_ttl_seconds: float = 120.0,
    ) -> None:
        if lease_ttl_seconds <= 0:
            raise ValueError("lease_ttl_seconds must be positive")
        self.provider = provider
        self.store = store
        self.lease_ttl_seconds = lease_ttl_seconds
        self.owner_id = str(uuid4())
        self.activity_registry = provider.activity_registry

    async def list_models(self) -> tuple[str, ...]:
        return await self.provider.list_models()

    async def list_running_models(self) -> tuple[RunningModel, ...]:
        return await self.provider.list_running_models()

    async def health(self) -> bool:
        return await self.provider.health()

    async def _heartbeat(self, lease_id: str, parent: asyncio.Task, *, eviction: bool) -> None:
        renew = self.store.renew_eviction if eviction else self.store.renew
        failures = 0
        while True:
            await asyncio.sleep(self.lease_ttl_seconds / 3)
            try:
                renewed = await asyncio.to_thread(
                    renew, lease_id, self.owner_id, self.lease_ttl_seconds
                )
            except Exception:
                failures += 1
                if failures < 2:
                    continue
                parent.cancel()
                return
            if not renewed:
                parent.cancel()
                return
            failures = 0

    async def generate(
        self, model: str, request: GenerationRequest, profile: ModelProfile
    ) -> GenerationResult:
        lease_id = str(uuid4())
        acquire_task = asyncio.create_task(asyncio.to_thread(
            self.store.acquire,
            model,
            lease_id,
            self.owner_id,
            self.lease_ttl_seconds,
            request.timeout_seconds,
        ))
        try:
            await asyncio.shield(acquire_task)
        except asyncio.CancelledError:
            try:
                await acquire_task
            except Exception:
                pass
            else:
                await asyncio.to_thread(self.store.release, lease_id, self.owner_id)
            raise
        parent = asyncio.current_task()
        if parent is None:
            await asyncio.to_thread(self.store.release, lease_id, self.owner_id)
            raise RuntimeError("Model lease must be acquired inside an asyncio task")
        heartbeat = asyncio.create_task(self._heartbeat(lease_id, parent, eviction=False))
        try:
            return await self.provider.generate(model, request, profile)
        finally:
            heartbeat.cancel()
            await asyncio.gather(heartbeat, return_exceptions=True)
            await asyncio.to_thread(self.store.release, lease_id, self.owner_id)

    async def unload_model(self, model: str) -> Mapping[str, Any]:
        lease_id = str(uuid4())
        acquire_task = asyncio.create_task(asyncio.to_thread(
            self.store.acquire_eviction,
            model,
            lease_id,
            self.owner_id,
            self.lease_ttl_seconds,
        ))
        try:
            acquired = await asyncio.shield(acquire_task)
        except asyncio.CancelledError:
            try:
                acquired_during_cancel = await acquire_task
            except Exception:
                acquired_during_cancel = False
            if acquired_during_cancel:
                await asyncio.to_thread(
                    self.store.release_eviction, lease_id, self.owner_id
                )
            raise
        if not acquired:
            raise ModelCoordinationBusy(
                f"Model {model} is active in another Oleg process; eviction was blocked"
            )
        parent = asyncio.current_task()
        if parent is None:
            await asyncio.to_thread(
                self.store.release_eviction, lease_id, self.owner_id
            )
            raise RuntimeError("Model eviction must run inside an asyncio task")
        heartbeat = asyncio.create_task(self._heartbeat(lease_id, parent, eviction=True))
        try:
            return await self.provider.unload_model(model)
        finally:
            heartbeat.cancel()
            await asyncio.gather(heartbeat, return_exceptions=True)
            await asyncio.to_thread(self.store.release_eviction, lease_id, self.owner_id)


@dataclass(slots=True)
class CoreCoordinationServices:
    """Shared local resource/model coordination services owned by the desktop composition root."""

    database_path: str
    resource_store: SharedResourceStore
    model_store: ModelCoordinationStore
    local_resource_manager: ResourceManager
    resource_manager: CoordinatedResourceManager
    hardware_monitor: HardwareMonitor
    hardware_monitor_service: HardwareMonitorService
    ollama_provider: OllamaProvider
    coordinated_provider: CoordinatedOllamaProvider
    resource_estimator: ModelResourceEstimator
    model_lifecycle_manager: ModelLifecycleManager
    model_router: ModelRouter


def _positive_setting(database, key: str, default: int) -> int:
    try:
        value = int(database.get_setting(key, str(default)))
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


def create_core_coordination_services(data_dir, database, model_name: str) -> CoreCoordinationServices:
    """Create one AppData-backed coordination graph; telemetry refreshes budgets before routing."""
    runtime_dir = data_dir / "runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    coordination_path = runtime_dir / "coordination.sqlite3"

    cpu_slots = max(1, (os.cpu_count() or 2) - 1)
    initial_budget = ResourceBudget(ram_mb=0, vram_mb=0, cpu_slots=cpu_slots)
    local_resources = ResourceManager(initial_budget)
    resource_store = SharedResourceStore(coordination_path)
    resources = CoordinatedResourceManager(local_resources, resource_store)
    model_store = ModelCoordinationStore(coordination_path)

    hardware = HardwareMonitor(resources)
    telemetry = HardwareMonitorService(hardware)

    ollama_url = database.get_setting("ollama_base_url", "http://127.0.0.1:11434")
    provider = OllamaProvider(base_url=ollama_url)
    coordinated_provider = CoordinatedOllamaProvider(provider, model_store)
    calibration = ModelResourceEstimator(
        calibration_path=runtime_dir / "model-resource-calibration.json"
    )
    lifecycle = ModelLifecycleManager(coordinated_provider, hardware, calibration)

    load_request = ResourceRequest(
        ram_mb=_positive_setting(database, "model_load_ram_mb", 4096),
        vram_mb=_positive_setting(database, "model_load_vram_mb", 3072),
        cpu_slots=1,
    )
    inference_request = ResourceRequest(
        ram_mb=_positive_setting(database, "model_inference_ram_mb", 1024),
        vram_mb=_positive_setting(database, "model_inference_vram_mb", 1024),
        cpu_slots=1,
    )
    profile = ModelProfile(
        name="desktop-default",
        model=model_name,
        capabilities=frozenset({"chat"}),
        resources=load_request,
        inference_resources=inference_request,
    )
    router = ModelRouter(
        coordinated_provider,
        (profile,),
        resource_manager=resources,
        lifecycle_manager=lifecycle,
    )

    return CoreCoordinationServices(
        database_path=str(coordination_path),
        resource_store=resource_store,
        model_store=model_store,
        local_resource_manager=local_resources,
        resource_manager=resources,
        hardware_monitor=hardware,
        hardware_monitor_service=telemetry,
        ollama_provider=provider,
        coordinated_provider=coordinated_provider,
        resource_estimator=calibration,
        model_lifecycle_manager=lifecycle,
        model_router=router,
    )
