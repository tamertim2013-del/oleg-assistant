from __future__ import annotations

from types import SimpleNamespace

import pytest

import app.bootstrap.runtime as runtime


def test_runtime_factory_builds_one_shared_core_graph(monkeypatch, tmp_path):
    data_dir = tmp_path / "data"
    install_dir = tmp_path / "install"
    class FakeDatabase:
        def __init__(self, path):
            self.path = path
            self.settings = {"ollama_model": "qwen2.5:3b"}

        def save_event(self, event):
            pass

        def ensure_conversation(self):
            return "conversation-123"

        def get_setting(self, key, default=""):
            return self.settings.get(key, default)

        def set_setting(self, key, value):
            self.settings[key] = value

    class FakeEventBus:
        def __init__(self):
            self.subscriptions = []

        def subscribe(self, event_type, handler):
            self.subscriptions.append((event_type, handler))

    class FakeEngineManager:
        def __init__(self, bus):
            self.bus = bus
            self.engines = []

        def register(self, engine):
            self.engines.append(engine)

    class FakeEngine:
        def __init__(self, *args, **kwargs):
            self.args = args
            self.kwargs = kwargs

    class FakeDispatcher:
        def __init__(self):
            self.started = False

        def start(self):
            self.started = True

    class FakeToolRegistry:
        def __init__(self, db, task_engine, bus, security_manager, **kwargs):
            self.args = (db, task_engine, bus, security_manager)
            self.kwargs = kwargs
            self.orchestrator = SimpleNamespace(dispatcher=FakeDispatcher())

    class FakeMobileGateway:
        def __init__(self, db, agent_runtime, model_name):
            self.args = (db, agent_runtime, model_name)

    class FakeShutdownCoordinator:
        def __init__(self, dispatcher, engine_manager, tool_registry, *, supervisors=()):
            self.args = (dispatcher, engine_manager, tool_registry)
            self.supervisors = tuple(supervisors)

    monkeypatch.setattr(runtime, "Database", FakeDatabase)
    monkeypatch.setattr(runtime, "KnowledgeGraphManager", lambda db: ("knowledge", db))
    monkeypatch.setattr(runtime, "EventBus", FakeEventBus)
    monkeypatch.setattr(runtime, "EngineManager", FakeEngineManager)
    monkeypatch.setattr(runtime, "DeskDiveEngine", FakeEngine)
    monkeypatch.setattr(runtime, "VideoAgentEngine", FakeEngine)
    monkeypatch.setattr(runtime, "OpenClawGatewayEngine", FakeEngine)
    monkeypatch.setattr(runtime, "MemoryManager", lambda db: ("memory", db))
    monkeypatch.setattr(runtime, "TaskEngine", lambda db, bus: ("tasks", db, bus))
    monkeypatch.setattr(runtime, "SecurityManager", lambda db, bus: ("security", db, bus))
    monkeypatch.setattr(runtime, "ToolRegistry", FakeToolRegistry)
    monkeypatch.setattr(runtime, "ShutdownCoordinator", FakeShutdownCoordinator)
    monkeypatch.setattr(runtime, "AgentRuntime", lambda memory, registry, bus: ("agent", memory, registry, bus))
    monkeypatch.setattr(runtime, "MobileGateway", FakeMobileGateway)

    services = runtime.create_runtime_services(data_dir=data_dir, install_dir=install_dir)

    assert services.data_dir == data_dir
    assert services.install_dir == install_dir
    assert services.db.path == data_dir / "oleg.sqlite3"
    assert services.knowledge_backup_manager.backup_dir == data_dir / "backups"
    assert services.knowledge_backup_scheduler.manager is services.knowledge_backup_manager
    assert services.conversation_id == "conversation-123"
    assert services.model_name == "qwen2.5:7b"
    assert services.db.settings["chat_quality_profile_migration"] == "v1"
    assert services.db.settings["ollama_model"] == "qwen2.5:7b"

    assert services.bus.subscriptions == [("*", services.db.save_event)]
    assert services.engine_manager.engines == [services.deskdive_engine, services.video_agent_engine, services.openclaw_engine]
    assert services.tool_registry.args == (
        services.db,
        services.task_engine,
        services.bus,
        services.security_manager,
    )
    assert services.tool_registry.kwargs["engine_manager"] is services.engine_manager
    assert services.tool_registry.kwargs["deskdive_engine"] is services.deskdive_engine
    assert services.tool_registry.kwargs["video_engine"] is services.video_agent_engine
    assert services.tool_registry.kwargs["knowledge_core"] is None
    assert services.openclaw_engine is services.engine_manager.engines[2]
    assert services.agent_orchestrator.dispatcher.started is True
    assert services.shutdown_coordinator.args == (
        services.agent_orchestrator.dispatcher,
        services.engine_manager,
        services.tool_registry,
    )
    assert services.hardware_monitor_host is not None
    assert services.hardware_monitor_host in services.shutdown_coordinator.supervisors
    assert services.hardware_monitor_host.stop(timeout=2.0) is True
    assert services.mobile_gateway.args == (
        services.db,
        services.agent_runtime,
        "qwen2.5:7b",
    )


