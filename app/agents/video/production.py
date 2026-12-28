from __future__ import annotations

import json
from pathlib import Path

from app.agents.video.models import VideoProject
from app.agents.video.remotion_root import render_entry_source, render_package_manifest, render_root_source


def _timestamp(seconds: float) -> str:
    milliseconds = round(seconds * 1000)
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, millis = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{whole_seconds:02},{millis:03}"


def build_srt(project: VideoProject) -> str:
    """Build scene-aligned subtitle cues from the approved narration."""
    cues: list[str] = []
    cursor = 0.0
    for index, scene in enumerate(project.selected_variant.scenes, start=1):
        end = cursor + scene.duration_seconds
        cues.append(f"{index}\n{_timestamp(cursor)} --> {_timestamp(end)}\n{scene.narration.strip()}")
        cursor = end
    return "\n\n".join(cues) + "\n"


def render_remotion_source(project: VideoProject) -> str:
    """Generate deterministic Remotion TSX; model text is serialized as data."""
    scenes = [{
        "title": scene.title,
        "visual": scene.visual_description,
        "narration": scene.narration,
        "caption": scene.on_screen_text or scene.narration,
        "durationFrames": max(1, round(scene.duration_seconds * project.fps)),
        "motion": scene.motion,
        "transition": scene.transition,
        "assetName": scene.asset_name,
    } for scene in project.selected_variant.scenes]
    data = json.dumps(scenes, ensure_ascii=False, separators=(",", ":"))
    return f'''import React from "react";
import {{ AbsoluteFill, Audio, Sequence, interpolate, staticFile, useCurrentFrame }} from "remotion";

const scenes = {data};
const totalFrames = scenes.reduce((sum, scene) => sum + scene.durationFrames, 0);

const Scene: React.FC<{{ scene: typeof scenes[number] }}> = ({{ scene }}) => {{
  const frame = useCurrentFrame();
  const progress = interpolate(frame, [0, scene.durationFrames], [0, 1], {{ extrapolateRight: "clamp" }});
  const scale = scene.motion.includes("zoom") ? 1 + progress * 0.08 : 1;
  return <AbsoluteFill style={{{{ background: "#101827", color: "#fff", justifyContent: "center", padding: 100, fontFamily: "Arial, sans-serif" }}}}>
    <div style={{{{ position: "absolute", inset: 0, opacity: 0.25, background: "radial-gradient(circle at 70% 25%, #4f8cff, transparent 55%)" }}}} />
    <div style={{{{ transform: "scale(" + scale + ")", fontSize: 34, opacity: 0.8, marginBottom: 28 }}}}>{{scene.visual}}</div>
    <div style={{{{ fontSize: 68, fontWeight: 700, lineHeight: 1.12, maxWidth: "90%" }}}}>{{scene.title}}</div>
    <div style={{{{ position: "absolute", bottom: 90, left: 100, right: 100, textAlign: "center", fontSize: 38, background: "rgba(0,0,0,.62)", padding: "18px 26px", borderRadius: 16 }}}}>{{scene.caption}}</div>
  </AbsoluteFill>;
}};

export const Video: React.FC = () => {{
  let from = 0;
  const sequences = scenes.map((scene, index) => {{
    const start = from;
    from += scene.durationFrames;
    return <Sequence key={{index}} from={{start}} durationInFrames={{scene.durationFrames}}><Scene scene={{scene}} /></Sequence>;
  }});
  return <AbsoluteFill>{{sequences}}{{/* TTS audio track is attached after voiceover synthesis. */}}</AbsoluteFill>;
}};

export const videoConfig = {{ id: "oleg-video", component: Video, durationInFrames: totalFrames, fps: {project.fps}, width: {project.width}, height: {project.height} }};
'''


def write_video_project(project: VideoProject, output_dir: Path) -> dict[str, Path]:
    """Write editable render source, approved script and subtitle sidecar."""
    output_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "project": output_dir / "video_project.json",
        "source": output_dir / "Video.tsx",
        "root": output_dir / "Root.tsx",
        "entry": output_dir / "index.ts",
        "package": output_dir / "package.json",
        "subtitles": output_dir / "subtitles.srt",
        "voiceover_script": output_dir / "voiceover.txt",
    }
    files["project"].write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    files["source"].write_text(render_remotion_source(project), encoding="utf-8")
    files["root"].write_text(render_root_source(), encoding="utf-8")
    files["entry"].write_text(render_entry_source(), encoding="utf-8")
    files["package"].write_text(render_package_manifest(), encoding="utf-8")
    files["subtitles"].write_text(build_srt(project), encoding="utf-8")
    script = "\n\n".join(scene.narration.strip() for scene in project.selected_variant.scenes)
    files["voiceover_script"].write_text(script + "\n", encoding="utf-8")
    return files
