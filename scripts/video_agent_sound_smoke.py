from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.skills.video_agent.animation_codegen import VideoAnimationCodeGenerator
from app.skills.video_agent.engine import VideoEngine
from app.skills.video_agent.scenarios import VideoScenarioManager


def _option(scenario_id: str, title: str, first_visual: str) -> dict:
    scenes = [
        {
            "id": f"{scenario_id}-impact",
            "duration_seconds": 2,
            "narration": "",
            "visual": first_visual,
            "camera": "slow push in",
            "on_screen_text": "Impact",
            "sound": "A short metallic impact with a low thump.",
        },
        {
            "id": f"{scenario_id}-whoosh",
            "duration_seconds": 3,
            "narration": "",
            "visual": "A bright line sweeps across the frame and reveals the final composition.",
            "camera": "pan right",
            "on_screen_text": "Reveal",
            "sound": "A quick airy whoosh sweeping from left to right.",
        },
    ]
    return {
        "id": scenario_id,
        "title": title,
        "hook": "A quick visual and sound check.",
        "summary": "A short, silent-storyboard test with two original procedural sound events.",
        "audience": "Build verification",
        "narration": "",
        "visual_direction": "Minimal motion design for runtime verification.",
        "music_mood": "pulse",
        "scenes": scenes,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run an end-to-end procedural sound generation smoke test.")
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/video-agent-sound"))
    args = parser.parse_args()

    output_dir = args.output_dir.expanduser().resolve()
    workspace = output_dir / "workspace"
    data_dir = output_dir / "app-data"
    workspace.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)

    repo_root = Path(__file__).resolve().parents[1]
    engine = VideoEngine(workspace_dir=workspace, data_dir=data_dir, project_root=repo_root, runtime_root=repo_root)
    status = engine.status()
    if not status.get("ready_for_silent_video"):
        raise SystemExit("Video Agent runtime is not ready: " + json.dumps(status, ensure_ascii=False))
    if status.get("video_encoder") != "h264_mf":
        raise SystemExit(f"Expected the pinned LGPL h264_mf encoder, got {status.get('video_encoder')!r}")

    created = engine.create_project(
        "Oleg Procedural Sound Smoke",
        narration="",
        aspect_ratio="16:9",
        target_duration=5,
        style="procedural sound generation verification",
    )
    project_id = created["project_id"]
    project_dir = Path(created["project_path"])

    score_path = project_dir / "score.json"
    score = json.loads(score_path.read_text(encoding="utf-8"))
    score.update({
        "size": [1280, 720],
        "fps": 24,
        "duration": 5.0,
        "captions": False,
        "lines": [],
        "cues": [],
    })
    score_path.write_text(json.dumps(score, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    scenarios = VideoScenarioManager(engine)
    package = {
        "version": "1.0",
        "options": [
            _option("sound-smoke-a", "Sound smoke A", "A large metal ring moves into a dark frame."),
            _option("sound-smoke-b", "Sound smoke B", "A warm geometric panel opens into a city silhouette."),
        ],
    }
    scenarios.save(project_id, package)
    selected = scenarios.select(project_id, "sound-smoke-a")
    validation = scenarios.validate(project_id)
    if validation.get("ready") is not True:
        raise SystemExit("Selected sound storyboard did not validate: " + json.dumps(validation, ensure_ascii=False))

    generated = VideoAnimationCodeGenerator(engine, scenarios).generate(project_id)
    if generated.get("sound_design") != "procedural_synthesis" or generated.get("sound_cues") != 2 or generated.get("music_bed") is not True:
        raise SystemExit("Procedural sound code generation did not create both expected cues: " + json.dumps(generated, ensure_ascii=False))

    sound_source = (project_dir / "sound.mjs").read_text(encoding="utf-8")
    syntax_checks = {}
    for source_name in ("film.mjs", "sound.mjs"):
        source_path = project_dir / source_name
        syntax = engine._run([str(engine.node), "--check", str(source_path)], timeout=30)
        syntax_checks[source_name] = syntax["returncode"] == 0
        if syntax["returncode"] != 0:
            raise SystemExit(f"Generated {source_name} failed Node syntax validation: " + syntax.get("output", "")[-3000:])
    if not sound_source.startswith("// OLEG_VIDEO_SCENARIO_ID: sound-smoke-a\n"):
        raise SystemExit("Generated sound.mjs is not bound to the selected scenario.")
    if "s.put(generated.sound" not in sound_source or "cue:oleg_music_bed" not in sound_source or "s.body(" not in sound_source or "s.noise(" not in sound_source or "function musicSample(t)" not in sound_source or "duckAt(t)" not in sound_source:
        raise SystemExit("Generated sound.mjs does not contain the expected procedural synthesis pipeline.")

    result = engine.render_project(project_id, quality="draft", generate_voice=False)
    if not result.get("success") or not result.get("audio"):
        raise SystemExit("Procedural sound render did not produce an MP4 audio stream: " + json.dumps(result, ensure_ascii=False))

    video_path = Path(result["video_path"])
    if not video_path.is_file() or video_path.stat().st_size < 2048:
        raise SystemExit("The sound smoke MP4 is missing or unexpectedly small.")

    report = {
        "status": "verified",
        "scenario_id": "sound-smoke-a",
        "sound_cue_count": generated["sound_cues"],
        "music_mood": generated["music_mood"],
        "music_bed": generated["music_bed"],
        "javascript_syntax_checks": syntax_checks,
        "narration_ducking": "duckAt(t)" in sound_source,
        "cue_ids": [cue["id"] for cue in json.loads(score_path.read_text(encoding="utf-8"))["cues"]],
        "video_path": str(video_path),
        "video_bytes": video_path.stat().st_size,
        "duration_seconds": result["duration_seconds"],
        "resolution": result["resolution"],
        "video_codec": result["video_codec"],
        "audio_stream": result["audio"],
        "quality": result["quality"],
        "quality_check_passed": result["quality_check_passed"],
        "selected_scenario": selected["selected_scenario"],
        "runtime": {"encoder": status["video_encoder"], "checks": status["checks"]},
        "note": "This proves scenario-bound procedural sound generation, sound-engine execution, MP4 muxing and ffprobe audio-stream detection. It does not claim subjective listening acceptance.",
    }
    report_path = output_dir / "sound-render-report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
