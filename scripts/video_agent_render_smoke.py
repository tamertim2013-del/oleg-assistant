from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.skills.video_agent.engine import VideoEngine


SMOKE_FILM = r'''export default k => {
  const F = k.font("libre-franklin", "libre-franklin/libre-franklin-latin-800-normal.woff2");
  return (g, t) => {
    const slide = Math.min(1, Math.max(0, t / 0.45));
    g.fillStyle = "#101b2b";
    g.fillRect(0, 0, k.W, k.H);

    // A strong first-half-second hook: a warm panel moves fully into frame.
    g.fillStyle = "#e8b65a";
    g.fillRect(-k.W * 0.42 * (1 - slide), 0, k.W * 0.42, k.H);

    // A moving full-height light bar prevents static stretches in the motion check.
    const barX = (t * 180) % k.W;
    g.fillStyle = "rgba(56,214,197,0.42)";
    g.fillRect(barX, 0, 30, k.H);

    const pulse = 1 + 0.06 * Math.sin(t * 3.2);
    const orbX = k.W * (0.68 + 0.045 * Math.sin(t * 2.1));
    const orbY = k.H * (0.43 + 0.025 * Math.cos(t * 2.7));
    g.fillStyle = "#38d6c5";
    g.beginPath();
    g.arc(orbX, orbY, k.H * 0.16 * pulse, 0, Math.PI * 2);
    g.fill();

    // Dark ink maintains WCAG-like 3:1 contrast on the warm panel throughout the animation.
    g.fillStyle = "#101b2b";
    g.font = `bold ${Math.round(k.W * 0.075)}px "${F}"`;
    g.fillText("OLEG", k.W * 0.09, k.H * 0.48);
    g.font = `bold ${Math.round(k.W * 0.036)}px "${F}"`;
    g.fillText("VIDEO ENGINE", k.W * 0.095, k.H * 0.61);

    g.fillStyle = "rgba(16,27,43,0.85)";
    g.fillRect(k.W * 0.095, k.H * 0.68, k.W * 0.25 * slide, 5);
  };
};
'''


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the integrated Oleg Video Agent renderer on Windows.")
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/video-agent-render"))
    args = parser.parse_args()

    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    workspace = output_dir / "workspace"
    data_dir = output_dir / "app-data"
    workspace.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)

    repo_root = Path(__file__).resolve().parents[1]
    engine = VideoEngine(
        workspace_dir=workspace,
        data_dir=data_dir,
        project_root=repo_root,
        runtime_root=repo_root,
    )
    status = engine.status()
    if not status.get("ready_for_silent_video"):
        raise SystemExit("Video Agent runtime is not ready: " + json.dumps(status, ensure_ascii=False))
    if status.get("video_encoder") != "h264_mf":
        raise SystemExit(f"Expected the pinned LGPL h264_mf encoder, got {status.get('video_encoder')!r}")

    created = engine.create_project(
        "Oleg Video Render Smoke",
        narration="",
        aspect_ratio="16:9",
        target_duration=5,
        style="motion design / render pipeline verification",
    )
    project_id = created["project_id"]
    project_dir = Path(created["project_path"])

    score = json.loads((project_dir / "score.json").read_text(encoding="utf-8"))
    score.update({"size": [1280, 720], "fps": 24, "duration": 5.0, "captions": False, "lines": [], "cues": []})
    engine.write_project_file(project_id, "score.json", json.dumps(score, ensure_ascii=False, indent=2))
    engine.write_project_file(project_id, "film.mjs", SMOKE_FILM)

    result = engine.render_project(project_id, quality="final", generate_voice=False)
    if not result.get("success"):
        raise SystemExit("Video Agent did not return a successful render: " + json.dumps(result, ensure_ascii=False))
    if result.get("quality") != "final" or not result.get("quality_check_passed"):
        raise SystemExit("The render did not pass the visual QA gate: " + json.dumps(result, ensure_ascii=False))

    video_path = Path(result["video_path"])
    poster_path = Path(result["poster_path"]) if result.get("poster_path") else None
    if not video_path.is_file() or video_path.stat().st_size < 2048:
        raise SystemExit("The final MP4 is missing or unexpectedly small.")
    if not poster_path or not poster_path.is_file():
        raise SystemExit("The final render did not produce its poster image.")
    if result.get("resolution") != "1280x720":
        raise SystemExit(f"Unexpected video resolution: {result.get('resolution')!r}")
    if not 4.5 <= float(result.get("duration_seconds") or 0) <= 5.5:
        raise SystemExit(f"Unexpected video duration: {result.get('duration_seconds')!r}")
    if str(result.get("video_codec") or "").lower() not in {"h264", "avc1"}:
        raise SystemExit("Unexpected video codec: " + repr(result.get("video_codec")))
    if result.get("audio"):
        raise SystemExit("Silent smoke fixture unexpectedly contains an audio stream.")

    report = {
        "status": "verified",
        "renderer": "integrated VideoEngine / explainer-video",
        "video_path": str(video_path),
        "video_bytes": video_path.stat().st_size,
        "poster_path": str(poster_path) if poster_path and poster_path.is_file() else None,
        "duration_seconds": result["duration_seconds"],
        "resolution": result["resolution"],
        "video_codec": result["video_codec"],
        "encoder": status["video_encoder"],
        "quality": result["quality"],
        "quality_check_passed": result["quality_check_passed"],
        "audio": result["audio"],
        "srt_path": result.get("srt_path"),
        "project_path": str(project_dir),
        "runtime": {
            "node": status["runtime"],
            "checks": status["checks"],
        },
        "note": "This proves silent local MP4 rendering and the visual QA gate. Local Piper/Whisper narration is tested separately because model files are not downloaded in CI.",
    }
    report_path = output_dir / "render-report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
