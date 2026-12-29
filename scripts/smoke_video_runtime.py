from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMPORT_ROOT = Path(os.environ.get("OLEG_VIDEO_PROJECT_ROOT", str(ROOT))).expanduser().resolve()
sys.path.insert(0, str(IMPORT_ROOT))
if IMPORT_ROOT != ROOT:
    sys.path.insert(1, str(ROOT))
os.environ.setdefault("MOTION_BLUR", "0")

from app.skills.video_agent.engine import VideoEngine  # noqa: E402
from app.skills.video_agent.scenarios import VideoScenarioManager  # noqa: E402
from app.skills.video_agent.animation_codegen import VideoAnimationCodeGenerator  # noqa: E402


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="oleg-video-runtime-smoke-"))
    project_root = Path(os.environ.get("OLEG_VIDEO_PROJECT_ROOT", str(ROOT))).resolve()
    runtime_root = Path(os.environ.get("OLEG_VIDEO_RUNTIME_ROOT", str(project_root))).resolve()
    engine = VideoEngine(
        work / "workspace",
        work / "data",
        project_root=project_root,
        runtime_root=runtime_root,
    )
    status = engine.status()
    if not status["ready_for_silent_video"]:
        raise RuntimeError(f"Video runtime is incomplete: {json.dumps(status['checks'], ensure_ascii=False)}")

    project = engine.create_project(
        "CI Video Runtime Smoke",
        narration="",
        aspect_ratio="16:9",
        target_duration=2,
    )
    scenarios = VideoScenarioManager(engine)
    package = {
        "version": "1.0",
        "options": [
            {
                "id": "smoke-data",
                "title": "Data reveal",
                "hook": "A simple visual reveal",
                "summary": "A short silent motion-graphics smoke scenario.",
                "audience": "Build verification",
                "narration": "",
                "visual_direction": "Clean high-contrast motion graphics",
                "scenes": [
                    {
                        "id": "smoke-data-open", "duration_seconds": 1, "narration": "",
                        "visual": "A data chart grows into a clear result.",
                        "camera": "slow push in from left", "on_screen_text": "Data in motion",
                        "sound": "silent smoke test",
                    },
                    {
                        "id": "smoke-data-result", "duration_seconds": 1, "narration": "",
                        "visual": "A city skyline rises from the finished chart.",
                        "camera": "zoom out and pan right", "on_screen_text": "Result",
                        "sound": "silent smoke test",
                    },
                ],
            },
            {
                "id": "smoke-nature",
                "title": "Nature reveal",
                "hook": "A second independent concept",
                "summary": "A second option verifies selection gating.",
                "audience": "Build verification",
                "narration": "",
                "visual_direction": "Natural forms",
                "scenes": [
                    {
                        "id": "smoke-nature-open", "duration_seconds": 1, "narration": "",
                        "visual": "A forest grows beside a river.",
                        "camera": "slow push in", "on_screen_text": "Growth",
                        "sound": "silent smoke test",
                    },
                    {
                        "id": "smoke-nature-result", "duration_seconds": 1, "narration": "",
                        "visual": "The river flows into a wide landscape.",
                        "camera": "pan right", "on_screen_text": "Flow",
                        "sound": "silent smoke test",
                    },
                ],
            },
        ],
    }
    scenarios.save(project["project_id"], package)
    scenarios.select(project["project_id"], "smoke-data")
    validation = scenarios.validate(project["project_id"])
    if validation.get("ready") is not True:
        raise RuntimeError(f"Scenario validation failed: {json.dumps(validation, ensure_ascii=False)}")
    generated = VideoAnimationCodeGenerator(engine, scenarios).generate(project["project_id"])
    result = engine.render_project(
        project["project_id"],
        quality="draft",
        generate_voice=False,
    )
    video = Path(result["video_path"])
    if not video.is_file() or video.stat().st_size < 2048:
        raise RuntimeError("Video runtime smoke did not produce a valid MP4.")

    report = {
        "success": True,
        "project_id": project["project_id"],
        "video_path": str(video),
        "video_bytes": video.stat().st_size,
        "encoder": engine._env()["FFMPEG_VIDEO_ENCODER"],
        "runtime_root": str(engine.runtime_root),
        "status": status["checks"],
        "animation_codegen": generated,
        "scenario_validation": validation,
    }
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
