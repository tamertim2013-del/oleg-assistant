from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("MOTION_BLUR", "0")

from app.skills.video_agent.engine import VideoEngine  # noqa: E402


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
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
