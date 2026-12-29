from __future__ import annotations

from dataclasses import asdict, dataclass

from app.agents.video.models import VideoProject


@dataclass(frozen=True, slots=True)
class VisualRenderConfig:
    """Style-specific motion-graphics treatment used by the Remotion compiler.

    These are procedural graphic treatments, not a substitute for generated
    photographic/3D scene assets. Asset compositing is a separate pipeline stage.
    """

    style_id: str
    background: str
    accent: str
    secondary: str
    text: str
    muted_text: str
    font_family: str
    title_weight: int
    title_transform: str
    panel_background: str
    panel_border: str
    panel_radius: int
    texture: str
    alignment: str
    eyebrow_transform: str


_STYLE_CONFIGS: dict[str, VisualRenderConfig] = {
    "cinematic_3d": VisualRenderConfig(
        "cinematic_3d", "#08111f", "#e7b66a", "#547caa", "#f7f4ed", "#b8c5d5",
        "Arial, sans-serif", 800, "none", "rgba(5, 10, 19, .72)",
        "1px solid rgba(231,182,106,.42)", 18,
        "radial-gradient(ellipse at 78% 18%, rgba(84,124,170,.42), transparent 58%), linear-gradient(135deg,#101d31,#050912)",
        "left", "uppercase",
    ),
    "stylized_3d": VisualRenderConfig(
        "stylized_3d", "#21143b", "#ffcb68", "#ff6d9a", "#fff9f0", "#e1cce9",
        "Trebuchet MS, Arial, sans-serif", 900, "none", "rgba(44, 25, 68, .76)",
        "3px solid rgba(255,203,104,.8)", 34,
        "radial-gradient(circle at 18% 22%, rgba(255,109,154,.5), transparent 34%), radial-gradient(circle at 82% 78%, rgba(91,179,255,.4), transparent 36%), linear-gradient(145deg,#38205d,#17102d)",
        "center", "uppercase",
    ),
    "hand_drawn_2d": VisualRenderConfig(
        "hand_drawn_2d", "#f2e7cb", "#a44732", "#315c50", "#2c2924", "#655b4d",
        "Georgia, serif", 700, "none", "rgba(255,249,232,.88)",
        "2px dashed rgba(164,71,50,.72)", 8,
        "repeating-linear-gradient(0deg,rgba(86,65,43,.035) 0px,rgba(86,65,43,.035) 1px,transparent 1px,transparent 7px), linear-gradient(135deg,#f6edd9,#e8d8b8)",
        "left", "none",
    ),
    "photoreal": VisualRenderConfig(
        "photoreal", "#111820", "#d9e3eb", "#91a8b7", "#ffffff", "#c5d0d8",
        "Arial, sans-serif", 700, "none", "rgba(5, 10, 14, .66)",
        "1px solid rgba(255,255,255,.22)", 6,
        "linear-gradient(120deg,rgba(10,18,26,.92),rgba(22,35,46,.58)), radial-gradient(ellipse at 70% 20%,rgba(145,168,183,.28),transparent 55%)",
        "left", "uppercase",
    ),
    "isometric": VisualRenderConfig(
        "isometric", "#101f29", "#65d6c2", "#e6b86a", "#f3fbf8", "#b9d1ce",
        "Arial, sans-serif", 800, "none", "rgba(13, 35, 43, .82)",
        "2px solid rgba(101,214,194,.58)", 12,
        "linear-gradient(30deg,transparent 48%,rgba(101,214,194,.12) 49%,rgba(101,214,194,.12) 51%,transparent 52%), linear-gradient(150deg,transparent 48%,rgba(101,214,194,.10) 49%,rgba(101,214,194,.10) 51%,transparent 52%), linear-gradient(135deg,#142b38,#0b171f)",
        "center", "uppercase",
    ),
    "motion_design": VisualRenderConfig(
        "motion_design", "#090d19", "#8af0dc", "#9d8cff", "#ffffff", "#aeb8d0",
        "Arial, sans-serif", 900, "uppercase", "rgba(19, 25, 46, .88)",
        "1px solid rgba(138,240,220,.5)", 4,
        "radial-gradient(circle at 12% 18%,rgba(157,140,255,.26),transparent 28%), linear-gradient(125deg,#10182b,#080b14)",
        "left", "uppercase",
    ),
    "animated_explainer": VisualRenderConfig(
        "animated_explainer", "#fff8ec", "#f15b3a", "#0d3442", "#102d3a", "#53666b",
        "Arial, Helvetica, sans-serif", 900, "none", "rgba(255,255,255,.94)",
        "2px solid rgba(241,91,58,.72)", 14,
        "radial-gradient(circle at 12% 18%,rgba(241,91,58,.10) 0px,transparent 3px), radial-gradient(circle at 82% 72%,rgba(13,52,66,.08) 0px,transparent 3px), linear-gradient(135deg,#fffaf1,#f5ead9)",
        "left", "uppercase",
    ),
    "anime_original": VisualRenderConfig(
        "anime_original", "#17152b", "#ff6b9d", "#74d7ff", "#fff8f4", "#c7c0e8",
        "Trebuchet MS, Arial, sans-serif", 900, "none", "rgba(35, 29, 61, .86)",
        "2px solid rgba(255,107,157,.72)", 20,
        "radial-gradient(circle at 75% 22%,rgba(116,215,255,.25),transparent 34%), linear-gradient(140deg,#292348,#121124)",
        "center", "uppercase",
    ),
    "documentary": VisualRenderConfig(
        "documentary", "#202724", "#d7b77b", "#89a39a", "#f5f3ec", "#bdc4bb",
        "Georgia, serif", 700, "none", "rgba(22, 30, 27, .78)",
        "1px solid rgba(215,183,123,.38)", 8,
        "linear-gradient(125deg,rgba(8,15,12,.45),rgba(40,54,47,.18)), radial-gradient(ellipse at 70% 20%,rgba(137,163,154,.2),transparent 55%)",
        "left", "uppercase",
    ),
    "paper_cutout": VisualRenderConfig(
        "paper_cutout", "#f0e2c9", "#c75c3d", "#4f8174", "#332b24", "#6c6255",
        "Georgia, serif", 700, "none", "rgba(255,249,235,.9)",
        "2px dashed rgba(199,92,61,.62)", 6,
        "repeating-linear-gradient(0deg,rgba(80,57,38,.04) 0px,rgba(80,57,38,.04) 1px,transparent 1px,transparent 6px), linear-gradient(135deg,#f7eddc,#e7d2ad)",
        "left", "none",
    ),
    "clay_stop_motion": VisualRenderConfig(
        "clay_stop_motion", "#352b29", "#e9a06e", "#91b9a2", "#fff2df", "#d7c3b4",
        "Trebuchet MS, Arial, sans-serif", 800, "none", "rgba(69, 48, 43, .86)",
        "3px solid rgba(233,160,110,.65)", 24,
        "radial-gradient(circle at 18% 20%,rgba(233,160,110,.22),transparent 35%), linear-gradient(145deg,#493633,#251d1c)",
        "center", "uppercase",
    ),
    "miniature_world": VisualRenderConfig(
        "miniature_world", "#1d2730", "#e7c58b", "#81a8b8", "#f6f1e7", "#c2cbd0",
        "Arial, sans-serif", 800, "none", "rgba(25, 38, 48, .82)",
        "1px solid rgba(231,197,139,.48)", 12,
        "radial-gradient(ellipse at 50% 12%,rgba(129,168,184,.3),transparent 48%), linear-gradient(135deg,#293b49,#111a22)",
        "center", "uppercase",
    ),
    "whiteboard": VisualRenderConfig(
        "whiteboard", "#fbfbf8", "#272727", "#2d80a0", "#202020", "#666666",
        "Comic Sans MS, Trebuchet MS, sans-serif", 700, "none", "rgba(255,255,255,.96)",
        "2px solid rgba(39,39,39,.7)", 3,
        "repeating-linear-gradient(0deg,transparent 0px,transparent 31px,rgba(45,128,160,.08) 32px), linear-gradient(135deg,#ffffff,#f5f6f2)",
        "left", "none",
    ),
}


def build_visual_render_config(project: VideoProject) -> dict[str, object]:
    """Resolve a known style and canvas-aware layout contract for a project."""
    try:
        style = _STYLE_CONFIGS[project.visual_style_id]
    except KeyError as exc:
        raise ValueError(f"unsupported visual style: {project.visual_style_id}") from exc

    width, height = project.width, project.height
    orientation = "landscape" if width > height else "portrait" if height > width else "square"
    short_edge = min(width, height)
    return {
        **asdict(style),
        "orientation": orientation,
        "width": width,
        "height": height,
        "shortEdge": short_edge,
        "safeMargin": round(short_edge * (0.075 if orientation == "portrait" else 0.085)),
        "titleFontSize": round(short_edge * (0.064 if orientation == "portrait" else 0.060)),
        "bodyFontSize": round(short_edge * 0.030),
        "captionFontSize": round(short_edge * (0.030 if orientation == "portrait" else 0.026)),
        "verticalLayout": orientation == "portrait",
    }
