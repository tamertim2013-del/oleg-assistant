from __future__ import annotations

import asyncio
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.core.oleg_core.coding_agent import CodingSessionState
from app.core.oleg_core.developer_runtime import DeveloperRuntime
from app.core.oleg_core.model_runtime import ModelProfile, ModelRouter, OllamaProvider


def create_developer_runtime(workspace: str | Path, model: str) -> DeveloperRuntime:
    """Create a project-scoped coding runtime backed by the local Ollama model."""
    provider = OllamaProvider()
    candidates = (
        ModelProfile(
            name="qwen35-coder-balanced",
            model="qwen3.5:4b",
            capabilities=frozenset({"coding", "code", "reasoning", "analysis", "general"}),
            priority=10, context_window=8192, max_output_tokens=2200,
            temperature=0.1, quality_score=0.84, speed_score=0.62,
        ),
        ModelProfile(
            name="qwen35-coder-fast",
            model="qwen3.5:2b",
            capabilities=frozenset({"coding", "code", "reasoning", "analysis", "general"}),
            priority=20, context_window=8192, max_output_tokens=1800,
            temperature=0.1, quality_score=0.68, speed_score=0.86,
        ),
        ModelProfile(
            name=f"selected-local-{model.replace(':', '-')}",
            model=model,
            capabilities=frozenset({"coding", "code", "reasoning", "analysis", "general"}),
            priority=30, context_window=8192, max_output_tokens=2000,
            temperature=0.1, quality_score=0.72, speed_score=0.65,
        ),
    )
    return DeveloperRuntime.create(
        Path(workspace),
        ModelRouter(provider, candidates),
        max_steps=32,
        output_tokens=2200,
    )


def run_developer_task(runtime: DeveloperRuntime, task: str) -> str:
    result = asyncio.run(runtime.run_task(task, capabilities=frozenset({"code.read", "code.write", "code.check", "git.read", "git.write"})))
    implementation = result.implementation
    payload: dict[str, Any] = {
        "state": result.state.value,
        "plan": asdict(result.plan),
        "exploration": asdict(result.exploration),
        "implementation": asdict(implementation),
        "review": asdict(result.review),
        "pending_approval": implementation.state == CodingSessionState.WAITING_APPROVAL,
        "session_id": implementation.session_id,
        "pending_tool": implementation.pending_tool,
        "pending_arguments": implementation.pending_arguments,
    }
    return json.dumps(payload, ensure_ascii=False, default=str, indent=2)


def resume_developer_task(runtime: DeveloperRuntime, session_id: str, approved: bool) -> str:
    result = asyncio.run(runtime.coder.resume_after_approval(session_id, approved=approved))
    payload = {
        "state": result.state.value,
        "implementation": asdict(result),
        "pending_approval": result.state == CodingSessionState.WAITING_APPROVAL,
        "session_id": result.session_id,
        "pending_tool": result.pending_tool,
        "pending_arguments": result.pending_arguments,
    }
    return json.dumps(payload, ensure_ascii=False, default=str, indent=2)
