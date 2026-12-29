from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from app.agents.video.application import FirstRenderApplication
from app.agents.video.models import SceneSpec
from app.agents.video.planning import ScenarioOption, TopicAnalysis
from app.skills.video_agent.engine import VideoEngine


class AcceptanceScenarioPlanner:
    """Deterministic planning fixture; runtime, Piper, Remotion and MP4 remain real."""

    def analyze_topic(self, theme: str) -> TopicAnalysis:
        return TopicAnalysis(
            theme=theme,
            objective="Verify the complete First Render execution path.",
            audience="Acceptance test",
            key_message="Oleg can create a narrated MP4 through the new render queue.",
            tone="Clear and concise",
            visual_style="Cinematic motion graphics",
            suggested_duration_seconds=8,
        )

    def generate_scenarios(self, analysis: TopicAnalysis) -> Sequence[ScenarioOption]:
        del analysis
        narration = "Олег создаёт видео с локальной озвучкой."
        values = (
            ("Cinematic", "cinematic", "Кинематографическая композиция"),
            ("Documentary", "documentary", "Документальная композиция"),
            ("Motion graphics", "motion graphics", "Графическая композиция"),
        )
        return tuple(
            ScenarioOption(
                title=title,
                premise=f"First Render acceptance: {title}",
                creative_direction=direction,
                audience="Acceptance test",
                script=narration,
                narration=narration,
                target_duration_seconds=8,
                hook="Проверка нового конвейера рендеринга.",
                key_points=("Сценарий", "Озвучка", "MP4"),
                ending="Рендер проверен.",
                music_mood="off",
            )
            for title, direction, _ in values
        )


class AcceptanceStoryboardPlanner:
    def generate_storyboard(self, scenario: ScenarioOption) -> ScenarioOption:
        return replace(
            scenario,
            scenes=(
                SceneSpec(
                    title="First Render acceptance",
                    visual_description="A clean cinematic title composition with layered motion graphics.",
                    narration=scenario.narration,
                    duration_seconds=8,
                    on_screen_text="FIRST RENDER · VERIFIED PIPELINE",
                    motion="slow zoom",
                    transition="fade",
                    composition="Centered title with clear visual hierarchy",
                    camera="Slow cinematic push-in",
                    shot_type="title card",
                    lighting="Soft studio lighting",
                    color_palette=("#101827", "#42D6B2", "#F5F7FA"),
                ),
            ),
        )


