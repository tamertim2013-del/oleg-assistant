from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import uuid4

def utc_now() -> datetime:
    return datetime.now(timezone.utc)

class TaskStatus(StrEnum):
    CREATED = "created"
    SCHEDULED = "scheduled"
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    WAITING_RESOURCE = "waiting_resource"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

class ActionRisk(StrEnum):
    READ = "read"
    WRITE = "write"
    EXTERNAL = "external"
    DESTRUCTIVE = "destructive"

@dataclass(frozen=True, slots=True)
class Event:
    event_type: str
    source: str
    payload: dict[str, Any] = field(default_factory=dict)
    event_id: str = field(default_factory=lambda: str(uuid4()))
    correlation_id: str = field(default_factory=lambda: str(uuid4()))
    priority: int = 100
    occurred_at: datetime = field(default_factory=utc_now)

@dataclass(frozen=True, slots=True)
class Task:
    title: str
    task_id: str = field(default_factory=lambda: str(uuid4()))
    status: TaskStatus = TaskStatus.CREATED
    payload: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)
    attempt: int = 0
    last_error: str | None = None

@dataclass(frozen=True, slots=True)
class ToolSpec:
    name: str
    description: str
    capability: str
    risk: ActionRisk = ActionRisk.READ
    requires_approval: bool = False
    timeout_seconds: float = 30.0

@dataclass(frozen=True, slots=True)
class ToolResult:
    ok: bool
    tool_name: str
    output: Any = None
    error: str | None = None
    audit_id: str | None = None
