from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import time
import wave
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.skills.video_agent.scenarios import VideoScenarioManager


class VideoEngineError(RuntimeError):
    """A recoverable video project, voice or rendering error."""


class VideoRenderCancelled(VideoEngineError):
    """A render job was cooperatively cancelled at a subprocess boundary."""


def _score_dimensions(score: dict[str, Any]) -> tuple[int, int]:
    """Return validated even-pixel output dimensions from a renderer score."""
    size = score.get("size")
    presets = {
        "9:16": (1080, 1920), "4:5": (1080, 1350),
        "1:1": (1080, 1080), "16:9": (1920, 1080),
        "3:2": (1620, 1080), "2:3": (1080, 1620),
        "4:3": (1440, 1080), "3:4": (1080, 1440),
    }
    if isinstance(size, str):
        dimensions = presets.get(size)
        if dimensions is None:
            raise ValueError("Unknown aspect-ratio preset.")
        return dimensions
    if not isinstance(size, list) or len(size) != 2:
        raise ValueError("Output size must be a supported ratio or a two-item pixel-size list.")
    width, height = size
    if any(isinstance(value, bool) or not isinstance(value, int) or value <= 0 or value % 2 for value in (width, height)):
        raise ValueError("Output dimensions must be positive even integers.")
    return width, height


def _score_captions_enabled(score: dict[str, Any]) -> bool:
    return score.get("captions") is not False



def _clear_stale_subtitle_artifact(project: Path) -> None:
    """Remove only this project's generated SRT when captions are disabled."""
    subtitle = project / f"{project.name}.srt"
    if subtitle.is_symlink():
        raise VideoEngineError("Файл субтитров не может быть символической ссылкой.")
    if not subtitle.exists():
        return
    if not subtitle.is_file():
        raise VideoEngineError("Путь выходных субтитров должен быть обычным файлом.")
    try:
        subtitle.unlink()
    except OSError as exc:
        raise VideoEngineError(f"Не удалось удалить устаревший SRT: {exc}") from exc


def _validate_narration_artifacts(voice_path: Path, words_path: Path) -> dict[str, Any]:
    """Validate the real WAV container and ensure word timestamps fit its timeline."""
    if any(path.is_symlink() or not path.is_file() or path.stat().st_size == 0 for path in (voice_path, words_path)):
        raise VideoEngineError("Озвученный ролик не содержит корректные WAV и метаданные синхронизации.")
    try:
        with wave.open(str(voice_path), "rb") as reader:
            channels = reader.getnchannels()
            sample_width = reader.getsampwidth()
            sample_rate = reader.getframerate()
            frame_count = reader.getnframes()
            compression = reader.getcomptype()
            payload_bytes = len(reader.readframes(frame_count))
            wav_duration = frame_count / sample_rate if sample_rate > 0 else 0.0
    except (OSError, EOFError, wave.Error) as exc:
        raise VideoEngineError(f"Файл дикторской речи не является корректным WAV: {exc}") from exc
    if (channels != 1 or sample_width != 2 or sample_rate != 22050 or compression != "NONE"
        or frame_count <= 0 or payload_bytes != frame_count * channels * sample_width or not math.isfinite(wav_duration)):
        raise VideoEngineError("WAV дикторской речи должен быть полным mono PCM 16-bit / 22050 Hz.")
    try:
        metadata = json.loads(words_path.read_text(encoding="utf-8-sig"))
        duration = float(metadata.get("duration") or 0)
        words = metadata.get("words")
    except (OSError, json.JSONDecodeError, AttributeError, TypeError, ValueError, OverflowError) as exc:
        raise VideoEngineError("Метаданные синхронизации дикторской речи некорректны.") from exc
    tolerance = max(0.01, 1.0 / sample_rate)
    if not isinstance(metadata, dict) or not isinstance(words, list) or not words or not math.isfinite(duration) or duration <= 0 or abs(duration - wav_duration) > tolerance:
        raise VideoEngineError("Длительность WAV не совпадает с метаданными синхронизации.")
    previous_end = 0.0
    for index, word in enumerate(words, start=1):
        if not isinstance(word, dict) or not isinstance(word.get("w"), str) or not word["w"].strip():
            raise VideoEngineError(f"Некорректное слово в метаданных синхронизации: позиция {index}.")
        start, end = word.get("start"), word.get("end")
        if (isinstance(start, bool) or isinstance(end, bool) or not isinstance(start, (int, float)) or not isinstance(end, (int, float))
            or not math.isfinite(float(start)) or not math.isfinite(float(end))
            or start < 0 or end <= start or start < previous_end - 0.02 or end > wav_duration + tolerance):
            raise VideoEngineError(f"Временные метки слова {index} выходят за границы WAV или нарушают порядок.")
        previous_end = float(end)
    return metadata


def _validate_subtitle_artifact(srt_path: Path, words_metadata: dict[str, Any], max_duration: float) -> None:
    """Require the current SRT to cover the same ordered words as voice alignment."""
    if srt_path.is_symlink() or not srt_path.is_file() or srt_path.stat().st_size == 0:
        raise VideoEngineError("Не создан актуальный SRT-файл запрошенных субтитров.")
    try:
        content = srt_path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").strip()
    except (OSError, UnicodeError) as exc:
        raise VideoEngineError(f"Не удалось прочитать SRT: {exc}") from exc
    blocks = [block for block in re.split(r"\n{2,}", content) if block.strip()]
    expected_words = [word.get("w") for word in words_metadata.get("words", []) if isinstance(word, dict)]
    actual_words: list[str] = []
    previous_end = 0.0

    def parse_timestamp(value: str) -> float | None:
        match = re.fullmatch(r"(\d{2,}):([0-5]\d):([0-5]\d),(\d{3})", value)
        if not match:
            return None
        hours, minutes, seconds, millis = (int(part) for part in match.groups())
        return hours * 3600 + minutes * 60 + seconds + millis / 1000

    if not blocks or not expected_words:
        raise VideoEngineError("SRT или список синхронизированных слов пуст.")
    for index, block in enumerate(blocks, start=1):
        lines = block.splitlines()
        if len(lines) != 3 or lines[0].strip() != str(index):
            raise VideoEngineError(f"Некорректный блок SRT №{index}.")
        timing = re.fullmatch(r"(\S+)\s+-->\s+(\S+)", lines[1].strip())
        if not timing:
            raise VideoEngineError(f"Некорректный таймкод SRT №{index}.")
        start = parse_timestamp(timing.group(1))
        end = parse_timestamp(timing.group(2))
        if (start is None or end is None or start < previous_end - 0.001
            or end <= start or end > max_duration + 0.01):
            raise VideoEngineError(f"Таймкод SRT №{index} выходит за границы или нарушает порядок.")
        caption_words = lines[2].strip().split()
        if not caption_words:
            raise VideoEngineError(f"Пустой текст SRT №{index}.")
        actual_words.extend(caption_words)
        previous_end = end
    if actual_words != expected_words:
        raise VideoEngineError("Текст SRT не совпадает с актуальным порядком слов из words.json.")


def _validate_final_audio_stream(
    audio_stream: dict[str, Any], expected_duration: float, *, minimum_duration: float = 0.0,
) -> float:
    """Validate ffprobe's final MP4 audio stream and its coverage of the timeline."""
    if not isinstance(audio_stream, dict):
        raise VideoEngineError("В итоговом MP4 отсутствует корректная аудиодорожка.")
    codec = audio_stream.get("codec_name")
    try:
        duration = float(audio_stream.get("duration") or 0)
        sample_rate = int(audio_stream.get("sample_rate") or 0)
        channels = int(audio_stream.get("channels") or 0)
    except (TypeError, ValueError, OverflowError):
        duration, sample_rate, channels = 0.0, 0, 0
    tolerance = max(0.1, 1.0 / 30.0 + 0.02)
    if (not isinstance(codec, str) or not codec.strip()
        or not math.isfinite(duration) or duration <= 0
        or sample_rate <= 0 or channels <= 0
        or not math.isfinite(expected_duration) or expected_duration <= 0
        or duration > expected_duration + tolerance
        or duration + tolerance < minimum_duration):
        raise VideoEngineError(
            "Аудиодорожка MP4 имеет некорректный кодек/параметры или не покрывает ожидаемую длительность."
        )
    return duration