def test_runtime_factory_preserves_existing_model_and_migration(monkeypatch, tmp_path):
    class FakeDatabase:
        def __init__(self, path):
            self.settings = {
                "ollama_model": "qwen2.5:14b",
                "chat_quality_profile_migration": "v1",
            }

        def save_event(self, event):
            pass

        def ensure_conversation(self):
            return "conversation-existing"

        def get_setting(self, key, default=""):
            return self.settings.get(key, default)

        def set_setting(self, key, value):
            self.settings[key] = value

    class FakeBus:
        def subscribe(self, event_type, handler):
            pass

    class FakeEngineManager:
        def __init__(self, bus):
            pass

        def register(self, engine):
            pass

    class FakeEngine:
        def __init__(self, *args, **kwargs):
            pass

    class FakeToolRegistry:
        def __init__(self, *args, **kwargs):
            self.orchestrator = SimpleNamespace(dispatcher=SimpleNamespace(start=lambda: None))

    monkeypatch.setattr(runtime, "Database", FakeDatabase)
    monkeypatch.setattr(runtime, "KnowledgeGraphManager", lambda db: object())
    monkeypatch.setattr(runtime, "EventBus", FakeBus)
    monkeypatch.setattr(runtime, "EngineManager", FakeEngineManager)
    monkeypatch.setattr(runtime, "DeskDiveEngine", FakeEngine)
    monkeypatch.setattr(runtime, "VideoAgentEngine", FakeEngine)
    monkeypatch.setattr(runtime, "OpenClawGatewayEngine", FakeEngine)
    monkeypatch.setattr(runtime, "MemoryManager", lambda db: object())
    monkeypatch.setattr(runtime, "TaskEngine", lambda db, bus: object())
    monkeypatch.setattr(runtime, "SecurityManager", lambda db, bus: object())
    monkeypatch.setattr(runtime, "ToolRegistry", FakeToolRegistry)
    monkeypatch.setattr(runtime, "ShutdownCoordinator", lambda *args, **kwargs: object())
    monkeypatch.setattr(runtime, "AgentRuntime", lambda *args: object())
    monkeypatch.setattr(runtime, "MobileGateway", lambda *args: object())

    services = runtime.create_runtime_services(data_dir=tmp_path / "data", install_dir=tmp_path / "install")

    assert services.model_name == "qwen2.5:14b"
    assert services.conversation_id == "conversation-existing"
    assert services.db.settings["chat_quality_profile_migration"] == "v1"


def test_main_window_delegates_core_construction_to_bootstrap():
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1] / "app" / "ui" / "main_window.py").read_text(
        encoding="utf-8"
    )

    assert "foundation = create_runtime_foundation()" in source
    assert "runtime = complete_runtime_services(foundation)" in source
    assert "self.runtime_foundation = foundation" in source
    assert "self.runtime_services = runtime" in source
    assert "self.db = Database(" not in source
    assert "self.tool_registry = ToolRegistry(" not in source
    assert "self.agent_orchestrator.dispatcher.start()" not in source

    foundation_position = source.index("foundation = create_runtime_foundation()")
    voice_position = source.index("self.voice_service = VoiceService(data_dir)")
    completion_position = source.index("runtime = complete_runtime_services(foundation)")
    assert foundation_position < voice_position < completion_position


