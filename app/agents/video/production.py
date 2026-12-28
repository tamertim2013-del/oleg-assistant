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
    """Compile the storyboard using the selected style and canvas-aware composition."""
    from app.agents.video.visual_rendering import build_visual_render_config

    data = json.dumps(_scene_payload(project, voiceover_files), ensure_ascii=False, separators=(",", ":"))
    style_data = json.dumps(build_visual_render_config(project), ensure_ascii=False, separators=(",", ":"))
    return f'''import React from "react";
import {{ AbsoluteFill, Audio, Sequence, interpolate, staticFile, useCurrentFrame }} from "remotion";

type SceneData = {{
  title: string; visual: string; narration: string; caption: string;
  durationFrames: number; motion: string; transition: string; assetName: string;
  composition: string; action: string; camera: string; shotType: string; lighting: string;
  palette: string[]; soundEffects: string[]; musicCue: string; assetPrompt: string; voiceoverSrc: string;
}};
type VisualStyle = {{
  style_id: string; background: string; accent: string; secondary: string;
  text: string; muted_text: string; font_family: string; title_weight: number;
  title_transform: string; panel_background: string; panel_border: string;
  panel_radius: number; texture: string; alignment: string; eyebrow_transform: string;
  orientation: string; width: number; height: number; shortEdge: number;
  safeMargin: number; titleFontSize: number; bodyFontSize: number;
  captionFontSize: number; verticalLayout: boolean;
}};
const scenes: SceneData[] = {data};
const visualStyle: VisualStyle = {style_data};
const totalFrames = scenes.reduce((sum, scene) => sum + scene.durationFrames, 0);
const fallbackPalette = [visualStyle.background, visualStyle.accent, visualStyle.text];

const Scene: React.FC<{{ scene: SceneData }}> = ({{ scene }}) => {{
  const frame = useCurrentFrame();
  const progress = interpolate(frame, [0, Math.max(1, scene.durationFrames - 1)], [0, 1], {{ extrapolateRight: "clamp" }});
  const palette = scene.palette.length ? scene.palette : fallbackPalette;
  const zoom = scene.motion.toLowerCase().includes("zoom") || scene.camera.toLowerCase().includes("наезд");
  const pan = scene.motion.toLowerCase().includes("pan") || scene.camera.toLowerCase().includes("панорам");
  const scale = zoom ? 1 + progress * 0.055 : 1;
  const translateX = pan ? (progress - 0.5) * -visualStyle.shortEdge * 0.06 : 0;
  const enter = scene.transition === "fade" ? interpolate(frame, [0, 12], [0, 1], {{ extrapolateRight: "clamp" }}) : 1;
  const accent = palette[1] || visualStyle.accent;
  const centered = visualStyle.alignment === "center" || visualStyle.verticalLayout;
  const textAlign = centered ? "center" : "left";
  const justify = visualStyle.verticalLayout ? "center" : "center";
  const titleSize = visualStyle.titleFontSize * (visualStyle.verticalLayout ? 0.92 : 1);
  const titleMaxWidth = visualStyle.verticalLayout ? "100%" : "88%";
  const captionBottom = visualStyle.safeMargin * 0.72;
  return <AbsoluteFill style={{{{ background: visualStyle.background, color: visualStyle.text, opacity: enter, overflow: "hidden", fontFamily: visualStyle.font_family }}}}>
    <AbsoluteFill style={{{{ background: visualStyle.texture }}}} />
    {{visualStyle.style_id === "isometric" ? <AbsoluteFill style={{{{ opacity: 0.55, background: "repeating-linear-gradient(30deg,transparent 0px,transparent 42px,rgba(101,214,194,.10) 43px,transparent 45px)" }}}} /> : null}}
    {{visualStyle.style_id === "motion_design" ? <div style={{{{ position: "absolute", top: visualStyle.safeMargin * .6, right: visualStyle.safeMargin, width: visualStyle.shortEdge * .22, height: visualStyle.shortEdge * .22, border: "2px solid " + visualStyle.secondary, transform: "rotate(45deg)", opacity: .5 }}}} /> : null}}
    {{visualStyle.style_id === "animated_explainer" ? <div style={{{{ position: "absolute", inset: visualStyle.safeMargin * .55, pointerEvents: "none", opacity: .96 }}}}>
      <div style={{{{ position: "absolute", right: 0, top: "17%", width: visualStyle.shortEdge * .23, height: visualStyle.shortEdge * .13, border: "2px solid " + visualStyle.secondary, borderRadius: 12, background: "rgba(255,255,255,.82)", boxShadow: "5px 5px 0 rgba(13,52,66,.10)" }}}}>
        <div style={{{{ position: "absolute", left: "18%", right: "18%", top: "32%", height: 3, background: visualStyle.accent, boxShadow: "0 12px 0 " + visualStyle.secondary }}}} />
        <div style={{{{ position: "absolute", left: "50%", top: -visualStyle.shortEdge * .055, width: 3, height: visualStyle.shortEdge * .055, background: visualStyle.secondary }}}} />
      </div>
      <div style={{{{ position: "absolute", left: 0, bottom: "8%", width: visualStyle.shortEdge * .12, height: visualStyle.shortEdge * .105, background: visualStyle.accent, border: "3px solid " + visualStyle.secondary, borderRadius: "18% 18% 8% 8%", boxShadow: "4px 5px 0 rgba(13,52,66,.16)" }}}}>
        <div style={{{{ position: "absolute", top: "32%", left: "23%", width: 5, height: 5, borderRadius: "50%", background: "#fff8ec", boxShadow: "14px 0 0 #fff8ec" }}}} />
      </div>
      <div style={{{{ position: "absolute", right: 0, bottom: "8%", display: "flex", flexDirection: "column", gap: 8, width: visualStyle.shortEdge * .2 }}}}>
        <div style={{{{ padding: "7px 10px", borderRadius: 8, background: "#0d3442", color: "#fff8ec", fontSize: visualStyle.bodyFontSize * .65, fontWeight: 800, textAlign: "center" }}}}>АНАЛИЗ</div>
        <div style={{{{ height: 2, width: "55%", background: visualStyle.accent, alignSelf: "center" }}}} />
        <div style={{{{ padding: "7px 10px", borderRadius: 8, background: "#e7f2ed", border: "1px solid #0d3442", color: "#0d3442", fontSize: visualStyle.bodyFontSize * .65, fontWeight: 800, textAlign: "center" }}}}>РЕШЕНИЕ</div>
      </div>
    </div> : null}}
    <AbsoluteFill style={{{{ justifyContent: justify, padding: visualStyle.safeMargin, transform: "translateX(" + translateX + "px) scale(" + scale + ")", boxSizing: "border-box" }}}}>
      <div style={{{{ display: "flex", flexDirection: "column", alignItems: centered ? "center" : "flex-start", textAlign, maxWidth: "100%", gap: visualStyle.verticalLayout ? 18 : 22 }}}}>
        <div style={{{{ color: accent, fontSize: visualStyle.bodyFontSize * .82, fontWeight: 800, letterSpacing: visualStyle.style_id === "motion_design" ? 7 : 4, textTransform: visualStyle.eyebrow_transform as any, marginBottom: 4 }}}}>{{scene.shotType || scene.title}}</div>
        <div style={{{{ color: visualStyle.muted_text, fontSize: visualStyle.bodyFontSize, lineHeight: 1.35, maxWidth: titleMaxWidth }}}}>{{scene.visual}}</div>
        <div style={{{{ color: visualStyle.text, fontSize: titleSize, fontWeight: visualStyle.title_weight, lineHeight: 1.04, maxWidth: titleMaxWidth, textTransform: visualStyle.title_transform as any, textShadow: visualStyle.style_id === "hand_drawn_2d" ? "1px 2px 0 rgba(164,71,50,.14)" : "none" }}}}>{{scene.title}}</div>
        {{scene.action ? <div style={{{{ marginTop: 4, fontSize: visualStyle.bodyFontSize * 1.12, color: accent, fontWeight: 700, maxWidth: titleMaxWidth }}}}>{{scene.action}}</div> : null}}
        {{scene.composition && !visualStyle.verticalLayout ? <div style={{{{ fontSize: visualStyle.bodyFontSize * .76, color: visualStyle.muted_text, opacity: .8, maxWidth: "82%" }}}}>{{scene.composition}}</div> : null}}
      </div>
    </AbsoluteFill>
    {{scene.camera ? <div style={{{{ position: "absolute", top: visualStyle.safeMargin * .55, right: visualStyle.safeMargin, maxWidth: "34%", textAlign: "right", fontSize: visualStyle.bodyFontSize * .62, color: visualStyle.muted_text, opacity: .72 }}}}>{{scene.camera}}</div> : null}}
    <div style={{{{ position: "absolute", left: visualStyle.safeMargin, right: visualStyle.safeMargin, bottom: captionBottom, textAlign: "center", fontSize: visualStyle.captionFontSize, fontWeight: 650, lineHeight: 1.25, color: visualStyle.text, background: visualStyle.panel_background, border: visualStyle.panel_border, padding: visualStyle.safeMargin * .18 + "px " + visualStyle.safeMargin * .24 + "px", borderRadius: visualStyle.panel_radius, boxSizing: "border-box" }}}}>{{scene.caption}}</div>
    <div style={{{{ position: "absolute", left: 0, bottom: 0, width: (progress * 100) + "%", height: Math.max(4, visualStyle.shortEdge * .005), background: accent }}}} />
  </AbsoluteFill>;
}};

export const Video: React.FC = () => {{
  let from = 0;
  // TTS audio track is attached per scene when voiceoverSrc is present.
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
