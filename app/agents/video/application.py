from __future__ import annotations

from pathlib import Path
from uuid import uuid4
from typing import Any

from app.agents.video.ollama_planner import OllamaScenarioPlanner
from app.agents.video.ollama_storyboard_planner import OllamaStoryboardPlanner
from app.agents.video.planning import TopicScenarioPlan, select_scenario_option
from app.agents.video.render_jobs import RenderJobStore
from app.agents.video.render_worker import run_next_render_job
from app.agents.video.scenario_store import ScenarioPlanStore
from app.agents.video.workflow import (
    generate_selected_storyboard,
    prepare_and_enqueue_selected_video,
    plan_video_from_topic,
)


class FirstRenderApplication:
    """Application facade for the new persisted scenario → storyboard → render queue path."""

    def __init__(self, data_dir: Path, workspace_dir: Path) -> None:
        self.data_dir = Path(data_dir).expanduser().resolve()
        self.workspace_dir = Path(workspace_dir).expanduser().resolve()
        self.plan_store = ScenarioPlanStore(self.data_dir / "video-agent-scenarios")
        self.render_store = RenderJobStore(self.data_dir / "video-agent-render-queue")

    def create_plan(
        self,
        topic: str,
        model: str,
        *,
        context_tokens: int = 8192,
        output_tokens: int = 4096,
        planner: Any | None = None,
    ) -> dict[str, Any]:
        selected_planner = planner or OllamaScenarioPlanner(
            model, context_tokens=context_tokens, output_tokens=output_tokens
        )
        plan = plan_video_from_topic(topic, selected_planner)
        plan_id = uuid4().hex
        revision = self.plan_store.save(plan_id, plan, expected_revision=0)
        return {
            "success": True,
            "plan_id": plan_id,
            "revision": revision,
            "analysis": plan.analysis.__dict__ if hasattr(plan.analysis, "__dict__") else {
                name: getattr(plan.analysis, name)
                for name in plan.analysis.__dataclass_fields__
            },
            "options": [
                {
                    name: getattr(option, name)
                    for name in option.__dataclass_fields__
                }
                for option in plan.options
            ],
        }

    def select_and_enqueue(
        self,
        plan_id: str,
        option_index: int,
        model: str,
        *,
        context_tokens: int = 8192,
        output_tokens: int = 4096,
        storyboard_planner: Any | None = None,
    ) -> dict[str, Any]:
        revision = self.plan_store.current_revision(plan_id)
        plan = self.plan_store.load(plan_id, revision=revision)
        selected = select_scenario_option(plan, option_index)
        planner = storyboard_planner or OllamaStoryboardPlanner(
            model, context_tokens=context_tokens, output_tokens=output_tokens
        )
        storyboard_plan = generate_selected_storyboard(selected, planner, option_index)
        saved_revision = self.plan_store.save(
            plan_id, storyboard_plan, expected_revision=revision
        )
        result = self.enqueue_saved_storyboard(plan_id)
        result["scenario_revision"] = saved_revision
        return result

    def enqueue_saved_storyboard(self, plan_id: str) -> dict[str, Any]:
        plan = self.plan_store.load(plan_id)
        option_index = plan.selected_option_index
        if option_index is None:
            raise RuntimeError("No scenario has been selected.")
        if not plan.options[option_index].has_storyboard:
            raise RuntimeError("The selected scenario has no saved storyboard yet.")

        project_dir = self.workspace_dir / "videos" / "first-render" / plan_id
        project_dir.mkdir(parents=True, exist_ok=True)
        job_id = "vr-" + uuid4().hex
        project, files, job = prepare_and_enqueue_selected_video(
            plan,
            project_dir,
            self.render_store,
            job_id=job_id,
            option_index=option_index,
            voiceover_data_dir=self.data_dir,
            output_path=Path("output") / "final.mp4",
        )
        return {
            "success": True,
            "plan_id": plan_id,
            "scenario_revision": self.plan_store.current_revision(plan_id),
            "project_id": project.project_id,
            "project_dir": str(project_dir),
            "job": {
                "job_id": job.job_id,
                "status": job.status,
                "attempts": job.attempts,
                "output_path": job.output_path,
            },
            "artifacts": {key: str(path) for key, path in files.items()},
        }

    def job_status(self, job_id: str) -> dict[str, Any]:
        job = self.render_store.get(job_id)
        return {
            "job_id": job.job_id,
            "status": job.status,
            "attempts": job.attempts,
            "output_path": job.output_path,
            "error": job.error,
        }

    def run_next_job(self):
        return run_next_render_job(self.render_store)
