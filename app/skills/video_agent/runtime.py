from __future__ import annotations

from datetime import datetime, timezone
from math import gcd
import json
from pathlib import Path
from typing import Any

from app.core.engine_contracts import EngineHealth, EngineManifest, EngineState
from app.core.paths import get_data_dir
from app.agents.video.style_registry import StylePackRegistry
from app.skills.video_agent.engine import VideoEngine, VideoEngineError
from app.skills.video_agent.jobs import VideoRenderJobManager
from app.skills.video_agent.scenarios import VideoScenarioManager
from app.skills.video_agent.animation_codegen import VideoAnimationCodeGenerator
from app.agents.video.application import FirstRenderApplication


class VideoAgentEngine:
    """Lifecycle adapter and guarded project API for the local Video Agent."""

    CORE_CHECKS = ("source_repo", "node26", "ffmpeg", "ffprobe", "canvas", "ffmpeg_encoder_patch", "caption_disable_patch", "node_runtime", "ffmpeg_runtime", "ffprobe_runtime", "canvas_runtime", "video_encoder_available")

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
            version="0.8.1",
            runtime="python",
            capabilities=(
                "video.runtime_preflight", "video.guide", "video.project.create", "video.project.create_from_scenario", "video.project.write",
                "video.project.inspect", "video.project.list", "video.project.read", "video.render",
                "video.job.submit", "video.job.status", "video.job.cancel",
                "video.scenario.save", "video.scenario.inspect", "video.scenario.select", "video.scenario.validate",
                "video.animation.generate",
                "video.styles.list", "video.styles.get", "video.styles.install", "video.styles.remove",
                "video.output.configure",
                "video.first_render.plan", "video.first_render.select_and_enqueue",
                "video.first_render.enqueue_saved", "video.first_render.job_status",
                "video.first_render.retry",
                "video.first_render.run_next_job",
            ),
            optional=True,
            metadata={"renderer": "Remotion First Render + legacy explainer-video", "render_mode": "Node.js 26 permission sandbox"},
        )
        self._started = False
        self.jobs = VideoRenderJobManager(self, self.data_dir)
        self.scenarios = VideoScenarioManager(self.renderer)
        self.animation_codegen = VideoAnimationCodeGenerator(self.renderer, self.scenarios)
        self.style_registry = StylePackRegistry(self.data_dir / "video-style-packs")
        self.first_render = FirstRenderApplication(self.data_dir, self.workspace_dir, renderer=self.renderer)

    def set_workspace_dir(self, path: str | Path) -> Path:
        candidate = Path(path).expanduser().resolve()
        candidate.mkdir(parents=True, exist_ok=True)
        self.workspace_dir = candidate
        self.renderer.workspace_dir = candidate
        self.renderer.projects_dir = candidate / "videos"
        self.first_render.workspace_dir = candidate
        return candidate

    def create_first_render_plan(self, topic: str, model: str, **kwargs: Any) -> dict[str, Any]:
        """Create and persist three narrative concepts for the new First Render path."""
        return self.first_render.create_plan(topic, model, **kwargs)

    def select_first_render_scenario(
        self, plan_id: str, option_index: int, model: str, **kwargs: Any
    ) -> dict[str, Any]:
        """Persist the user's selection, generate its storyboard and enqueue a narrated render."""
        return self.first_render.select_and_enqueue(plan_id, option_index, model, **kwargs)

    def enqueue_saved_first_render(self, plan_id: str) -> dict[str, Any]:
        """Retry queue preparation from an already persisted storyboard without another LLM call."""
        return self.first_render.enqueue_saved_storyboard(plan_id)

    def list_first_render_jobs(self, *, status: str | None = None, limit: int = 50) -> dict[str, Any]:
        """List durable render history, including jobs restored after an app restart."""
        return self.first_render.list_jobs(status=status, limit=limit)

    def retry_first_render_job(self, job_id: str) -> dict[str, Any]:
        return self.first_render.retry_job(job_id)

    def first_render_job_status(self, job_id: str) -> dict[str, Any]:
        return self.first_render.job_status(job_id)

    def run_next_first_render_job(self):
        """Execute one queued Remotion render and validate its final media streams."""
        return self.first_render.run_next_job()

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
        style_id = kwargs.pop("style_id", None)
        style_version = kwargs.pop("style_version", None)
        selected_style = None
        if style_id is not None:
            pack = self.style_registry.get_pack(str(style_id), style_version)
            requested_ratio = kwargs.get("aspect_ratio", "9:16")
            if requested_ratio not in pack.supported_aspect_ratios:
                raise VideoEngineError(
                    f"Стиль {pack.style_id} не поддерживает формат {requested_ratio}."
                )
            kwargs["style"] = f"{pack.style.rendering_direction}; {pack.style.prompt_suffix}"
            selected_style = {
                "style_id": pack.style_id, "version": pack.version,
                "name_ru": pack.style.name_ru, "name_en": pack.style.name_en,
                "prompt_suffix": pack.style.prompt_suffix,
            }
        result = self.renderer.create_project(title, **kwargs)
        if selected_style is not None:
            result["selected_style"] = selected_style
            project_path = Path(result["project_path"])
            project_doc = project_path / "PROJECT.md"
            content = project_doc.read_text(encoding="utf-8")
            content += (
                f"\n## Selected style pack\n"
                f"- ID: {selected_style['style_id']}\n"
                f"- Version: {selected_style['version']}\n"
                f"- Prompt direction: {selected_style['prompt_suffix']}\n"
            )
            project_doc.write_text(content, encoding="utf-8")
            score_path = project_path / "score.json"
            score = json.loads(score_path.read_text(encoding="utf-8"))
            score["oleg_style"] = {"style_id": selected_style["style_id"], "version": selected_style["version"]}
            temporary = score_path.with_name("score.json.tmp")
            temporary.write_text(json.dumps(score, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temporary.replace(score_path)
        return result

    def create_project_from_scenario(
        self,
        title: str,
        scenario_payload: dict[str, Any],
        *,
        aspect_ratio: str = "9:16",
        resolution: str = "1080p",
        fps: int = 30,
        quality_preset: str = "high",
    ) -> dict[str, Any]:
        return self.renderer.create_project_from_scenario(
            title, scenario_payload, aspect_ratio=aspect_ratio,
            resolution=resolution, fps=fps, quality_preset=quality_preset,
        )

    def configure_output_settings(self, project_id: str, **kwargs: Any) -> dict[str, Any]:
        project = self.renderer._project_path(project_id)
        score_path = project / "score.json"
        if not score_path.is_file() or score_path.is_symlink():
            raise VideoEngineError("score.json проекта недоступен.")
        score = json.loads(score_path.read_text(encoding="utf-8"))
        selected = score.get("oleg_style")
        if isinstance(selected, dict):
            pack = self.style_registry.get_pack(selected.get("style_id", ""), selected.get("version"))
            current_size = score.get("size", "9:16")
            if isinstance(current_size, (list, tuple)) and len(current_size) == 2:
                width, height = current_size
                divisor = gcd(int(width), int(height)) if width and height else 1
                current_ratio = f"{int(width) // divisor}:{int(height) // divisor}"
            else:
                current_ratio = str(current_size)
            requested_ratio = kwargs.get("aspect_ratio", current_ratio)
            requested_resolution = kwargs.get("resolution", "1080p")
            requested_fps = kwargs.get("fps", 30)
            if requested_ratio not in pack.supported_aspect_ratios:
                raise VideoEngineError(f"Выбранный стиль {pack.style_id} не поддерживает формат {requested_ratio}.")
            if requested_resolution not in pack.supported_resolutions:
                raise VideoEngineError(f"Выбранный стиль {pack.style_id} не поддерживает разрешение {requested_resolution}.")
            if requested_fps not in pack.supported_fps:
                raise VideoEngineError(f"Выбранный стиль {pack.style_id} не поддерживает {requested_fps} FPS.")
        return self.renderer.configure_output_settings(project_id, **kwargs)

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
        result = self.renderer.render_project(
            project_id,
            quality=quality,
            generate_voice=generate_voice,
            progress_callback=progress_callback,
            cancel_event=cancel_event,
        )
        if quality == "final" and (
            result.get("quality") != "final" or result.get("quality_check_passed") is not True
        ):
            raise VideoEngineError(
                "Финальный рендер остановлен: визуальный QA не пройден; "
                "черновик не считается готовым финальным видео. "
                + str(result.get("quality_report") or result.get("message") or "")
            )
        return result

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

    def list_styles(self, *, category: str | None = None, tags: tuple[str, ...] = ()) -> dict[str, Any]:
        packs = self.style_registry.list_packs(category=category, tags=tags)
        return {"success": True, "styles": [pack.to_dict() for pack in packs]}

    def get_style(self, style_id: str, version: str | None = None) -> dict[str, Any]:
        pack = self.style_registry.get_pack(style_id, version)
        return {"success": True, "style": pack.to_dict(), "prompt_suffix": pack.style.prompt_suffix}

    def install_style_pack(self, source_dir: str | Path) -> dict[str, Any]:
        pack = self.style_registry.install_pack(Path(source_dir))
        return {"success": True, "style": pack.to_dict()}

    def remove_style_pack(self, style_id: str) -> dict[str, Any]:
        self.style_registry.remove_pack(style_id)
        return {"success": True, "style_id": style_id, "removed": True}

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
            allowed = {"title", "narration", "aspect_ratio", "target_duration", "style", "style_id", "style_version"}
            if set(arguments) - allowed or "title" not in arguments:
                raise ValueError("Invalid video.project.create arguments.")
            return self.create_project(**arguments)
        if capability == "video.project.create_from_scenario":
            allowed = {"title", "scenario", "aspect_ratio", "resolution", "fps", "quality_preset"}
            if set(arguments) - allowed or "scenario" not in arguments:
                raise ValueError("Invalid video.project.create_from_scenario arguments.")
            return self.create_project_from_scenario(
                str(arguments.get("title", "")), arguments["scenario"],
                aspect_ratio=arguments.get("aspect_ratio", "9:16"),
                resolution=arguments.get("resolution", "1080p"),
                fps=arguments.get("fps", 30),
                quality_preset=arguments.get("quality_preset", "high"),
            )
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
        if capability == "video.styles.list":
            if set(arguments) - {"category", "tags"}:
                raise ValueError("Invalid video.styles.list arguments.")
            return self.list_styles(category=arguments.get("category"), tags=tuple(arguments.get("tags", ())))
        if capability == "video.styles.get":
            if set(arguments) - {"style_id", "version"} or "style_id" not in arguments:
                raise ValueError("Invalid video.styles.get arguments.")
            return self.get_style(arguments["style_id"], arguments.get("version"))
        if capability == "video.styles.install":
            if set(arguments) != {"source_dir"}:
                raise ValueError("Invalid video.styles.install arguments.")
            return self.install_style_pack(arguments["source_dir"])
        if capability == "video.styles.remove":
            if set(arguments) != {"style_id"}:
                raise ValueError("Invalid video.styles.remove arguments.")
            return self.remove_style_pack(arguments["style_id"])
        if capability == "video.output.configure":
            allowed = {"project_id", "aspect_ratio", "resolution", "fps", "output_container", "quality_preset", "custom_width", "custom_height"}
            if set(arguments) - allowed or "project_id" not in arguments:
                raise ValueError("Invalid video.output.configure arguments.")
            project_id = arguments["project_id"]
            options = {key: value for key, value in arguments.items() if key != "project_id"}
            return self.configure_output_settings(project_id, **options)
        raise ValueError(f"Unsupported Video Agent capability: {capability}")

    def get_guide(self) -> dict[str, Any]:
        path = Path(__file__).resolve().parent / "SKILL.md"
        if not path.is_file():
            raise VideoEngineError("Video Agent guide is not packaged.")
        return {"success": True, "guide": path.read_text(encoding="utf-8"), "path": str(path)}
