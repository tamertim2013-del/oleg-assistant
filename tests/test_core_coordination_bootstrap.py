from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.bootstrap.coordination import (
    CoordinatedOllamaProvider,
    create_core_coordination_services,
)
from oleg_core import ModelActivityRegistry, ModelCoordinationBusy, ModelCoordinationStore


class SettingsDatabase:
    def get_setting(self, key: str, default: str = "") -> str:
        return default


def test_composition_uses_one_appdata_sqlite_store_for_resource_and_model_leases(tmp_path):
    services = create_core_coordination_services(
        tmp_path, SettingsDatabase(), "qwen3.5:4b"
    )

    assert Path(services.database_path).as_posix().endswith("runtime/coordination.sqlite3")
    assert services.resource_store.database == services.database_path
    assert services.model_store.database == services.database_path
    assert services.resource_manager.store is services.resource_store
    assert services.hardware_monitor.resource_manager is services.resource_manager
    assert services.model_lifecycle_manager.provider is services.coordinated_provider
    assert services.model_router.provider is services.coordinated_provider
    assert services.model_router.resource_manager is services.resource_manager
    assert services.model_router.lifecycle_manager is services.model_lifecycle_manager
    assert services.hardware_monitor_service.monitor is services.hardware_monitor


def test_coordinated_provider_releases_model_lease_after_generation(tmp_path):
    store = ModelCoordinationStore(tmp_path / "coordination.sqlite3")

    class FakeProvider:
        activity_registry = ModelActivityRegistry()

        async def generate(self, model, request, profile):
            return SimpleNamespace(text="ok")

        async def list_models(self):
            return ("qwen3.5:4b",)

        async def list_running_models(self):
            return ()

        async def unload_model(self, model):
            return {"done": True}

        async def health(self):
            return True

    provider = CoordinatedOllamaProvider(
        FakeProvider(), store, lease_ttl_seconds=3.0
    )
    request = SimpleNamespace(timeout_seconds=2.0)

    result = asyncio.run(provider.generate("qwen3.5:4b", request, object()))

    assert result.text == "ok"
    assert store.active_models() == frozenset()


def test_coordinated_provider_refuses_to_unload_a_model_used_by_another_process(tmp_path):
    store = ModelCoordinationStore(tmp_path / "coordination.sqlite3")
    store.acquire("qwen3.5:4b", "active-lease", "other-process", 30.0, 0.0)

    class FakeProvider:
        activity_registry = ModelActivityRegistry()

        async def generate(self, model, request, profile):
            raise AssertionError("generation is not part of this test")

        async def list_models(self):
            return ()

        async def list_running_models(self):
            return ()

        async def unload_model(self, model):
            raise AssertionError("active model must not be unloaded")

        async def health(self):
            return True

    provider = CoordinatedOllamaProvider(FakeProvider(), store)

    with pytest.raises(ModelCoordinationBusy):
        asyncio.run(provider.unload_model("qwen3.5:4b"))

    assert store.active_count("qwen3.5:4b") == 1
