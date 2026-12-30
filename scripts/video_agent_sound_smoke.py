from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path

from app.skills.video_agent.animation_codegen import VideoAnimationCodeGenerator
from app.skills.video_agent.engine import VideoEngine
from app.skills.video_agent.scenarios import VideoScenarioManager


def _parse_audio_levels(output: str) -> dict[str, float]:
    """Parse FFmpeg volumedetect output and reject silence or clipped samples."""
    mean_match = re.search(r"mean_volume:\s*(-?(?:[0-9]+(?:\.[0-9]+)?|inf|nan))\s*dB", output, re.IGNORECASE)
    peak_match = re.search(r"max_volume:\s*(-?(?:[0-9]+(?:\.[0-9]+)?|inf|nan))\s*dB", output, re.IGNORECASE)
    if not mean_match or not peak_match:
        raise ValueError("FFmpeg did not report finite mean and peak audio levels.")
    mean_volume_db = float(mean_match.group(1))
    peak_volume_db = float(peak_match.group(1))
    if not math.isfinite(mean_volume_db) or not math.isfinite(peak_volume_db):
        raise ValueError("Generated soundtrack contains no measurable audio signal.")
    if peak_volume_db >= 0:
        raise ValueError(f"Generated soundtrack clips at {peak_volume_db:.2f} dBFS.")
    return {"mean": mean_volume_db, "peak": peak_volume_db}


def _option(scenario_id: str, title: str, first_visual: str) -> dict:
    scenes = [
        {
            "id": f"{scenario_id}-impact",
            "duration_seconds": 2,
            "narration": "A brief narration window for soundtrack ducking verification.",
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
        "summary": "A short procedural sound test with one narration timing window and two original sound events.",
        "audience": "Build verification",
        "narration": "A brief narration window for soundtrack ducking verification.",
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
            _option("sound-smoke-c", "Sound smoke C", "A bright signal travels across a layered abstract landscape."),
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

    animation_plan = json.loads((project_dir / "animation_plan.json").read_text(encoding="utf-8"))
    narration_windows = [
        {"start": scene["start_seconds"], "end": scene["end_seconds"]}
        for scene in animation_plan["scenes"] if str(scene.get("narration", "")).strip()
    ]
    if not narration_windows or "MUSIC.voice_windows" not in sound_source:
        raise SystemExit("The sound smoke must exercise at least one narration ducking window.")

    # Keep the scenario's narration windows in animation_plan.json for music ducking,
    # but clear the voice lines so this smoke exercises procedural SFX/music without
    # downloading or synthesizing a speech model.
    score = json.loads(score_path.read_text(encoding="utf-8"))
    score["lines"] = []
    score_path.write_text(json.dumps(score, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    result = engine.render_project(project_id, quality="draft", generate_voice=False)
    if not result.get("success") or not result.get("audio"):
        raise SystemExit("Procedural sound render did not produce an MP4 audio stream: " + json.dumps(result, ensure_ascii=False))

    video_path = Path(result["video_path"])
    if not video_path.is_file() or video_path.stat().st_size < 2048:
        raise SystemExit("The sound smoke MP4 is missing or unexpectedly small.")

    volume = engine._run([
        str(engine.ffmpeg_bin / "ffmpeg.exe"), "-hide_banner", "-i", str(video_path),
        "-map", "0:a:0", "-af", "volumedetect", "-f", "null", "-",
    ], timeout=60)
    if volume["returncode"] != 0:
        raise SystemExit("FFmpeg audio level analysis failed: " + volume.get("output", "")[-3000:])
    try:
        audio_levels = _parse_audio_levels(volume["output"])
    except ValueError as exc:
        raise SystemExit(str(exc) + " " + volume.get("output", "")[-3000:]) from exc

    report = {
        "status": "verified",
        "scenario_id": "sound-smoke-a",
        "sound_cue_count": generated["sound_cues"],
        "music_mood": generated["music_mood"],
        "music_bed": generated["music_bed"],
        "javascript_syntax_checks": syntax_checks,
        "narration_ducking": "duckAt(t)" in sound_source,
        "narration_windows": narration_windows,
        "audio_levels_dbfs": audio_levels,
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
        "note": "This proves scenario-bound procedural sound generation, narration-window ducking configuration, MP4 audio muxing, ffprobe stream detection and finite unclipped mean/peak levels. It does not claim subjective listening or speech-masking acceptance.",
    }
    report_path = output_dir / "sound-render-report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
