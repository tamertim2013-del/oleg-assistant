from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.agent_runtime import AgentRuntime
from app.core.agent_orchestrator import AgentOrchestrator
from app.core.database import Database
from app.core.engine_manager import EngineManager
from app.core.event_bus import EventBus
from app.core.knowledge_graph import KnowledgeGraphManager
from app.core.memory import MemoryManager
from app.core.mobile_gateway import MobileGateway
from app.core.paths import get_data_dir, get_install_dir
from app.core.security import SecurityManager
from app.core.shutdown_coordinator import ShutdownCoordinator
from app.core.task_engine import TaskEngine
from app.core.tool_registry import ToolRegistry
from app.skills.desktop_agent.deskdive_engine import DeskDiveEngine
from app.skills.video_agent.runtime import VideoAgentEngine


@dataclass(slots=True)
class RuntimeServices:
    """Application-owned services shared by the UI and background adapters."""

    data_dir: Path
    install_dir: Path
    db: Database
    knowledge_graph: KnowledgeGraphManager
    bus: EventBus
    engine_manager: EngineManager
    deskdive_engine: DeskDiveEngine
    video_agent_engine: VideoAgentEngine
    conversation_id: str
    model_name: str
    memory_manager: MemoryManager
    task_engine: TaskEngine
    security_manager: SecurityManager
    tool_registry: ToolRegistry
    agent_orchestrator: AgentOrchestrator
    shutdown_coordinator: ShutdownCoordinator
    agent_runtime: AgentRuntime
    mobile_gateway: MobileGateway


def create_runtime_services(
    *,
    data_dir: Path | None = None,
    install_dir: Path | None = None,
) -> RuntimeServices:
    """Build the trusted Oleg runtime graph without depending on Qt widgets.

    This is the composition root for application services. It deliberately
    preserves the previous MainWindow construction order and startup behavior.
    UI-only objects (Qt pages, timers, recorders and presentation workers) stay
    in the UI layer.
    """
    resolved_data_dir = Path(data_dir) if data_dir is not None else get_data_dir()
    resolved_install_dir = Path(install_dir) if install_dir is not None else get_install_dir()

    db = Database(resolved_data_dir / "oleg.sqlite3")
    knowledge_graph = KnowledgeGraphManager(db)
    bus = EventBus()
    bus.subscribe("*", db.save_event)

    engine_manager = EngineManager(bus)
    deskdive_engine = DeskDiveEngine(
        resolved_install_dir / "tools" / "deskdive" / "deskdive.exe",
        working_directory=resolved_install_dir,
        request_timeout=45.0,
    )
    video_agent_engine = VideoAgentEngine(resolved_install_dir)
    engine_manager.register(deskdive_engine)
    engine_manager.register(video_agent_engine)

    conversation_id = db.ensure_conversation()
    model_name = db.get_setting("ollama_model", "qwen2.5:7b")
    if (
        model_name == "qwen2.5:3b"
        and db.get_setting("chat_quality_profile_migration", "") != "v1"
    ):
        model_name = "qwen2.5:7b"
        db.set_setting("ollama_model", model_name)
        db.set_setting("chat_quality_profile_migration", "v1")

    memory_manager = MemoryManager(db)
    task_engine = TaskEngine(db, bus)
    security_manager = SecurityManager(db, bus)

    tool_registry = ToolRegistry(
        db,
        task_engine,
        bus,
        security_manager,
        engine_manager=engine_manager,
        deskdive_engine=deskdive_engine,
        video_engine=video_agent_engine,
    )
    agent_orchestrator = tool_registry.orchestrator
    agent_orchestrator.dispatcher.start()
    shutdown_coordinator = ShutdownCoordinator(
        agent_orchestrator.dispatcher,
        engine_manager,
        tool_registry,
    )
    agent_runtime = AgentRuntime(memory_manager, tool_registry, bus)
    mobile_gateway = MobileGateway(db, agent_runtime, model_name)

    return RuntimeServices(
        data_dir=resolved_data_dir,
        install_dir=resolved_install_dir,
        db=db,
        knowledge_graph=knowledge_graph,
        bus=bus,
        engine_manager=engine_manager,
        deskdive_engine=deskdive_engine,
        video_agent_engine=video_agent_engine,
        conversation_id=conversation_id,
        model_name=model_name,
        memory_manager=memory_manager,
        task_engine=task_engine,
        security_manager=security_manager,
        tool_registry=tool_registry,
        agent_orchestrator=agent_orchestrator,
        shutdown_coordinator=shutdown_coordinator,
        agent_runtime=agent_runtime,
        mobile_gateway=mobile_gateway,
    )