def test_runtime_completion_rolls_back_started_dispatcher_when_gateway_fails(monkeypatch, tmp_path):
    class FakeDispatcher:
        def __init__(self):
            self.started = False
            self.stopped = False

        def start(self):
            self.started = True

        def stop(self, timeout=2.0):
            self.stopped = True
            return True

    class FakeEngineManager:
        def __init__(self):
            self.stopped = False

        def stop_all(self, timeout=2.0):
            self.stopped = True
            return {}

    registries = []

    class FakeToolRegistry:
        def __init__(self, *args, **kwargs):
            self.shutdown_called = False
            self.orchestrator = SimpleNamespace(dispatcher=FakeDispatcher())
            registries.append(self)

        def shutdown(self):
            self.shutdown_called = True

    class GatewayFailure:
        def __init__(self, *args, **kwargs):
            raise RuntimeError("gateway startup failed")

    engine_manager = FakeEngineManager()
    foundation = SimpleNamespace(
        data_dir=tmp_path / "data",
        install_dir=tmp_path / "install",
        db=object(),
        knowledge_graph=object(),
        bus=object(),
        engine_manager=engine_manager,
        deskdive_engine=object(),
        video_agent_engine=object(),
        conversation_id="conversation-rollback",
        model_name="qwen2.5:7b",
        memory_manager=object(),
        task_engine=object(),
        security_manager=object(),
    )
    monkeypatch.setattr(runtime, "ToolRegistry", FakeToolRegistry)
    monkeypatch.setattr(runtime, "AgentRuntime", lambda *args: object())
    monkeypatch.setattr(runtime, "MobileGateway", GatewayFailure)

    with pytest.raises(RuntimeError, match="gateway startup failed"):
        runtime.complete_runtime_services(foundation)

    assert engine_manager.stopped is True
    assert registries[0].orchestrator.dispatcher.started is True
    assert registries[0].orchestrator.dispatcher.stopped is True
    assert registries[0].shutdown_called is True


def test_runtime_wires_hardware_samples_to_dispatcher_capacity(monkeypatch, tmp_path):
    class FakeDispatcher:
        max_worker_capacity = 4

        def __init__(self):
            self.limit = 1
            self.started = False

        def set_max_concurrent(self, value):
            self.limit = max(1, min(value, self.max_worker_capacity))
            return self.limit

        def start(self):
            self.started = True

        def stop(self, timeout=2.0):
            return True

    class FakeMonitorService:
        def __init__(self):
            self.on_sample = None
            self.monitor = SimpleNamespace(
                budget_for=lambda _snapshot: SimpleNamespace(
                    ram_mb=9000, vram_mb=9000, cpu_slots=3,
                )
            )

    class FakeHost:
        def __init__(self, service):
            self.service = service

        def start(self):
            self.service.on_sample(SimpleNamespace(snapshot=object()))

        def stop(self, timeout=2.0):
            return True

    class FakeToolRegistry:
        def __init__(self, *args, **kwargs):
            self.orchestrator = SimpleNamespace(dispatcher=FakeDispatcher())

        def shutdown(self):
            pass

    class FakeShutdownCoordinator:
        def __init__(self, *args, supervisors=()):
            self.supervisors = tuple(supervisors)

        def shutdown(self, timeout=2.0):
            return {}

    monitor_service = FakeMonitorService()
    foundation = SimpleNamespace(
        data_dir=tmp_path / "data",
        install_dir=tmp_path / "install",
        db=object(),
        knowledge_core=None,
        knowledge_backup_manager=object(),
        knowledge_backup_scheduler=object(),
        knowledge_graph=object(),
        bus=object(),
        engine_manager=object(),
        deskdive_engine=object(),
        video_agent_engine=object(),
        openclaw_engine=object(),
        conversation_id="adaptive-dispatch",
        model_name="qwen3.5:4b",
        memory_manager=object(),
        task_engine=object(),
        security_manager=object(),
        core_coordination=SimpleNamespace(hardware_monitor_service=monitor_service),
    )
    monkeypatch.setattr(runtime, "ToolRegistry", FakeToolRegistry)
    monkeypatch.setattr(runtime, "HardwareMonitorHost", FakeHost)
    monkeypatch.setattr(runtime, "ShutdownCoordinator", FakeShutdownCoordinator)
    monkeypatch.setattr(runtime, "AgentRuntime", lambda *args: object())
    monkeypatch.setattr(runtime, "MobileGateway", lambda *args: object())

    services = runtime.complete_runtime_services(foundation)

    assert callable(monitor_service.on_sample)
    assert services.agent_orchestrator.dispatcher.limit == 2
    assert services.agent_orchestrator.dispatcher.started is True