def _score_has_sound_cues(score: dict[str, Any]) -> bool:
    cues = score.get("cues")
    return isinstance(cues, list) and any(
        isinstance(cue, dict) and bool(cue.get("sound")) for cue in cues
    )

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

    def _encoder_patch_is_applied(self) -> bool:
        """The pinned upstream script must honor the locally verified LGPL encoder."""
        try:
            source = (self.film_dir / "film.mjs").read_text(encoding="utf-8-sig")
        except OSError:
            return False
        return (
            'const codecArgs = encoder === "h264_mf"' in source
            and "...codecArgs" in source
            and 'const filterArgs = ["-vf", "scale=out_color_matrix=bt709:out_range=tv,format=" + pixelFormat];' in source
            and "...filterArgs" in source
            and 'const pixelFormat = encoder === "h264_mf" ? "nv12" : "yuv420p";' in source
            and 'const qualityPreset = process.env.OLEG_VIDEO_QUALITY_PRESET || "high";' in source
            and "const qualityLevels = {" in source
            and 'const segmentFrom = fromFlag ? Number(fromFlag.slice(7)) : 0;' in source
            and "t: (firstFrame + i) / film.fps" in source
            and 'outFile(dir, "render_segments", segmentId + ".mp4")' in source
        )


    def _caption_disable_patch_is_applied(self) -> bool:
        """The pinned score parser must preserve an explicit captions=false choice."""
        try:
            source = (self.film_dir / "score.mjs").read_text(encoding="utf-8-sig")
        except OSError:
            return False
        return 'phrases: score.captions === false ? [] : phrases(words, score.captions || {}),' in source


    def _probe_runtime_command(
        self, args: list[str], *, cwd: Path, timeout: int = 8,
        extra_env: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        env = os.environ.copy()
        env["PATH"] = str(self.node.parent) + os.pathsep + str(self.ffmpeg_bin) + os.pathsep + env.get("PATH", "")
        if extra_env:
            env.update(extra_env)
        try:
            result = subprocess.run(
                args, cwd=str(cwd), env=env, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=timeout,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            output = ((result.stdout or "") + (result.stderr or "")).strip()
            return {"ok": result.returncode == 0, "output": output[-500:], "returncode": result.returncode}
        except subprocess.TimeoutExpired:
            return {"ok": False, "output": f"Timed out after {timeout}s", "returncode": None}
        except OSError as exc:
            return {"ok": False, "output": str(exc)[:500], "returncode": None}


    def status(self) -> dict[str, Any]:
        models = self.data_dir / "models"
        piper = models / "piper" / "ru_RU-dmitri-medium.onnx"
        whisper = models / "whisper" / "models--Systran--faster-whisper-small" / "snapshots"
        snapshots = list(whisper.glob("*")) if whisper.is_dir() else []
        checks = {
            "source_repo": all((self.film_dir / name).is_file() for name in ("film.mjs", "mix.mjs", "check.mjs", "score.mjs")),
            "voice_pipeline": self.voice_script.is_file(),
            "voice_python": self.video_python.is_file(),
            "node26": self.node.is_file(),
            "ffmpeg": (self.ffmpeg_bin / "ffmpeg.exe").is_file(),
            "ffprobe": (self.ffmpeg_bin / "ffprobe.exe").is_file(),
            "canvas": (self.canvas_cache / "node_modules" / "@napi-rs" / "canvas").is_dir(),
            "ffmpeg_encoder_patch": self._encoder_patch_is_applied(),
            "caption_disable_patch": self._caption_disable_patch_is_applied(),
            "piper_voice": piper.is_file() and piper.with_suffix(".onnx.json").is_file(),
            "whisper_small": any(p.is_dir() for p in snapshots),
        }
        runtime_env = {
            "PATH": str(self.node.parent) + os.pathsep + str(self.ffmpeg_bin) + os.pathsep + os.environ.get("PATH", ""),
        }
        node_probe = self._probe_runtime_command([str(self.node), "--version"], cwd=self.film_dir, extra_env=runtime_env)
        ffmpeg_probe = self._probe_runtime_command([str(self.ffmpeg_bin / "ffmpeg.exe"), "-version"], cwd=self.film_dir, extra_env=runtime_env)
        ffprobe_probe = self._probe_runtime_command([str(self.ffmpeg_bin / "ffprobe.exe"), "-version"], cwd=self.film_dir, extra_env=runtime_env)
        canvas_probe = self._probe_runtime_command(
            [str(self.node), "-e", "const c=require('@napi-rs/canvas'); const x=c.createCanvas(16,16); if(x.width!==16) process.exit(2); console.log('canvas-ok')"],
            cwd=self.canvas_cache,
            extra_env={**runtime_env, "CANVAS_PATH": str(self.canvas_cache)},
        ) if checks["canvas"] and node_probe["ok"] else {"ok": False, "output": "Canvas directory or Node.js runtime unavailable", "returncode": None}
        encoder = self._video_encoder() if ffmpeg_probe["ok"] else "unavailable"
        checks.update({
            "node_runtime": node_probe["ok"],
            "ffmpeg_runtime": ffmpeg_probe["ok"],
            "ffprobe_runtime": ffprobe_probe["ok"],
            "canvas_runtime": canvas_probe["ok"],
            "video_encoder_available": encoder != "unavailable",
        })
        core_keys = (
            "source_repo", "node26", "ffmpeg", "ffprobe", "canvas",
            "node_runtime", "ffmpeg_runtime", "ffprobe_runtime", "canvas_runtime",
            "video_encoder_available", "ffmpeg_encoder_patch", "caption_disable_patch",
        )
        core_ready = all(checks[key] for key in core_keys)
        voice_ready = all(checks[key] for key in ("voice_pipeline", "voice_python", "piper_voice", "whisper_small"))
        diagnostics = {
            "node": node_probe["output"], "ffmpeg": ffmpeg_probe["output"],
            "ffprobe": ffprobe_probe["output"], "canvas": canvas_probe["output"],
        }
        return {
            "success": core_ready and voice_ready, "ready_for_silent_video": core_ready,
            "ready_for_narrated_video": core_ready and voice_ready, "checks": checks,
            "runtime_diagnostics": diagnostics,
            "runtime_root": str(self.runtime_root), "projects_dir": str(self.projects_dir),
            "runtime": "Node.js 26 permission sandbox + LGPL FFmpeg + Canvas + optional local Piper/Whisper",
            "video_encoder": encoder,
            "message": "Видеодвижок готов." if core_ready and voice_ready else ("Доступен рендер без диктора; голосовые компоненты не полностью настроены." if core_ready else "Не все компоненты видеодвижка доступны. Подробности находятся в runtime_diagnostics."),
        }

    @staticmethod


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
        # Inspect the lexical path before resolve(): resolving first hides a
        # symlink in the project directory (or any parent below videos/).
        lexical_candidate = Path(os.path.abspath(str(candidate)))
        try:
            relative = lexical_candidate.relative_to(root)
        except ValueError:
            raise VideoEngineError("Видеопроекты разрешено открывать только внутри workspace/videos.") from None
        cursor = root
        for part in relative.parts:
            cursor = cursor / part
            if cursor.is_symlink():
                raise VideoEngineError("Папка видеопроекта и её родительские каталоги не могут быть символическими ссылками.")
        candidate = lexical_candidate.resolve()
        if candidate == root or not candidate.is_relative_to(root):
            raise VideoEngineError("Видеопроекты разрешено открывать только внутри workspace/videos.")
        return candidate

    def create_project(
        self, title: str, *, narration: str = "", aspect_ratio: str = "9:16",
        target_duration: int = 30, style: str = "modern editorial",
    ) -> dict[str, Any]:
        title = str(title or "").strip()
        if not title or len(title) > 160:
            raise VideoEngineError("Название проекта должно содержать от 1 до 160 символов.")
        if aspect_ratio not in self.FORMATS:
            raise VideoEngineError("Формат должен быть одним из: 9:16, 4:5, 1:1, 16:9.")
        if isinstance(target_duration, bool) or not isinstance(target_duration, int):
            raise VideoEngineError("Целевая длительность должна быть целым числом секунд.")
        from app.agents.video.duration_policy import build_render_segments, validate_video_duration
        try:
            validate_video_duration(target_duration)
        except ValueError as exc:
            raise VideoEngineError(str(exc)) from exc
        render_segments = build_render_segments(target_duration)
        if len(narration) > 8000:
            raise VideoEngineError("Текст озвучки не должен превышать 8000 символов.")
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        project_id = f"{self._slug(title)}-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid4().hex[:4]}"
        project = self.projects_dir / project_id
        project.mkdir(parents=False, exist_ok=False)
        lines = [{"text": line.strip(), "gap": 0.25} for line in narration.splitlines() if line.strip()]
        if aspect_ratio in {"9:16", "4:5", "1:1", "16:9"}:
            renderer_size: str | list[int] = aspect_ratio
        else:
            from app.agents.video.visual_style import AspectRatio, Resolution, VideoOutputSettings
            profile = VideoOutputSettings(
                aspect_ratio=AspectRatio(aspect_ratio),
                resolution=Resolution.FULL_HD,
            )
            renderer_size = [profile.width, profile.height]
        score: dict[str, Any] = {
            "size": renderer_size,
            "fps": 30,
            "blur": 5,
            "captions": {"chars": 24, "most": 5},
            "lead": 0.12,
            "tail": 0.6,
            "voice": {"name": "ru_RU-dmitri-medium", "speed": 1.0},
            "lines": lines,
            "cues": [],
        }
        # Keep the requested project timeline for narrated videos as well.
        # Voice duration is validated against this target, and shorter speech is
        # padded by the final mix instead of producing a sub-5-second video.
        score["duration"] = float(target_duration)
        if not lines:
            score["captions"] = False
        (project / "score.json").write_text(json.dumps(score, ensure_ascii=False, indent=2), encoding="utf-8")
        render_plan = {
            "schema_version": 1,
            "duration_seconds": target_duration,
            "segment_seconds": 300,
            "execution_status": "tracked_per_quality",
            "executions": {},
            "segments": [
                {
                    "index": segment.index,
                    "start_seconds": segment.start_seconds,
                    "end_seconds": segment.end_seconds,
                    "duration_seconds": segment.duration_seconds,
                    "status": "pending",
                }
                for segment in render_segments
            ],
        }
        (project / "render_plan.json").write_text(
            json.dumps(render_plan, ensure_ascii=False, indent=2), encoding="utf-8"
        )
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
            f"# {title}\n\n- Aspect ratio: {aspect_ratio}\n- Target duration: {target_duration} s\n- Visual direction: {style}\n- Narration: {'Piper Dmitri + local Whisper word alignment' if lines else 'No narration'}\n\n## Files\n- `score.json`: narration, format, timing and cues.\n- `render_plan.json`: planned five-minute segments plus per-quality execution and reuse status.\n- `film.mjs`: animation scene code (runs in the Node permission sandbox).\n- `sound.mjs`: optional original sound effects.\n- Output: `{project_id}.mp4`, `.srt`, and `poster.jpg`.\n",
            encoding="utf-8",
        )
        return {
            "success": True, "project_id": project_id, "project_path": str(project),
            "files": ["score.json", "render_plan.json", "film.mjs", "sound.mjs", "PROJECT.md"],
            "render_plan": render_plan,
            "narration_lines": len(lines),
            "next": "Изучи PROJECT.md и score.json. Подготовь раскадровку, затем замени film.mjs оригинальным кодом анимации. Используй k.caption(t) для синхронных субтитров. После этого вызови render_explainer_video.",
        }

    def create_project_from_scenario(
        self,
        title: str,
        scenario_payload: dict[str, Any],
        *,
        aspect_ratio: str = "9:16",
        resolution: str = "1080p",
        fps: int = 30,
        quality_preset: str = "high",
    ) -> dict[str, Any]:
        """Create a project from a validated scenario and persist a procedural storyboard animatic."""
        from app.agents.video.storyboard_animatic import (
            build_storyboard_animatic_module,
            scenario_to_dict,
            validate_scenario_payload,
        )

        try:
            scenario = validate_scenario_payload(scenario_payload)
        except (TypeError, ValueError, KeyError, AttributeError) as exc:
            raise VideoEngineError(f"Раскадровка не прошла проверку: {exc}") from exc
        duration = int(round(scenario.duration_seconds))
        narration = "\n".join(scene.narration for scene in scenario.scenes)
        result = self.create_project(
            title or scenario.title,
            narration=narration,
            aspect_ratio=aspect_ratio,
            target_duration=duration,
            style=scenario.creative_direction,
        )
        project = self._project_path(result["project_id"])
        try:
            storyboard = {
                "schema_version": 1,
                "theme": str(scenario_payload.get("theme") or title or scenario.title)[:2000],
                "scenario": scenario_to_dict(scenario),
                "target_duration_seconds": scenario.duration_seconds,
                "animation_mode": "procedural_storyboard_animatic",
            }
            storyboard_path = project / "storyboard.json"
            film_path = project / "film.mjs"
            storyboard_tmp = storyboard_path.with_suffix(".json.tmp")
            film_tmp = film_path.with_suffix(".mjs.tmp")
            storyboard_tmp.write_text(
                json.dumps(storyboard, ensure_ascii=True, indent=2) + "\n",
                encoding="utf-8",
            )
            film_tmp.write_text(build_storyboard_animatic_module(scenario), encoding="utf-8")
            storyboard_tmp.replace(storyboard_path)
            film_tmp.replace(film_path)
            project_file = project / "PROJECT.md"
            with project_file.open("a", encoding="utf-8") as stream:
                stream.write(
                    "\n## Selected scenario / Выбранный сценарий\n"
                    f"- Scenario: {scenario.title}\n"
                    f"- Creative direction: {scenario.creative_direction}\n"
                    f"- Storyboard scenes: {len(scenario.scenes)}\n"
                    f"- Planned duration: {scenario.duration_seconds:.1f} s\n"
                    "- Scene rendering: deterministic procedural storyboard animatic; no external footage is generated.\n"
                )
            settings = self.configure_output_settings(
                result["project_id"],
                aspect_ratio=aspect_ratio,
                resolution=resolution,
                fps=fps,
                quality_preset=quality_preset,
            )
            result.update({
                "storyboard_path": str(storyboard_path),
                "scene_count": len(scenario.scenes),
                "target_duration_seconds": scenario.duration_seconds,
                "animation_mode": storyboard["animation_mode"],
                "output_settings": settings.get("output_settings"),
            })
            result["files"] = sorted(set(result.get("files", [])) | {"storyboard.json"})
            return result
        except Exception:
            # The project directory was created by this call; do not leave a half-created project.
            import shutil
            shutil.rmtree(project, ignore_errors=True)
            raise

    PROJECT_FILE_ALLOWLIST = {"idea.md", "sources.md", "score.json", "film.mjs", "sound.mjs"}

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
        except OSError as exc:
            temporary.unlink(missing_ok=True)
            raise VideoEngineError(f"Не удалось сохранить настройки экспорта: {exc}") from exc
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
                encoding="utf-8", errors="replace", timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            available = (result.stdout + result.stderr) if result.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            available = ""
        for encoder in ("libx264", "h264_mf", "h264_nvenc", "mpeg4"):
            if any(
                re.search(r"^\s*[A-Z.]{6}\s+" + re.escape(encoder) + r"(?:\s|$)", line)
                for line in available.splitlines()
            ):
                self._video_encoder_cache = encoder
                return encoder
        return "unavailable"

    def _probe_runtime_command(
        self, args: list[str], *, cwd: Path, timeout: int = 8,
        extra_env: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        env = os.environ.copy()
        env["PATH"] = str(self.node.parent) + os.pathsep + str(self.ffmpeg_bin) + os.pathsep + env.get("PATH", "")
        if extra_env:
            env.update(extra_env)
        try:
            result = subprocess.run(
                args, cwd=str(cwd), env=env, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=timeout,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            output = ((result.stdout or "") + (result.stderr or "")).strip()
            return {"ok": result.returncode == 0, "output": output[-500:], "returncode": result.returncode}
        except subprocess.TimeoutExpired:
            return {"ok": False, "output": f"Timed out after {timeout}s", "returncode": None}
        except OSError as exc:
            return {"ok": False, "output": str(exc)[:500], "returncode": None}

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

    def _run(self, args: list[str], timeout: int = 900, env_overrides: dict[str, str] | None = None) -> dict[str, Any]:
        env = self._env()
        if env_overrides:
            env.update(env_overrides)
        try:
            result = subprocess.run(
                args, cwd=str(self.film_dir), env=env, capture_output=True,
                text=True, encoding="utf-8", errors="replace", timeout=timeout,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired as exc:
            raise VideoEngineError(f"Этап видеорендера превысил лимит {timeout} секунд.") from exc
        except OSError as exc:
            raise VideoEngineError(f"Не удалось запустить видеокомпонент: {exc}") from exc
        output = (result.stdout or "") + (result.stderr or "")
        return {"returncode": result.returncode, "output": output[-12000:]}


    def _render_segment_set(
        self, project: Path, score: dict[str, Any], *, quality: str,
        render_env: dict[str, str],
    ) -> dict[str, Any]:
        """Render or safely reuse independently encoded absolute-time segments."""
        from app.agents.video.duration_policy import build_render_segments
        from app.skills.video_agent.render_segments import (
            SegmentArtifactError, build_segment_fingerprint, file_sha256, project_source_digest,
            read_segment_metadata, renderer_source_digest, update_render_plan, validate_segment_probe, write_concat_manifest, write_segment_metadata,
        )

        try:
            width, height = _score_dimensions(score)
        except ValueError as exc:
            raise VideoEngineError(f"Некорректные размеры сегмента в score.json: {exc}") from exc
        fps = score.get("fps", 30)
        if isinstance(fps, bool) or not isinstance(fps, int) or fps <= 0:
            raise VideoEngineError("FPS в score.json должен быть положительным целым числом.")
        duration = float(score.get("duration") or 0)
        if duration <= 0:
            # Narrated films receive their final duration from audio/words.json.
            words_path = project / "audio" / "words.json"
            if words_path.is_file():
                words = json.loads(words_path.read_text(encoding="utf-8-sig"))
                duration = float(words.get("duration") or 0)
        if not math.isfinite(duration) or duration <= 0:
            raise VideoEngineError("Длительность таймлайна для сегментного рендера должна быть конечной и положительной.")

        encoder = os.environ.get("OLEG_FFMPEG_VIDEO_ENCODER") or os.environ.get("FFMPEG_VIDEO_ENCODER") or render_env.get("FFMPEG_VIDEO_ENCODER") or self._video_encoder()
        codec = "mpeg4" if encoder == "mpeg4" else "h264"
        node_identity = self._run([str(self.node), "--version"], timeout=15)
        ffmpeg_identity = self._run([str(self.ffmpeg_bin / "ffmpeg.exe"), "-version"], timeout=15)
        if node_identity["returncode"] != 0 or ffmpeg_identity["returncode"] != 0:
            raise VideoEngineError("Не удалось определить версии Node.js и FFmpeg для проверки кэша сегментов.")
        try:
            renderer_digest = renderer_source_digest(
                self.third_party, ("scripts/film", "fonts")
            )
            canvas_digest = renderer_source_digest(
                self.canvas_cache / "node_modules", ("@napi-rs",)
            )
        except SegmentArtifactError as exc:
            raise VideoEngineError(f"Не удалось подтвердить исходники видеорендерера: {exc}") from exc
        renderer_revision = (
            "56058a4269a597c82ff85068898982161429ed1c+oleg-absolute-time-segments-v1"
            + "|" + renderer_digest
            + "|" + canvas_digest
            + "|" + node_identity["output"].strip()
            + "|" + ffmpeg_identity["output"]
        )
        try:
            source_digest = project_source_digest(project)
            frame_aligned_duration = int(duration * fps + 1e-9) / fps
            if frame_aligned_duration <= 0:
                raise SegmentArtifactError("Timeline is shorter than one output frame.")
            segments = build_render_segments(frame_aligned_duration)
        except (OSError, ValueError, TypeError, OverflowError) as exc:
            raise VideoEngineError(f"Не удалось подготовить план сегментов: {exc}") from exc

        update_render_plan(
            project / "render_plan.json", quality, "running",
            segment_count=len(segments), rendered_segments=0, reused_segments=0,
            planned_segments=[
                {
                    "index": item.index, "start_seconds": item.start_seconds,
                    "end_seconds": item.end_seconds, "duration_seconds": item.duration_seconds,
                    "status": "pending",
                }
                for item in segments
            ],
        )
        output_dir = project / "render_segments"
        if output_dir.is_symlink():
            raise VideoEngineError("Каталог сегментов не может быть символической ссылкой.")
        output_dir.mkdir(parents=True, exist_ok=True)
        results: list[dict[str, Any]] = []
        rendered = reused = 0
        node = str(self.node)
        for segment in segments:
            segment_id = f"{quality}-{segment.index:04d}"
            video_path = output_dir / f"{segment_id}.mp4"
            metadata_path = output_dir / f"{segment_id}.json"
            # Never turn an unsafe cache path into a cache miss: the renderer
            # must not be allowed to write through a pre-existing symlink.
            if video_path.is_symlink() or metadata_path.is_symlink():
                raise VideoEngineError(f"Путь артефакта сегмента {segment.index} является символической ссылкой.")
            fingerprint = build_segment_fingerprint(
                project_digest=source_digest, renderer_revision=renderer_revision,
                segment_index=segment.index, start_seconds=segment.start_seconds,
                end_seconds=segment.end_seconds, width=width, height=height, fps=fps,
                quality=quality, encoder=encoder,
            )
            expected_duration = segment.duration_seconds
            media: dict[str, Any] | None = None
            was_reused = False
            update_render_plan(
                project / "render_plan.json", quality, "running",
                segment_index=segment.index, segment_status="running",
                start_seconds=segment.start_seconds, end_seconds=segment.end_seconds,
            )
            try:
                saved = read_segment_metadata(metadata_path, expected_fingerprint=fingerprint)
                if saved.get("status") != "completed" or saved.get("file_name") != video_path.name:
                    raise SegmentArtifactError("Segment metadata does not describe a completed expected artifact.")
                if not video_path.is_file() or video_path.is_symlink() or video_path.stat().st_size < 2048:
                    raise SegmentArtifactError("Segment MP4 is missing or too small.")
                probe = self._run([
                    str(self.ffmpeg_bin / "ffprobe.exe"), "-v", "error", "-show_entries",
                    "format=duration,size:stream=codec_type,codec_name,width,height,avg_frame_rate,duration,sample_rate,channels",
                    "-of", "json", str(video_path),
                ], timeout=30)
                if probe["returncode"] != 0:
                    raise SegmentArtifactError("ffprobe could not read the cached segment.")
                media = validate_segment_probe(
                    json.loads(probe["output"]), duration_seconds=expected_duration,
                    width=width, height=height, fps=fps, video_codec=codec,
                    audio_expected=False,
                )
                if saved.get("file_size_bytes") != video_path.stat().st_size:
                    raise SegmentArtifactError("Cached segment file size changed.")
                if saved.get("sha256") != file_sha256(video_path):
                    raise SegmentArtifactError("Cached segment content hash changed.")
                reused += 1
                was_reused = True
            except (SegmentArtifactError, OSError, json.JSONDecodeError, TypeError, ValueError):
                command = [
                    node, str(self.film_dir / "film.mjs"), "video", str(project),
                    f"--from={segment.start_seconds:.9f}",
                    f"--to={segment.end_seconds:.9f}",
                    f"--segment={segment_id}",
                ]
                if quality == "draft":
                    command.append("--draft")
                result = self._run(command, timeout=max(900, int(expected_duration * 30)), env_overrides=render_env)
                if result["returncode"] != 0:
                    raise VideoEngineError(
                        f"Рендер сегмента {segment.index}/{len(segments)} не удался: {result['output'][-3000:]}"
                    )
                if not video_path.is_file() or video_path.is_symlink() or video_path.stat().st_size < 2048:
                    raise VideoEngineError(f"Сегмент {segment.index} не создал корректный MP4.")
                probe = self._run([
                    str(self.ffmpeg_bin / "ffprobe.exe"), "-v", "error", "-show_entries",
                    "format=duration,size:stream=codec_type,codec_name,width,height,avg_frame_rate",
                    "-of", "json", str(video_path),
                ], timeout=30)
                if probe["returncode"] != 0:
                    raise VideoEngineError(f"ffprobe не смог проверить сегмент {segment.index}.")
                try:
                    media = validate_segment_probe(
                        json.loads(probe["output"]), duration_seconds=expected_duration,
                        width=width, height=height, fps=fps, video_codec=codec,
                        audio_expected=False,
                    )
                except (SegmentArtifactError, json.JSONDecodeError) as exc:
                    raise VideoEngineError(f"Сегмент {segment.index} не прошёл проверку: {exc}") from exc
                artifact_sha256 = file_sha256(video_path)
                write_segment_metadata(metadata_path, {
                    "fingerprint": fingerprint, "status": "completed",
                    "sha256": artifact_sha256,
                    "segment_index": segment.index, "start_seconds": segment.start_seconds,
                    "end_seconds": segment.end_seconds, "file_name": video_path.name,
                    "file_size_bytes": video_path.stat().st_size, "media": media,
                    "renderer_revision": renderer_revision, "encoder": encoder,
                })
                rendered += 1
            results.append({
                "index": segment.index, "start_seconds": segment.start_seconds,
                "end_seconds": segment.end_seconds, "path": str(video_path),
                "reused": was_reused,
            })
            update_render_plan(
                project / "render_plan.json", quality, "running",
                segment_index=segment.index,
                segment_status="reused" if was_reused else "completed",
                file_name=video_path.name, file_size_bytes=video_path.stat().st_size,
                sha256=file_sha256(video_path),
            )

        concat_list = output_dir / f"{quality}-concat.txt"
        try:
            write_concat_manifest(concat_list, [item["path"] for item in results])
        except SegmentArtifactError as exc:
            raise VideoEngineError(f"Не удалось безопасно подготовить сборку сегментов: {exc}") from exc
        look_dir = project / "look"
        if look_dir.is_symlink():
            raise VideoEngineError("Каталог look не может быть символической ссылкой.")
        look_dir.mkdir(parents=True, exist_ok=True)
        picture_path = look_dir / "picture.mp4"
        if picture_path.is_symlink():
            raise VideoEngineError("picture.mp4 не может быть символической ссылкой.")
        assembled = self._run([
            str(self.ffmpeg_bin / "ffmpeg.exe"), "-hide_banner", "-loglevel", "error", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-map", "0:v:0", "-c:v", "copy", "-an", "-movflags", "+faststart",
            str(picture_path),
        ], timeout=max(120, int(duration * 2)))
        if assembled["returncode"] != 0 or not picture_path.is_file() or picture_path.is_symlink() or picture_path.stat().st_size < 2048:
            raise VideoEngineError("Не удалось собрать проверенные сегменты в полную видеодорожку: " + assembled["output"][-3000:])
        assembled_probe = self._run([
            str(self.ffmpeg_bin / "ffprobe.exe"), "-v", "error", "-show_entries",
            "format=duration,size:stream=codec_type,codec_name,width,height,avg_frame_rate",
            "-of", "json", str(picture_path),
        ], timeout=30)
        if assembled_probe["returncode"] != 0:
            raise VideoEngineError("ffprobe не смог проверить собранную видеодорожку.")
        try:
            assembled_media = validate_segment_probe(
                json.loads(assembled_probe["output"]),
                duration_seconds=frame_aligned_duration,
                width=width, height=height, fps=fps, video_codec=codec,
                audio_expected=False,
            )
        except (SegmentArtifactError, json.JSONDecodeError) as exc:
            raise VideoEngineError(f"Собранная видеодорожка не прошла проверку: {exc}") from exc
        update_render_plan(
            project / "render_plan.json", quality, "completed",
            segment_count=len(segments), rendered_segments=rendered,
            reused_segments=reused, assembled_path=str(picture_path),
            duration_seconds=frame_aligned_duration,
        )
        return {
            "path": str(picture_path), "segments": results,
            "rendered_segments": rendered, "reused_segments": reused,
            "output": assembled["output"],
            "assembled_media": assembled_media,
        }

    def render_project(self, project_id: str, *, quality: str = "draft", generate_voice: bool = True) -> dict[str, Any]:
        """Run one render attempt and persist a terminal failure for every uncaught error."""
        project = None
        checkpoint = None
        initial_attempt = None
        try:
            project = self._project_path(project_id)
            from app.skills.video_agent.render_checkpoint import RenderCheckpointStore
            checkpoint = RenderCheckpointStore(project)
            initial_attempt = int(checkpoint.snapshot().get("attempt", 0))
            return self._render_project_attempt(
                project_id, quality=quality, generate_voice=generate_voice,
            )
        except Exception as exc:
            if checkpoint is not None and initial_attempt is not None:
                try:
                    current_attempt = int(checkpoint.snapshot().get("attempt", 0))
                    if current_attempt > initial_attempt:
                        checkpoint.fail(str(exc))
                except Exception:
                    # Preserve the original render exception if the journal itself is unavailable.
                    pass
            raise

    def _render_project_attempt(self, project_id: str, *, quality: str = "draft", generate_voice: bool = True) -> dict[str, Any]:
        if quality not in {"draft", "final"}:
            raise VideoEngineError("quality должен быть draft или final.")
        project = self._project_path(project_id)
        from app.skills.video_agent.render_checkpoint import RenderCheckpointStore
        checkpoint = RenderCheckpointStore(project)
        checkpoint.start(quality)
        score_path, scene_path = project / "score.json", project / "film.mjs"
        if not score_path.is_file() or not scene_path.is_file():
            raise VideoEngineError("В проекте должны быть score.json и film.mjs.")
        score = json.loads(score_path.read_text(encoding="utf-8-sig"))
        has_narration = bool(score.get("lines"))
        has_sound_cues = _score_has_sound_cues(score)
        output_profile = score.get("oleg_output") or {}
        quality_preset = output_profile.get("quality_preset", "high")
        if quality_preset not in {"draft", "standard", "high", "maximum"}:
            raise VideoEngineError("В score.json указан неизвестный пресет качества.")
        render_env = {"OLEG_VIDEO_QUALITY_PRESET": quality_preset}
        if has_narration and not generate_voice:
            raise VideoEngineError("В сценарии есть текст диктора. Для синхронных субтитров и аудио включи generate_voice.")
        status = self.status()
        required_checks = ["source_repo", "node26", "ffmpeg", "ffprobe", "canvas", "ffmpeg_encoder_patch", "caption_disable_patch"]
        if has_narration and generate_voice:
            required_checks.extend(["voice_pipeline", "voice_python", "piper_voice", "whisper_small"])
        missing = [key for key in required_checks if not status["checks"].get(key, False)]
        if missing:
            raise VideoEngineError("Видеодвижок не готов: " + ", ".join(missing))
        checkpoint.mark("voice", "running")
        if has_narration and generate_voice:
            voice = self._run([
                str(self.video_python), str(self.voice_script),
                "--project", str(project), "--models", str(self.data_dir / "models"),
            ], timeout=240)
            if voice["returncode"] != 0:
                checkpoint.mark("voice", "failed", error=voice["output"][-2000:])
                raise VideoEngineError("Не удалось подготовить локальную озвучку: " + voice["output"][-3000:])
        elif not has_narration:
            # A project may have had narration in an earlier revision. Remove its
            # generated artifacts before the silent render so stale speech/timing
            # cannot leak into the final mix or determine the timeline.
            from app.skills.video_agent.voice_pipeline import _clear_stale_voice_artifacts
            try:
                _clear_stale_voice_artifacts(project)
            except Exception as exc:
                checkpoint.mark("voice", "failed", error=str(exc))
                raise VideoEngineError("Не удалось очистить устаревшие артефакты озвучки: " + str(exc)) from exc
        # SRT is generated output: clear the previous render's file even when
        # captions remain enabled, so a failed current mix cannot pass on stale text.
        _clear_stale_subtitle_artifact(project)
        checkpoint.mark("voice", "completed", narration=has_narration and generate_voice)
        expected_duration = float(score.get("duration") or 0)
        if has_narration and generate_voice:
            words_metadata = _validate_narration_artifacts(project / "audio" / "voice.wav", project / "audio" / "words.json")
            voice_duration = float(words_metadata["duration"])
            if expected_duration > 0 and expected_duration + 0.01 < voice_duration:
                raise VideoEngineError("Длительность таймлайна короче WAV дикторской речи: голос будет обрезан.")
            if expected_duration <= 0:
                expected_duration = voice_duration
        elif expected_duration <= 0:
            raise VideoEngineError("Не удалось определить длительность проекта после подготовки озвучки.")
        if not (project / "sound.mjs").is_file():
            (project / "sound.mjs").write_text("export default s => {};\n", encoding="utf-8")

        node = str(self.node)
        checkpoint.mark("timeline", "running")
        times = self._run([node, str(self.film_dir / "film.mjs"), "times", str(project)], timeout=90)
        if times["returncode"] != 0:
            checkpoint.mark("timeline", "failed", error=times["output"][-2000:])
            raise VideoEngineError("Ошибка сценария или временной шкалы: " + times["output"][-3000:])
        checkpoint.mark("timeline", "completed")

        checkpoint.mark("draft", "running")
        try:
            draft_segments = self._render_segment_set(project, score, quality="draft", render_env=render_env)
            draft = {"returncode": 0, "output": draft_segments["output"]}
        except VideoEngineError as exc:
            from app.skills.video_agent.render_segments import update_render_plan
            update_render_plan(
                project / "render_plan.json", "draft", "failed",
                error=str(exc)[-2000:],
            )
            checkpoint.mark("draft", "failed", error=str(exc)[-2000:])
            raise
        checkpoint.mark(
            "draft", "completed",
            rendered_segments=draft_segments["rendered_segments"],
            reused_segments=draft_segments["reused_segments"],
            segment_count=len(draft_segments["segments"]),
        )
        checkpoint.mark("visual_qa", "running")
        checks = self._run([node, str(self.film_dir / "check.mjs"), str(project)], timeout=900)
        quality_ok = checks["returncode"] == 0
        checkpoint.mark("visual_qa", "completed", passed=quality_ok, report=checks["output"][-2000:])
        checkpoint.mark("final_picture", "running")
        if quality == "final" and quality_ok:
            try:
                final_segments = self._render_segment_set(project, score, quality="final", render_env=render_env)
                final_picture = {"returncode": 0, "output": final_segments["output"]}
            except VideoEngineError as exc:
                from app.skills.video_agent.render_segments import update_render_plan
                update_render_plan(
                    project / "render_plan.json", "final", "failed",
                    error=str(exc)[-2000:],
                )
                checkpoint.mark("final_picture", "failed", error=str(exc)[-2000:])
                raise
            checkpoint.mark(
                "final_picture", "completed",
                rendered_segments=final_segments["rendered_segments"],
                reused_segments=final_segments["reused_segments"],
                segment_count=len(final_segments["segments"]),
            )
        elif quality == "final" and not quality_ok:
            from app.skills.video_agent.render_segments import update_render_plan
            update_render_plan(
                project / "render_plan.json", "final", "failed",
                error="Visual QA did not pass; final render was not started.",
            )
            checkpoint.mark("final_picture", "failed", error="Visual QA did not pass; final render was not started.")
            quality = "draft"
        else:
            checkpoint.mark("final_picture", "completed", skipped=True)

        checkpoint.mark("audio_mix", "running")
        mixed = self._run([node, str(self.film_dir / "mix.mjs"), str(project)], timeout=600)
        video_path = project / f"{project.name}.mp4"
        if mixed["returncode"] != 0:
            mix_output = mixed.get("output", "")
            no_narration = not score.get("lines")
            silent_without_audio = (
                no_narration and not has_sound_cues
                and "0 sounds" in mix_output
                and "true peak -Infinity" in mix_output
            )
            picture_path = project / "look" / "picture.mp4"
            if not silent_without_audio or not picture_path.is_file():
                checkpoint.mark("audio_mix", "failed", error=mix_output[-2000:])
                raise VideoEngineError("Сборка MP4/звука не прошла проверку: " + mix_output[-4000:])
            video_only = self._run([
                str(self.ffmpeg_bin / "ffmpeg.exe"), "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(picture_path), "-map", "0:v:0", "-c:v", "copy", "-an",
                "-movflags", "+faststart", str(video_path),
            ], timeout=120)
            if video_only["returncode"] != 0:
                checkpoint.mark("audio_mix", "failed", error=video_only["output"][-2000:])
                raise VideoEngineError("Не удалось собрать беззвучный MP4: " + video_only["output"][-3000:])
            mixed = {"returncode": 0, "output": "Создан MP4 без аудиодорожки: в сценарии нет дикторского текста и звуковых событий.\n" + video_only["output"]}
        if not video_path.is_file() or video_path.stat().st_size < 2048:
            checkpoint.mark("audio_mix", "failed", error="Final MP4 is missing or smaller than 2 KB.")
            raise VideoEngineError("Рендер завершился без корректного MP4-файла.")
        checkpoint.mark("audio_mix", "completed", audio_requested=has_narration or has_sound_cues)
        checkpoint.mark("output_probe", "running")
        poster = project / "poster.jpg"
        poster_result = self._run([
            str(self.ffmpeg_bin / "ffmpeg.exe"), "-hide_banner", "-loglevel", "error", "-y",
            "-ss", "0.5", "-i", str(video_path), "-frames:v", "1", "-q:v", "3", str(poster),
        ], timeout=60)
        if poster_result["returncode"] != 0 or not poster.is_file() or poster.stat().st_size < 128:
            detail = poster_result.get("output", "")[-2000:]
            checkpoint.mark("output_probe", "failed", error="Poster extraction failed: " + detail)
            raise VideoEngineError("Не удалось создать корректный постер готового MP4.")
        probe = self._run([
            str(self.ffmpeg_bin / "ffprobe.exe"), "-v", "error", "-show_entries",
            "format=duration,size:stream=codec_type,codec_name,width,height,avg_frame_rate,duration,sample_rate,channels", "-of", "json", str(video_path),
        ], timeout=30)
        metadata: dict[str, Any] = {}
        if probe["returncode"] == 0:
            try:
                parsed = json.loads(probe["output"])
                metadata = parsed if isinstance(parsed, dict) else {}
            except (json.JSONDecodeError, TypeError):
                metadata = {}
        if probe["returncode"] != 0 or not metadata:
            checkpoint.mark("output_probe", "failed", error=probe["output"][-2000:])
            raise VideoEngineError("Не удалось подтвердить метаданные готового MP4 через ffprobe.")
        streams = metadata.get("streams", [])
        fmt = metadata.get("format", {})
        if not isinstance(streams, list) or not isinstance(fmt, dict):
            checkpoint.mark("output_probe", "failed", error="ffprobe returned invalid streams/format structures.")
            raise VideoEngineError("ffprobe вернул некорректную структуру метаданных MP4.")
        video_stream = next((s for s in streams if isinstance(s, dict) and s.get("codec_type") == "video"), {})
        audio_stream = next((s for s in streams if isinstance(s, dict) and s.get("codec_type") == "audio"), {})
        try:
            actual_duration = float(fmt.get("duration") or 0)
        except (TypeError, ValueError, OverflowError):
            actual_duration = 0.0
        if not video_stream or not math.isfinite(actual_duration) or actual_duration <= 0:
            checkpoint.mark("output_probe", "failed", error="ffprobe did not report a video stream and finite positive duration.")
            raise VideoEngineError("ffprobe не подтвердил видеопоток или конечную положительную длительность MP4.")

        codec_name = video_stream.get("codec_name")
        try:
            width = int(video_stream.get("width"))
            height = int(video_stream.get("height"))
            expected_width, expected_height = _score_dimensions(score)
        except (TypeError, ValueError, OverflowError):
            width = height = expected_width = expected_height = 0
        frame_rate = video_stream.get("avg_frame_rate")
        try:
            numerator, denominator = str(frame_rate).split("/", 1)
            rate_value = float(numerator) / float(denominator)
        except (AttributeError, TypeError, ValueError, ZeroDivisionError, OverflowError):
            rate_value = 0.0
        try:
            expected_fps = int(score.get("fps", 30))
        except (TypeError, ValueError, OverflowError):
            expected_fps = 30
        if expected_fps <= 0:
            expected_fps = 30
        try:
            reported_size = int(fmt.get("size"))
            actual_size = video_path.stat().st_size
        except (OSError, TypeError, ValueError, OverflowError):
            reported_size = actual_size = 0
        if (
            not isinstance(codec_name, str) or not codec_name.strip()
            or width <= 0 or height <= 0
            or width != expected_width or height != expected_height
            or not math.isfinite(rate_value) or rate_value <= 0
            or abs(rate_value - expected_fps) > 0.01
            or reported_size <= 0 or actual_size <= 0 or reported_size != actual_size
        ):
            checkpoint.mark(
                "output_probe", "failed",
                error="ffprobe returned invalid codec, dimensions, frame rate, or file size.",
            )
            raise VideoEngineError("Метаданные MP4 содержат некорректный кодек, размер кадра, FPS или размер файла.")

        audio_requested = has_narration or has_sound_cues
        if audio_requested and not audio_stream:
            checkpoint.mark("output_probe", "failed", error="The project requested audio but ffprobe found no audio stream.")
            raise VideoEngineError("Проект запрашивал звук, но в итоговом MP4 отсутствует аудиодорожка.")
        if audio_requested:
            try:
                _validate_final_audio_stream(audio_stream, expected_duration)
            except VideoEngineError as exc:
                checkpoint.mark("output_probe", "failed", error=str(exc))
                raise

        if has_narration and generate_voice:
            voice_path = project / "audio" / "voice.wav"
            words_path = project / "audio" / "words.json"
            srt_path = project / f"{project.name}.srt"
            narration_artifacts = [voice_path, words_path]
            if _score_captions_enabled(score):
                narration_artifacts.append(srt_path)
            if any(path.is_symlink() or not path.is_file() or path.stat().st_size == 0 for path in narration_artifacts):
                checkpoint.mark("output_probe", "failed", error="Narrated render is missing required voice, word metadata, or requested subtitles.")
                raise VideoEngineError("Озвученный ролик не содержит WAV, метаданные синхронизации или запрошенные SRT-субтитры.")
            try:
                words_metadata = _validate_narration_artifacts(voice_path, words_path)
            except VideoEngineError as exc:
                checkpoint.mark("output_probe", "failed", error=str(exc))
                raise
            try:
                _validate_final_audio_stream(audio_stream, expected_duration, minimum_duration=float(words_metadata["duration"]))
            except VideoEngineError as exc:
                checkpoint.mark("output_probe", "failed", error=str(exc))
                raise
            if _score_captions_enabled(score):
                try:
                    _validate_subtitle_artifact(srt_path, words_metadata, expected_duration)
                except VideoEngineError as exc:
                    checkpoint.mark("output_probe", "failed", error=str(exc))
                    raise

        fps = expected_fps
        if abs(actual_duration - expected_duration) > max(0.1, 1.0 / fps + 0.02):
            checkpoint.mark("output_probe", "failed", error=f"Output duration {actual_duration:.3f}s does not match project timeline {expected_duration:.3f}s.")
            raise VideoEngineError("Длительность итогового MP4 не совпадает с таймлайном проекта.")
        checkpoint.mark("output_probe", "completed", duration_seconds=actual_duration,
                        file_size_bytes=actual_size,
                        video_codec=codec_name, resolution=f"{width}x{height}",
                        fps=frame_rate, audio=bool(audio_stream))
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
            "file_size_bytes": actual_size,
            "resolution": f"{width}x{height}",
            "fps": frame_rate,
            "video_codec": codec_name,
            "output_profile": score.get("oleg_output"),
            "quality_preset": quality_preset,
            "quality_preset_applied": self._encoder_patch_is_applied(),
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
        render_plan = None
        render_state = None
        render_progress_error = None
        plan_path = project / "render_plan.json"
        if plan_path.is_file() and not plan_path.is_symlink():
            try:
                render_plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
                if not isinstance(render_plan, dict):
                    raise ValueError("render_plan.json must contain an object.")
            except (OSError, json.JSONDecodeError, ValueError) as exc:
                render_progress_error = f"render_plan.json: {exc}"
        try:
            from app.skills.video_agent.render_checkpoint import RenderCheckpointStore
            render_state = RenderCheckpointStore(project).snapshot()
        except (OSError, ValueError, RuntimeError) as exc:
            detail = f"render_state.json: {exc}"
            render_progress_error = f"{render_progress_error}; {detail}" if render_progress_error else detail
        storyboard_summary = None
        storyboard_path = project / "storyboard.json"
        if storyboard_path.is_file() and not storyboard_path.is_symlink():
            try:
                storyboard_data = json.loads(storyboard_path.read_text(encoding="utf-8-sig"))
                scenario = storyboard_data.get("scenario", {}) if isinstance(storyboard_data, dict) else {}
                scenes = scenario.get("scenes", []) if isinstance(scenario, dict) else []
                storyboard_summary = {
                    "title": scenario.get("title", ""),
                    "scene_count": len(scenes) if isinstance(scenes, list) else 0,
                    "target_duration_seconds": storyboard_data.get("target_duration_seconds"),
                    "animation_mode": storyboard_data.get("animation_mode", ""),
                }
            except (OSError, json.JSONDecodeError, AttributeError, TypeError):
                storyboard_summary = {"error": "storyboard.json is invalid"}
        video = project / f"{project.name}.mp4"
        return {
            "success": True, "project_id": project.name, "project_path": str(project),
            "files": sorted(p.name for p in project.iterdir() if p.is_file()),
            "narration_lines": len(score.get("lines") or []),
            "aspect_ratio": score.get("size"),
            "fps": score.get("fps", 30),
            "output_profile": score.get("oleg_output"),
            "storyboard": storyboard_summary,
            "render_plan": render_plan,
            "render_state": render_state,
            "render_progress_error": render_progress_error,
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
            raise VideoEngineError("Формат должен быть одним из: 9:16, 4:5, 1:1, 16:9, 3:2, 2:3, 4:3, 3:4.")
        from app.agents.video.duration_policy import build_render_segments, validate_video_duration
        try:
            validate_video_duration(target_duration)
        except ValueError as exc:
            raise VideoEngineError(str(exc)) from exc
        render_segments = build_render_segments(target_duration)
        if aspect_ratio in {"9:16", "4:5", "1:1", "16:9"}:
            renderer_size: str | list[int] = aspect_ratio
        else:
            from app.agents.video.visual_style import AspectRatio, Resolution, VideoOutputSettings
            profile = VideoOutputSettings(
                aspect_ratio=AspectRatio(aspect_ratio),
                resolution=Resolution.FULL_HD,
            )
            renderer_size = [profile.width, profile.height]
        if len(narration) > 8000:
            raise VideoEngineError("Текст озвучки не должен превышать 8000 символов.")
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        project_id = f"{self._slug(title)}-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid4().hex[:4]}"
        project = self.projects_dir / project_id
        project.mkdir(parents=False, exist_ok=False)
        lines = [{"text": line.strip(), "gap": 0.25} for line in narration.splitlines() if line.strip()]
        score: dict[str, Any] = {
            "size": renderer_size,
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
        render_plan = {
            "schema_version": 1,
            "duration_seconds": target_duration,
            "segment_seconds": 300,
            "execution_status": "tracked_per_quality",
            "executions": {},
            "segments": [
                {
                    "index": segment.index,
                    "start_seconds": segment.start_seconds,
                    "end_seconds": segment.end_seconds,
                    "duration_seconds": segment.duration_seconds,
                    "status": "pending",
                }
                for segment in render_segments
            ],
        }
        (project / "render_plan.json").write_text(
            json.dumps(render_plan, ensure_ascii=False, indent=2), encoding="utf-8"
        )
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
            f"# {title}\n\n- Aspect ratio: {aspect_ratio}\n- Target duration: {target_duration} s\n- Visual direction: {style}\n- Narration: {'Piper Dmitri + local Whisper word alignment' if lines else 'No narration'}\n\n## Scenario workflow\n- Prepare 2–5 distinct scenario alternatives with complete 2–12-scene storyboards.\n- Save them as scenarios.json and wait for the user's explicit selection.\n- Validate the selected storyboard before writing animation code.\n- When scenarios.json exists, the first line of both film.mjs and sound.mjs must be // OLEG_VIDEO_SCENARIO_ID: <scenario_id>.\n\n## Files\n- `score.json`: narration, format, timing and cues.\n- `render_plan.json`: planned five-minute segments plus per-quality execution and reuse status.\n- `storyboard.json` / `storyboard.md`: selected storyboard.\n- `animation_plan.json`: derived scene timeline with exact start/end times.\n- `film.mjs`: original animation scene code (runs in the Node permission sandbox).\n- `sound.mjs`: optional original sound effects.\n- Output: `{project_id}.mp4`, `.srt`, and `poster.jpg`.\n",
            encoding="utf-8",
        )
        return {
            "success": True, "project_id": project_id, "project_path": str(project),
            "files": ["score.json", "render_plan.json", "film.mjs", "sound.mjs", "PROJECT.md"],
            "narration_lines": len(lines),
            "render_plan": render_plan,
            "next": "Изучи PROJECT.md и score.json. Подготовь 2–5 альтернатив с полными раскадровками, сохрани их и дождись явного выбора пользователя. После выбора вызови validate_explainer_video_storyboard и продолжай только при ready=true. Затем создай film.mjs и sound.mjs с маркером выбранного scenario_id, проверь результат и запроси отдельное подтверждение перед финальным рендером.",
        }

    PROJECT_FILE_ALLOWLIST = {"idea.md", "sources.md", "score.json", "film.mjs", "sound.mjs"}
    PROJECT_READ_ALLOWLIST = PROJECT_FILE_ALLOWLIST | {
        "PROJECT.md", "scenarios.json", "selected_scenario.json",
        "storyboard.json", "storyboard.md", "animation_plan.json", "render_plan.json", "render_state.json",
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

    def create_project_from_scenario(
        self,
        title: str,
        scenario_payload: dict[str, Any],
        *,
        aspect_ratio: str = "9:16",
        resolution: str = "1080p",
        fps: int = 30,
        quality_preset: str = "high",
    ) -> dict[str, Any]:
        """Create a project from a validated scenario and persist a procedural storyboard animatic."""
        from app.agents.video.storyboard_animatic import (
            build_storyboard_animatic_module,
            scenario_to_dict,
            validate_scenario_payload,
        )

        try:
            scenario = validate_scenario_payload(scenario_payload)
        except (TypeError, ValueError, KeyError, AttributeError) as exc:
            raise VideoEngineError(f"Раскадровка не прошла проверку: {exc}") from exc
        duration = int(round(scenario.duration_seconds))
        narration = "\n".join(scene.narration for scene in scenario.scenes)
        result = self.create_project(
            title or scenario.title,
            narration=narration,
            aspect_ratio=aspect_ratio,
            target_duration=duration,
            style=scenario.creative_direction,
        )
        project = self._project_path(result["project_id"])
        try:
            storyboard = {
                "schema_version": 1,
                "theme": str(scenario_payload.get("theme") or title or scenario.title)[:2000],
                "scenario": scenario_to_dict(scenario),
                "target_duration_seconds": scenario.duration_seconds,
                "animation_mode": "procedural_storyboard_animatic",
            }
            storyboard_path = project / "storyboard.json"
            film_path = project / "film.mjs"
            storyboard_tmp = storyboard_path.with_suffix(".json.tmp")
            film_tmp = film_path.with_suffix(".mjs.tmp")
            storyboard_tmp.write_text(
                json.dumps(storyboard, ensure_ascii=True, indent=2) + "\n",
                encoding="utf-8",
            )
            film_tmp.write_text(build_storyboard_animatic_module(scenario), encoding="utf-8")
            storyboard_tmp.replace(storyboard_path)
            film_tmp.replace(film_path)
            project_file = project / "PROJECT.md"
            with project_file.open("a", encoding="utf-8") as stream:
                stream.write(
                    "\n## Selected scenario / Выбранный сценарий\n"
                    f"- Scenario: {scenario.title}\n"
                    f"- Creative direction: {scenario.creative_direction}\n"
                    f"- Storyboard scenes: {len(scenario.scenes)}\n"
                    f"- Planned duration: {scenario.duration_seconds:.1f} s\n"
                    "- Scene rendering: deterministic procedural storyboard animatic; no external footage is generated.\n"
                )
            settings = self.configure_output_settings(
                result["project_id"],
                aspect_ratio=aspect_ratio,
                resolution=resolution,
                fps=fps,
                quality_preset=quality_preset,
            )
            result.update({
                "storyboard_path": str(storyboard_path),
                "scene_count": len(scenario.scenes),
                "target_duration_seconds": scenario.duration_seconds,
                "animation_mode": storyboard["animation_mode"],
                "output_settings": settings.get("output_settings"),
            })
            result["files"] = sorted(set(result.get("files", [])) | {"storyboard.json"})
            return result
        except Exception:
            # The project directory was created by this call; do not leave a half-created project.
            import shutil
            shutil.rmtree(project, ignore_errors=True)
            raise

    PROJECT_FILE_ALLOWLIST = {"idea.md", "sources.md", "score.json", "film.mjs", "sound.mjs"}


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
        env_overrides: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        if cancel_event is not None and cancel_event.is_set():
            raise VideoRenderCancelled("Рендер отменён пользователем.")
        try:
            process = subprocess.Popen(
                args, cwd=str(self.film_dir), env={**self._env(), **(env_overrides or {})},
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

    def _render_segment_set(
        self, project: Path, score: dict[str, Any], *, quality: str,
        render_env: dict[str, str], cancel_event: Any = None, progress_callback: Any = None,
    ) -> dict[str, Any]:
        """Render or safely reuse independently encoded absolute-time segments."""
        from app.agents.video.duration_policy import build_render_segments
        from app.skills.video_agent.render_segments import (
            SegmentArtifactError, build_segment_fingerprint, file_sha256, project_source_digest,
            read_segment_metadata, renderer_source_digest, update_render_plan, validate_segment_probe, write_concat_manifest, write_segment_metadata,
        )

        try:
            width, height = _score_dimensions(score)
        except ValueError as exc:
            raise VideoEngineError(f"Некорректные размеры сегмента в score.json: {exc}") from exc
        fps = score.get("fps", 30)
        if isinstance(fps, bool) or not isinstance(fps, int) or fps <= 0:
            raise VideoEngineError("FPS в score.json должен быть положительным целым числом.")
        duration = float(score.get("duration") or 0)
        if duration <= 0:
            # Narrated films receive their final duration from audio/words.json.
            words_path = project / "audio" / "words.json"
            if words_path.is_file():
                words = json.loads(words_path.read_text(encoding="utf-8-sig"))
                duration = float(words.get("duration") or 0)
        if not math.isfinite(duration) or duration <= 0:
            raise VideoEngineError("Длительность таймлайна для сегментного рендера должна быть конечной и положительной.")

        encoder = os.environ.get("OLEG_FFMPEG_VIDEO_ENCODER") or os.environ.get("FFMPEG_VIDEO_ENCODER") or render_env.get("FFMPEG_VIDEO_ENCODER") or self._video_encoder()
        codec = "mpeg4" if encoder == "mpeg4" else "h264"
        node_identity = self._run([str(self.node), "--version"], timeout=15, cancel_event=cancel_event)
        ffmpeg_identity = self._run([str(self.ffmpeg_bin / "ffmpeg.exe"), "-version"], timeout=15, cancel_event=cancel_event)
        if node_identity["returncode"] != 0 or ffmpeg_identity["returncode"] != 0:
            raise VideoEngineError("Не удалось определить версии Node.js и FFmpeg для проверки кэша сегментов.")
        try:
            renderer_digest = renderer_source_digest(
                self.third_party, ("scripts/film", "fonts")
            )
            canvas_digest = renderer_source_digest(
                self.canvas_cache / "node_modules", ("@napi-rs",)
            )
        except SegmentArtifactError as exc:
            raise VideoEngineError(f"Не удалось подтвердить исходники видеорендерера: {exc}") from exc
        renderer_revision = (
            "56058a4269a597c82ff85068898982161429ed1c+oleg-absolute-time-segments-v1"
            + "|" + renderer_digest
            + "|" + canvas_digest
            + "|" + node_identity["output"].strip()
            + "|" + ffmpeg_identity["output"]
        )
        try:
            source_digest = project_source_digest(project)
            frame_aligned_duration = int(duration * fps + 1e-9) / fps
            if frame_aligned_duration <= 0:
                raise SegmentArtifactError("Timeline is shorter than one output frame.")
            segments = build_render_segments(frame_aligned_duration)
        except (OSError, ValueError, TypeError, OverflowError) as exc:
            raise VideoEngineError(f"Не удалось подготовить план сегментов: {exc}") from exc

        update_render_plan(
            project / "render_plan.json", quality, "running",
            segment_count=len(segments), rendered_segments=0, reused_segments=0,
            planned_segments=[
                {
                    "index": item.index, "start_seconds": item.start_seconds,
                    "end_seconds": item.end_seconds, "duration_seconds": item.duration_seconds,
                    "status": "pending",
                }
                for item in segments
            ],
        )
        output_dir = project / "render_segments"
        if output_dir.is_symlink():
            raise VideoEngineError("Каталог сегментов не может быть символической ссылкой.")
        output_dir.mkdir(parents=True, exist_ok=True)
        results: list[dict[str, Any]] = []
        rendered = reused = 0
        node = str(self.node)
        for segment in segments:
            segment_id = f"{quality}-{segment.index:04d}"
            video_path = output_dir / f"{segment_id}.mp4"
            metadata_path = output_dir / f"{segment_id}.json"
            # Never turn an unsafe cache path into a cache miss: the renderer
            # must not be allowed to write through a pre-existing symlink.
            if video_path.is_symlink() or metadata_path.is_symlink():
                raise VideoEngineError(f"Путь артефакта сегмента {segment.index} является символической ссылкой.")
            fingerprint = build_segment_fingerprint(
                project_digest=source_digest, renderer_revision=renderer_revision,
                segment_index=segment.index, start_seconds=segment.start_seconds,
                end_seconds=segment.end_seconds, width=width, height=height, fps=fps,
                quality=quality, encoder=encoder,
            )
            expected_duration = segment.duration_seconds
            media: dict[str, Any] | None = None
            was_reused = False
            update_render_plan(
                project / "render_plan.json", quality, "running",
                segment_index=segment.index, segment_status="running",
                start_seconds=segment.start_seconds, end_seconds=segment.end_seconds,
            )
            try:
                saved = read_segment_metadata(metadata_path, expected_fingerprint=fingerprint)
                if saved.get("status") != "completed" or saved.get("file_name") != video_path.name:
                    raise SegmentArtifactError("Segment metadata does not describe a completed expected artifact.")
                if not video_path.is_file() or video_path.is_symlink() or video_path.stat().st_size < 2048:
                    raise SegmentArtifactError("Segment MP4 is missing or too small.")
                probe = self._run([
                    str(self.ffmpeg_bin / "ffprobe.exe"), "-v", "error", "-show_entries",
                    "format=duration,size:stream=codec_type,codec_name,width,height,avg_frame_rate,duration,sample_rate,channels",
                    "-of", "json", str(video_path),
                ], timeout=30, cancel_event=cancel_event)
                if probe["returncode"] != 0:
                    raise SegmentArtifactError("ffprobe could not read the cached segment.")
                media = validate_segment_probe(
                    json.loads(probe["output"]), duration_seconds=expected_duration,
                    width=width, height=height, fps=fps, video_codec=codec,
                    audio_expected=False,
                )
                if saved.get("file_size_bytes") != video_path.stat().st_size:
                    raise SegmentArtifactError("Cached segment file size changed.")
                if saved.get("sha256") != file_sha256(video_path):
                    raise SegmentArtifactError("Cached segment content hash changed.")
                reused += 1
                was_reused = True
            except (SegmentArtifactError, OSError, json.JSONDecodeError, TypeError, ValueError):
                command = [
                    node, str(self.film_dir / "film.mjs"), "video", str(project),
                    f"--from={segment.start_seconds:.9f}",
                    f"--to={segment.end_seconds:.9f}",
                    f"--segment={segment_id}",
                ]
                if quality == "draft":
                    command.append("--draft")
                result = self._run(command, timeout=max(900, int(expected_duration * 30)), cancel_event=cancel_event, env_overrides=render_env)
                if result["returncode"] != 0:
                    raise VideoEngineError(
                        f"Рендер сегмента {segment.index}/{len(segments)} не удался: {result['output'][-3000:]}"
                    )
                if not video_path.is_file() or video_path.is_symlink() or video_path.stat().st_size < 2048:
                    raise VideoEngineError(f"Сегмент {segment.index} не создал корректный MP4.")
                probe = self._run([
                    str(self.ffmpeg_bin / "ffprobe.exe"), "-v", "error", "-show_entries",
                    "format=duration,size:stream=codec_type,codec_name,width,height,avg_frame_rate",
                    "-of", "json", str(video_path),
                ], timeout=30, cancel_event=cancel_event)
                if probe["returncode"] != 0:
                    raise VideoEngineError(f"ffprobe не смог проверить сегмент {segment.index}.")
                try:
                    media = validate_segment_probe(
                        json.loads(probe["output"]), duration_seconds=expected_duration,
                        width=width, height=height, fps=fps, video_codec=codec,
                        audio_expected=False,
                    )
                except (SegmentArtifactError, json.JSONDecodeError) as exc:
                    raise VideoEngineError(f"Сегмент {segment.index} не прошёл проверку: {exc}") from exc
                artifact_sha256 = file_sha256(video_path)
                write_segment_metadata(metadata_path, {
                    "fingerprint": fingerprint, "status": "completed",
                    "sha256": artifact_sha256,
                    "segment_index": segment.index, "start_seconds": segment.start_seconds,
                    "end_seconds": segment.end_seconds, "file_name": video_path.name,
                    "file_size_bytes": video_path.stat().st_size, "media": media,
                    "renderer_revision": renderer_revision, "encoder": encoder,
                })
                rendered += 1
            results.append({
                "index": segment.index, "start_seconds": segment.start_seconds,
                "end_seconds": segment.end_seconds, "path": str(video_path),
                "reused": was_reused,
            })
            self._report_progress(
                progress_callback,
                25 + int(40 * segment.index / max(1, len(segments))),
                f"Сегмент {segment.index}/{len(segments)} готов",
            )
            update_render_plan(
                project / "render_plan.json", quality, "running",
                segment_index=segment.index,
                segment_status="reused" if was_reused else "completed",
                file_name=video_path.name, file_size_bytes=video_path.stat().st_size,
                sha256=file_sha256(video_path),
            )

        concat_list = output_dir / f"{quality}-concat.txt"
        try:
            write_concat_manifest(concat_list, [item["path"] for item in results])
        except SegmentArtifactError as exc:
            raise VideoEngineError(f"Не удалось безопасно подготовить сборку сегментов: {exc}") from exc
        look_dir = project / "look"
        if look_dir.is_symlink():
            raise VideoEngineError("Каталог look не может быть символической ссылкой.")
        look_dir.mkdir(parents=True, exist_ok=True)
        picture_path = look_dir / "picture.mp4"
        if picture_path.is_symlink():
            raise VideoEngineError("picture.mp4 не может быть символической ссылкой.")
        assembled = self._run([
            str(self.ffmpeg_bin / "ffmpeg.exe"), "-hide_banner", "-loglevel", "error", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-map", "0:v:0", "-c:v", "copy", "-an", "-movflags", "+faststart",
            str(picture_path),
        ], timeout=max(120, int(duration * 2)), cancel_event=cancel_event)
        if assembled["returncode"] != 0 or not picture_path.is_file() or picture_path.is_symlink() or picture_path.stat().st_size < 2048:
            raise VideoEngineError("Не удалось собрать проверенные сегменты в полную видеодорожку: " + assembled["output"][-3000:])
        assembled_probe = self._run([
            str(self.ffmpeg_bin / "ffprobe.exe"), "-v", "error", "-show_entries",
            "format=duration,size:stream=codec_type,codec_name,width,height,avg_frame_rate",
            "-of", "json", str(picture_path),
        ], timeout=30, cancel_event=cancel_event)
        if assembled_probe["returncode"] != 0:
            raise VideoEngineError("ffprobe не смог проверить собранную видеодорожку.")
        try:
            assembled_media = validate_segment_probe(
                json.loads(assembled_probe["output"]),
                duration_seconds=frame_aligned_duration,
                width=width, height=height, fps=fps, video_codec=codec,
                audio_expected=False,
            )
        except (SegmentArtifactError, json.JSONDecodeError) as exc:
            raise VideoEngineError(f"Собранная видеодорожка не прошла проверку: {exc}") from exc
        update_render_plan(
            project / "render_plan.json", quality, "completed",
            segment_count=len(segments), rendered_segments=rendered,
            reused_segments=reused, assembled_path=str(picture_path),
            duration_seconds=frame_aligned_duration,
        )
        return {
            "path": str(picture_path), "segments": results,
            "rendered_segments": rendered, "reused_segments": reused,
            "output": assembled["output"],
            "assembled_media": assembled_media,
        }


    def render_project(
        self,
        project_id: str,
        *,
        quality: str = "draft",
        generate_voice: bool = True,
        progress_callback: Any = None,
        cancel_event: Any = None,
    ) -> dict[str, Any]:
        project = self._project_path(project_id)
        from app.skills.video_agent.render_checkpoint import RenderCheckpointStore
        checkpoint = RenderCheckpointStore(project)
        initial_attempt = int(checkpoint.snapshot().get("attempt", 0))
        try:
            return self._render_project_attempt(
                project_id, quality=quality, generate_voice=generate_voice,
                progress_callback=progress_callback, cancel_event=cancel_event,
            )
        except Exception as exc:
            try:
                if int(checkpoint.snapshot().get("attempt", 0)) > initial_attempt:
                    checkpoint.fail(str(exc))
            except Exception:
                pass
            raise

    def _render_project_attempt(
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
        from app.skills.video_agent.render_checkpoint import RenderCheckpointStore
        checkpoint = RenderCheckpointStore(project)
        checkpoint.start(quality)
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
        has_sound_cues = _score_has_sound_cues(score)
        captions_enabled = _score_captions_enabled(score)
        expected_duration = float(score.get("duration") or 0)
        voice_duration = 0.0
        words_metadata: dict[str, Any] | None = None
        if has_narration and not generate_voice:
            raise VideoEngineError("В сценарии есть текст диктора. Для синхронных субтитров и аудио включи generate_voice.")
        status = self.status()
        required_checks = ["source_repo", "node26", "ffmpeg", "ffprobe", "canvas", "ffmpeg_encoder_patch", "caption_disable_patch"]
        if has_narration and generate_voice:
            required_checks.extend(["voice_pipeline", "voice_python", "piper_voice", "whisper_small"])
        missing = [key for key in required_checks if not status["checks"].get(key, False)]
        if missing:
            raise VideoEngineError("Видеодвижок не готов: " + ", ".join(missing))
        self._report_progress(progress_callback, 1, "Проверка проекта и runtime")
        checkpoint.mark("voice", "running")
        if has_narration and generate_voice:
            self._report_progress(progress_callback, 5, "Подготовка локальной озвучки")
            voice = self._run([
                str(self.video_python), str(self.voice_script),
                "--project", str(project), "--models", str(self.data_dir / "models"),
            ], timeout=240, cancel_event=cancel_event)
            if voice["returncode"] != 0:
                raise VideoEngineError("Не удалось подготовить локальную озвучку: " + voice["output"][-3000:])
            words_metadata = _validate_narration_artifacts(
                project / "audio" / "voice.wav", project / "audio" / "words.json",
            )
            voice_duration = float(words_metadata["duration"])
            if expected_duration > 0 and expected_duration + 0.01 < voice_duration:
                raise VideoEngineError("Длительность таймлайна короче WAV дикторской речи: голос будет обрезан.")
            if expected_duration <= 0:
                expected_duration = voice_duration
        else:
            from app.skills.video_agent.voice_pipeline import _clear_stale_voice_artifacts
            _clear_stale_voice_artifacts(project)
        _clear_stale_subtitle_artifact(project)
        self._report_progress(progress_callback, 12, "Озвучка подготовлена")
        checkpoint.mark("voice", "completed", narration=has_narration and generate_voice)
        if not (project / "sound.mjs").is_file():
            (project / "sound.mjs").write_text("export default s => {};\n", encoding="utf-8")

        node = str(self.node)
        self._report_progress(progress_callback, 16, "Расчёт временной шкалы")
        checkpoint.mark("timeline", "running")
        times = self._run([node, str(self.film_dir / "film.mjs"), "times", str(project)], timeout=90, cancel_event=cancel_event)
        if times["returncode"] != 0:
            raise VideoEngineError("Ошибка сценария или временной шкалы: " + times["output"][-3000:])
        checkpoint.mark("timeline", "completed")

        self._report_progress(progress_callback, 25, "Черновой рендер кадров")
        checkpoint.mark("draft", "running")
        output_profile = score.get("oleg_output") or {}
        render_env = {"OLEG_VIDEO_QUALITY_PRESET": str(output_profile.get("quality_preset", "high"))}
        draft_segments = self._render_segment_set(
            project, score, quality="draft", render_env=render_env,
            cancel_event=cancel_event, progress_callback=progress_callback,
        )
        draft = {"returncode": 0, "output": draft_segments["output"]}
        checkpoint.mark("draft", "completed", segment_count=len(draft_segments["segments"]), rendered_segments=draft_segments["rendered_segments"], reused_segments=draft_segments["reused_segments"])
        self._report_progress(progress_callback, 55, "Проверка качества кадров")
        checkpoint.mark("visual_qa", "running")
        checks = self._run([node, str(self.film_dir / "check.mjs"), str(project)], timeout=900, cancel_event=cancel_event)
        quality_ok = checks["returncode"] == 0
        checkpoint.mark("visual_qa", "completed", passed=quality_ok, report=checks["output"][-2000:])
        checkpoint.mark("final_picture", "running")
        if quality == "final" and quality_ok:
            self._report_progress(progress_callback, 68, "Финальный рендер изображения")
            final_segments = self._render_segment_set(
                project, score, quality="final", render_env=render_env,
                cancel_event=cancel_event, progress_callback=progress_callback,
            )
            final_picture = {"returncode": 0, "output": final_segments["output"]}
            checkpoint.mark("final_picture", "completed", segment_count=len(final_segments["segments"]), rendered_segments=final_segments["rendered_segments"], reused_segments=final_segments["reused_segments"])
        elif quality == "final" and not quality_ok:
            checkpoint.mark("final_picture", "failed", error="Visual QA did not pass; final render was not started.")
            quality = "draft"
        else:
            checkpoint.mark("final_picture", "completed", skipped=True)

        self._report_progress(progress_callback, 82, "Сборка MP4 и аудио")
        checkpoint.mark("audio_mix", "running")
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
        checkpoint.mark("audio_mix", "completed")
        poster = project / "poster.jpg"
        self._report_progress(progress_callback, 92, "Создание постера и проверка MP4")
        checkpoint.mark("output_probe", "running")
        poster_result = self._run([
            str(self.ffmpeg_bin / "ffmpeg.exe"), "-hide_banner", "-loglevel", "error", "-y",
            "-ss", "0.5", "-i", str(video_path), "-frames:v", "1", "-q:v", "3", str(poster),
        ], timeout=60, cancel_event=cancel_event)
        probe = self._run([
            str(self.ffmpeg_bin / "ffprobe.exe"), "-v", "error", "-show_entries",
            "format=duration,size:stream=codec_type,codec_name,width,height,duration,sample_rate,channels",
            "-of", "json", str(video_path),
        ], timeout=30, cancel_event=cancel_event)
        if probe["returncode"] != 0:
            raise VideoEngineError("ffprobe не смог проверить итоговый MP4: " + probe["output"][-2000:])
        try:
            metadata = json.loads(probe["output"])
        except json.JSONDecodeError as exc:
            raise VideoEngineError("ffprobe вернул некорректный JSON для итогового MP4.") from exc
        streams = metadata.get("streams", [])
        video_stream = next((item for item in streams if item.get("codec_type") == "video"), {})
        audio_stream = next((item for item in streams if item.get("codec_type") == "audio"), {})
        fmt = metadata.get("format", {})
        if not video_stream or int(video_stream.get("width") or 0) <= 0 or int(video_stream.get("height") or 0) <= 0:
            raise VideoEngineError("Итоговый MP4 не содержит корректный видеопоток.")
        if has_narration or has_sound_cues:
            _validate_final_audio_stream(
                audio_stream, expected_duration,
                minimum_duration=voice_duration if has_narration else 0.0,
            )
        if has_narration and generate_voice:
            subtitle_path = project / f"{project.name}.srt"
            if captions_enabled:
                if words_metadata is None:
                    raise VideoEngineError("Отсутствуют метаданные слов для проверки субтитров.")
                _validate_subtitle_artifact(subtitle_path, words_metadata, expected_duration)
            elif subtitle_path.exists():
                raise VideoEngineError("Субтитры отключены, но после рендера остался SRT-файл.")
        if cancel_event is not None and cancel_event.is_set():
            raise VideoRenderCancelled("Рендер отменён пользователем.")
        self._report_progress(progress_callback, 100, "Рендер завершён и проверен")
        checkpoint.mark("output_probe", "completed", video_path=str(video_path), file_size_bytes=int(fmt.get("size") or video_path.stat().st_size))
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
        render_plan = None
        render_state = None
        render_progress_error = None
        plan_path = project / "render_plan.json"
        if plan_path.is_file() and not plan_path.is_symlink():
            try:
                render_plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
                if not isinstance(render_plan, dict):
                    raise ValueError("render_plan.json must contain an object.")
            except (OSError, json.JSONDecodeError, ValueError) as exc:
                render_progress_error = f"render_plan.json: {exc}"
        try:
            from app.skills.video_agent.render_checkpoint import RenderCheckpointStore
            render_state = RenderCheckpointStore(project).snapshot()
        except (OSError, ValueError, RuntimeError) as exc:
            detail = f"render_state.json: {exc}"
            render_progress_error = f"{render_progress_error}; {detail}" if render_progress_error else detail
        storyboard_summary = None
        storyboard_path = project / "storyboard.json"
        if storyboard_path.is_file() and not storyboard_path.is_symlink():
            try:
                storyboard_data = json.loads(storyboard_path.read_text(encoding="utf-8-sig"))
                scenario = storyboard_data.get("scenario", {}) if isinstance(storyboard_data, dict) else {}
                scenes = scenario.get("scenes", []) if isinstance(scenario, dict) else []
                storyboard_summary = {
                    "title": scenario.get("title", ""),
                    "scene_count": len(scenes) if isinstance(scenes, list) else 0,
                    "target_duration_seconds": storyboard_data.get("target_duration_seconds"),
                    "animation_mode": storyboard_data.get("animation_mode", ""),
                }
            except (OSError, json.JSONDecodeError, AttributeError, TypeError):
                storyboard_summary = {"error": "storyboard.json is invalid"}
        video = project / f"{project.name}.mp4"
        return {
            "success": True, "project_id": project.name, "project_path": str(project),
            "files": sorted(p.name for p in project.iterdir() if p.is_file()),
            "narration_lines": len(score.get("lines") or []),
            "aspect_ratio": score.get("size"),
            "fps": score.get("fps", 30),
            "output_profile": score.get("oleg_output"),
            "storyboard": storyboard_summary,
            "render_plan": render_plan,
            "render_state": render_state,
            "render_progress_error": render_progress_error,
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
