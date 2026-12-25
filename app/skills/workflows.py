from __future__ import annotations
from dataclasses import dataclass

@dataclass(frozen=True)
class WorkflowStep:
    skill_id: str
    action: str
    requires_approval: bool = False

CONTENT_FACTORY = (
    WorkflowStep("yt-dlp", "download_source"),
    WorkflowStep("autoclip", "create_short_clips"),
    WorkflowStep("postiz", "prepare_drafts"),
    WorkflowStep("postiz", "publish", True),
)

class WorkflowPlanner:
    """Produces a transparent plan; execution requires adapters and approval gates."""
    def preview(self, steps=CONTENT_FACTORY) -> list[dict]:
        return [{"number": i + 1, "skill": s.skill_id, "action": s.action,
                 "approval_required": s.requires_approval} for i, s in enumerate(steps)]