def test_runtime_injects_the_shared_knowledge_core_into_tool_registry(monkeypatch, tmp_path):
    core = object()
    captured = {}

    class Dispatcher:
        def start(self):
            self.started = True

    class Registry:
        def __init__(self, *args, **kwargs):
            captured.update(kwargs)
            self.orchestrator = SimpleNamespace(dispatcher=Dispatcher())
            self.orchestrator.dispatcher.started = False

        def shutdown(self):
            pass

    class Shutdown:
        def __init__(self, *args, **kwargs):
            self.supervisors = kwargs.get("supervisors", ())

        def shutdown(self, timeout=2.0):
            return {}

    foundation = SimpleNamespace(
        data_dir=tmp_path / "data",
        install_dir=tmp_path / "install",
        db=object(),
        knowledge_core=core,
        knowledge_backup_manager=object(),
        knowledge_backup_scheduler=object(),
        knowledge_graph=object(),
        bus=object(),
        engine_manager=object(),
        deskdive_engine=object(),
        video_agent_engine=object(),
        openclaw_engine=object(),
        conversation_id="knowledge-injection",
        model_name="qwen3.5:4b",
        memory_manager=object(),
        task_engine=object(),
        security_manager=object(),
        core_coordination=SimpleNamespace(hardware_monitor_service=None),
    )
    monkeypatch.setattr(runtime, "ToolRegistry", Registry)
    monkeypatch.setattr(runtime, "ShutdownCoordinator", Shutdown)
    monkeypatch.setattr(runtime, "AgentRuntime", lambda *args: object())
    monkeypatch.setattr(runtime, "MobileGateway", lambda *args: object())

    services = runtime.complete_runtime_services(foundation)

    assert captured["knowledge_core"] is core
    assert services.knowledge_core is core
    assert services.tool_registry is not None


def test_runtime_starts_and_registers_continuous_execution_supervisor(monkeypatch, tmp_path):
    captured = {}

    class Dispatcher:
        def start(self):
            self.started = True

    class ContinuousSupervisor:
        def __init__(self):
            self.started = False

        def start(self):
            self.started = True

        def stop(self, timeout=5.0):
            return True

    supervisor = ContinuousSupervisor()

    class Registry:
        def __init__(self, *args, **kwargs):
            self.orchestrator = SimpleNamespace(dispatcher=Dispatcher())
            self.continuous_engine = supervisor

        def shutdown(self):
            pass

    class Shutdown:
        def __init__(self, *args, supervisors=()):
            self.supervisors = tuple(supervisors)
            captured["supervisors"] = self.supervisors

        def shutdown(self, timeout=2.0):
            return {}

    foundation = SimpleNamespace(
        data_dir=tmp_path / "data",
        install_dir=tmp_path / "install",
        db=object(),
        knowledge_core=None,
        knowledge_graph=object(),
        bus=object(),
        engine_manager=object(),
        deskdive_engine=object(),
        video_agent_engine=object(),
        openclaw_engine=object(),
        conversation_id="continuous-runtime-lifecycle",
        model_name="qwen3.5:4b",
        memory_manager=object(),
        task_engine=object(),
        security_manager=object(),
        core_coordination=SimpleNamespace(hardware_monitor_service=None),
    )
    monkeypatch.setattr(runtime, "ToolRegistry", Registry)
    monkeypatch.setattr(runtime, "ShutdownCoordinator", Shutdown)
    monkeypatch.setattr(runtime, "AgentRuntime", lambda *args: object())
    monkeypatch.setattr(runtime, "MobileGateway", lambda *args: object())

    services = runtime.complete_runtime_services(foundation)

    assert supervisor.started is True
    assert services.continuous_execution_engine is supervisor
    assert supervisor in captured["supervisors"]
