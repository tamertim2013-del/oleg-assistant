from __future__ import annotations

import json
from datetime import datetime, timezone
from math import gcd
from pathlib import Path
from typing import Any

from app.core.engine_contracts import EngineHealth, EngineManifest, EngineState
from app.core.paths import get_data_dir
from app.agents.video.style_registry import StylePackRegistry
from app.skills.video_agent.engine import VideoEngine, VideoEngineError


class VideoAgentEngine:
    """Lifecycle adapter and guarded project API for the local Video Agent."""

    CORE_CHECKS = ("source_repo", "node26", "ffmpeg", "ffprobe", "canvas", "ffmpeg_encoder_patch", "caption_disable_patch")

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
            version="0.2.0",
            runtime="python",
            capabilities=(
                "video.runtime_preflight", "video.project.create", "video.project.write",
                "video.project.inspect", "video.project.list", "video.render",
                "video.styles.list", "video.styles.get", "video.styles.install", "video.styles.remove",
                "video.output.configure",
            ),
            optional=True,
            metadata={"renderer": "blen-labs/explainer-video", "render_mode": "Node.js 26 permission sandbox"},
        )
        self.style_registry = StylePackRegistry(self.data_dir / "video-style-packs")
        self._started = False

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
            kwargs["style"] = (
                f"{pack.style.rendering_direction}; {pack.style.prompt_suffix}"
            )
            selected_style = {
                "style_id": pack.style_id,
                "version": pack.version,
                "name_ru": pack.style.name_ru,
                "name_en": pack.style.name_en,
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
            score["oleg_style"] = {
                "style_id": selected_style["style_id"],
                "version": selected_style["version"],
            }
            temporary = score_path.with_name("score.json.tmp")
            temporary.write_text(json.dumps(score, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temporary.replace(score_path)
        return result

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
                raise VideoEngineError(
                    f"Выбранный стиль {pack.style_id} не поддерживает формат {requested_ratio}."
                )
            if requested_resolution not in pack.supported_resolutions:
                raise VideoEngineError(
                    f"Выбранный стиль {pack.style_id} не поддерживает разрешение {requested_resolution}."
                )
            if requested_fps not in pack.supported_fps:
                raise VideoEngineError(
                    f"Выбранный стиль {pack.style_id} не поддерживает {requested_fps} FPS."
                )
        return self.renderer.configure_output_settings(project_id, **kwargs)

    def write_project_file(self, project_id: str, file_name: str, content: str) -> dict[str, Any]:
        return self.renderer.write_project_file(project_id, file_name, content)

    def render_project(self, project_id: str, *, quality: str = "final", generate_voice: bool = True) -> dict[str, Any]:
        status = self.status()
        missing = [key for key in self.CORE_CHECKS if not status["checks"].get(key, False)]
        if missing:
            raise VideoEngineError("Video runtime is incomplete: " + ", ".join(missing))
        result = self.renderer.render_project(project_id, quality=quality, generate_voice=generate_voice)
        # A requested final render must never be reported as successful after a QA downgrade.
        if quality == "final" and (
            result.get("quality") != "final" or result.get("quality_check_passed") is not True
        ):
            raise VideoEngineError(
                "Финальный рендер остановлен: визуальный QA не пройден; "
                "черновик не считается готовым финальным видео. "
                + str(result.get("quality_report") or result.get("message") or "")
            )
        return result

    def inspect_project(self, project_id: str) -> dict[str, Any]:
        return self.renderer.inspect_project(project_id)

    def list_projects(self, limit: int = 30) -> dict[str, Any]:
        return self.renderer.list_projects(limit)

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

    def get_guide(self) -> dict[str, Any]:
        path = Path(__file__).resolve().parent / "SKILL.md"
        if not path.is_file():
            raise VideoEngineError("Video Agent guide is not packaged.")
        return {"success": True, "guide": path.read_text(encoding="utf-8"), "path": str(path)}
