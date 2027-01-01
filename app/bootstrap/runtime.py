from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.core.agent_runtime import AgentRuntime
from app.bootstrap.coordination import CoreCoordinationServices, create_core_coordination_services
from app.core.agent_orchestrator import AgentOrchestrator
from app.core.continuous_execution import ContinuousExecutionEngine
from app.core.database import Database
from app.core.engine_manager import EngineManager
from app.core.event_bus import EventBus
from app.core.knowledge_graph import KnowledgeGraphManager
from app.core.knowledge_core import OlegKnowledgeCore
from app.core.knowledge_backup import KnowledgeBackupManager, KnowledgeBackupScheduler
from app.core.memory import MemoryManager
from app.core.mobile_gateway import MobileGateway
from app.core.openclaw_gateway import OpenClawGatewayEngine
from app.core.paths import get_data_dir, get_install_dir
from app.core.security import SecurityManager
from app.core.shutdown_coordinator import ShutdownCoordinator
from app.core.hardware_monitor_host import HardwareMonitorHost
from app.core.task_engine import TaskEngine
from app.core.tool_registry import ToolRegistry
from app.skills.desktop_agent.deskdive_engine import DeskDiveEngine
from app.skills.video_agent.runtime import VideoAgentEngine


@dataclass(slots=True)
class RuntimeFoundation:
    """Core services that must exist before UI-dependent startup work."""

    data_dir: Path
    install_dir: Path
    db: Database
    knowledge_core: OlegKnowledgeCore | None
    knowledge_backup_manager: KnowledgeBackupManager
    knowledge_backup_scheduler: KnowledgeBackupScheduler
    knowledge_graph: KnowledgeGraphManager
    bus: EventBus
    engine_manager: EngineManager
    deskdive_engine: DeskDiveEngine
    video_agent_engine: VideoAgentEngine
    openclaw_engine: OpenClawGatewayEngine
    conversation_id: str
    model_name: str
    memory_manager: MemoryManager
    task_engine: TaskEngine
    security_manager: SecurityManager
    core_coordination: CoreCoordinationServices


