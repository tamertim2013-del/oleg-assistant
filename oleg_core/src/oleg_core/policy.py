from __future__ import annotations
from dataclasses import dataclass
from .models import ActionRisk, ToolSpec

@dataclass(frozen=True, slots=True)
class PolicyRequest:
    tool: ToolSpec
    granted_capabilities: frozenset[str]
    approval_granted: bool = False
    workspace_only: bool = True

@dataclass(frozen=True, slots=True)
class PolicyVerdict:
    allowed: bool
    requires_approval: bool
    reason: str

class PolicyEngine:
    """Fail-closed policy evaluator; capabilities and approvals are never implicit."""
    def evaluate(self, request: PolicyRequest) -> PolicyVerdict:
        tool = request.tool
        if not tool.name.strip() or not tool.capability.strip():
            return PolicyVerdict(False, False, "Tool identity and capability must be explicit")
        if tool.timeout_seconds <= 0:
            return PolicyVerdict(False, False, "Tool timeout must be positive")
        if tool.capability not in request.granted_capabilities:
            return PolicyVerdict(False, False, f"Missing capability: {tool.capability}")
        needs_approval = tool.requires_approval or tool.risk in {ActionRisk.EXTERNAL, ActionRisk.DESTRUCTIVE}
        if tool.risk == ActionRisk.WRITE and not request.workspace_only:
            needs_approval = True
        if needs_approval and not request.approval_granted:
            return PolicyVerdict(False, True, "Explicit user approval is required")
        return PolicyVerdict(True, False, "Allowed by explicit capability and risk policy")
