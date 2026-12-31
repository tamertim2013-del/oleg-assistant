from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.engine_contracts import EngineState  # noqa: E402
from app.skills.video_agent.process_worker import VideoAgentProcessWorker  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run an end-to-end local Video Agent MP4 smoke test.")
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()

    runtime_root = Path(os.environ.get("OLEG_VIDEO_RUNTIME_ROOT", str(ROOT))).expanduser().resolve()
    install_root = runtime_root.parent if runtime_root.name.lower() == "_internal" else runtime_root
    output_dir = args.output_dir.expanduser().resolve() if args.output_dir else None
    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="oleg-video-runtime-smoke-") as temp:
        work = Path(temp)
        worker = VideoAgentProcessWorker(
            install_root,
            workspace_dir=work / "workspace",
            data_dir=work / "data",
            runtime_root=runtime_root,
            request_timeout=60,
            render_timeout=900,
            health_timeout=30,
            heartbeat_interval=300,
        )
        request_index = 0

        def invoke(capability: str, arguments: dict) -> dict:
            nonlocal request_index
            request_index += 1
            return worker.invoke(
                capability,
                arguments,
                request_id=f"video-smoke-{request_index}",
                correlation_id="packaged-video-animation-smoke",
            )

        try:
            worker.start()
            health = worker.health()
            if health.state is not EngineState.RUNNING:
                raise RuntimeError(f"Packaged Video Agent Worker is not ready: {health.message}")

            project = invoke("video.project.create", {
                "title": "CI Video Animation Runtime Smoke",
                "narration": "",
                "aspect_ratio": "16:9",
                "target_duration": 2,
                "style": "clean high-contrast motion graphics",
            })
            project_id = project["project_id"]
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
            saved = invoke("video.scenario.save", {"project_id": project_id, "package": package})
            selected = invoke("video.scenario.select", {"project_id": project_id, "scenario_id": "smoke-data"})
            validation = invoke("video.scenario.validate", {"project_id": project_id})
            if validation.get("ready") is not True:
                raise RuntimeError(f"Scenario validation failed: {json.dumps(validation, ensure_ascii=False)}")
            generated = invoke("video.animation.generate", {"project_id": project_id})
            source = invoke("video.project.read", {"project_id": project_id, "file_name": "film.mjs"})
            if "// OLEG_VIDEO_SCENARIO_ID: smoke-data" not in source.get("content", "").splitlines()[0]:
                raise RuntimeError("Generated animation source is missing the selected scenario marker.")

            result = invoke("video.render", {
                "project_id": project_id,
                "quality": "draft",
                "generate_voice": False,
            })
            video = Path(result["video_path"])
            if not video.is_file() or video.stat().st_size < 2048:
                raise RuntimeError("Video runtime smoke did not produce a valid MP4.")
            if result.get("quality_check_passed") is not True:
                raise RuntimeError("Generated animation did not pass the renderer frame-quality check.")

            artifact_video = None
            if output_dir is not None:
                artifact_video = output_dir / "video-agent-smoke.mp4"
                shutil.copy2(video, artifact_video)

            report = {
                "success": True,
                "worker_state": health.state.value,
                "project_id": project_id,
                "video_bytes": video.stat().st_size,
                "video_artifact": str(artifact_video) if artifact_video else str(video),
                "resolution": result.get("resolution"),
                "duration_seconds": result.get("duration_seconds"),
                "quality_check_passed": result.get("quality_check_passed"),
                "encoder": "packaged FFmpeg runtime",
                "runtime_root": str(runtime_root),
                "scenario_saved": saved.get("success") is True,
                "scenario_selected": selected.get("status") == "selected",
                "scenario_validation": validation,
                "animation_codegen": generated,
                "source_readback_bytes": source.get("bytes_read"),
            }
            if output_dir is not None:
                (output_dir / "report.json").write_text(
                    json.dumps(report, ensure_ascii=True, indent=2) + "\n",
                    encoding="utf-8",
                )
            print(json.dumps(report, ensure_ascii=True, indent=2))
            return 0
        finally:
            worker.stop()


if __name__ == "__main__":
    raise SystemExit(main())
