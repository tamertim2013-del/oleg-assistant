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
        "note": "This proves scenario-bound procedural sound generation, sound-engine execution, MP4 muxing and ffprobe audio-stream detection. It does not claim subjective listening acceptance.",
    }
    report_path = output_dir / "sound-render-report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