@dataclass(slots=True)
class RuntimeServices(RuntimeFoundation):
    """Complete application service graph shared by UI and background adapters."""

    tool_registry: ToolRegistry
    agent_orchestrator: AgentOrchestrator
    shutdown_coordinator: ShutdownCoordinator
    agent_runtime: AgentRuntime
    mobile_gateway: MobileGateway
    continuous_execution_engine: ContinuousExecutionEngine | None = None
    hardware_monitor_host: HardwareMonitorHost | None = None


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
    # Lightweight test doubles and migration adapters may not expose the
    # SQLite connection contract. Keep bootstrap usable for those adapters;
    # production Database always exposes connection() and gets the first-party core.
    knowledge_core = OlegKnowledgeCore(db) if callable(getattr(db, "connection", None)) else None
    knowledge_backup_manager = KnowledgeBackupManager(db, resolved_data_dir / "backups")
    knowledge_backup_scheduler = KnowledgeBackupScheduler(db, knowledge_backup_manager)
    knowledge_graph = (
        KnowledgeGraphManager(db, knowledge_core=knowledge_core)
        if knowledge_core is not None
        else KnowledgeGraphManager(db)
    )
    bus = EventBus()
    bus.subscribe("*", db.save_event)

    engine_manager = EngineManager(bus)
    deskdive_engine = DeskDiveEngine(
        resolved_install_dir / "tools" / "deskdive" / "deskdive.exe",
        working_directory=resolved_install_dir,
        request_timeout=45.0,
    )
    video_agent_engine = VideoAgentEngine(resolved_install_dir)
    openclaw_engine = OpenClawGatewayEngine(resolved_data_dir)
    engine_manager.register(deskdive_engine)
    engine_manager.register(video_agent_engine)
    engine_manager.register(openclaw_engine)

    conversation_id = db.ensure_conversation()
    model_name = (db.get_setting("ollama_model", "qwen2.5:7b") or "qwen2.5:7b").strip()
    if (
        model_name == "qwen2.5:3b"
        and db.get_setting("chat_quality_profile_migration", "") != "v1"
    ):
        model_name = "qwen2.5:7b"
        db.set_setting("ollama_model", model_name)
        db.set_setting("chat_quality_profile_migration", "v1")

    # Keep compatibility with lightweight factories/test doubles that expose
    # only the historical one-argument constructor. The production manager
    # owns this attribute and receives the shared first-party core here.
    memory_manager = MemoryManager(db)
    if knowledge_core is not None and hasattr(memory_manager, "knowledge_core"):
        memory_manager.knowledge_core = knowledge_core
    task_engine = TaskEngine(db, bus)
    security_manager = SecurityManager(db, bus)
    core_coordination = create_core_coordination_services(
        resolved_data_dir, db, model_name
    )

    return RuntimeFoundation(
        data_dir=resolved_data_dir,
        install_dir=resolved_install_dir,
        db=db,
        knowledge_core=knowledge_core,
        knowledge_backup_manager=knowledge_backup_manager,
        knowledge_backup_scheduler=knowledge_backup_scheduler,
        knowledge_graph=knowledge_graph,
        bus=bus,
        engine_manager=engine_manager,
        deskdive_engine=deskdive_engine,
        video_agent_engine=video_agent_engine,
        openclaw_engine=openclaw_engine,
        conversation_id=conversation_id,
        model_name=model_name,
        memory_manager=memory_manager,
        task_engine=task_engine,
        security_manager=security_manager,
        core_coordination=core_coordination,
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
        knowledge_core=getattr(foundation, "knowledge_core", None),
    )
    agent_orchestrator = tool_registry.orchestrator
    continuous_execution_engine = getattr(tool_registry, "continuous_engine", None)
    coordination = getattr(foundation, "core_coordination", None)
    monitor_service = getattr(coordination, "hardware_monitor_service", None)
    hardware_monitor_host = (
        HardwareMonitorHost(monitor_service) if monitor_service is not None else None
    )
    dispatcher = agent_orchestrator.dispatcher
    if monitor_service is not None and callable(getattr(dispatcher, "set_max_concurrent", None)):

        def update_dispatch_capacity(health) -> None:
            snapshot = getattr(health, "snapshot", None)
            if snapshot is None:
                return  # Keep the last safe admission limit when telemetry is unavailable.
            budget = monitor_service.monitor.budget_for(snapshot)
            # A concurrent plan reserves a conservative 4 GiB envelope in both
            # RAM and VRAM. This intentionally keeps 6 GiB GPUs at one worker.
            ram_slots = max(1, budget.ram_mb // 4096)
            vram_slots = max(1, budget.vram_mb // 4096)
            dispatcher.set_max_concurrent(
                min(budget.cpu_slots, ram_slots, vram_slots, dispatcher.max_worker_capacity)
            )

        monitor_service.on_sample = update_dispatch_capacity
    supervisors = tuple(
        supervisor for supervisor in (continuous_execution_engine, hardware_monitor_host)
        if supervisor is not None
    )
    shutdown_coordinator = ShutdownCoordinator(
        agent_orchestrator.dispatcher,
        foundation.engine_manager,
        tool_registry,
        supervisors=supervisors,
    )
    try:
        if hardware_monitor_host is not None:
            hardware_monitor_host.start()
        agent_orchestrator.dispatcher.start()
        if continuous_execution_engine is not None:
            continuous_execution_engine.start()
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
        knowledge_core=foundation.knowledge_core,
        knowledge_backup_manager=getattr(foundation, "knowledge_backup_manager", None),
        knowledge_backup_scheduler=getattr(foundation, "knowledge_backup_scheduler", None),
        knowledge_graph=foundation.knowledge_graph,
        bus=foundation.bus,
        engine_manager=foundation.engine_manager,
        deskdive_engine=foundation.deskdive_engine,
        video_agent_engine=foundation.video_agent_engine,
        openclaw_engine=foundation.openclaw_engine,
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
        continuous_execution_engine=continuous_execution_engine,
        hardware_monitor_host=hardware_monitor_host,
        core_coordination=foundation.core_coordination,
    )


def create_runtime_services(
    *,
    data_dir: Path | None = None,
    install_dir: Path | None = None,
) -> RuntimeServices:
    """Convenience factory for non-UI entrypoints that need the complete graph."""
    foundation = create_runtime_foundation(data_dir=data_dir, install_dir=install_dir)
    return complete_runtime_services(foundation)
