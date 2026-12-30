from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

# A machine-wide PYTHONPATH may point at another Oleg checkout. The acceptance
# smoke must always import the source tree that owns this script.
REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from app.skills.video_agent.engine import VideoEngine

ENGINE_MODULE_PATH = Path(__import__("app.skills.video_agent.engine", fromlist=["VideoEngine"]).__file__).resolve()
try:
    ENGINE_MODULE_PATH.relative_to(REPO_ROOT)
except ValueError as exc:
    raise RuntimeError(
        f"VideoEngine was imported outside the acceptance checkout: {ENGINE_MODULE_PATH}; expected under {REPO_ROOT}"
    ) from exc


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run a real local narrated Video Agent smoke test using installed Piper and Whisper models."
    )
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/video-agent-narrated"))
    parser.add_argument("--data-dir", type=Path, default=None)
    args = parser.parse_args()

    if args.data_dir is not None:
        data_dir = args.data_dir.expanduser().resolve()
    else:
        local_app_data = os.environ.get("LOCALAPPDATA")
        if not local_app_data:
            raise SystemExit("Set --data-dir or run this script on Windows with LOCALAPPDATA available.")
        data_dir = Path(local_app_data) / "OlegAssistant"

    output_dir = args.output_dir.expanduser().resolve()
    workspace = output_dir / "workspace"
    workspace.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)

    repo_root = REPO_ROOT
    engine = VideoEngine(
        workspace_dir=workspace,
        data_dir=data_dir,
        project_root=repo_root,
        runtime_root=repo_root,
    )
    status = engine.status()
    if not status.get("ready_for_narrated_video"):
        raise SystemExit(
            "Narrated Video Agent runtime is not ready. Install local Piper/Whisper assets first: "
            + json.dumps(status, ensure_ascii=False)
        )
    if status.get("video_encoder") != "h264_mf":
        diagnostics = {
            "engine_module": str(Path(__import__("app.skills.video_agent.engine", fromlist=["VideoEngine"]).__file__).resolve()),
            "engine_class": f"{engine.__class__.__module__}.{engine.__class__.__qualname__}",
            "status_keys": sorted(status.keys()),
            "status": status,
            "ffmpeg_path": str((repo_root / "tools" / "ffmpeg" / "bin" / "ffmpeg.exe").resolve()),
        }
        raise SystemExit(
            "Expected the pinned LGPL h264_mf encoder. Runtime diagnostic: "
            + json.dumps(diagnostics, ensure_ascii=False, default=str)
        )

    created = engine.create_project(
        "Oleg Narrated Video Smoke",
        narration="Проверка локальной озвучки. Олег создает видео и синхронизирует субтитры.",
        aspect_ratio="16:9",
        target_duration=8,
        style="motion design / narrated render verification",
    )
    project_id = created["project_id"]
    project_dir = Path(created["project_path"])
    result = engine.render_project(project_id, quality="final", generate_voice=True)
    if not result.get("success") or result.get("quality") != "final" or not result.get("quality_check_passed"):
        raise SystemExit("Narrated final render did not pass: " + json.dumps(result, ensure_ascii=False))

    video_path = Path(result["video_path"])
    poster_path = Path(result["poster_path"]) if result.get("poster_path") else None
    srt_path = Path(result["srt_path"]) if result.get("srt_path") else None
    voice_path = project_dir / "audio" / "voice.wav"
    words_path = project_dir / "audio" / "words.json"
    if not video_path.is_file() or video_path.stat().st_size < 2048:
        raise SystemExit("The narrated MP4 is missing or unexpectedly small.")
    if not poster_path or not poster_path.is_file():
        raise SystemExit("The narrated render did not produce its poster image.")
    if not srt_path or not srt_path.is_file():
        raise SystemExit("The narrated render did not produce its SRT subtitles.")
    if not voice_path.is_file() or not words_path.is_file():
        raise SystemExit("The local Piper audio or Whisper word-alignment metadata is missing.")
    if not result.get("audio"):
        raise SystemExit("ffprobe did not detect an audio stream in the final MP4.")

    words = json.loads(words_path.read_text(encoding="utf-8"))
    if not words.get("words") or words.get("duration", 0) <= 0:
        raise SystemExit("Whisper word-alignment metadata is empty or invalid.")

    report = {
        "status": "verified",
        "renderer": "integrated VideoEngine / explainer-video",
        "engine_module": str(ENGINE_MODULE_PATH),
        "video_path": str(video_path),
        "video_bytes": video_path.stat().st_size,
        "poster_path": str(poster_path),
        "srt_path": str(srt_path),
        "voice_path": str(voice_path),
        "word_alignment_path": str(words_path),
        "word_count": len(words["words"]),
        "narration_duration_seconds": words["duration"],
        "video_duration_seconds": result["duration_seconds"],
        "resolution": result["resolution"],
        "fps": result["fps"],
        "video_codec": result["video_codec"],
        "encoder": status["video_encoder"],
        "audio_stream": result["audio"],
        "quality_check_passed": result["quality_check_passed"],
        "project_path": str(project_dir),
        "note": "This report is written only after a real local Piper + Whisper + final MP4 + ffprobe + SRT validation.",
    }
    report_path = output_dir / "narrated-render-report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
