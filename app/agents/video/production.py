from __future__ import annotations

import json
import shutil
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


def _scene_payload(project: VideoProject, voiceover_files: dict[int, str] | None = None) -> list[dict[str, object]]:
    payload: list[dict[str, object]] = []
    for scene in project.selected_variant.scenes:
        payload.append({
            "title": scene.title,
            "visual": scene.visual_description,
            "narration": scene.narration,
            "caption": scene.on_screen_text or scene.narration,
            "durationFrames": max(1, round(scene.duration_seconds * project.fps)),
            "motion": scene.motion,
            "transition": scene.transition,
            "assetName": scene.asset_name,
            "composition": scene.composition,
            "action": scene.action,
            "camera": scene.camera,
            "shotType": scene.shot_type,
            "lighting": scene.lighting,
            "palette": list(scene.color_palette),
            "soundEffects": list(scene.sound_effects),
            "musicCue": scene.music_cue,
            "assetPrompt": scene.asset_prompt,
            "voiceoverSrc": (voiceover_files or {}).get(len(payload) + 1, ""),
        })
    return payload


def render_remotion_source(project: VideoProject, voiceover_files: dict[int, str] | None = None) -> str:
    """Generate deterministic motion-graphics source from the approved storyboard."""
    data = json.dumps(_scene_payload(project, voiceover_files), ensure_ascii=False, separators=(",", ":"))
    return f'''import React from "react";
// TTS audio track is attached to each storyboard scene when voiceover assets are supplied.
import {{ AbsoluteFill, Audio, Sequence, interpolate, staticFile, useCurrentFrame }} from "remotion";

type SceneData = {{
  title: string; visual: string; narration: string; caption: string;
  durationFrames: number; motion: string; transition: string; assetName: string;
  composition: string; action: string; camera: string; shotType: string; lighting: string;
  palette: string[]; soundEffects: string[]; musicCue: string; assetPrompt: string; voiceoverSrc: string;
}};
const scenes: SceneData[] = {data};
const totalFrames = scenes.reduce((sum, scene) => sum + scene.durationFrames, 0);
const fallbackPalette = ["#101827", "#4f8cff", "#ffffff"];

const Scene: React.FC<{{ scene: SceneData }}> = ({{ scene }}) => {{
  const frame = useCurrentFrame();
  const progress = interpolate(frame, [0, Math.max(1, scene.durationFrames - 1)], [0, 1], {{ extrapolateRight: "clamp" }});
  const palette = scene.palette.length ? scene.palette : fallbackPalette;
  const zoom = scene.motion.toLowerCase().includes("zoom") || scene.camera.toLowerCase().includes("наезд");
  const pan = scene.motion.toLowerCase().includes("pan") || scene.camera.toLowerCase().includes("панорам");
  const scale = zoom ? 1 + progress * 0.09 : 1;
  const translateX = pan ? (progress - 0.5) * -70 : 0;
  const enter = scene.transition === "fade" ? interpolate(frame, [0, 12], [0, 1], {{ extrapolateRight: "clamp" }}) : 1;
  const accent = palette[1] || "#4f8cff";
  return <AbsoluteFill style={{{{ background: palette[0] || fallbackPalette[0], color: palette[2] || "#ffffff", opacity: enter, overflow: "hidden", fontFamily: "Arial, sans-serif" }}}}>
    <AbsoluteFill style={{{{ background: "radial-gradient(ellipse at 75% 20%, " + accent + "66, transparent 58%)" }}}} />
    <AbsoluteFill style={{{{ justifyContent: "center", padding: 100, transform: "translateX(" + translateX + "px) scale(" + scale + ")" }}}}>
      <div style={{{{ color: accent, fontSize: 24, fontWeight: 700, letterSpacing: 5, textTransform: "uppercase", marginBottom: 26 }}}}>{{scene.shotType || "STORY"}}</div>
      <div style={{{{ fontSize: 34, opacity: 0.78, marginBottom: 24, maxWidth: "88%" }}}}>{{scene.visual}}</div>
      <div style={{{{ fontSize: 68, fontWeight: 800, lineHeight: 1.08, maxWidth: "90%" }}}}>{{scene.title}}</div>
      {{scene.action ? <div style={{{{ marginTop: 28, fontSize: 30, color: accent }}}}>{{scene.action}}</div> : null}}
      {{scene.composition ? <div style={{{{ marginTop: 16, fontSize: 20, opacity: 0.65 }}}}>{{scene.composition}}</div> : null}}
      {{scene.camera ? <div style={{{{ position: "absolute", top: 0, right: 0, fontSize: 18, opacity: 0.5 }}}}>{{scene.camera}}</div> : null}}
    </AbsoluteFill>
    <div style={{{{ position: "absolute", left: 100, right: 100, bottom: 76, textAlign: "center", fontSize: 36, fontWeight: 600, background: "rgba(0,0,0,.68)", padding: "18px 26px", borderRadius: 16 }}}}>{{scene.caption}}</div>
    <div style={{{{ position: "absolute", left: 0, bottom: 0, width: (progress * 100) + "%", height: 7, background: accent }}}} />
  </AbsoluteFill>;
}};

export const Video: React.FC = () => {{
  let from = 0;
  const sequences = scenes.map((scene, index) => {{
    const start = from;
    from += scene.durationFrames;
    return <Sequence key={{index}} from={{start}} durationInFrames={{scene.durationFrames}}><Scene scene={{scene}} />{{scene.voiceoverSrc ? <Audio src={{staticFile(scene.voiceoverSrc)}} /> : null}}</Sequence>;
  }});
  return <AbsoluteFill>{{sequences}}</AbsoluteFill>;
}};

export const videoConfig = {{ id: "oleg-video", component: Video, durationInFrames: totalFrames, fps: {project.fps}, width: {project.width}, height: {project.height} }};
'''


def write_video_project(
    project: VideoProject,
    output_dir: Path,
    voiceover_files: dict[int, Path] | None = None,
) -> dict[str, Path]:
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
    remotion_audio: dict[int, str] = {}
    if voiceover_files:
        public_audio = output_dir / "public" / "audio"
        public_audio.mkdir(parents=True, exist_ok=True)
        for scene_index, source_path in voiceover_files.items():
            if not 1 <= scene_index <= len(project.selected_variant.scenes):
                raise IndexError(f"voiceover scene index out of range: {scene_index}")
            source = Path(source_path)
            if not source.is_file() or source.stat().st_size <= 0:
                raise FileNotFoundError(f"voiceover asset is missing or empty: {source}")
            suffix = source.suffix.lower()
            if suffix not in {".wav", ".mp3", ".m4a", ".aac", ".ogg"}:
                raise ValueError(f"unsupported voiceover format: {suffix}")
            destination = public_audio / f"scene_{scene_index:03d}{suffix}"
            if source.resolve() != destination.resolve():
                shutil.copy2(source, destination)
            remotion_audio[scene_index] = f"audio/scene_{scene_index:03d}{suffix}"
            files[f"audio_{scene_index:03d}"] = destination
    files["project"].write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    files["source"].write_text(render_remotion_source(project, remotion_audio), encoding="utf-8")
    files["root"].write_text(render_root_source(), encoding="utf-8")
    files["entry"].write_text(render_entry_source(), encoding="utf-8")
    files["package"].write_text(render_package_manifest(), encoding="utf-8")
    files["subtitles"].write_text(build_srt(project), encoding="utf-8")
    script = "\n\n".join(scene.narration.strip() for scene in project.selected_variant.scenes)
    files["voiceover_script"].write_text(script + "\n", encoding="utf-8")
    return files
