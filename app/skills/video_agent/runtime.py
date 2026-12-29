from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.engine_contracts import EngineHealth, EngineManifest, EngineState
from app.core.paths import get_data_dir
from app.skills.video_agent.engine import VideoEngine, VideoEngineError
from app.skills.video_agent.jobs import VideoRenderJobManager
from app.skills.video_agent.scenarios import VideoScenarioManager
from app.skills.video_agent.animation_codegen import VideoAnimationCodeGenerator


class VideoAgentEngine:
    """Lifecycle adapter and guarded project API for the local Video Agent."""

    CORE_CHECKS = ("source_repo", "node26", "ffmpeg", "ffprobe", "canvas")

    def __init__(
        self,
        install_root: str | Path,
        workspace_dir: str | Path | None = None,
        data_dir: str | Path | None = None,
        runtime_root: str | Path | None = None,
    ) -> None:
        self.install_root = Path(install_root).expanduser().resolve()
        self.data_dir = Path(data_dir).expanduser().resolve() if data_dir else get_data_dir()
        self.workspace_dir = Path(workspace_dir).expanduser().resolve() if workspace_dir else self.data_dir / "workspace"
        resource_candidates = (self.install_root / "_internal", self.install_root)
        self.resource_root = next((root for root in resource_candidates if (root / "third_party" / "explainer-video" / "skills" / "make" / "scripts" / "film" / "film.mjs").is_file()), self.install_root)
        self.renderer = VideoEngine(
            self.workspace_dir, self.data_dir, self.resource_root,
            Path(runtime_root).expanduser().resolve() if runtime_root else None,
        )
        self.manifest = EngineManifest(
            name="video-agent",
            version="0.7.0",
            runtime="python",
            capabilities=(
                "video.runtime_preflight", "video.guide", "video.project.create", "video.project.write",
                "video.project.inspect", "video.project.list", "video.project.read", "video.render",
                "video.job.submit", "video.job.status", "video.job.cancel",
                "video.scenario.save", "video.scenario.inspect", "video.scenario.select", "video.scenario.validate",
                "video.animation.generate",
            ),
            optional=True,
            metadata={"renderer": "blen-labs/explainer-video", "render_mode": "Node.js 26 permission sandbox"},
        )
        self._started = False
        self.jobs = VideoRenderJobManager(self, self.data_dir)
        self.scenarios = VideoScenarioManager(self.renderer)
        self.animation_codegen = VideoAnimationCodeGenerator(self.renderer, self.scenarios)

    def set_workspace_dir(self, path: str | Path) -> Path:
        candidate = Path(path).expanduser().resolve()
        candidate.mkdir(parents=True, exist_ok=True)
        self.workspace_dir = candidate
        self.renderer.workspace_dir = candidate
        self.renderer.projects_dir = candidate / "videos"
        return candidate

    def status(self) -> dict[str, Any]:
        return self.renderer.status()

    def start(self) -> None:
        status = self.status()
        missing = [key for key in self.CORE_CHECKS if not status["checks"].get(key, False)]
        if missing:
            self._started = False
            raise RuntimeError("Video runtime is incomplete: " + ", ".join(missing))
        self._started = True

    def stop(self) -> None:
        self._started = False

    def health(self) -> EngineHealth:
        status = self.status()
        ready = all(status["checks"].get(key, False) for key in self.CORE_CHECKS)
        return EngineHealth(
            state=EngineState.RUNNING if ready else EngineState.DEGRADED,
            checked_at=datetime.now(timezone.utc).isoformat(),
            message="" if ready else str(status.get("message") or "Video runtime is not ready."),
            details=status,
        )

    def create_project(self, title: str, **kwargs: Any) -> dict[str, Any]:
        return self.renderer.create_project(title, **kwargs)

    def write_project_file(self, project_id: str, file_name: str, content: str) -> dict[str, Any]:
        return self.renderer.write_project_file(project_id, file_name, content)

    def read_project_file(self, project_id: str, file_name: str) -> dict[str, Any]:
        return self.renderer.read_project_file(project_id, file_name)

    def render_project(
        self,
        project_id: str,
        *,
        quality: str = "final",
        generate_voice: bool = True,
        progress_callback: Any = None,
        cancel_event: Any = None,
    ) -> dict[str, Any]:
        status = self.status()
        missing = [key for key in self.CORE_CHECKS if not status["checks"].get(key, False)]
        if missing:
            raise VideoEngineError("Video runtime is incomplete: " + ", ".join(missing))
        return self.renderer.render_project(
            project_id,
            quality=quality,
            generate_voice=generate_voice,
            progress_callback=progress_callback,
            cancel_event=cancel_event,
        )

    def submit_render_job(
        self, project_id: str, *, quality: str = "final", generate_voice: bool = True,
    ) -> dict[str, Any]:
        if not self._started:
            raise RuntimeError("Video Agent lifecycle is not running.")
        return self.jobs.submit(project_id, quality=quality, generate_voice=generate_voice)

    def render_job_status(self, job_id: str) -> dict[str, Any]:
        return self.jobs.status(job_id)

    def cancel_render_job(self, job_id: str) -> dict[str, Any]:
        return self.jobs.cancel(job_id)

    def save_scenarios(self, project_id: str, package: Any) -> dict[str, Any]:
        return self.scenarios.save(project_id, package)

    def inspect_scenarios(self, project_id: str) -> dict[str, Any]:
        return self.scenarios.inspect(project_id)

    def select_scenario(self, project_id: str, scenario_id: str) -> dict[str, Any]:
        return self.scenarios.select(project_id, scenario_id)

    def validate_scenario(self, project_id: str) -> dict[str, Any]:
        return self.scenarios.validate(project_id)

    def generate_animation_code(self, project_id: str) -> dict[str, Any]:
        return self.animation_codegen.generate(project_id)

    def inspect_project(self, project_id: str) -> dict[str, Any]:
        result = self.renderer.inspect_project(project_id)
        result["scenario_workflow"] = self.scenarios.inspect(project_id)
        result["scenario_validation"] = self.scenarios.validate(project_id)
        return result

    def list_projects(self, limit: int = 30) -> dict[str, Any]:
        return self.renderer.list_projects(limit)

    def invoke(
        self,
        capability: str,
        arguments: dict[str, Any],
        *,
        request_id: str,
        correlation_id: str,
    ) -> dict[str, Any]:
        """Execute one manifest-declared capability through the Core gateway."""
        if not isinstance(arguments, dict):
            raise TypeError("Worker arguments must be an object.")
        # IDs are accepted by every adapter so process transports can preserve
        # trace identity; this in-process renderer currently records them at the gateway.
        if not request_id or len(request_id) > 128 or len(correlation_id) > 128:
            raise ValueError("Invalid worker trace identifiers.")

        if capability == "video.runtime_preflight":
            if arguments:
                raise ValueError("video.runtime_preflight accepts no arguments.")
            return self.health().to_dict()
        if capability == "video.guide":
            if arguments:
                raise ValueError("video.guide accepts no arguments.")
            return self.get_guide()
        if capability == "video.project.create":
            allowed = {"title", "narration", "aspect_ratio", "target_duration", "style"}
            if set(arguments) - allowed or "title" not in arguments:
                raise ValueError("Invalid video.project.create arguments.")
            return self.create_project(**arguments)
        if capability == "video.scenario.save":
            if set(arguments) != {"project_id", "package"}:
                raise ValueError("Invalid video.scenario.save arguments.")
            return self.save_scenarios(arguments["project_id"], arguments["package"])
        if capability == "video.scenario.inspect":
            if set(arguments) != {"project_id"}:
                raise ValueError("Invalid video.scenario.inspect arguments.")
            return self.inspect_scenarios(arguments["project_id"])
        if capability == "video.scenario.select":
            if set(arguments) != {"project_id", "scenario_id"}:
                raise ValueError("Invalid video.scenario.select arguments.")
            return self.select_scenario(arguments["project_id"], arguments["scenario_id"])
        if capability == "video.scenario.validate":
            if set(arguments) != {"project_id"}:
                raise ValueError("Invalid video.scenario.validate arguments.")
            return self.validate_scenario(arguments["project_id"])
        if capability == "video.animation.generate":
            if set(arguments) != {"project_id"}:
                raise ValueError("Invalid video.animation.generate arguments.")
            return self.generate_animation_code(arguments["project_id"])
        if capability == "video.project.read":
            if set(arguments) != {"project_id", "file_name"}:
                raise ValueError("Invalid video.project.read arguments.")
            return self.read_project_file(arguments["project_id"], arguments["file_name"])
        if capability == "video.project.write":
            if set(arguments) != {"project_id", "file_name", "content"}:
                raise ValueError("Invalid video.project.write arguments.")
            return self.write_project_file(
                arguments["project_id"], arguments["file_name"], arguments["content"],
            )
        if capability == "video.render":
            if set(arguments) - {"project_id", "quality", "generate_voice"} or "project_id" not in arguments:
                raise ValueError("Invalid video.render arguments.")
            if not self._started:
                raise RuntimeError("Video Agent lifecycle is not running.")
            return self.render_project(
                arguments["project_id"],
                quality=arguments.get("quality", "final"),
                generate_voice=arguments.get("generate_voice", True),
            )
        if capability == "video.job.submit":
            if set(arguments) - {"project_id", "quality", "generate_voice"} or "project_id" not in arguments:
                raise ValueError("Invalid video.job.submit arguments.")
            return self.submit_render_job(
                arguments["project_id"],
                quality=arguments.get("quality", "final"),
                generate_voice=arguments.get("generate_voice", True),
            )
        if capability == "video.job.status":
            if set(arguments) != {"job_id"}:
                raise ValueError("Invalid video.job.status arguments.")
            return self.render_job_status(arguments["job_id"])
        if capability == "video.job.cancel":
            if set(arguments) != {"job_id"}:
                raise ValueError("Invalid video.job.cancel arguments.")
            return self.cancel_render_job(arguments["job_id"])
        if capability == "video.project.inspect":
            if set(arguments) != {"project_id"}:
                raise ValueError("Invalid video.project.inspect arguments.")
            return self.inspect_project(arguments["project_id"])
        if capability == "video.project.list":
            if set(arguments) - {"limit"}:
                raise ValueError("Invalid video.project.list arguments.")
            return self.list_projects(arguments.get("limit", 30))
        raise ValueError(f"Unsupported Video Agent capability: {capability}")

    def get_guide(self) -> dict[str, Any]:
        path = Path(__file__).resolve().parent / "SKILL.md"
        if not path.is_file():
            raise VideoEngineError("Video Agent guide is not packaged.")
        return {"success": True, "guide": path.read_text(encoding="utf-8"), "path": str(path)}
