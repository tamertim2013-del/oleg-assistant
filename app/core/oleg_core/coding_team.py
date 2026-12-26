from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import ClassVar

from .coding_agent import CodingAgent, CodingRunResult, CodingSessionState
from .model_runtime import ChatMessage, GenerationRequest, ModelRouter


@dataclass(frozen=True, slots=True)
class SpecialistReport:
    role: str
    text: str
    error: str | None = None


@dataclass(frozen=True, slots=True)
class CodingTeamResult:
    state: CodingSessionState
    plan: SpecialistReport
    exploration: SpecialistReport
    implementation: CodingRunResult
    review: SpecialistReport


class CodingTeam:
    """Coordinates specialist model passes around the tool-using implementation agent."""

    ROLE_PROMPTS: ClassVar[dict[str, str]] = {
        "architect": (
            "You are the software architect. Convert the task into a concise, ordered implementation plan. "
            "Identify likely files, interfaces, risks and acceptance criteria. Do not invent repository facts."
        ),
        "explorer": (
            "You are the codebase explorer. You receive only the supplied inventory, not direct filesystem tools. "
            "Identify likely modules, dependencies and tests from names alone. Never claim you read files or "
            "lack tools in the overall system; the implementation agent will inspect the workspace. "
            "Clearly label inferences and unknowns; do not invent file contents."
        ),
        "reviewer": (
            "You are an independent senior code reviewer. Review the task, specialist reports and verified "
            "tool transcript. Identify correctness, security, regression and missing-test risks. "
            "Return actionable findings grounded only in the supplied transcript. Do not claim a tool ran unless its "
            "successful result appears in the transcript. Do not claim tests passed unless a successful "
            "test command and output appear. Do not infer types unless explicit annotations are present. "
            "Return plain concise Markdown, not a JSON tool-call envelope."
        ),
    }

    def __init__(self, router: ModelRouter, coder: CodingAgent, *, capability: str = "coding") -> None:
        self.router = router
        self.coder = coder
        self.capability = capability

    async def _specialist(self, role: str, prompt: str, *, output_tokens: int = 900) -> SpecialistReport:
        try:
            response = await self.router.generate(GenerationRequest(
                capability=self.capability,
                messages=(ChatMessage("system", self.ROLE_PROMPTS[role]),
                          ChatMessage("user", prompt)),
                max_output_tokens=output_tokens,
                temperature=0.1,
                timeout_seconds=120,
                resource_priority=70,
            ))
            text = response.text.strip()
            return SpecialistReport(role, text or "No content returned.")
        except Exception as exc:  # noqa: BLE001 - isolate specialist failures
            return SpecialistReport(role, "", f"{type(exc).__name__}: {exc}")

    async def run(
        self, task: str, *, capabilities: frozenset[str], workspace_inventory: str
    ) -> CodingTeamResult:
        plan, exploration = await asyncio.gather(
            self._specialist("architect", task),
            self._specialist("explorer", f"Task: {task}\nWorkspace inventory:\n{workspace_inventory}"),
        )
        context = (
            f"Original task: {task}\n\nArchitect plan:\n{plan.text or plan.error}\n\n"
            f"Explorer report:\n{exploration.text or exploration.error}\n\n"
            "Implement the task using only the registered code tools. Follow the plan where appropriate, "
            "but verify repository facts yourself. Run checks and report exact results."
        )
        started = self.coder.start(context, capabilities=capabilities)
        implementation = await self.coder.run(started.session_id)
        session = self.coder.get_session(started.session_id)
        transcript = "\n".join(
            f"{message.role}: {message.content[:5000]}" for message in (session.messages[-18:] if session else [])
        )
        review = await self._specialist(
            "reviewer",
            f"Task: {task}\nPlan:\n{plan.text}\nExplorer:\n{exploration.text}\n"
            f"Implementation status: {implementation.state.value}\n"
            f"Implementation report: {implementation.text}\nTool transcript:\n{transcript}",
            output_tokens=1100,
        )
        state = implementation.state
        if state == CodingSessionState.COMPLETED and review.error:
            # A failed review model does not invalidate verified implementation.
            pass
        return CodingTeamResult(state, plan, exploration, implementation, review)
