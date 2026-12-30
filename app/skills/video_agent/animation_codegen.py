from __future__ import annotations

import json
import math
import os
import uuid
from pathlib import Path
from typing import Any


class VideoAnimationCodeError(RuntimeError):
    """The selected storyboard cannot be converted into a safe animation draft."""


class VideoAnimationCodeGenerator:
    """Create deterministic, scenario-bound Canvas animation source from a validated timeline."""

    MAX_PLAN_BYTES = 256 * 1024

    def __init__(self, renderer: Any, scenarios: Any) -> None:
        self.renderer = renderer
        self.scenarios = scenarios

    @staticmethod
    def _safe_text(value: Any, field: str, maximum: int = 1200) -> str:
        if not isinstance(value, str):
            raise VideoAnimationCodeError(f"{field} must be a string.")
        value = value.strip()
        if len(value) > maximum:
            raise VideoAnimationCodeError(f"{field} exceeds {maximum} characters.")
        return value

    def _load_plan(self, project_id: str) -> tuple[Path, dict[str, Any]]:
        project = self.renderer._project_path(project_id)
        if not project.is_dir() or project.is_symlink():
            raise VideoAnimationCodeError("Video project is missing or unsafe.")
        validation = self.scenarios.validate(project_id)
        if validation.get("ready") is not True:
            raise VideoAnimationCodeError(
                "Animation generation is blocked until storyboard validation is ready: "
                + "; ".join(validation.get("errors", []))
            )
        path = project / "animation_plan.json"
        if path.is_symlink() or not path.is_file():
            raise VideoAnimationCodeError("animation_plan.json must be a regular file.")
        if path.stat().st_size > self.MAX_PLAN_BYTES:
            raise VideoAnimationCodeError("animation_plan.json exceeds the size limit.")
        try:
            plan = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise VideoAnimationCodeError("animation_plan.json is invalid or unreadable.") from exc
        if not isinstance(plan, dict) or not isinstance(plan.get("scenes"), list):
            raise VideoAnimationCodeError("animation_plan.json has an invalid structure.")
        scenario_id = validation.get("selected_scenario_id")
        if not isinstance(scenario_id, str) or plan.get("scenario_id") != scenario_id:
            raise VideoAnimationCodeError("Animation plan does not match the explicitly selected scenario.")
        return project, plan

    @staticmethod
    def _film_source(plan: dict[str, Any]) -> str:
        scenario_id = plan["scenario_id"]
        scenes = []
        previous_end = 0.0
        for index, raw in enumerate(plan["scenes"], start=1):
            if not isinstance(raw, dict):
                raise VideoAnimationCodeError(f"Scene {index} must be an object.")
            start = raw.get("start_seconds")
            end = raw.get("end_seconds")
            duration = raw.get("duration_seconds")
            if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)) for v in (start, end, duration)):
                raise VideoAnimationCodeError(f"Scene {index} contains invalid timing.")
            if abs(start - previous_end) > 0.001 or end <= start or abs((end - start) - duration) > 0.001:
                raise VideoAnimationCodeError(f"Scene {index} contains a non-contiguous or invalid timeline.")
            previous_end = end
            scenes.append({
                "id": VideoAnimationCodeGenerator._safe_text(raw.get("scene_id"), f"scenes[{index}].scene_id", 80),
                "start": float(start),
                "end": float(end),
                "narration": VideoAnimationCodeGenerator._safe_text(raw.get("narration", ""), f"scenes[{index}].narration", 3000),
                "visual": VideoAnimationCodeGenerator._safe_text(raw.get("visual", ""), f"scenes[{index}].visual", 1200),
                "camera": VideoAnimationCodeGenerator._safe_text(raw.get("camera", ""), f"scenes[{index}].camera", 500),
                "text": VideoAnimationCodeGenerator._safe_text(raw.get("on_screen_text", ""), f"scenes[{index}].on_screen_text", 500),
                "sound": VideoAnimationCodeGenerator._safe_text(raw.get("sound", ""), f"scenes[{index}].sound", 500),
            })
        if not 2 <= len(scenes) <= 12:
            raise VideoAnimationCodeError("Animation plan must contain between 2 and 12 scenes.")
        if previous_end <= 0 or abs(previous_end - float(plan.get("duration_seconds", -1))) > 0.001:
            raise VideoAnimationCodeError("Animation plan duration does not match its final scene.")
        aspect_ratio = plan.get("aspect_ratio")
        valid_aspect_ratio = (
            aspect_ratio in {"9:16", "4:5", "1:1", "16:9"}
            if isinstance(aspect_ratio, str)
            else isinstance(aspect_ratio, list)
            and len(aspect_ratio) == 2
            and all(
                isinstance(value, int) and not isinstance(value, bool)
                and value > 0 and value % 2 == 0
                for value in aspect_ratio
            )
        )
        if not valid_aspect_ratio:
            raise VideoAnimationCodeError("Animation plan contains an unsupported aspect ratio or pixel size.")
        fps = plan.get("fps")
        if isinstance(fps, bool) or not isinstance(fps, int) or not 1 <= fps <= 120:
            raise VideoAnimationCodeError("Animation plan contains an unsupported FPS value.")

        payload = json.dumps(scenes, ensure_ascii=False, separators=(",", ":"))
        total = json.dumps(float(previous_end))
        title = json.dumps(VideoAnimationCodeGenerator._safe_text(plan.get("title", "Video"), "title", 160), ensure_ascii=False)
        return f'''// OLEG_VIDEO_SCENARIO_ID: {scenario_id}
// Generated deterministically from the validated animation_plan.json.
// Original Canvas animation; no network, filesystem, or process access.
const SCENES = {payload};
const TOTAL = {total};
const TITLE = {title};
const PALETTES = [
  ["#101827", "#1d3557", "#f4b942", "#f5f1e8"],
  ["#102a2a", "#1f6f68", "#e7c46a", "#f4f0e6"],
  ["#241b35", "#563d67", "#e79a72", "#f8eee5"],
  ["#182536", "#315b76", "#72c7c2", "#f1f5f9"],
  ["#2b2118", "#72583e", "#d9a441", "#f7edd8"]
];
const clamp = (v, a=0, b=1) => Math.max(a, Math.min(b, v));
const ease = v => {{ v=clamp(v); return v*v*(3-2*v); }};
const hash = text => {{ let h=2166136261; for (let i=0;i<text.length;i++) h=Math.imul(h^text.charCodeAt(i),16777619); return h>>>0; }};
const wrap = (g, text, x, y, maxWidth, lineHeight, maxLines=3) => {{
  const words = String(text || "").split(/\\s+/).filter(Boolean);
  let line="", row=0;
  for (const word of words) {{
    const test = line ? line+" "+word : word;
    if (line && g.measureText(test).width > maxWidth) {{
      g.fillText(line,x,y+row*lineHeight); row++; line=word;
      if (row>=maxLines) break;
    }} else line=test;
  }}
  if (line && row<maxLines) g.fillText(line,x,y+row*lineHeight);
}};
const drawScene = (g, k, scene, local, index) => {{
  const W=k.W, H=k.H, p=ease(local), palette=PALETTES[hash(scene.id)%PALETTES.length];
  const words=(scene.visual+" "+scene.narration).toLowerCase();
  const cx=W*(0.5+0.08*Math.sin(local*Math.PI*2)), cy=H*0.43;
  const radius=Math.min(W,H)*0.18;
  g.fillStyle=palette[0]; g.fillRect(0,0,W,H);
  const glow=g.createRadialGradient(cx,cy,1,cx,cy,Math.max(W,H)*0.72);
  glow.addColorStop(0,palette[1]); glow.addColorStop(1,palette[0]);
  g.fillStyle=glow; g.fillRect(0,0,W,H);
  g.save();
  const camera=scene.camera.toLowerCase();
  const hasCamera=(...terms)=>terms.some(term=>camera.includes(term));
  const panX=hasCamera("left","pan left","влево","слева","панорама влево")?-1:
    hasCamera("right","pan right","вправо","справа","панорама вправо")?1:0;
  const panY=hasCamera("up","tilt up","вверх","наклон вверх")?-1:
    hasCamera("down","tilt down","вниз","наклон вниз")?1:0;
  const pushIn=hasCamera("push in","dolly in","zoom in","наезд","приближен","приблизить");
  const pullOut=hasCamera("pull out","dolly out","zoom out","отъезд","удален","удаление","отдалить");
  const staticShot=hasCamera("static","locked","tripod","неподвиж","статич");
  const orbit=hasCamera("orbit","orbiting","облет","облёт","обход","облет камеры");
  const handheld=hasCamera("handheld","camera shake","shake","дрож","тряск","с рук");
  const tracking=hasCamera("tracking","follow","сопровожд","следован","камера следует");
  const zoom=pushIn?1+0.12*p:pullOut?1.12-0.12*p:staticShot?1:1+0.025*Math.sin(local*Math.PI);
  const shakeX=handheld?Math.sin(local*41+index)*W*0.003:0;
  const shakeY=handheld?Math.cos(local*37+index)*H*0.003:0;
  const trackX=tracking?W*0.018*Math.sin(local*Math.PI*2):0;
  g.translate(W/2 + panX*W*0.035*p + shakeX + trackX,H/2 + panY*H*0.035*p + shakeY);
  g.rotate(orbit?0.035*Math.sin(local*Math.PI*2):0);
  g.scale(zoom,zoom); g.translate(-W/2,-H/2);
  g.globalAlpha=0.16;
  g.strokeStyle=palette[3]; g.lineWidth=Math.max(1,W*0.0015);
  for(let n=0;n<8;n++) {{
    const rr=radius*(0.55+n*0.23)+p*W*0.025;
    g.beginPath(); g.arc(cx,cy,rr,0,Math.PI*2); g.stroke();
  }}
  g.globalAlpha=1;
  const mode=words.match(/city|город|дом|здание|архитект|строитель/)?"city":
    words.match(/data|данн|цифр|граф|аналит|рост|процент|эконом/)?"data":
    words.match(/chip|neural|network|software|computer|robot|ai|технолог|компьют|нейросет|цифров|робот|микросхем|датчик/)?"technology":
    words.match(/car|vehicle|train|ship|plane|road|транспорт|автомобил|поезд|самол[её]т|корабл|дорог/)?"transport":
    words.match(/factory|industrial|machine|engine|production|завод|станок|производств|механизм|цех|оборудован/)?"industry":
    words.match(/money|bank|market|investment|price|budget|currency|деньг|банк|рынок|инвестиц|цен|бюджет|валют/)?"finance":
    words.match(/cell|dna|molecule|biology|medical|virus|клетк|днк|молекул|биолог|медицин|вирус|организм/)?"biology":
    words.match(/product|bottle|package|товар|продукт|упаковк|карточк/)?"product":
    words.match(/nature|природ|лес|дерев|растен|земл|вода|океан|климат/)?"nature":
    words.match(/people|человек|команд|семь|люд|общест|врач|ученик/)?"people":
    words.match(/rocket|космос|планет|звезд|запуск|будущ/)?"space":"abstract";
  g.fillStyle=palette[2]; g.strokeStyle=palette[3]; g.lineWidth=Math.max(3,W*0.008);
  if(mode==="city") {{
    const count=7;
    for(let n=0;n<count;n++) {{
      const bw=W*0.075, bh=H*(0.12+0.1*((n*7+index)%5)/4);
      const x=W*(0.08+n*0.125), y=H*0.69-bh;
      g.globalAlpha=0.55+0.45*p; g.fillRect(x,y,bw,bh);
      g.globalAlpha=0.7; for(let q=0;q<3;q++) g.fillRect(x+bw*0.2+q*bw*0.24,y+bh*0.18,bw*0.1,bh*0.08);
    }}
    g.globalAlpha=1; g.fillRect(0,H*0.7,W,H*0.012);
  }} else if(mode==="data") {{
    for(let n=0;n<7;n++) {{
      const bh=H*(0.12+0.32*((hash(scene.id+n)%100)/100))*p;
      g.globalAlpha=0.5+0.5*p; g.fillRect(W*(0.12+n*0.11),H*0.68-bh,W*0.065,bh);
    }}
    g.globalAlpha=1; g.beginPath(); g.moveTo(W*0.1,H*0.57);
    for(let n=0;n<7;n++) g.lineTo(W*(0.14+n*0.11),H*(0.48-0.18*Math.sin((n+local*2)*0.7)));
    g.stroke();
  }} else if(mode==="technology") {{
    const chipX=W*0.5, chipY=H*0.43, chip=W*0.25;
    g.globalAlpha=0.25; g.strokeStyle=palette[3]; g.lineWidth=Math.max(2,W*0.004);
    for(let n=0;n<12;n++) {{
      const side=n%4, step=Math.floor(n/4), offset=(step-1)*chip*0.42;
      g.beginPath();
      if(side===0) {{ g.moveTo(chipX+offset,chipY-chip*0.5); g.lineTo(chipX+offset,chipY-chip*0.9); g.lineTo(W*(0.1+step*0.06),H*0.12); }}
      if(side===1) {{ g.moveTo(chipX+chip*0.5,chipY+offset); g.lineTo(chipX+chip*0.9,chipY+offset); g.lineTo(W*0.88,H*(0.2+step*0.08)); }}
      if(side===2) {{ g.moveTo(chipX-offset,chipY+chip*0.5); g.lineTo(chipX-offset,chipY+chip*0.9); g.lineTo(W*(0.18+step*0.07),H*0.86); }}
      if(side===3) {{ g.moveTo(chipX-chip*0.5,chipY-offset); g.lineTo(chipX-chip*0.9,chipY-offset); g.lineTo(W*0.12,H*(0.22+step*0.07)); }}
      g.stroke();
    }}
    g.globalAlpha=1; g.fillStyle=palette[2]; g.fillRect(chipX-chip*0.5,chipY-chip*0.5,chip,chip);
    g.strokeStyle=palette[3]; g.lineWidth=Math.max(3,W*0.009); g.strokeRect(chipX-chip*0.5,chipY-chip*0.5,chip,chip);
    g.fillStyle=palette[0]; g.font="800 "+Math.round(W*0.055)+"px Arial"; g.textAlign="center";
    g.fillText("AI",chipX,chipY+W*0.018); g.textAlign="left";
    for(let n=0;n<8;n++) {{
      const x=W*(0.12+(n%4)*0.25), y=H*(0.16+Math.floor(n/4)*0.55);
      g.globalAlpha=0.35+0.65*Math.abs(Math.sin(local*3+n)); g.beginPath(); g.arc(x,y,W*0.009,0,Math.PI*2); g.fill();
    }}
    g.globalAlpha=1;
  }} else if(mode==="transport") {{
    const roadY=H*0.7;
    g.fillStyle=palette[1]; g.fillRect(0,roadY,W,H*0.18);
    g.strokeStyle=palette[3]; g.lineWidth=Math.max(3,W*0.006); g.setLineDash([W*0.04,W*0.03]);
    g.beginPath(); g.moveTo(0,roadY+H*0.09); g.lineTo(W,roadY+H*0.09); g.stroke(); g.setLineDash([]);
    const x=W*(0.18+0.5*p), y=roadY-H*0.14;
    g.fillStyle=palette[2]; g.beginPath(); g.moveTo(x,y+H*0.08); g.lineTo(x+W*0.08,y); g.lineTo(x+W*0.3,y); g.lineTo(x+W*0.38,y+H*0.08); g.closePath(); g.fill();
    g.fillRect(x,y+H*0.08,W*0.38,H*0.1);
    g.fillStyle=palette[0]; for(const wx of [x+W*0.07,x+W*0.29]) {{ g.beginPath(); g.arc(wx,y+H*0.19,W*0.035,0,Math.PI*2); g.fill(); }}
  }} else if(mode==="industry") {{
    const base=H*0.7;
    g.fillStyle=palette[1]; g.fillRect(W*0.12,base-H*0.24,W*0.76,H*0.24);
    g.fillStyle=palette[2]; g.beginPath(); g.moveTo(W*0.12,base-H*0.24); g.lineTo(W*0.27,base-H*0.39); g.lineTo(W*0.42,base-H*0.24); g.lineTo(W*0.57,base-H*0.39); g.lineTo(W*0.72,base-H*0.24); g.closePath(); g.fill();
    for(let n=0;n<3;n++) {{ const x=W*(0.22+n*0.25); g.fillStyle=palette[3]; g.fillRect(x,base-H*(0.55+(n%2)*0.08),W*0.07,H*0.31); g.globalAlpha=0.25+0.2*Math.sin(local*3+n); g.beginPath(); g.arc(x+W*0.04,base-H*0.62,W*(0.04+0.01*Math.sin(local*2+n)),0,Math.PI*2); g.fill(); g.globalAlpha=1; }}
    g.fillStyle=palette[0]; for(let n=0;n<8;n++) g.fillRect(W*(0.19+(n%4)*0.16),base-H*0.18,W*0.055,H*0.065);
  }} else if(mode==="finance") {{
    const coinX=W*0.34, coinY=H*0.43, coinR=Math.min(W,H)*0.14;
    g.fillStyle=palette[2]; g.beginPath(); g.arc(coinX,coinY,coinR*(0.92+0.05*Math.sin(local*3)),0,Math.PI*2); g.fill();
    g.strokeStyle=palette[3]; g.lineWidth=Math.max(3,W*0.009); g.stroke();
    g.fillStyle=palette[0]; g.font="800 "+Math.round(coinR*1.1)+"px Arial"; g.textAlign="center"; g.fillText("₽",coinX,coinY+coinR*0.38); g.textAlign="left";
    for(let n=0;n<5;n++) {{ const bh=H*(0.12+0.22*((n*17)%7)/6)*p; g.fillStyle=palette[3]; g.fillRect(W*(0.58+n*0.065),H*0.7-bh,W*0.045,bh); }}
    g.strokeStyle=palette[2]; g.beginPath(); g.moveTo(W*0.55,H*0.43); g.lineTo(W*0.68,H*0.32); g.lineTo(W*0.78,H*0.38); g.lineTo(W*0.9,H*0.2); g.stroke();
  }} else if(mode==="biology") {{
    const cx2=W*0.5, cy2=H*0.43, r2=Math.min(W,H)*0.2;
    g.fillStyle=palette[1]; g.globalAlpha=0.72; g.beginPath(); g.arc(cx2,cy2,r2*(0.9+0.04*Math.sin(local*2)),0,Math.PI*2); g.fill(); g.globalAlpha=1;
    g.strokeStyle=palette[3]; g.lineWidth=Math.max(2,W*0.004);
    for(let n=0;n<8;n++) {{ const a=n*Math.PI/4+local*0.2, x=cx2+Math.cos(a)*r2*0.72, y=cy2+Math.sin(a)*r2*0.72; g.beginPath(); g.moveTo(cx2,cy2); g.lineTo(x,y); g.stroke(); g.fillStyle=palette[2]; g.beginPath(); g.arc(x,y,r2*0.11,0,Math.PI*2); g.fill(); }}
    g.fillStyle=palette[2]; g.beginPath(); g.arc(cx2,cy2,r2*0.26,0,Math.PI*2); g.fill();
  }} else if(mode==="product") {{
    const bx=W*0.5, by=H*0.62, bw=W*0.28, bh=H*0.34;
    g.fillStyle=palette[1]; g.beginPath(); g.ellipse(bx,by+bh*0.42,bw*0.9,bh*0.16,0,0,Math.PI*2); g.fill();
    g.fillStyle=palette[2]; g.fillRect(bx-bw*0.5,by-bh*0.5,bw,bh*0.72);
    g.fillStyle=palette[3]; g.fillRect(bx-bw*0.25,by-bh*0.42,bw*0.5,bh*0.11);
    g.strokeStyle=palette[3]; g.lineWidth=Math.max(2,W*0.004); g.strokeRect(bx-bw*0.5,by-bh*0.5,bw,bh*0.72);
    g.globalAlpha=0.55; g.fillStyle=palette[0]; g.font="700 "+Math.round(W*0.035)+"px Arial"; g.textAlign="center"; g.fillText("PRODUCT",bx,by+bh*0.04); g.textAlign="left"; g.globalAlpha=1;
  }} else if(mode==="nature") {{
    for(let n=0;n<9;n++) {{
      const x=W*(0.08+n*0.105), h=H*(0.12+0.18*((n*13)%7)/6);
      g.beginPath(); g.moveTo(x,H*0.72); g.lineTo(x,H*0.72-h); g.stroke();
      g.beginPath(); g.arc(x,H*0.72-h,radius*(0.24+0.08*Math.sin(local*3+n)),0,Math.PI*2); g.fill();
    }}
    g.globalAlpha=0.4; g.fillRect(0,H*0.72,W,H*0.012); g.globalAlpha=1;
  }} else if(mode==="people") {{
    for(let n=0;n<5;n++) {{
      const x=W*(0.2+n*0.15), y=H*(0.54+0.025*Math.sin(local*3+n));
      g.beginPath(); g.arc(x,y,radius*0.22,0,Math.PI*2); g.fill();
      g.fillRect(x-radius*0.25,y+radius*0.3,radius*0.5,radius*0.85);
    }}
  }} else if(mode==="space") {{
    for(let n=0;n<24;n++) {{
      const x=(hash(scene.id+":"+n)%1000)/1000*W, y=(hash("star"+scene.id+n)%1000)/1000*H;
      g.globalAlpha=0.3+0.7*Math.abs(Math.sin(local*2+n)); g.beginPath(); g.arc(x,y,Math.max(1,W*0.003),0,Math.PI*2); g.fill();
    }}
    g.globalAlpha=1; g.beginPath(); g.arc(cx,cy,radius*(0.7+0.12*Math.sin(local*2)),0,Math.PI*2); g.fill();
    g.strokeStyle=palette[3]; g.beginPath(); g.ellipse(cx,cy,radius*1.6,radius*0.42,-0.25,0,Math.PI*2); g.stroke();
  }} else {{
    for(let n=0;n<6;n++) {{
      const a=local*Math.PI*2+n*Math.PI/3, r=radius*(0.6+0.2*Math.sin(local*3+n));
      const x=cx+Math.cos(a)*r, y=cy+Math.sin(a)*r;
      g.globalAlpha=0.65; g.beginPath(); g.arc(x,y,radius*(0.12+0.035*Math.sin(local*4+n)),0,Math.PI*2); g.fill();
    }}
    g.globalAlpha=1;
    g.beginPath(); g.arc(cx,cy,radius*(0.38+0.05*Math.sin(local*4)),0,Math.PI*2); g.stroke();
  }}
  g.restore();
  const headline=scene.text || scene.id;
  const fade=ease(Math.min(1,local/0.18));
  g.globalAlpha=fade; g.fillStyle=palette[3]; g.textAlign="left";
  g.font="800 "+Math.round(W*0.075)+"px Arial";
  wrap(g,headline,W*0.08,H*0.70,W*0.82,Math.round(W*0.075),2);
  g.globalAlpha=0.82; g.font="500 "+Math.round(W*0.031)+"px Arial";
  wrap(g,scene.visual,W*0.08,H*0.76,W*0.82,Math.round(W*0.028),2);
  g.globalAlpha=1;
  g.fillStyle=palette[2]; g.fillRect(W*0.08,H*0.965,W*0.84,Math.max(3,H*0.004));
  g.fillRect(W*0.08,H*0.965,W*0.84*clamp(local),Math.max(3,H*0.004));
  g.fillStyle=palette[3]; g.textAlign="left"; g.font="600 "+Math.round(W*0.024)+"px Arial";
  g.fillText(TITLE,W*0.08,H*0.075);
  g.textAlign="right";
  g.fillText(String(index+1).padStart(2,"0")+" / "+String(SCENES.length).padStart(2,"0"),W*0.92,H*0.075);
  g.textAlign="left";
  const caption=k.caption(tGlobal);
  if(caption && caption.words && caption.words.length) {{
    const active=caption.words.filter(w=>w.state==="now" || w.state==="next").slice(0,7);
    if(active.length) {{
      const text=active.map(w=>w.w).join(" ");
      g.font="700 "+Math.round(W*0.036)+"px Arial";
      const tw=Math.min(W*0.84,g.measureText(text).width+W*0.08);
      g.fillStyle="rgba(0,0,0,0.58)"; g.fillRect((W-tw)/2,H*0.62,tw,H*0.06);
      g.fillStyle=palette[3]; g.textAlign="center"; g.fillText(text,W/2,H*0.66); g.textAlign="left";
    }}
  }}
}};
let tGlobal=0;
export default k => (g,t) => {{
  tGlobal=t;
  const sceneIndex=SCENES.findIndex(s=>t>=s.start && t<s.end);
  const index=sceneIndex<0?(t>=TOTAL?SCENES.length-1:0):sceneIndex;
  const scene=SCENES[index];
  const local=clamp((t-scene.start)/Math.max(0.001,scene.end-scene.start));
  const next=SCENES[index+1];
  drawScene(g,k,scene,local,index);
  if(next && local>0.88) {{
    const alpha=ease((local-0.88)/0.12);
    g.save(); g.globalAlpha=alpha; g.fillStyle=PALETTES[hash(next.id)%PALETTES.length][0]; g.fillRect(0,0,k.W,k.H); g.restore();
  }}
}};
'''
    @staticmethod
    def _sound_events(plan: dict[str, Any]) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        silent_words = {"silent", "silence", "none", "no sound", "без звука", "тишина", "без звуков"}
        for index, raw in enumerate(plan.get("scenes", []), start=1):
            if not isinstance(raw, dict):
                continue
            description = raw.get("sound", "")
            if not isinstance(description, str) or not description.strip() or description.strip().casefold() in silent_words:
                continue
            cue_id = raw.get("sound_cue_id")
            if not isinstance(cue_id, str) or not cue_id.startswith("oleg_scene_"):
                raise VideoAnimationCodeError(f"Scene {index} has sound but no scenario-bound score cue.")
            if not cue_id.replace("_", "").isalnum() or len(cue_id) > 60:
                raise VideoAnimationCodeError(f"Scene {index} has an invalid sound cue identifier.")
            events.append({
                "cue_id": cue_id,
                "description": VideoAnimationCodeGenerator._safe_text(description, f"scenes[{index}].sound", 500),
                "seed": 1701 + index * 97,
                "scene_index": index,
            })
        return events

    @staticmethod
    def _sound_source(plan: dict[str, Any]) -> str:
        scenario_id = plan["scenario_id"]
        events = VideoAnimationCodeGenerator._sound_events(plan)
        payload = json.dumps(events, ensure_ascii=False, separators=(",", ":"))
        return f'''// OLEG_VIDEO_SCENARIO_ID: {scenario_id}
// Original deterministic procedural sound effects. No downloads, imports or external processes.
const EVENTS = {payload};
const contains = (text, words) => words.some(word => text.includes(word));

function makeCue(s, event) {{
  const text = event.description.toLowerCase();
  const seed = event.seed;
  let sound;
  let level = -12;

  if (contains(text, ["impact", " удар", "удар", "паден", "столкнов", "crash", "hit", "thud", "boom", "взрыв", "хлоп"])) {{
    const click = s.filter(s.noise(0.018, seed), "high", 2800, 0.8);
    const body = s.body(s.knock(1.5, seed + 1), [[87, 0.24, 0.9], [163, 0.18, 0.55], [287, 0.1, 0.24]], 0.28);
    const low = s.env(s.tone(0.32, t => Math.max(42, 112 - 170 * t), "sine"), [[0, 0.65], [0.32, 0]]);
    sound = s.mix([click, 0, 0.22], [body, 0, 0.78], [low, 0.012, 0.24]);
    level = -8;
  }} else if (contains(text, ["click", "tick", "tap", "switch", "key", "клик", "щелч", "кноп", "переключ"])) {{
    const click = s.filter(s.noise(0.025, seed), "high", 3200, 0.9);
    const body = s.body(s.knock(0.2, seed + 1), [[2140, 0.035, 0.8], [1170, 0.06, 0.24], [430, 0.08, 0.08]], 0.08);
    sound = s.mix([click, 0, 0.3], [body, 0, 0.72]);
    level = -10;
  }} else if (contains(text, ["whoosh", "sweep", "wind", "swish", "воздух", "свист", "взмах", "переход"])) {{
    const air = s.filter(s.noise(0.68, seed), "band", t => 420 + 1900 * Math.sin(Math.PI * t / 0.68), 0.72);
    sound = s.env(air, [[0, 0], [0.12, 0.72], [0.42, 0.48], [0.68, 0]]);
    level = -13;
  }} else if (contains(text, ["water", "rain", "splash", "wave", "вода", "дожд", "брызг", "волна", "капл"])) {{
    const drops = s.filter(s.noise(0.72, seed), "low", 1150, 0.8);
    const sparkle = s.filter(s.noise(0.42, seed + 1), "high", 4200, 0.7);
    sound = s.mix(
      [s.env(drops, [[0, 0], [0.08, 0.62], [0.48, 0.42], [0.72, 0]]), 0, 0.8],
      [s.env(sparkle, [[0, 0], [0.12, 0.35], [0.34, 0]]), 0.04, 0.22]
    );
    level = -13;
  }} else if (contains(text, ["paper", "page", "rustle", "cloth", "лист", "бумаг", "страниц", "шелест", "ткан"])) {{
    const texture = s.filter(s.noise(0.38, seed), "band", 1850, 0.95);
    sound = s.env(texture, [[0, 0], [0.04, 0.48], [0.19, 0.24], [0.38, 0]]);
    level = -14;
  }} else if (contains(text, ["bell", "chime", "glass", "ring", "колокол", "звон", "стекл", "хруст"])) {{
    sound = s.body(s.knock(0.35, seed), [[612, 0.72, 0.8], [947, 0.88, 0.48], [1381, 0.55, 0.22], [2017, 0.32, 0.1]], 0.82);
    level = -12;
  }} else if (contains(text, ["beep", "electronic", "digital", "pulse", "signal", "сигнал", "электрон", "импульс", "пик"])) {{
    const tone = s.tone(0.34, t => 520 + 360 * Math.sin(Math.PI * t / 0.34), "sine");
    sound = s.env(tone, [[0, 0], [0.025, 0.7], [0.22, 0.42], [0.34, 0]]);
    level = -13;
  }} else {{
    const texture = s.filter(s.noise(0.34, seed), "band", 1450 + (event.scene_index % 4) * 260, 0.82);
    const body = s.body(s.knock(0.8 + (event.scene_index % 3) * 0.25, seed + 1), [[240, 0.14, 0.55], [510, 0.1, 0.2]], 0.16);
    sound = s.mix([s.env(texture, [[0, 0], [0.05, 0.42], [0.28, 0.18], [0.34, 0]]), 0, 0.5], [body, 0.015, 0.45]);
    level = -14;
  }}

  return {{ sound: s.room(sound, {{ secs: 0.24, size: 3.2, dark: 0.68, wet: 0.16 }}), level }};
}}

export default s => {{
  for (const event of EVENTS) {{
    const generated = makeCue(s, event);
    s.put(generated.sound, "cue:" + event.cue_id, generated.level);
  }}
}};
'''

    @staticmethod
    def _music_source(plan: dict[str, Any]) -> tuple[str, bool]:
        mood = str(plan.get("music_mood", "off")).casefold()
        if mood not in {"off", "calm", "bright", "pulse", "cinematic"}:
            raise VideoAnimationCodeError(f"Unsupported music mood: {mood}.")
        if mood == "off":
            return "// Original music bed disabled by the selected storyboard.\nexport default s => {};\n", False

        moods = {
            "calm": {"bpm": 70, "chords": [[48, 52, 55, 59], [45, 48, 52, 55], [41, 45, 48, 52], [43, 47, 50, 53]], "level": -25},
            "bright": {"bpm": 84, "chords": [[53, 57, 60, 64], [57, 60, 64, 67], [50, 53, 57, 60], [46, 50, 53, 57]], "level": -23},
            "pulse": {"bpm": 96, "chords": [[50, 53, 57, 60], [46, 50, 53, 57], [43, 46, 50, 53], [45, 48, 52, 55]], "level": -22},
            "cinematic": {"bpm": 76, "chords": [[50, 53, 57, 60], [46, 50, 53, 57], [41, 45, 48, 52], [48, 52, 55, 59]], "level": -24},
        }
        selected = moods[mood]
        duration = float(plan["duration_seconds"])
        voice_windows = [
            [float(scene["start_seconds"]), float(scene["end_seconds"])]
            for scene in plan.get("scenes", [])
            if str(scene.get("narration", "")).strip()
        ]
        payload = json.dumps({
            "duration": duration,
            "bpm": selected["bpm"],
            "chords": selected["chords"],
            "voice_windows": voice_windows,
            "level": selected["level"],
        }, separators=(",", ":"), allow_nan=False)
        source = f'''// Original deterministic procedural music bed. Mood: {mood}. No samples or downloads.
const MUSIC = {payload};
const hz = midi => 440 * Math.pow(2, (midi - 69) / 12);
const CHORD_HZ = MUSIC.chords.map(chord => chord.map(note => hz(note + 12)));
const BASS_HZ = MUSIC.chords.map(chord => hz(chord[0] - 12));
const clamp = value => Math.max(0, Math.min(1, value));
const smooth = value => {{ const x = clamp(value); return x * x * (3 - 2 * x); }};

function duckAt(t) {{
  let voice = 0;
  for (const [start, end] of MUSIC.voice_windows) {{
    const attack = smooth((t - (start - 0.28)) / 0.28);
    const release = 1 - smooth((t - end) / 0.55);
    voice = Math.max(voice, attack * release);
  }}
  return 1 - 0.82 * voice;
}}

function musicSample(t) {{
  const beat = 60 / MUSIC.bpm;
  const chordSpan = beat * 8;
  const chordIndex = Math.floor(t / chordSpan) % MUSIC.chords.length;
  const chord = MUSIC.chords[chordIndex];
  let pad = 0;
  for (let i = 0; i < chord.length; i++) {{
    const frequency = CHORD_HZ[chordIndex][i];
    const detune = i % 2 ? 1.0017 : 0.9983;
    pad += Math.sin(2 * Math.PI * frequency * detune * t + i * 0.31) * (i === 0 ? 0.34 : 0.23);
  }}
  const bassPulse = 0.5 + 0.5 * Math.cos(2 * Math.PI * t / (beat * 2));
  const bass = Math.sin(2 * Math.PI * BASS_HZ[chordIndex] * t) * (0.12 + bassPulse * 0.08);
  const step = Math.floor(t / (beat * 2));
  const localBeat = (t % (beat * 2));
  const motifFrequency = CHORD_HZ[chordIndex][1 + (step % (chord.length - 1))] * 2;\n  const pluck = Math.sin(2 * Math.PI * motifFrequency * t) * Math.exp(-localBeat / 0.38) * 0.11;
  const fadeIn = smooth(t / 1.25);
  const fadeOut = smooth((MUSIC.duration - t) / 2.0);
  return (pad * 0.17 + bass + pluck) * fadeIn * fadeOut * duckAt(t);
}}

export default s => {{
  const bed = s.make(MUSIC.duration, musicSample);
  const softened = s.filter(bed, "low", 5200, 0.7);
  s.put(s.room(softened, {{ secs: 0.35, size: 4.2, dark: 0.72, wet: 0.12 }}), "cue:oleg_music_bed", MUSIC.level);
}};
'''
        return source, True

    def generate(self, project_id: str) -> dict[str, Any]:
        project, plan = self._load_plan(project_id)
        film = self._film_source(plan)
        sound_events = self._sound_events(plan)
        sound = self._sound_source(plan)
        music, music_enabled = self._music_source(plan)
        if music_enabled:
            music_header, music_body = music.split("export default s => {", 1)
            music_declarations = music_header.split("\n", 1)[1]
            sound = sound.replace(
                "const EVENTS = ",
                music_declarations + "\nconst EVENTS = ",
                1,
            )
            sound = sound.replace(
                "export default s => {\n  for (const event of EVENTS) {",
                "export default s => {" + music_body.rsplit("};", 1)[0] + "\n  for (const event of EVENTS) {"
            )
            if "const MUSIC =" not in sound or "function musicSample(t)" not in sound or sound == self._sound_source(plan):
                raise VideoAnimationCodeError("Could not compose the complete procedural music bed into sound.mjs.")
        targets = (project / "film.mjs", project / "sound.mjs")
        for target in targets:
            if target.is_symlink() or (target.exists() and not target.is_file()):
                raise VideoAnimationCodeError(f"Refusing to replace unsafe project file: {target.name}")

        previous = {target.name: target.read_bytes() if target.exists() else None for target in targets}
        staged: list[tuple[Path, Path]] = []
        try:
            for target, content in zip(targets, (film, sound)):
                temp = project / f".{target.name}.{uuid.uuid4().hex}.tmp"
                with temp.open("x", encoding="utf-8", newline="\n") as handle:
                    handle.write(content)
                    handle.flush()
                    os.fsync(handle.fileno())
                staged.append((temp, target))
            for temp, target in staged:
                os.replace(temp, target)
        except Exception:
            for target in targets:
                old = previous[target.name]
                if old is None:
                    target.unlink(missing_ok=True)
                else:
                    rollback = project / f".{target.name}.{uuid.uuid4().hex}.rollback"
                    rollback.write_bytes(old)
                    os.replace(rollback, target)
            raise
        finally:
            for temp, _ in staged:
                temp.unlink(missing_ok=True)

        return {
            "success": True,
            "project_id": project.name,
            "scenario_id": plan["scenario_id"],
            "scene_count": len(plan["scenes"]),
            "duration_seconds": plan["duration_seconds"],
            "film_path": str(targets[0]),
            "sound_path": str(targets[1]),
            "film_bytes": len(film.encode("utf-8")),
            "sound_bytes": len(sound.encode("utf-8")),
            "generator": "deterministic-canvas-v1",
            "sound_design": "procedural_synthesis" if sound_events else "silent_by_request",
            "sound_cues": len(sound_events),
            "music_mood": plan.get("music_mood", "calm"),
            "music_bed": music_enabled,
            "next": "Inspect the generated film.mjs, run a draft render, review the frames and refine the scene code before final-render approval.",
        }
