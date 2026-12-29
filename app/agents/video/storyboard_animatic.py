from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any, Mapping

from app.agents.video.models import SceneSpec
from app.agents.video.planning import ScenarioOption


def validate_scenario_payload(payload: Mapping[str, Any]) -> ScenarioOption:
    """Convert untrusted planner JSON into validated typed scene data."""
    if not isinstance(payload, Mapping):
        raise ValueError("scenario must be a JSON object")
    try:
        encoded_size = len(json.dumps(payload, ensure_ascii=True).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise ValueError("scenario must contain JSON-compatible values") from exc
    if encoded_size > 200_000:
        raise ValueError("scenario payload must not exceed 200 KB")

    def scenario_text(key: str, limit: int, *, required: bool = True) -> str:
        value = payload.get(key, "")
        if not isinstance(value, str) or (required and not value.strip()) or len(value) > limit:
            raise ValueError(f"{key} must be a string of at most {limit} characters")
        return value.strip()

    scenario_text("title", 160)
    scenario_text("premise", 1500)
    scenario_text("creative_direction", 1000)
    scenario_text("audience", 500)
    scenario_text("music_direction", 500, required=False)
    scenario_text("sound_design", 500, required=False)
    raw_scenes = payload.get("scenes")
    if not isinstance(raw_scenes, list) or not 3 <= len(raw_scenes) <= 120:
        raise ValueError("scenario must contain between 3 and 120 storyboard scenes")
    allowed_scene_fields = set(SceneSpec.__dataclass_fields__)
    scenes: list[SceneSpec] = []
    for raw in raw_scenes:
        if not isinstance(raw, Mapping):
            raise ValueError("each storyboard scene must be a JSON object")
        unknown = set(raw) - allowed_scene_fields
        if unknown:
            raise ValueError("unsupported storyboard scene fields: " + ", ".join(sorted(unknown)))
        limits = {
            "title": 160, "visual_description": 1800, "narration": 1800,
            "on_screen_text": 240, "motion": 120, "transition": 24,
            "asset_name": 160, "composition": 400, "action": 500,
            "camera": 300, "shot_type": 120, "lighting": 240,
            "music_cue": 240, "asset_prompt": 800,
        }
        for field, limit in limits.items():
            value = raw.get(field, "")
            if not isinstance(value, str) or len(value) > limit:
                raise ValueError(f"scene {field} must be a string of at most {limit} characters")
        duration_value = raw.get("duration_seconds", 5.0)
        if isinstance(duration_value, bool) or not isinstance(duration_value, (int, float)):
            raise ValueError("scene duration_seconds must be a finite number")
        values = dict(raw)
        values["duration_seconds"] = float(duration_value)
        palette = values.get("color_palette") or ()
        effects = values.get("sound_effects") or ()
        if not isinstance(palette, (list, tuple)) or len(palette) > 8 or any(
            not isinstance(item, str) or not item.strip() or len(item) > 32 for item in palette
        ):
            raise ValueError("scene color_palette must contain at most eight short text colors")
        if not isinstance(effects, (list, tuple)) or len(effects) > 12 or any(
            not isinstance(item, str) or not item.strip() or len(item) > 240 for item in effects
        ):
            raise ValueError("scene sound_effects must contain at most twelve short descriptions")
        values["color_palette"] = tuple(palette)
        values["sound_effects"] = tuple(effects)
        scenes.append(SceneSpec(**values))
    scene_narration = "\\n".join(scene.narration for scene in scenes)
    generated_script = "\\n\\n".join(
        f"{scene.title}: {scene.visual_description}\\n{scene.narration}"
        for scene in scenes
    )
    script = scenario_text("script", 20_000, required=False) or generated_script
    narration = scenario_text("narration", 20_000, required=False) or scene_narration
    raw_target_duration = payload.get(
        "target_duration_seconds",
        round(sum(scene.duration_seconds for scene in scenes)),
    )
    if isinstance(raw_target_duration, bool) or not isinstance(raw_target_duration, int):
        raise ValueError("target_duration_seconds must be an integer")
    raw_key_points = payload.get("key_points", ())
    if not isinstance(raw_key_points, (list, tuple)) or any(
        not isinstance(item, str) or not item.strip() for item in raw_key_points
    ):
        raise ValueError("key_points must be a list of non-empty strings")
    return ScenarioOption(
        title=str(payload.get("title", "")),
        premise=str(payload.get("premise", "")),
        creative_direction=str(payload.get("creative_direction", "")),
        audience=str(payload.get("audience", "General")),
        script=script,
        narration=narration,
        target_duration_seconds=raw_target_duration,
        hook=str(payload.get("hook", scenes[0].narration[:240])),
        key_points=tuple(raw_key_points),
        ending=str(payload.get("ending", scenes[-1].narration)),
        scenes=tuple(scenes),
        music_direction=str(payload.get("music_direction", "")),
        sound_design=str(payload.get("sound_design", "")),
        music_mood=str(payload.get("music_mood", "off")).casefold(),
    )


def scenario_to_dict(scenario: ScenarioOption) -> dict[str, Any]:
    return asdict(scenario)


def build_storyboard_animatic_module(scenario: ScenarioOption) -> str:
    """Build deterministic, sandbox-safe Canvas motion graphics from validated storyboard data.

    This is a procedural animatic: it visualizes scene timing, titles, descriptions and
    narration without executing model-supplied JavaScript or pretending to generate footage.
    """
    data = json.dumps(scenario_to_dict(scenario), ensure_ascii=False, separators=(",", ":")).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return f'''// Generated by Oleg from a validated storyboard. Procedural animatic, not generated footage.
const STORYBOARD = {data};

export default k => {{
  const font = k.font("libre-franklin", "libre-franklin/libre-franklin-latin-800-normal.woff2");
  const scenes = STORYBOARD.scenes;
  const total = scenes.reduce((sum, scene) => sum + Number(scene.duration_seconds), 0);
  const clamp = value => Math.max(0, Math.min(1, value));
  const wrap = (ctx, text, maxWidth, maxLines) => {{
    const words = String(text || "").split(/\\s+/).filter(Boolean);
    const lines = [];
    let line = "";
    for (const word of words) {{
      const candidate = line ? line + " " + word : word;
      if (line && ctx.measureText(candidate).width > maxWidth) {{
        lines.push(line);
        line = word;
      }} else line = candidate;
    }}
    if (line) lines.push(line);
    return lines.slice(0, maxLines);
  }};
  return (g, t) => {{
    const time = Math.max(0, t % Math.max(0.1, total));
    let cursor = 0;
    let index = scenes.length - 1;
    for (let i = 0; i < scenes.length; i++) {{
      if (time < cursor + Number(scenes[i].duration_seconds)) {{ index = i; break; }}
      cursor += Number(scenes[i].duration_seconds);
    }}
    const scene = scenes[index];
    const duration = Math.max(0.5, Number(scene.duration_seconds));
    const local = clamp((time - cursor) / duration);
    const palette = (scene.color_palette || []).filter(value => /^#[0-9a-fA-F]{{6}}$/.test(value));
    const background = palette[0] || "#101b2b";
    const accent = palette[1] || "#e8b65a";
    const foreground = palette[2] || "#f4f1e8";
    const secondary = palette[3] || "#6d9db0";
    const ease = 1 - Math.pow(1 - local, 3);
    const scale = 0.88 + 0.12 * ease;
    const minSide = Math.min(k.W, k.H);
    const cx = k.W * 0.5;
    const cy = k.H * 0.37;
    g.fillStyle = background;
    g.fillRect(0, 0, k.W, k.H);

    // Animated scene motif: layered rings, orbiting nodes and a rising accent panel.
    g.save();
    g.translate(cx, cy);
    g.rotate((index % 2 ? -1 : 1) * (1 - local) * 0.12);
    g.scale(scale, scale);
    for (let ring = 3; ring >= 1; ring--) {{
      g.beginPath();
      g.arc(0, 0, minSide * (0.095 + ring * 0.055), 0, Math.PI * 2);
      g.strokeStyle = ring === 1 ? accent : secondary;
      g.globalAlpha = 0.18 + (ring === 1 ? 0.52 * ease : 0.12);
      g.lineWidth = Math.max(2, minSide * 0.004);
      g.stroke();
    }}
    g.globalAlpha = 1;
    const orbit = minSide * 0.22;
    for (let node = 0; node < 5; node++) {{
      const angle = time * (0.35 + node * 0.04) + node * Math.PI * 2 / 5;
      const x = Math.cos(angle) * orbit;
      const y = Math.sin(angle) * orbit * 0.62;
      g.beginPath();
      g.arc(x, y, minSide * (0.012 + 0.006 * Math.sin(time * 2 + node)), 0, Math.PI * 2);
      g.fillStyle = node % 2 ? secondary : accent;
      g.fill();
    }}
    g.restore();

    const margin = k.W * 0.075;
    const titleSize = Math.max(24, Math.round(k.W * 0.052));
    g.fillStyle = foreground;
    g.font = "bold " + titleSize + "px \\"libre-franklin\\"";
    const titleLines = wrap(g, scene.title, k.W - margin * 2, 2);
    titleLines.forEach((line, lineIndex) => g.fillText(line, margin, k.H * 0.68 + lineIndex * titleSize * 1.12));

    g.fillStyle = accent;
    g.fillRect(margin, k.H * 0.635, k.W * (0.16 + 0.22 * ease), Math.max(3, k.H * 0.005));
    g.fillStyle = foreground;
    g.globalAlpha = 0.82;
    g.font = Math.max(15, Math.round(k.W * 0.022)) + "px \\"libre-franklin\\"";
    const description = wrap(g, scene.visual_description, k.W - margin * 2, 3);
    description.forEach((line, lineIndex) => g.fillText(line, margin, k.H * 0.78 + lineIndex * k.H * 0.034));
    g.globalAlpha = 1;

    g.fillStyle = secondary;
    g.font = "bold " + Math.max(12, Math.round(k.W * 0.016)) + "px \\"libre-franklin\\"";
    g.fillText(String(index + 1).padStart(2, "0") + " / " + String(scenes.length).padStart(2, "0"), margin, k.H * 0.94);

    const caption = k.caption(t);
    if (caption && caption.words && caption.words.length) {{
      g.font = "bold " + Math.max(15, Math.round(k.W * 0.026)) + "px \\"libre-franklin\\"";
      let x = margin;
      const y = k.H * 0.88;
      for (const word of caption.words) {{
        const label = word.w + " ";
        const width = k.measure(label, g.font).w;
        if (x + width > k.W - margin) break;
        g.globalAlpha = word.state === "now" ? 1 : 0.68;
        g.fillStyle = foreground;
        g.fillText(label, x, y);
        x += width;
      }}
      g.globalAlpha = 1;
    }}
  }};
}};
'''


__all__ = [
    "validate_scenario_payload",
    "scenario_to_dict",
    "build_storyboard_animatic_module",
]