def _require_file(path: Path, label: str) -> None:
    if path.is_symlink() or not path.is_file() or path.stat().st_size <= 0:
        raise RuntimeError(f"Required {label} is missing, empty or unsafe: {path}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Render and ffprobe-verify a real narrated MP4 through FirstRenderApplication and the Remotion queue."
    )
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--data-dir", type=Path, default=None)
    args = parser.parse_args()

    local_app_data = os.environ.get("LOCALAPPDATA")
    if args.data_dir is not None:
        data_dir = args.data_dir.expanduser().resolve()
    elif local_app_data:
        data_dir = Path(local_app_data) / "OlegAssistant"
    else:
        parser.error("Set --data-dir or run this acceptance script on Windows with LOCALAPPDATA available.")

    if args.output_dir is not None:
        output_dir = args.output_dir.expanduser().resolve()
    elif local_app_data:
        stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
        output_dir = Path(local_app_data) / "OlegAssistant" / "acceptance" / "first-render" / stamp
    else:
        parser.error("Set --output-dir when LOCALAPPDATA is unavailable.")

    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "first-render-remotion-report.json"
    report: dict = {
        "status": "starting",
        "stage": "bootstrap",
        "renderer": "FirstRenderApplication / durable RenderJobStore / Remotion",
        "planner_mode": "deterministic acceptance fixture; actual local Piper synthesis and Remotion render",
        "repository_root": str(REPO_ROOT),
        "data_dir": str(data_dir),
        "output_dir": str(output_dir),
    }
    app: FirstRenderApplication | None = None

    def persist_report() -> None:
        report["report_path"] = str(report_path)
        temporary = report_path.with_name(report_path.name + ".tmp")
        temporary.write_text(
            json.dumps(report, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        temporary.replace(report_path)

    try:
        report["stage"] = "workspace"
        workspace = output_dir / "workspace"
        workspace.mkdir(parents=True, exist_ok=True)
        data_dir.mkdir(parents=True, exist_ok=True)

        report["stage"] = "runtime_resolution"
        runtime = VideoEngine(
            workspace_dir=workspace,
            data_dir=data_dir,
            project_root=REPO_ROOT,
            runtime_root=REPO_ROOT,
        )
        node = runtime.node
        ffmpeg_bin = runtime.ffmpeg_bin
        npm_cli = node.parent / "node_modules" / "npm" / "bin" / "npm-cli.js"
        npx_cli = node.parent / "node_modules" / "npm" / "bin" / "npx-cli.js"
        ffmpeg = ffmpeg_bin / "ffmpeg.exe"
        ffprobe = ffmpeg_bin / "ffprobe.exe"
        voice_python = runtime.video_python
        piper_model = data_dir / "models" / "piper" / "ru_RU-dmitri-medium.onnx"
        piper_config = piper_model.with_suffix(".onnx.json")
        report["runtime"] = {
            "node": str(node),
            "npm_cli": str(npm_cli),
            "npx_cli": str(npx_cli),
            "ffmpeg": str(ffmpeg),
            "ffprobe": str(ffprobe),
            "voice_python": str(voice_python),
            "piper_model": str(piper_model),
            "piper_config": str(piper_config),
        }
        for path, label in (
            (node, "Node.js 26 executable"),
            (npm_cli, "npm CLI"),
            (npx_cli, "npx CLI"),
            (ffmpeg, "FFmpeg executable"),
            (ffprobe, "FFprobe executable"),
            (voice_python, "isolated Video Agent Python"),
            (piper_model, "Piper Dmitri model"),
            (piper_config, "Piper model configuration"),
        ):
            _require_file(path, label)

        report["stage"] = "application_initialization"
        app = FirstRenderApplication(data_dir=data_dir, workspace_dir=workspace, renderer=runtime)

        report["stage"] = "scenario_planning"
        created = app.create_plan(
            "First Render narrated MP4 acceptance",
            "acceptance-fixture",
            planner=AcceptanceScenarioPlanner(),
        )
        if not created.get("success") or len(created.get("options", [])) != 3:
            raise RuntimeError("First Render did not persist exactly three scenario concepts.")
        report["plan_id"] = created["plan_id"]
        report["scenario_count"] = len(created["options"])
        report["plan_revision_before_selection"] = created["revision"]

        report["stage"] = "storyboard_and_piper_preparation"
        queued = app.select_and_enqueue(
            created["plan_id"],
            0,
            "acceptance-fixture",
            storyboard_planner=AcceptanceStoryboardPlanner(),
        )
        if not queued.get("success") or queued.get("job", {}).get("status") != "queued":
            raise RuntimeError("Selected storyboard was not persisted and queued.")
        report["selected_scenario"] = queued["selected_scenario"]["title"]
        report["scenario_revision_after_selection"] = queued["scenario_revision"]
        report["project_dir"] = queued["project_dir"]
        report["job_id"] = queued["job"]["job_id"]
        report["queued_job_status"] = queued["job"]["status"]
        report["generated_artifacts"] = queued["artifacts"]

        project_dir = Path(queued["project_dir"])
        manifest_path = project_dir / "artifact_manifest.json"
        voice_manifest_path = project_dir / "voiceover_assets" / "voiceover_manifest.json"
        subtitles_path = project_dir / "subtitles.srt"
        for path, label in (
            (manifest_path, "prepared artifact manifest"),
            (voice_manifest_path, "Piper voiceover manifest"),
            (subtitles_path, "SRT subtitle sidecar"),
            (project_dir / "public" / "audio" / "scene_001.wav", "Remotion narration asset"),
        ):
            _require_file(path, label)
        prepared_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        voice_manifest = json.loads(voice_manifest_path.read_text(encoding="utf-8"))
        report["prepared_manifest"] = prepared_manifest
        report["voiceover_manifest"] = voice_manifest

        report["stage"] = "remotion_render_and_ffprobe"
        worker_result = app.run_next_job()
        if worker_result is None:
            raise RuntimeError("The durable render queue contained no claimable job.")
        report["worker_job_status"] = worker_result.job.status
        if not worker_result.succeeded or worker_result.probe is None:
            raise RuntimeError(
                "First Render Remotion worker failed: "
                + str(worker_result.job.error or "no ffprobe verification result")
            )

        probe = worker_result.probe
        output_path = Path(worker_result.job.output_path)
        _require_file(output_path, "final Remotion MP4")
        if (probe.width, probe.height) != (1920, 1080):
            raise RuntimeError(f"First Render MVP requires 1920x1080; got {probe.width}x{probe.height}.")
        if abs(probe.frame_rate - 30.0) > 0.01:
            raise RuntimeError(f"First Render MVP requires 30 FPS; got {probe.frame_rate}.")
        if probe.video_codec.lower() != "h264":
            raise RuntimeError(f"First Render MVP requires H.264; got {probe.video_codec}.")
        if "mp4" not in probe.format_name.split(","):
            raise RuntimeError(f"First Render MVP requires an MP4 container; got {probe.format_name}.")
        if probe.audio_streams < 1:
            raise RuntimeError("Final Remotion MP4 has no audio stream.")
        if subtitles_path.stat().st_size > 0 and probe.subtitle_streams < 1:
            raise RuntimeError("Final Remotion MP4 has no embedded subtitle stream.")

        report["stage"] = "independent_artifact_verification"
        digest = hashlib.sha256()
        with output_path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        independent_sha256 = digest.hexdigest()
        final_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        final_artifact = final_manifest.get("artifacts", {}).get("final_video", {})
        verification = worker_result.job.verification or {}
        if final_manifest.get("render_status") != "completed" or final_manifest.get("production_status") != "rendered":
            raise RuntimeError("The durable artifact manifest was not finalized as rendered/completed.")
        if final_artifact.get("sha256") != verification.get("sha256"):
            raise RuntimeError("The artifact manifest SHA-256 does not match the render worker verification.")
        if independent_sha256 != verification.get("sha256"):
            raise RuntimeError("Independent MP4 SHA-256 does not match the worker and artifact manifest.")
        if voice_manifest.get("synchronization_status") != "measured_within_tolerance":
            raise RuntimeError("Piper narration duration was not measured within the storyboard tolerance.")

        report.update({
            "status": "verified",
            "stage": "complete",
            "video_path": str(output_path),
            "video_bytes": output_path.stat().st_size,
            "verification": verification,
            "independent_sha256": independent_sha256,
            "final_manifest": final_manifest,
            "ffprobe": {
                "duration_seconds": probe.duration_seconds,
                "resolution": f"{probe.width}x{probe.height}",
                "fps": probe.frame_rate,
                "video_codec": probe.video_codec,
                "format_name": probe.format_name,
                "audio_streams": probe.audio_streams,
                "subtitle_streams": probe.subtitle_streams,
            },
            "note": (
                "This report is written only after a real Piper synthesis, Remotion render, "
                "FFmpeg MP4 mux and render-worker ffprobe acceptance."
            ),
        })
    except Exception as exc:
        report["status"] = "failed"
        report["error"] = f"{type(exc).__name__}: {exc}"
        try:
            if app is not None:
                jobs = app.list_jobs(limit=10)
                report["recent_jobs"] = jobs.get("jobs", [])
        except Exception as history_error:
            report["history_error"] = str(history_error)

    try:
        persist_report()
    except Exception as report_error:
        print(f"CRITICAL: unable to persist First Render acceptance report {report_path}: {report_error}", file=sys.stderr)
        print(json.dumps(report, ensure_ascii=False, indent=2, default=str), file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return 0 if report["status"] == "verified" else 1

if __name__ == "__main__":
    raise SystemExit(main())
