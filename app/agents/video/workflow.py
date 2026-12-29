from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from app.agents.video.duration_policy import build_render_segments
from app.agents.video.models import VideoProject
from app.agents.video.planning import ScenarioPlanner, TopicScenarioPlan, create_topic_scenario_plan
from app.agents.video.production import write_video_project
from app.agents.video.visual_style import VideoOutputSettings


def plan_video_from_topic(theme: str, planner: ScenarioPlanner) -> TopicScenarioPlan:
    """Analyze a topic and return narrative alternatives; this stage never renders or bills."""
    return create_topic_scenario_plan(theme, planner)


def prepare_selected_video(
    plan: TopicScenarioPlan,
    option_index: int | None = None,
    output_dir: Path | None = None,
    *,
    language: str = "ru",
    fps: int = 30,
    width: int = 1920,
    height: int = 1080,
    output_settings: VideoOutputSettings | None = None,
    visual_style_id: str = "cinematic_3d",
) -> tuple[VideoProject, dict[str, Path]]:
    """Compile a selected concept only after a storyboard has been attached."""
    if output_dir is None:
        raise ValueError("output_dir is required")
    if option_index is None:
        option_index = plan.selected_option_index
        if option_index is None:
            raise RuntimeError("no scenario has been selected by the user")
    if not isinstance(option_index, int) or isinstance(option_index, bool):
        raise TypeError("option_index must be an integer")
    if not 0 <= option_index < len(plan.options):
        raise IndexError("selected scenario does not exist")
    option = plan.options[option_index]
    if not option.has_storyboard:
        raise RuntimeError("storyboard stage is not complete; selected scenario cannot be compiled yet")
    if output_settings is not None:
        fps = output_settings.fps
        width = output_settings.width
        height = output_settings.height
    if not visual_style_id.strip():
        raise ValueError("visual_style_id cannot be empty")
    project = VideoProject(
        theme=plan.analysis.theme,
        selected_variant=option.to_storyboard_variant(),
        language=language,
        fps=fps,
        width=width,
        height=height,
        visual_style_id=visual_style_id,
        output_resolution=output_settings.resolution.value if output_settings is not None else "custom",
    )
    files = write_video_project(project, output_dir)
    manifest = build_artifact_manifest(project, files, output_dir)
    manifest_path = output_dir / "artifact_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    files["manifest"] = manifest_path
    return project, files


def _aspect_ratio(width: int, height: int) -> str:
    from math import gcd
    divisor = gcd(width, height)
    return f"{width // divisor}:{height // divisor}"


def build_artifact_manifest(
    project: VideoProject,
    files: dict[str, Path],
    output_dir: Path,
) -> dict[str, Any]:
    """Describe generated files and hashes; never imply that rendering occurred."""
    entries: dict[str, dict[str, str]] = {}
    root = output_dir.resolve()
    for role, path in files.items():
        resolved = path.resolve()
        try:
            relative = resolved.relative_to(root)
        except ValueError as exc:
            raise ValueError(f"artifact escapes project directory: {path}") from exc
        if not resolved.is_file():
            raise FileNotFoundError(f"generated artifact is missing: {path}")
        digest = hashlib.sha256(resolved.read_bytes()).hexdigest()
        entries[role] = {"path": relative.as_posix(), "sha256": digest}
    segments = build_render_segments(project.duration_seconds)
    return {
        "schema_version": 1,
        "project_id": project.project_id,
        "theme": project.theme,
        "selected_scenario": project.selected_variant.title,
        "duration_seconds": project.duration_seconds,
        "fps": project.fps,
        "width": project.width,
        "height": project.height,
        "visual_style_id": project.visual_style_id,
        "output_resolution": project.output_resolution,
        "aspect_ratio": _aspect_ratio(project.width, project.height),
        "render_segments": [
            {
                "index": segment.index,
                "start_seconds": segment.start_seconds,
                "end_seconds": segment.end_seconds,
                "duration_seconds": segment.duration_seconds,
            }
            for segment in segments
        ],
        "production_status": "source_prepared",
        "voiceover_status": "not_generated",
        "render_status": "not_rendered",
        "artifacts": entries,
    }


def plan_video_with_local_ollama(
    theme: str,
    model: str,
    *,
    client: Any | None = None,
) -> TopicScenarioPlan:
    """Convenience entry point for local topic analysis and scenario writing."""
    from app.agents.video.ollama_planner import OllamaScenarioPlanner

    return plan_video_from_topic(theme, OllamaScenarioPlanner(model, client=client))
