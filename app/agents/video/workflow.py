from __future__ import annotations

import hashlib
from dataclasses import replace
import json
import os
from pathlib import Path
from typing import Any, Protocol

from app.agents.video.duration_policy import build_render_segments
from app.agents.video.models import VideoProject
from app.agents.video.planning import ScenarioOption, ScenarioPlanner, TopicScenarioPlan, create_topic_scenario_plan
from app.agents.video.production import write_video_project
from app.agents.video.voiceover import PiperVoiceoverProvider, VoiceoverProvider, probe_audio_duration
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
    voiceover_provider: "VoiceoverProvider | None" = None,
    voiceover_duration_probe: Any | None = None,
    voiceover_data_dir: Path | None = None,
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
    if voiceover_provider is not None and voiceover_data_dir is not None:
        raise ValueError("provide either voiceover_provider or voiceover_data_dir, not both")
    if voiceover_data_dir is not None:
        voiceover_provider = PiperVoiceoverProvider.from_data_dir(voiceover_data_dir)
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
    voiceover_files: dict[int, Path] | None = None
    if voiceover_provider is not None:
        from app.agents.video.voiceover import generate_voiceover_assets

        duration_probe = voiceover_duration_probe
        if duration_probe is None and isinstance(voiceover_provider, PiperVoiceoverProvider):
            duration_probe = probe_audio_duration
        generated = generate_voiceover_assets(
            project,
            voiceover_provider,
            output_dir / "voiceover_assets",
            duration_probe=duration_probe,
        )
        voiceover_files = {
            index: generated[f"scene_{index:03d}"]
            for index in range(1, len(project.selected_variant.scenes) + 1)
        }
    files = write_video_project(project, output_dir, voiceover_files)
    if voiceover_files:
        files["voiceover_manifest"] = output_dir / "voiceover_assets" / "voiceover_manifest.json"
    manifest = build_artifact_manifest(project, files, output_dir)
    manifest_path = output_dir / "artifact_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    files["manifest"] = manifest_path
    return project, files



def prepare_and_enqueue_selected_video(
    plan: TopicScenarioPlan,
    output_dir: Path,
    store: "RenderJobStore",
    *,
    job_id: str,
    option_index: int | None = None,
    language: str = "ru",
    fps: int = 30,
    width: int = 1920,
    height: int = 1080,
    output_settings: VideoOutputSettings | None = None,
    visual_style_id: str = "cinematic_3d",
    output_path: Path | str = Path("output/final.mp4"),
    voiceover_provider: "VoiceoverProvider | None" = None,
    voiceover_duration_probe: Any | None = None,
    voiceover_data_dir: Path | None = None,
) -> tuple[VideoProject, dict[str, Path], "RenderJob"]:
    """Compile the selected storyboard and enqueue it for the existing render worker.

    This is the first executable orchestration boundary from a selected scenario
    to the durable render queue. Rendering remains asynchronous and is performed
    only by run_next_render_job.
    """
    from app.agents.video.render_jobs import RenderJob, RenderJobStore
    from app.agents.video.render_queue_adapter import enqueue_video_project_render

    if not isinstance(store, RenderJobStore):
        raise TypeError("store must be a RenderJobStore")
    project, files = prepare_selected_video(
        plan,
        option_index,
        output_dir,
        language=language,
        fps=fps,
        width=width,
        height=height,
        output_settings=output_settings,
        visual_style_id=visual_style_id,
        **({"voiceover_provider": voiceover_provider} if voiceover_provider is not None else {}),
        **({"voiceover_duration_probe": voiceover_duration_probe} if voiceover_duration_probe is not None else {}),
        **({"voiceover_data_dir": voiceover_data_dir} if voiceover_data_dir is not None else {}),
    )
    job = enqueue_video_project_render(
        project,
        output_dir,
        store,
        job_id=job_id,
        output_path=output_path,
    )
    return project, files, job


def _aspect_ratio(width: int, height: int) -> str:
    from math import gcd
    divisor = gcd(width, height)
    return f"{width // divisor}:{height // divisor}"


def _hash_artifact_file(path: Path, root: Path) -> tuple[Path, str]:
    """Hash one generated artifact with bounded memory and mutation detection."""
    candidate = Path(path)
    if candidate.is_symlink():
        raise ValueError(f"artifact cannot be a symbolic link: {candidate}")
    resolved = candidate.resolve()
    try:
        relative = resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"artifact escapes project directory: {candidate}") from exc
    if not resolved.is_file():
        raise FileNotFoundError(f"generated artifact is missing: {candidate}")
    digest = hashlib.sha256()
    byte_count = 0
    with resolved.open("rb") as stream:
        before = os.fstat(stream.fileno())
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
            byte_count += len(chunk)
        after = os.fstat(stream.fileno())
    current = resolved.stat()
    if (
        byte_count <= 0
        or byte_count != before.st_size
        or before.st_size != after.st_size
        or before.st_mtime_ns != after.st_mtime_ns
        or current.st_size != after.st_size
        or current.st_mtime_ns != after.st_mtime_ns
    ):
        raise ValueError(f"artifact changed while its integrity hash was calculated: {candidate}")
    return relative, digest.hexdigest()


def build_artifact_manifest(
    project: VideoProject,
    files: dict[str, Path],
    output_dir: Path,
) -> dict[str, Any]:
    """Describe generated files and hashes; never imply that rendering occurred."""
    entries: dict[str, dict[str, str]] = {}
    root = output_dir.resolve()
    for role, path in files.items():
        relative, digest = _hash_artifact_file(path, root)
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
        "voiceover_status": "generated" if any(role.startswith("audio_") for role in files) else "not_generated",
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


class StoryboardPlanner(Protocol):
    """Provider contract for expanding one selected narrative concept into shots."""

    def generate_storyboard(self, scenario: ScenarioOption) -> ScenarioOption:
        ...


def generate_selected_storyboard(
    plan: TopicScenarioPlan,
    planner: StoryboardPlanner,
    option_index: int | None = None,
) -> TopicScenarioPlan:
    """Generate and attach a storyboard only to the selected narrative concept."""
    if not isinstance(plan, TopicScenarioPlan):
        raise TypeError("plan must be a TopicScenarioPlan")
    if option_index is None:
        option_index = plan.selected_option_index
    if option_index is None:
        raise RuntimeError("no scenario has been selected by the user")
    if not isinstance(option_index, int) or isinstance(option_index, bool):
        raise TypeError("option_index must be an integer")
    if not 0 <= option_index < len(plan.options):
        raise IndexError("selected scenario does not exist")
    if not callable(getattr(planner, "generate_storyboard", None)):
        raise TypeError("planner must implement generate_storyboard")
    source = plan.options[option_index]
    if source.has_storyboard:
        raise ValueError("selected scenario already has a storyboard")
    storyboard = planner.generate_storyboard(source)
    if not isinstance(storyboard, ScenarioOption):
        raise ValueError("storyboard planner returned an invalid scenario")
    if not storyboard.has_storyboard:
        raise ValueError("storyboard planner returned no typed scenes")
    if (
        storyboard.title != source.title
        or storyboard.script != source.script
        or storyboard.narration != source.narration
        or storyboard.target_duration_seconds != source.target_duration_seconds
    ):
        raise ValueError("storyboard planner changed the selected scenario's narrative contract")
    options = list(plan.options)
    options[option_index] = storyboard
    return replace(plan, options=tuple(options), selected_option_index=option_index)
