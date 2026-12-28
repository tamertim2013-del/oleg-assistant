from __future__ import annotations

import argparse
import json
import wave
from pathlib import Path

from app.agents.video.models import SceneSpec, StoryboardVariant, VideoProject
from app.agents.video.production import write_video_project
from app.agents.video.rendering import probe_video_file, render_remotion_project


def write_silence(path: Path, duration_seconds: float, sample_rate: int = 44100) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = int(duration_seconds * sample_rate)
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(sample_rate)
        stream.writeframes(b"\x00\x00" * frames)
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a real five-second Remotion MP4 smoke render.")
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/video_render_smoke"))
    args = parser.parse_args()

    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    project_dir = output_dir / "project"
    project_dir.mkdir(parents=True, exist_ok=True)

    duration = 5.0
    scene = SceneSpec(
        title="Олег — видеостудия",
        visual_description="Графическая сцена: тёмный фон, световые линии и крупная типографика.",
        narration="Это контрольный рендер видеодвижка Олега.",
        duration_seconds=duration,
        on_screen_text="Первый настоящий MP4",
        motion="slow zoom",
        transition="fade",
        composition="Центральная композиция с безопасными полями.",
        action="Сценарий → анимация → MP4",
        camera="Плавный наезд камеры",
        shot_type="ТЕХНИЧЕСКОЕ ДЕМО",
        color_palette=("#0B1726", "#38D6C5", "#F5F7FA"),
    )
    variant = StoryboardVariant(
        title="Oleg Render Smoke",
        creative_direction="Чистая кинетическая типографика для проверки полного рендер-контура.",
        audience="Внутренняя проверка движка",
        target_duration_seconds=5,
        scenes=(scene,),
    )
    project = VideoProject(
        theme="Проверка видеорендеринга Олега",
        selected_variant=variant,
        language="ru",
        fps=30,
        width=1280,
        height=720,
        visual_style_id="motion_design",
        output_resolution="720p",
    )

    silence = write_silence(project_dir / "source" / "silence.wav", duration)
    artifacts = write_video_project(project, project_dir, voiceover_files={1: silence})
    output_path = project_dir / "output" / "oleg-render-smoke.mp4"
    render = render_remotion_project(
        project_dir,
        output_path,
        duration_frames=round(duration * project.fps),
        fps=project.fps,
        width=project.width,
        height=project.height,
        segment_seconds=300,
        timeout_seconds=1800,
    )
    probe = probe_video_file(render.output_path)
    if (probe.width, probe.height) != (project.width, project.height):
        raise SystemExit(f"Unexpected dimensions: {probe.width}x{probe.height}")
    if abs(probe.duration_seconds - duration) > 1.0:
        raise SystemExit(f"Unexpected duration: {probe.duration_seconds:.3f}s")
    if probe.video_codec.lower() not in {"h264", "avc1"}:
        raise SystemExit(f"Unexpected video codec: {probe.video_codec}")
    if probe.audio_streams < 1:
        raise SystemExit("Expected an AAC audio stream, but none was found.")

    report = {
        "status": "verified",
        "video": str(render.output_path),
        "bytes": render.output_path.stat().st_size,
        "duration_seconds": probe.duration_seconds,
        "width": probe.width,
        "height": probe.height,
        "fps": project.fps,
        "video_codec": probe.video_codec,
        "audio_streams": probe.audio_streams,
        "subtitles": str(artifacts["subtitles"]),
        "source_project": str(artifacts["source"]),
        "note": "The smoke test uses a silent audio bed to verify the audio mux path; it is not a TTS voiceover acceptance test.",
    }
    report_path = output_dir / "render-report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
