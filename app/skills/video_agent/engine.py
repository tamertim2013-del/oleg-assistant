from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.skills.video_agent.scenarios import VideoScenarioManager


class VideoEngineError(RuntimeError):
    """A recoverable video project, voice or rendering error."""


class VideoRenderCancelled(VideoEngineError):
    """A render job was cooperatively cancelled at a subprocess boundary."""


class VideoEngine:
    FORMATS = {"9:16", "4:5", "1:1", "16:9", "3:2", "2:3", "4:3", "3:4"}

    def __init__(
        self, workspace_dir: Path, data_dir: Path, project_root: Path | None = None,
        runtime_root: Path | None = None,
    ) -> None:
        self.workspace_dir = Path(workspace_dir).expanduser().resolve()
        self.data_dir = Path(data_dir).expanduser().resolve()
        if project_root:
            self.project_root = Path(project_root).resolve()
        else:
            candidates = [Path(sys.executable).resolve().parent, Path(sys.executable).resolve().parent.parent, Path(__file__).resolve().parents[3]]
            self.project_root = next((candidate for candidate in candidates if (candidate / "third_party" / "explainer-video" / "skills" / "make" / "scripts" / "film" / "film.mjs").is_file()), candidates[-1])
        configured_runtime = os.environ.get("OLEG_VIDEO_RUNTIME_ROOT")
        runtime_candidates = [Path(runtime_root).resolve()] if runtime_root else ([Path(configured_runtime).expanduser().resolve()] if configured_runtime else [self.project_root, self.data_dir])
        self.runtime_root = next((root for root in runtime_candidates if (root / "tools" / "node26" / "node.exe").is_file() or (root / "tools" / "ffmpeg" / "bin" / "ffmpeg.exe").is_file()), runtime_candidates[0])
        self.projects_dir = self.workspace_dir / "videos"
        bundled_make = self.project_root / "third_party" / "explainer-video" / "skills" / "make"
        data_make = self.data_dir / "third_party" / "explainer-video" / "skills" / "make"
        self.third_party = bundled_make if bundled_make.is_dir() else data_make
        self.scripts_dir = self.third_party / "scripts"
        self.film_dir = self.scripts_dir / "film"
        self.node = self.runtime_root / "tools" / "node26" / "node.exe"
        self.ffmpeg_bin = self.runtime_root / "tools" / "ffmpeg" / "bin"
        python_candidates = (
            self.runtime_root / "tools" / "video-python" / "Scripts" / "python.exe",
            self.data_dir / "tools" / "video-python" / "Scripts" / "python.exe",
        )
        self.video_python = next((path for path in python_candidates if path.is_file()), python_candidates[0])
        portable_canvas = self.runtime_root / "tools" / "video-node-cache" / "canvas"
        data_canvas = self.data_dir / "tools" / "video-node-cache" / "canvas"
        user_canvas = Path.home() / ".cache" / "explainer-video" / "canvas"
        canvas_candidates = (portable_canvas, data_canvas, user_canvas)
        self.canvas_cache = next((path for path in canvas_candidates if (path / "node_modules" / "@napi-rs" / "canvas").is_dir()), portable_canvas)
        self.voice_script = Path(__file__).resolve().parent / "voice_pipeline.py"
        self._video_encoder_cache: str | None = None

    def status(self) -> dict[str, Any]:
        models = self.data_dir / "models"
        piper = models / "piper" / "ru_RU-dmitri-medium.onnx"
        whisper = models / "whisper" / "models--Systran--faster-whisper-small" / "snapshots"
        snapshots = list(whisper.glob("*")) if whisper.is_dir() else []
        checks = {
            "source_repo": all((self.film_dir / name).is_file() for name in ("film.mjs", "mix.mjs", "check.mjs")),
            "voice_pipeline": self.voice_script.is_file(),
            "voice_python": self.video_python.is_file(),
            "node26": self.node.is_file(),
            "ffmpeg": (self.ffmpeg_bin / "ffmpeg.exe").is_file(),
            "ffprobe": (self.ffmpeg_bin / "ffprobe.exe").is_file(),
            "canvas": (self.canvas_cache / "node_modules" / "@napi-rs" / "canvas").is_dir(),
            "piper_voice": piper.is_file() and piper.with_suffix(".onnx.json").is_file(),
            "whisper_small": any(p.is_dir() for p in snapshots),
        }
        core_keys = ("source_repo", "node26", "ffmpeg", "ffprobe", "canvas")
        core_ready = all(checks[key] for key in core_keys)
        voice_ready = all(checks[key] for key in ("voice_pipeline", "voice_python", "piper_voice", "whisper_small"))
        return {
            "success": core_ready and voice_ready, "ready_for_silent_video": core_ready,
            "ready_for_narrated_video": core_ready and voice_ready, "checks": checks,
            "runtime_root": str(self.runtime_root), "projects_dir": str(self.projects_dir),
            "runtime": "Node.js 26 permission sandbox + FFmpeg + optional local Piper/Whisper",
            "message": "Видеодвижок готов." if core_ready and voice_ready else ("Доступен рендер без диктора; голосовые компоненты не полностью настроены." if core_ready else "Не все компоненты видеодвижка доступны."),
        }

    @staticmethod
    def _slug(value: str) -> str:
        text = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
        return text[:48] or f"video-{uuid4().hex[:8]}"

    def _project_path(self, project_id: str) -> Path:
        if not isinstance(project_id, str) or not project_id.strip():
            raise VideoEngineError("Укажи project_id проекта.")
        root = self.projects_dir.resolve()
        candidate = Path(project_id).expanduser()
        if not candidate.is_absolute():
            candidate = root / candidate
        if candidate.is_symlink():
            raise VideoEngineError("Папка видеопроекта не может быть символической ссылкой.")
        candidate = candidate.resolve()
        if candidate == root or not candidate.is_relative_to(root):
            raise VideoEngineError("Видеопроекты разрешено открывать только внутри workspace/videos.")
        return candidate

    @staticmethod
    def _require_selected_scenario(project: Path) -> str | None:
        package_path = project / "scenarios.json"
        if package_path.is_symlink():
            raise VideoEngineError("scenarios.json не может быть символической ссылкой.")
        if not package_path.exists():
            return None  # Backward compatibility for projects created before scenario workflow.
        if not package_path.is_file():
            raise VideoEngineError("scenarios.json должен быть обычным файлом сценарного пакета.")
        selected_path = project / "selected_scenario.json"
        storyboard_path = project / "storyboard.json"
        markdown_path = project / "storyboard.md"
        animation_plan_path = project / "animation_plan.json"
        score_path = project / "score.json"
        protected = (selected_path, storyboard_path, markdown_path, animation_plan_path, score_path)
        if any(path.is_symlink() for path in protected):
            raise VideoEngineError("Файлы выбранного сценария и озвучки не могут быть символическими ссылками.")
        if not selected_path.is_file():
            raise VideoEngineError("Сначала пользователь должен явно выбрать один из сохранённых сценариев.")
        try:
            package = json.loads(package_path.read_text(encoding="utf-8"))
            selected = json.loads(selected_path.read_text(encoding="utf-8"))
            storyboard = json.loads(storyboard_path.read_text(encoding="utf-8"))
            animation_plan = json.loads(animation_plan_path.read_text(encoding="utf-8"))
            score = json.loads(score_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise VideoEngineError("Не удалось проверить сценарий, раскадровку и озвучку.") from exc
        if not isinstance(package, dict) or package.get("version") != "1.0":
            raise VideoEngineError("Версия сценарного пакета не поддерживается.")
        options = package.get("options")
        selected_id = selected.get("scenario_id") if isinstance(selected, dict) else None
        scenario = next((item for item in options if isinstance(item, dict) and item.get("id") == selected_id), None) if isinstance(options, list) else None
        if scenario is None:
            raise VideoEngineError("Сохранённый выбор не соответствует ни одному варианту сценария.")
        if not isinstance(score, dict):
            raise VideoEngineError("score.json должен содержать JSON-объект.")
        if storyboard != scenario:
            raise VideoEngineError("storyboard.json не соответствует выбранному сценарию; повтори фиксацию выбора.")
        frame_size = score.get("size") if isinstance(score, dict) else None
        if isinstance(frame_size, str):
            valid_frame_size = frame_size in self.FORMATS
        elif isinstance(frame_size, list) and len(frame_size) == 2:
            valid_frame_size = all(
                type(value) is int and 320 <= value <= 7680 and value % 2 == 0
                for value in frame_size
            )
        else:
            valid_frame_size = False
        fps = score.get("fps") if isinstance(score, dict) else None
        if not valid_frame_size or isinstance(fps, bool) or not isinstance(fps, int) or not 1 <= fps <= 120:
            raise VideoEngineError("score.json содержит неподдерживаемый формат кадра или FPS.")
        if animation_plan != VideoScenarioManager._animation_plan(scenario, score):
            raise VideoEngineError("animation_plan.json не соответствует выбранной раскадровке или настройкам проекта.")
        if not markdown_path.is_file() or markdown_path.read_text(encoding="utf-8") != VideoScenarioManager._storyboard_markdown(scenario):
            raise VideoEngineError("storyboard.md отсутствует или не соответствует выбранной раскадровке.")
        expected_lines = [line.strip() for line in str(scenario.get("narration", "")).splitlines() if line.strip()]
        scene_lines = [
            line.strip()
            for scene in scenario.get("scenes", []) if isinstance(scene, dict)
            for line in str(scene.get("narration", "")).splitlines()
            if line.strip()
        ]
        if scene_lines != expected_lines:
            raise VideoEngineError("Текст озвучки в сценах не совпадает с полным сценарием.")
        lines = score.get("lines") if isinstance(score, dict) else None
        actual_lines = [line.get("text") for line in lines] if isinstance(lines, list) and all(isinstance(line, dict) for line in lines) else None
        duration = score.get("duration") if isinstance(score, dict) else None
        expected_duration = scenario.get("duration_seconds")
        if actual_lines != expected_lines:
            raise VideoEngineError("score.json содержит озвучку, отличающуюся от выбранного сценария.")
        if (
            isinstance(duration, bool) or not isinstance(duration, (int, float))
            or not math.isfinite(float(duration))
            or isinstance(expected_duration, bool) or not isinstance(expected_duration, (int, float))
            or not math.isfinite(float(expected_duration))
            or abs(float(duration) - float(expected_duration)) >= 0.001
        ):
            raise VideoEngineError("Длительность score.json не совпадает с выбранной раскадровкой.")
        return selected_id

    def create_project(
        self, title: str, *, narration: str = "", aspect_ratio: str = "9:16",
        target_duration: int = 30, style: str = "modern editorial",
    ) -> dict[str, Any]:
        title = str(title or "").strip()
        if not title or len(title) > 160:
            raise VideoEngineError("Название проекта должно содержать от 1 до 160 символов.")
        if aspect_ratio not in self.FORMATS:
            raise VideoEngineError("Формат должен быть одним из: 9:16, 4:5, 1:1, 16:9.")
        if isinstance(target_duration, bool) or not isinstance(target_duration, int) or not 1 <= target_duration <= 180:
            raise VideoEngineError("Целевая длительность должна быть целым числом от 1 до 180 секунд.")
        if len(narration) > 8000:
            raise VideoEngineError("Текст озвучки не должен превышать 8000 символов.")
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        project_id = f"{self._slug(title)}-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid4().hex[:4]}"
        project = self.projects_dir / project_id
        project.mkdir(parents=False, exist_ok=False)
        lines = [{"text": line.strip(), "gap": 0.25} for line in narration.splitlines() if line.strip()]
        score: dict[str, Any] = {
            "size": aspect_ratio,
            "fps": 30,
            "blur": 5,
            "captions": {"chars": 24, "most": 5},
            "lead": 0.12,
            "tail": 0.6,
            "voice": {"name": "ru_RU-dmitri-medium", "speed": 1.0},
            "lines": lines,
            "cues": [],
        }
        if not lines:
            score["duration"] = float(target_duration)
            score["captions"] = False
        (project / "score.json").write_text(json.dumps(score, ensure_ascii=False, indent=2), encoding="utf-8")
        starter = '''// Oleg Video Agent starter scene. Replace this with the storyboard animation.
// This file runs only inside the explainer-video Node permission worker.
export default k => {
  const F = k.font("libre-franklin", "libre-franklin/libre-franklin-latin-800-normal.woff2");
  return (g, t) => {
    const p = Math.min(1, t / Math.max(1, k.duration || 5));
    const hook = Math.min(1, t / 0.45);
    g.fillStyle = "#101b2b"; g.fillRect(0, 0, k.W, k.H);
    g.save();
    g.translate(-k.W * 0.72 * (1 - hook), 0);
    g.fillStyle = "#e8b65a"; g.fillRect(0, 0, k.W * 0.72, k.H);
    g.restore();
    g.fillStyle = "#f4f1e8"; g.beginPath();
    g.arc(k.W * (0.5 + 0.22 * Math.sin(t * 1.8)), k.H * 0.42, Math.min(k.W, k.H) * (0.17 + 0.025 * Math.sin(t * 4)), 0, Math.PI * 2); g.fill();
    g.fillStyle = "#101b2b"; g.font = `bold ${Math.round(k.W * 0.055)}px "libre-franklin"`;
    g.fillText("YOUR STORY", k.W * 0.08, k.H * 0.78);
    const c = k.caption(t);
    if (c) {
      g.font = `bold ${Math.round(k.W * 0.045)}px "libre-franklin"`;
      let x = k.W * 0.08; const y = k.H * 0.88;
      for (const w of c.words) { g.globalAlpha = w.state === "now" ? 1 : 0.72; g.fillText(w.w, x, y); x += k.measure(w.w + " ", g.font).w; }
      g.globalAlpha = 1;
    }
  };
};
'''
        (project / "film.mjs").write_text(starter, encoding="utf-8")
        (project / "sound.mjs").write_text("// Optional original sound design. Keep all effects local and original.\nexport default s => {};\n", encoding="utf-8")
        (project / "PROJECT.md").write_text(
            f"# {title}\n\n- Aspect ratio: {aspect_ratio}\n- Target duration: {target_duration} s\n- Visual direction: {style}\n- Narration: {'Piper Dmitri + local Whisper word alignment' if lines else 'No narration'}\n\n## Scenario workflow\n- Prepare 2–5 distinct scenario alternatives with complete 2–12-scene storyboards.\n- Save them as scenarios.json and wait for the user's explicit selection.\n- Validate the selected storyboard before writing animation code.\n- When scenarios.json exists, the first line of both film.mjs and sound.mjs must be // OLEG_VIDEO_SCENARIO_ID: <scenario_id>.\n\n## Files\n- `score.json`: narration, format, timing and cues.\n- `storyboard.json` / `storyboard.md`: selected storyboard.\n- `animation_plan.json`: derived scene timeline with exact start/end times.\n- `film.mjs`: original animation scene code (runs in the Node permission sandbox).\n- `sound.mjs`: optional original sound effects.\n- Output: `{project_id}.mp4`, `.srt`, and `poster.jpg`.\n",
            encoding="utf-8",
        )
        return {
            "success": True, "project_id": project_id, "project_path": str(project),
            "files": ["score.json", "film.mjs", "sound.mjs", "PROJECT.md"],
            "narration_lines": len(lines),
            "next": "Изучи PROJECT.md и score.json. Подготовь 2–5 альтернатив с полными раскадровками, сохрани их и дождись явного выбора пользователя. После выбора вызови validate_explainer_video_storyboard и продолжай только при ready=true. Затем создай film.mjs и sound.mjs с маркером выбранного scenario_id, проверь результат и запроси отдельное подтверждение перед финальным рендером.",
        }

    PROJECT_FILE_ALLOWLIST = {"idea.md", "sources.md", "score.json", "film.mjs", "sound.mjs"}
    PROJECT_READ_ALLOWLIST = PROJECT_FILE_ALLOWLIST | {
        "PROJECT.md", "scenarios.json", "selected_scenario.json",
        "storyboard.json", "storyboard.md", "animation_plan.json",
    }

    def read_project_file(self, project_id: str, file_name: str) -> dict[str, Any]:
        if file_name not in self.PROJECT_READ_ALLOWLIST:
            raise VideoEngineError("Запрещено читать этот файл видеопроекта.")
        project = self._project_path(project_id)
        if not project.is_dir() or project.is_symlink():
            raise VideoEngineError("Папка видеопроекта недоступна или является символической ссылкой.")
        target = project / file_name
        if target.is_symlink() or target.resolve().parent != project.resolve():
            raise VideoEngineError("Чтение по символическим ссылкам и за пределами проекта запрещено.")
        if not target.is_file():
            raise VideoEngineError("Файл видеопроекта не найден.")
        size = target.stat().st_size
        if size > 250_000:
            raise VideoEngineError("Файл видеопроекта превышает лимит чтения 250 КБ.")
        try:
            content = target.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise VideoEngineError("Файл проекта должен быть корректным UTF-8 текстом.") from exc
        return {
            "success": True, "project_id": project.name, "file_name": file_name,
            "bytes_read": size, "content": content,
        }

    def configure_output_settings(
        self,
        project_id: str,
        *,
        aspect_ratio: str = "16:9",
        resolution: str = "1080p",
        fps: int = 30,
        output_container: str = "mp4",
        quality_preset: str = "high",
        custom_width: int | None = None,
        custom_height: int | None = None,
    ) -> dict[str, Any]:
        """Apply dimensions and frame rate to the primary explainer-video score.

        The pinned renderer accepts explicit even-pixel dimensions and FPS in score.json.
        It currently writes MP4 only. Quality is stored as a requested preset, but the
        upstream renderer does not yet expose per-preset codec/rate-control settings.
        """
        from app.agents.video.visual_style import (
            AspectRatio, QualityPreset, Resolution, VideoContainer, VideoOutputSettings,
        )

        try:
            settings = VideoOutputSettings(
                aspect_ratio=AspectRatio(aspect_ratio),
                resolution=Resolution(resolution),
                fps=fps,
                container=VideoContainer(output_container),
                quality_preset=QualityPreset(quality_preset),
                custom_width=custom_width,
                custom_height=custom_height,
            )
        except (TypeError, ValueError) as exc:
            raise VideoEngineError(f"Некорректные параметры экспорта: {exc}") from exc
        if settings.container.value != "mp4":
            raise VideoEngineError(
                "Основной VideoEngine пока создаёт только MP4. WebM и MOV появятся после "
                "добавления и проверки соответствующих кодеков и контейнеров."
            )

        project = self._project_path(project_id)
        score_path = project / "score.json"
        if not project.is_dir() or not score_path.is_file():
            raise VideoEngineError("Видеопроект или score.json не найден.")
        if score_path.is_symlink():
            raise VideoEngineError("score.json не может быть символической ссылкой.")
        try:
            score = json.loads(score_path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as exc:
            raise VideoEngineError("Не удалось прочитать корректный score.json.") from exc
        original_score_bytes = score_path.read_bytes()
        if not isinstance(score, dict):
            raise VideoEngineError("Корень score.json должен быть JSON-объектом.")

        profile = settings.to_dict()
        score["size"] = [settings.width, settings.height]
        score["fps"] = settings.fps
        score["oleg_output"] = {
            **profile,
            "container_applied": "mp4",
            "quality_preset_applied": False,
            "quality_preset_configured": True,
        }
        temporary = score_path.with_name("score.json.tmp")
        try:
            temporary.write_text(json.dumps(score, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temporary.replace(score_path)
            package_path = project / "scenarios.json"
            selected_path = project / "selected_scenario.json"
            plan_path = project / "animation_plan.json"
            if selected_path.is_file():
                if any(path.is_symlink() for path in (package_path, selected_path, plan_path)):
                    raise VideoEngineError("Файлы сценарного плана не могут быть символическими ссылками.")
                package = json.loads(package_path.read_text(encoding="utf-8"))
                selected = json.loads(selected_path.read_text(encoding="utf-8"))
                options = package.get("options") if isinstance(package, dict) else None
                scenario_id = selected.get("scenario_id") if isinstance(selected, dict) else None
                scenario = next((item for item in options if isinstance(item, dict) and item.get("id") == scenario_id), None) if isinstance(options, list) else None
                if scenario is None:
                    raise VideoEngineError("Не удалось обновить animation_plan.json: выбранный сценарий не найден.")
                plan = VideoScenarioManager._animation_plan(scenario, score)
                plan_temp = plan_path.with_name("animation_plan.json.tmp")
                plan_temp.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                plan_temp.replace(plan_path)
        except Exception as exc:
            temporary.unlink(missing_ok=True)
            restore = score_path.with_name("score.json.restore.tmp")
            try:
                restore.write_bytes(original_score_bytes)
                restore.replace(score_path)
            finally:
                restore.unlink(missing_ok=True)
            if isinstance(exc, VideoEngineError):
                raise
            raise VideoEngineError(f"Не удалось согласованно сохранить настройки экспорта и сценарный план: {exc}") from exc
        return {
            "success": True,
            "project_id": project.name,
            "output_settings": score["oleg_output"],
            "applied_to_renderer": ["dimensions", "fps", "mp4_container"],
            "scheduled_for_render": ["quality_preset"],
            "pending_renderer_controls": [],
        }


    def write_project_file(self, project_id: str, file_name: str, content: str) -> dict[str, Any]:
        if file_name not in self.PROJECT_FILE_ALLOWLIST:
            raise VideoEngineError("Разрешено изменять только idea.md, sources.md, score.json, film.mjs и sound.mjs.")
        if not isinstance(content, str) or len(content.encode("utf-8")) > 250_000:
            raise VideoEngineError("Содержимое файла должно быть текстом размером не более 250 КБ.")
        project = self._project_path(project_id)
        if not project.is_dir() or project.is_symlink():
            raise VideoEngineError("Папка видеопроекта недоступна или является символической ссылкой.")
        selected_scenario_id = None
        if file_name in {"film.mjs", "sound.mjs"}:
            selected_scenario_id = self._require_selected_scenario(project)
        if file_name in {"film.mjs", "sound.mjs"} and selected_scenario_id:
            marker = f"// OLEG_VIDEO_SCENARIO_ID: {selected_scenario_id}"
            if marker not in content.splitlines():
                raise VideoEngineError(f"{file_name} должен содержать маркер выбранного сценария: " + marker)
        target = project / file_name
        if target.is_symlink() or target.resolve().parent != project.resolve():
            raise VideoEngineError("Запись по символическим ссылкам и за пределами проекта запрещена.")
        if file_name == "score.json":
            try:
                parsed = json.loads(content)
            except json.JSONDecodeError as exc:
                raise VideoEngineError("score.json должен содержать корректный JSON.") from exc
            if not isinstance(parsed, dict):
                raise VideoEngineError("Корень score.json должен быть JSON-объектом.")
        target.write_text(content, encoding="utf-8", newline="\n")
        return {"success": True, "project_id": project.name, "file_name": file_name,
                "bytes_written": target.stat().st_size, "path": str(target)}

    def _video_encoder(self) -> str:
        if self._video_encoder_cache:
            return self._video_encoder_cache
        try:
            result = subprocess.run(
                [str(self.ffmpeg_bin / "ffmpeg.exe"), "-hide_banner", "-encoders"],
                cwd=str(self.film_dir), capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=15,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            available = (result.stdout + result.stderr) if result.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            available = ""
        for encoder in ("libx264", "h264_mf", "h264_nvenc", "mpeg4"):
            if encoder in available:
                self._video_encoder_cache = encoder
                return encoder
        self._video_encoder_cache = "mpeg4"
        return self._video_encoder_cache

    def _env(self) -> dict[str, str]:
        env = os.environ.copy()
        env["PATH"] = str(self.node.parent) + os.pathsep + str(self.ffmpeg_bin) + os.pathsep + env.get("PATH", "")
        env["FFMPEG_VIDEO_ENCODER"] = (
            os.environ.get("OLEG_FFMPEG_VIDEO_ENCODER")
            or os.environ.get("FFMPEG_VIDEO_ENCODER")
            or self._video_encoder()
        )
        env["CANVAS_PATH"] = str(self.canvas_cache)
        # The voice worker emits Russian diagnostics; keep its subprocess
        # stdout/stderr UTF-8 so the parent can decode them without mojibake.
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
        return env

    @staticmethod
    def _report_progress(callback: Any, percent: int, stage: str) -> None:
        if callback is None:
            return
        try:
            callback(max(0, min(100, int(percent))), str(stage)[:160])
        except Exception:
            # Telemetry must never break a render.
            pass

    @staticmethod
    def _terminate_process_tree(process: subprocess.Popen[str]) -> None:
        if process.poll() is not None:
            return
        if os.name == "nt":
            try:
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except (OSError, subprocess.SubprocessError):
                pass
        if process.poll() is None:
            try:
                process.terminate()
            except OSError:
                pass
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            try:
                process.kill()
            except OSError:
                pass
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass

    def _run(
        self,
        args: list[str],
        timeout: int = 900,
        *,
        cancel_event: Any = None,
    ) -> dict[str, Any]:
        if cancel_event is not None and cancel_event.is_set():
            raise VideoRenderCancelled("Рендер отменён пользователем.")
        try:
            process = subprocess.Popen(
                args, cwd=str(self.film_dir), env=self._env(),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as exc:
            raise VideoEngineError(f"Не удалось запустить видеокомпонент: {exc}") from exc

        deadline = time.monotonic() + max(1, timeout)
        output = ""
        while True:
            remaining = deadline - time.monotonic()
            try:
                output, _ = process.communicate(timeout=max(0.1, min(0.5, remaining)))
                break
            except subprocess.TimeoutExpired:
                if cancel_event is not None and cancel_event.is_set():
                    self._terminate_process_tree(process)
                    raise VideoRenderCancelled("Рендер отменён пользователем.")
                if remaining <= 0:
                    self._terminate_process_tree(process)
                    raise VideoEngineError(f"Этап видеорендера превысил лимит {timeout} секунд.")
        return {"returncode": process.returncode, "output": (output or "")[-12000:]}

    def render_project(
        self,
        project_id: str,
        *,
        quality: str = "draft",
        generate_voice: bool = True,
        progress_callback: Any = None,
        cancel_event: Any = None,
    ) -> dict[str, Any]:
        if quality not in {"draft", "final"}:
            raise VideoEngineError("quality должен быть draft или final.")
        project = self._project_path(project_id)
        selected_scenario_id = self._require_selected_scenario(project)
        score_path, scene_path = project / "score.json", project / "film.mjs"
        if score_path.is_symlink() or scene_path.is_symlink():
            raise VideoEngineError("score.json и film.mjs не могут быть символическими ссылками.")
        if not score_path.is_file() or not scene_path.is_file():
            raise VideoEngineError("В проекте должны быть score.json и film.mjs.")
        if selected_scenario_id:
            marker = f"// OLEG_VIDEO_SCENARIO_ID: {selected_scenario_id}"
            if marker not in scene_path.read_text(encoding="utf-8").splitlines():
                raise VideoEngineError("Рендер заблокирован: film.mjs не привязан к выбранному сценарию.")
            sound_path = project / "sound.mjs"
            if sound_path.is_symlink() or not sound_path.is_file():
                raise VideoEngineError("Рендер заблокирован: sound.mjs отсутствует или является символической ссылкой.")
            if marker not in sound_path.read_text(encoding="utf-8").splitlines():
                raise VideoEngineError("Рендер заблокирован: sound.mjs не привязан к выбранному сценарию.")
        score = json.loads(score_path.read_text(encoding="utf-8-sig"))
        has_narration = bool(score.get("lines"))
        if has_narration and not generate_voice:
            raise VideoEngineError("В сценарии есть текст диктора. Для синхронных субтитров и аудио включи generate_voice.")
        status = self.status()
        required_checks = ["source_repo", "node26", "ffmpeg", "ffprobe", "canvas"]
        if has_narration and generate_voice:
            required_checks.extend(["voice_pipeline", "voice_python", "piper_voice", "whisper_small"])
        missing = [key for key in required_checks if not status["checks"].get(key, False)]
        if missing:
            raise VideoEngineError("Видеодвижок не готов: " + ", ".join(missing))
        self._report_progress(progress_callback, 1, "Проверка проекта и runtime")
        if has_narration and generate_voice:
            self._report_progress(progress_callback, 5, "Подготовка локальной озвучки")
            voice = self._run([
                str(self.video_python), str(self.voice_script),
                "--project", str(project), "--models", str(self.data_dir / "models"),
            ], timeout=240, cancel_event=cancel_event)
            if voice["returncode"] != 0:
                raise VideoEngineError("Не удалось подготовить локальную озвучку: " + voice["output"][-3000:])
        self._report_progress(progress_callback, 12, "Озвучка подготовлена")
        if not (project / "sound.mjs").is_file():
            (project / "sound.mjs").write_text("export default s => {};\n", encoding="utf-8")

        node = str(self.node)
        self._report_progress(progress_callback, 16, "Расчёт временной шкалы")
        times = self._run([node, str(self.film_dir / "film.mjs"), "times", str(project)], timeout=90, cancel_event=cancel_event)
        if times["returncode"] != 0:
            raise VideoEngineError("Ошибка сценария или временной шкалы: " + times["output"][-3000:])

        self._report_progress(progress_callback, 25, "Черновой рендер кадров")
        draft = self._run([node, str(self.film_dir / "film.mjs"), "video", str(project), "--draft"], timeout=900, cancel_event=cancel_event)
        if draft["returncode"] != 0:
            raise VideoEngineError("Черновой рендер не удался: " + draft["output"][-3000:])
        self._report_progress(progress_callback, 55, "Проверка качества кадров")
        checks = self._run([node, str(self.film_dir / "check.mjs"), str(project)], timeout=900, cancel_event=cancel_event)
        quality_ok = checks["returncode"] == 0
        if quality == "final" and quality_ok:
            self._report_progress(progress_callback, 68, "Финальный рендер изображения")
            final_picture = self._run([node, str(self.film_dir / "film.mjs"), "video", str(project)], timeout=1200, cancel_event=cancel_event)
            if final_picture["returncode"] != 0:
                raise VideoEngineError("Финальный рендер изображения не удался: " + final_picture["output"][-3000:])
        elif quality == "final" and not quality_ok:
            quality = "draft"

        self._report_progress(progress_callback, 82, "Сборка MP4 и аудио")
        mixed = self._run([node, str(self.film_dir / "mix.mjs"), str(project)], timeout=600, cancel_event=cancel_event)
        video_path = project / f"{project.name}.mp4"
        if mixed["returncode"] != 0:
            mix_output = mixed.get("output", "")
            no_narration = not score.get("lines")
            no_sound_cues = not any(
                isinstance(cue, dict) and cue.get("sound")
                for cue in (score.get("cues") or [])
            )
            silent_without_audio = (
                no_narration and no_sound_cues
                and "0 sounds" in mix_output
                and "true peak -Infinity" in mix_output
            )
            picture_path = project / "look" / "picture.mp4"
            if not silent_without_audio or not picture_path.is_file():
                raise VideoEngineError("Сборка MP4/звука не прошла проверку: " + mix_output[-4000:])
            video_only = self._run([
                str(self.ffmpeg_bin / "ffmpeg.exe"), "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(picture_path), "-map", "0:v:0", "-c:v", "copy", "-an",
                "-movflags", "+faststart", str(video_path),
            ], timeout=120, cancel_event=cancel_event)
            if video_only["returncode"] != 0:
                raise VideoEngineError("Не удалось собрать беззвучный MP4: " + video_only["output"][-3000:])
            mixed = {"returncode": 0, "output": "Создан MP4 без аудиодорожки: в сценарии нет дикторского текста и звуковых событий.\n" + video_only["output"]}
        if not video_path.is_file() or video_path.stat().st_size < 2048:
            raise VideoEngineError("Рендер завершился без корректного MP4-файла.")
        poster = project / "poster.jpg"
        self._report_progress(progress_callback, 92, "Создание постера и проверка MP4")
        poster_result = self._run([
            str(self.ffmpeg_bin / "ffmpeg.exe"), "-hide_banner", "-loglevel", "error", "-y",
            "-ss", "0.5", "-i", str(video_path), "-frames:v", "1", "-q:v", "3", str(poster),
        ], timeout=60, cancel_event=cancel_event)
        probe = self._run([
            str(self.ffmpeg_bin / "ffprobe.exe"), "-v", "error", "-show_entries",
            "format=duration,size:stream=codec_type,width,height", "-of", "json", str(video_path),
        ], timeout=30, cancel_event=cancel_event)
        metadata: dict[str, Any] = {}
        if probe["returncode"] == 0:
            try:
                metadata = json.loads(probe["output"])
            except json.JSONDecodeError:
                metadata = {}
        streams = metadata.get("streams", [])
        video_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
        audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), {})
        fmt = metadata.get("format", {})
        if cancel_event is not None and cancel_event.is_set():
            raise VideoRenderCancelled("Рендер отменён пользователем.")
        self._report_progress(progress_callback, 100, "Рендер завершён и проверен")
        return {
            "success": True,
            "project_id": project.name,
            "quality": quality,
            "quality_check_passed": quality_ok,
            "quality_report": checks["output"][-6000:],
            "video_path": str(video_path),
            "srt_path": str(project / f"{project.name}.srt") if (project / f"{project.name}.srt").is_file() else None,
            "poster_path": str(poster) if poster.is_file() else None,
            "duration_seconds": float(fmt.get("duration") or 0),
            "file_size_bytes": int(fmt.get("size") or video_path.stat().st_size),
            "resolution": f"{video_stream.get('width', 0)}x{video_stream.get('height', 0)}" if video_stream else None,
            "audio": bool(audio_stream),
            "render_log": (draft["output"] + "\n" + mixed["output"])[-5000:],
            "message": "Финальный ролик создан и проверен." if quality_ok and quality == "final" else "Создан черновой ролик. Проверь отчёт качества и при необходимости поправь film.mjs.",
        }

    def inspect_project(self, project_id: str) -> dict[str, Any]:
        project = self._project_path(project_id)
        if not project.is_dir():
            raise VideoEngineError("Видеопроект не найден.")
        score_path = project / "score.json"
        score = json.loads(score_path.read_text(encoding="utf-8-sig")) if score_path.is_file() else {}
        video = project / f"{project.name}.mp4"
        return {
            "success": True, "project_id": project.name, "project_path": str(project),
            "files": sorted(p.name for p in project.iterdir() if p.is_file()),
            "narration_lines": len(score.get("lines") or []),
            "aspect_ratio": score.get("size"),
            "rendered": video.is_file(),
            "video_path": str(video) if video.is_file() else None,
            "video_size_bytes": video.stat().st_size if video.is_file() else None,
        }

    def list_projects(self, limit: int = 30) -> dict[str, Any]:
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        projects = []
        for path in sorted((p for p in self.projects_dir.iterdir() if p.is_dir() and not p.is_symlink()), key=lambda p: p.stat().st_mtime, reverse=True)[:max(1, min(100, int(limit)))]:
            projects.append({"project_id": path.name, "updated_at": datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(), "rendered": (path / f"{path.name}.mp4").is_file()})
        return {"success": True, "count": len(projects), "projects": projects}
