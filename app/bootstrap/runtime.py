from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys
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
from app.skills.video_agent.process_worker import VideoAgentProcessWorker


@dataclass(slots=True)
class RuntimeFoundation:
    """Core services that must exist before UI-dependent startup work."""

    data_dir: Path
    install_dir: Path
    db: Database
    knowledge_graph: KnowledgeGraphManager
    bus: EventBus
    engine_manager: EngineManager
    deskdive_engine: DeskDiveEngine
    video_agent_engine: Any
    conversation_id: str
    model_name: str
    memory_manager: MemoryManager
    task_engine: TaskEngine
    security_manager: SecurityManager


@dataclass(slots=True)
class RuntimeServices(RuntimeFoundation):
    """Complete application service graph shared by UI and background adapters."""

    tool_registry: ToolRegistry
    agent_orchestrator: AgentOrchestrator
    shutdown_coordinator: ShutdownCoordinator
    agent_runtime: AgentRuntime
    mobile_gateway: MobileGateway


def create_runtime_foundation(
    *,
    data_dir: Path | None = None,
    install_dir: Path | None = None,
) -> RuntimeFoundation:
    """Build the database, event, engine and domain-service foundation.

    This first stage deliberately excludes dispatcher startup and the mobile
    gateway. MainWindow can initialize its local voice/UI services between
    foundation creation and completion, preserving the historical startup order.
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
    worker_executable = resolved_install_dir / "_internal" / "tools" / "video-agent-worker" / "video-agent-worker.exe"
    if not worker_executable.is_file():
        worker_executable = resolved_install_dir / "tools" / "video-agent-worker" / "video-agent-worker.exe"
    if worker_executable.is_file() or not getattr(sys, "frozen", False):
        runtime_candidates = (
            resolved_install_dir / "_internal",
            resolved_install_dir,
            resolved_data_dir,
        )
        runtime_root = next(
            (
                candidate for candidate in runtime_candidates
                if (candidate / "tools" / "node26" / "node.exe").is_file()
                or (candidate / "tools" / "ffmpeg" / "bin" / "ffmpeg.exe").is_file()
            ),
            resolved_install_dir,
        )
        video_agent_engine = VideoAgentProcessWorker(
            resolved_install_dir,
            workspace_dir=resolved_data_dir / "workspace",
            data_dir=resolved_data_dir,
            runtime_root=runtime_root,
            executable=worker_executable if worker_executable.is_file() else None,
        )
    else:
        # Compatibility fallback for older portable builds that predate the
        # dedicated worker bundle. New candidate builds must include the EXE.
        video_agent_engine = VideoAgentEngine(resolved_install_dir, data_dir=resolved_data_dir)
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

    return RuntimeFoundation(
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
    )


def complete_runtime_services(foundation: RuntimeFoundation) -> RuntimeServices:
    """Attach the agent dispatcher, tool catalog and client gateway to Core."""
    tool_registry = ToolRegistry(
        foundation.db,
        foundation.task_engine,
        foundation.bus,
        foundation.security_manager,
        engine_manager=foundation.engine_manager,
        deskdive_engine=foundation.deskdive_engine,
        video_engine=foundation.video_agent_engine,
    )
    agent_orchestrator = tool_registry.orchestrator
    shutdown_coordinator = ShutdownCoordinator(
        agent_orchestrator.dispatcher,
        foundation.engine_manager,
        tool_registry,
    )
    try:
        agent_orchestrator.dispatcher.start()
        agent_runtime = AgentRuntime(foundation.memory_manager, tool_registry, foundation.bus)
        mobile_gateway = MobileGateway(foundation.db, agent_runtime, foundation.model_name)
    except Exception:
        # If completion fails after dispatcher startup, release the resources
        # already owned by the application before propagating the original error.
        try:
            shutdown_coordinator.shutdown(timeout=2.0)
        except Exception:
            pass
        raise

    return RuntimeServices(
        data_dir=foundation.data_dir,
        install_dir=foundation.install_dir,
        db=foundation.db,
        knowledge_graph=foundation.knowledge_graph,
        bus=foundation.bus,
        engine_manager=foundation.engine_manager,
        deskdive_engine=foundation.deskdive_engine,
        video_agent_engine=foundation.video_agent_engine,
        conversation_id=foundation.conversation_id,
        model_name=foundation.model_name,
        memory_manager=foundation.memory_manager,
        task_engine=foundation.task_engine,
        security_manager=foundation.security_manager,
        tool_registry=tool_registry,
        agent_orchestrator=agent_orchestrator,
        shutdown_coordinator=shutdown_coordinator,
        agent_runtime=agent_runtime,
        mobile_gateway=mobile_gateway,
    )


def create_runtime_services(
    *,
    data_dir: Path | None = None,
    install_dir: Path | None = None,
) -> RuntimeServices:
    """Convenience factory for non-UI entrypoints that need the complete graph."""
    foundation = create_runtime_foundation(data_dir=data_dir, install_dir=install_dir)
    return complete_runtime_services(foundation)
