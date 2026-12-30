from __future__ import annotations

from pathlib import Path
from dataclasses import asdict
import os
import hashlib
import subprocess
import sys
import json
import tempfile
from math import isfinite
from uuid import uuid4
from typing import Any

from app.agents.video.ollama_planner import OllamaScenarioPlanner
from app.agents.video.ollama_storyboard_planner import OllamaStoryboardPlanner
from app.agents.video.planning import select_scenario_option
from app.agents.video.render_jobs import RenderJobStore
from app.agents.video.render_worker import run_next_render_job
from app.agents.video.rendering import render_remotion_project, probe_video_file
from app.agents.video.scenario_store import ScenarioPlanStore
from app.agents.video.voiceover import PiperVoiceoverProvider, probe_audio_duration
from app.agents.video.workflow import (
    generate_selected_storyboard,
    prepare_and_enqueue_selected_video,
    plan_video_from_topic,
)


def build_node_permission_flags(
    project_dir: Path,
    node_dir: Path,
    ffmpeg_dir: Path,
    npm_cache_dir: Path,
    temp_dir: Path | None = None,
    *,
    allow_net: bool = False,
) -> list[str]:
    """Constrain Remotion's Node processes to project/runtime/cache/temp paths."""
    project = Path(project_dir).resolve()
    temp = Path(temp_dir or tempfile.gettempdir()).resolve()
    read_roots = (project, Path(node_dir).resolve(), Path(ffmpeg_dir).resolve(),
                  Path(npm_cache_dir).resolve(), temp)
    write_roots = (project, Path(npm_cache_dir).resolve(), temp)
    flags = ["--permission"]
    # Node.js 20.7+ treats comma-separated paths as one literal path.
    # Repeat each permission flag so every scoped root is actually granted.
    flags.extend("--allow-fs-read=" + str(path) for path in read_roots)
    flags.extend("--allow-fs-write=" + str(path) for path in write_roots)
    flags.extend(("--allow-child-process", "--allow-worker"))
    if allow_net:
        # Remotion controls its local headless browser over a loopback WebSocket.
        # Chromium receives a separate host-resolver policy that blocks external hosts.
        flags.append("--allow-net")
    return flags


class FirstRenderApplication:
    """Application facade for the new persisted scenario → storyboard → render queue path."""

    def __init__(
        self,
        data_dir: Path,
        workspace_dir: Path,
        renderer: Any | None = None,
        *,
        runtime_runner: Any = subprocess.run,
    ) -> None:
        self.data_dir = Path(data_dir).expanduser().resolve()
        self.workspace_dir = Path(workspace_dir).expanduser().resolve()
        self.renderer = renderer
        self.runtime_runner = runtime_runner
        self.plan_store = ScenarioPlanStore(self.data_dir / "video-agent-scenarios")
        self.render_store = RenderJobStore(self.data_dir / "video-agent-render-queue")
        # Reconcile the crash window where the verified manifest was atomically
        # published but the durable queue record was not yet marked completed.
        # Only a matching in-project artifact with the recorded size and SHA-256
        # is trusted; remaining running jobs are then recovered for retry.
        self.reconciled_jobs = self._reconcile_completed_manifest_jobs()
        self.recovered_jobs = self.render_store.recover_interrupted()

    def _reconcile_completed_manifest_jobs(self) -> tuple[Any, ...]:
        reconciled = []
        for job in self.render_store.list_jobs(status="running"):
            try:
                root = Path(job.project_dir).resolve()
                manifest_path = root / "artifact_manifest.json"
                if manifest_path.is_symlink() or not manifest_path.is_file():
                    continue
                if not manifest_path.resolve().is_relative_to(root):
                    continue
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                if not isinstance(manifest, dict):
                    continue
                artifact = manifest.get("artifacts", {}).get("final_video")
                verification = manifest.get("render_acceptance")
                if not isinstance(artifact, dict) or not isinstance(verification, dict):
                    continue
                output = Path(job.output_path)
                if output.is_symlink() or not output.is_file():
                    continue
                resolved_output = output.resolve()
                if not resolved_output.is_relative_to(root):
                    continue
                if artifact.get("path") != resolved_output.relative_to(root).as_posix():
                    continue
                size = output.stat().st_size
                expected_size = artifact.get("size_bytes")
                expected_hash = artifact.get("sha256")
                if not isinstance(expected_size, int) or size <= 0 or size != expected_size:
                    continue
                if not isinstance(expected_hash, str) or len(expected_hash) != 64:
                    continue
                digest = hashlib.sha256()
                with output.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                if digest.hexdigest() != expected_hash:
                    continue
                if verification.get("sha256") != expected_hash or verification.get("artifact_size_bytes") != size:
                    continue
                # The manifest must satisfy this exact queued job's technical
                # profile; a valid hash alone must not bless a stale artifact
                # rendered for a different resolution, frame rate or duration.
                expected_duration = job.duration_frames / job.fps
                try:
                    width = verification["width"]
                    height = verification["height"]
                    fps = verification["frame_rate"]
                    duration = verification["duration_seconds"]
                    audio_streams = verification["audio_streams"]
                    subtitle_streams = verification["subtitle_streams"]
                    container = verification["container"]
                    codec = verification["video_codec"]
                except (KeyError, TypeError):
                    continue
                try:
                    valid_fps = (
                        isinstance(fps, (int, float))
                        and not isinstance(fps, bool)
                        and isfinite(fps)
                        and abs(fps - job.fps) <= 0.01
                    )
                    valid_duration = (
                        isinstance(duration, (int, float))
                        and not isinstance(duration, bool)
                        and isfinite(duration)
                        and abs(duration - expected_duration) <= 1.0
                    )
                except OverflowError:
                    continue
                if (
                    width != job.width
                    or height != job.height
                    or not valid_fps
                    or not valid_duration
                    or not isinstance(audio_streams, int)
                    or isinstance(audio_streams, bool)
                    or audio_streams < 1
                    or not isinstance(subtitle_streams, int)
                    or isinstance(subtitle_streams, bool)
                    or subtitle_streams < (1 if (root / "subtitles.srt").is_file() and (root / "subtitles.srt").stat().st_size > 0 else 0)
                    or not isinstance(container, str)
                    or "mp4" not in container.split(",")
                    or not isinstance(codec, str)
                    or codec.lower() != "h264"
                ):
                    continue
                reconciled.append(
                    self.render_store.complete(job.job_id, verification=verification)
                )
            except (OSError, UnicodeError, ValueError, TypeError, KeyError):
                # Invalid, incomplete or inaccessible manifests are not trusted.
                # The ordinary interrupted-job recovery path handles the job.
                continue
        return tuple(reconciled)

    def _safe_project_dir(self, path: Path) -> Path:
        candidate = Path(path)
        workspace = self.workspace_dir.resolve()
        current = candidate
        while current != workspace and current != current.parent:
            if current.is_symlink():
                raise RuntimeError(f"First Render project path contains a symbolic link: {current}")
            current = current.parent
        resolved = candidate.resolve()
        if not resolved.is_relative_to(workspace):
            raise RuntimeError("First Render project path escapes the configured workspace.")
        return resolved

    def _runtime_command_status(self, command: list[str]) -> tuple[bool, str]:
        """Execute one bounded version/import probe without a shell."""
        try:
            result = self.runtime_runner(
                command,
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return False, "timed out after 8 seconds"
        except OSError as exc:
            return False, f"could not start: {exc}"
        if result.returncode != 0:
            details = (result.stderr or result.stdout or "no diagnostic output").strip()
            return False, details[-500:]
        version = (result.stdout or result.stderr or "ok").strip().splitlines()
        return True, (version[0][:160] if version else "ok")

    def runtime_status(self) -> dict[str, Any]:
        checks = {
            "node": False, "npm_cli": False, "npx_cli": False,
            "ffmpeg": False, "ffprobe": False,
            "piper_model": False, "piper_config": False, "piper_runtime": False,
        }
        diagnostics: dict[str, str] = {}
        if self.renderer is not None:
            node_value = getattr(self.renderer, "node", None)
            ffmpeg_value = getattr(self.renderer, "ffmpeg_bin", None)
            if node_value and ffmpeg_value:
                node = Path(node_value)
                ffmpeg_bin = Path(ffmpeg_value)
                npm_cli = node.parent / "node_modules" / "npm" / "bin" / "npm-cli.js"
                npx_cli = node.parent / "node_modules" / "npm" / "bin" / "npx-cli.js"
                ffmpeg = ffmpeg_bin / "ffmpeg.exe"
                ffprobe = ffmpeg_bin / "ffprobe.exe"
                candidates = {
                    "node": (node, [str(node), "--version"]),
                    "npm_cli": (npm_cli, [str(node), str(npm_cli), "--version"]),
                    "npx_cli": (npx_cli, [str(node), str(npx_cli), "--version"]),
                    "ffmpeg": (ffmpeg, [str(ffmpeg), "-version"]),
                    "ffprobe": (ffprobe, [str(ffprobe), "-version"]),
                }
                for name, (binary, command) in candidates.items():
                    if binary.is_symlink() or not binary.is_file():
                        diagnostics[name] = "missing or symbolic-link runtime file"
                        continue
                    checks[name], diagnostics[name] = self._runtime_command_status(command)
        model = self.data_dir / "models" / "piper" / "ru_RU-dmitri-medium.onnx"
        checks["piper_model"] = model.is_file() and not model.is_symlink() and model.stat().st_size > 0 if model.exists() else False
        config = model.with_suffix(".onnx.json")
        if config.is_file() and not config.is_symlink():
            try:
                config_data = json.loads(config.read_text(encoding="utf-8"))
                checks["piper_config"] = isinstance(config_data, dict) and bool(config_data)
            except (OSError, UnicodeError, ValueError):
                checks["piper_config"] = False
        piper_probe = (
            "try:\n"
            " from piper_tts import PiperVoice\n"
            "except ImportError:\n"
            " from piper import PiperVoice\n"
            "assert callable(PiperVoice.load)"
        )
        voice_python = getattr(self.renderer, "video_python", None) if self.renderer is not None else None
        piper_python = Path(voice_python).expanduser() if voice_python else Path(sys.executable)
        if piper_python.is_symlink() or not piper_python.is_file():
            checks["piper_runtime"] = False
            diagnostics["piper_runtime"] = f"isolated Piper Python is missing or unsafe: {piper_python}"
        else:
            checks["piper_runtime"], diagnostics["piper_runtime"] = self._runtime_command_status(
                [str(piper_python.resolve()), "-c", piper_probe]
            )
        if not checks["piper_model"]:
            diagnostics["piper_model"] = "model missing, empty or symbolic link"
        if not checks["piper_config"]:
            diagnostics["piper_config"] = "model config missing, invalid JSON or not an object"
        ready = all(checks.values())
        return {
            "checks": checks,
            "diagnostics": diagnostics,
            "ready_for_narrated_video": ready,
            "verification_scope": "runtime_execution_checks_only",
            "execution_verified": False,
            "readiness_note": (
                "Runtime executables and Piper import checks succeeded; model/config files are valid. "
                "This verifies runtime readiness only; a real narrated MP4 is still required "
                "before execution can be marked verified."
                if ready else
                "One or more runtime execution, Piper import, model or config checks failed. "
                "See diagnostics; file presence alone does not make the renderer ready."
            ),
            "renderer": "Remotion / Node.js 26 permission sandbox",
            "voice": "Piper Dmitri",
        }

    def create_plan(
        self,
        topic: str,
        model: str,
        *,
        context_tokens: int = 8192,
        output_tokens: int = 4096,
        planner: Any | None = None,
    ) -> dict[str, Any]:
        selected_planner = planner or OllamaScenarioPlanner(
            model, context_tokens=context_tokens, output_tokens=output_tokens
        )
        plan = plan_video_from_topic(topic, selected_planner)
        plan_id = uuid4().hex
        revision = self.plan_store.save(plan_id, plan, expected_revision=0)
        return {
            "success": True,
            "plan_id": plan_id,
            "revision": revision,
            "analysis": asdict(plan.analysis),
            "options": [asdict(option) for option in plan.options],
        }

    def select_and_enqueue(
        self,
        plan_id: str,
        option_index: int,
        model: str,
        *,
        context_tokens: int = 8192,
        output_tokens: int = 4096,
        storyboard_planner: Any | None = None,
    ) -> dict[str, Any]:
        revision = self.plan_store.current_revision(plan_id)
        plan = self.plan_store.load(plan_id, revision=revision)
        selected = select_scenario_option(plan, option_index)
        planner = storyboard_planner or OllamaStoryboardPlanner(
            model, context_tokens=context_tokens, output_tokens=output_tokens
        )
        storyboard_plan = generate_selected_storyboard(selected, planner, option_index)
        saved_revision = self.plan_store.save(
            plan_id, storyboard_plan, expected_revision=revision
        )
        result = self.enqueue_saved_storyboard(plan_id)
        result["scenario_revision"] = saved_revision
        return result

    def enqueue_saved_storyboard(self, plan_id: str) -> dict[str, Any]:
        plan = self.plan_store.load(plan_id)
        option_index = plan.selected_option_index
        if option_index is None:
            raise RuntimeError("No scenario has been selected.")
        if not plan.options[option_index].has_storyboard:
            raise RuntimeError("The selected scenario has no saved storyboard yet.")

        revision = self.plan_store.current_revision(plan_id)
        project_dir = self._safe_project_dir(
            self.workspace_dir / "videos" / "first-render" / plan_id
        )
        job_id = f"fr-{plan_id}-{revision}"
        try:
            existing = self.render_store.get(job_id)
        except KeyError:
            existing = None
        if existing is not None:
            return {
                "success": True,
                "already_enqueued": True,
                "plan_id": plan_id,
                "scenario_revision": revision,
                "selected_scenario": asdict(plan.options[option_index]),
                "analysis": asdict(plan.analysis),
                "project_dir": str(project_dir),
                "job": {
                    "job_id": existing.job_id,
                    "status": existing.status,
                    "attempts": existing.attempts,
                    "output_path": existing.output_path,
                    "error": existing.error,
                },
            }
        project_dir.mkdir(parents=True, exist_ok=True)
        duration_probe = None
        if self.renderer is not None:
            ffmpeg_bin = getattr(self.renderer, "ffmpeg_bin", None)
            if not ffmpeg_bin:
                raise RuntimeError("Bundled FFmpeg runtime is not configured in VideoAgentEngine.")
            ffprobe_path = Path(ffmpeg_bin) / "ffprobe.exe"
            if not ffprobe_path.is_file():
                raise RuntimeError(f"Bundled ffprobe is missing: {ffprobe_path}")
            duration_probe = lambda audio_path: probe_audio_duration(
                audio_path, ffprobe_command=str(ffprobe_path)
            )
        voiceover_options: dict[str, Any] = {"voiceover_data_dir": self.data_dir}
        voice_python = getattr(self.renderer, "video_python", None) if self.renderer is not None else None
        if voice_python is not None and not Path(voice_python).is_symlink() and Path(voice_python).is_file():
            voiceover_options = {
                "voiceover_provider": PiperVoiceoverProvider.from_data_dir(
                    self.data_dir, python_executable=Path(voice_python)
                )
            }
        project, files, job = prepare_and_enqueue_selected_video(
            plan,
            project_dir,
            self.render_store,
            job_id=job_id,
            option_index=option_index,
            voiceover_duration_probe=duration_probe,
            output_path=Path("output") / "final.mp4",
            **voiceover_options,
        )
        return {
            "success": True,
            "plan_id": plan_id,
            "scenario_revision": revision,
            "selected_scenario": asdict(plan.options[option_index]),
            "analysis": asdict(plan.analysis),
            "project_id": project.project_id,
            "project_dir": str(project_dir),
            "job": {
                "job_id": job.job_id,
                "status": job.status,
                "attempts": job.attempts,
                "output_path": job.output_path,
            },
            "artifacts": {key: str(path) for key, path in files.items()},
        }

    def list_jobs(self, *, status: str | None = None, limit: int = 50) -> dict[str, Any]:
        """Return durable First Render history for recovery and agent-side monitoring."""
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 200:
            raise ValueError("limit must be an integer between 1 and 200")
        jobs = self.render_store.list_jobs(status=status)
        selected = jobs[-limit:]
        return {
            "success": True,
            "count": len(selected),
            "total": len(jobs),
            "jobs": [
                {
                    "job_id": job.job_id,
                    "status": job.status,
                    "attempts": job.attempts,
                    "project_dir": job.project_dir,
                    "output_path": job.output_path,
                    "created_at": job.created_at,
                    "updated_at": job.updated_at,
                    "error": job.error,
                    "verification": job.verification,
                }
                for job in reversed(selected)
            ],
        }

    def retry_job(self, job_id: str) -> dict[str, Any]:
        job = self.render_store.retry(job_id)
        return {
            "job_id": job.job_id,
            "status": job.status,
            "attempts": job.attempts,
            "output_path": job.output_path,
        }

    def job_status(self, job_id: str) -> dict[str, Any]:
        job = self.render_store.get(job_id)
        return {
            "job_id": job.job_id,
            "status": job.status,
            "attempts": job.attempts,
            "output_path": job.output_path,
            "error": job.error,
            "verification": job.verification,
        }

    def run_next_job(self):
        if self.renderer is None:
            return run_next_render_job(self.render_store)

        node_value = getattr(self.renderer, "node", None)
        ffmpeg_value = getattr(self.renderer, "ffmpeg_bin", None)
        if not node_value or not ffmpeg_value:
            raise RuntimeError("Bundled Node.js/FFmpeg runtime is not configured in VideoAgentEngine.")
        node = Path(node_value)
        ffmpeg_bin = Path(ffmpeg_value)
        npm_cli = node.parent / "node_modules" / "npm" / "bin" / "npm-cli.js"
        npx_cli = node.parent / "node_modules" / "npm" / "bin" / "npx-cli.js"
        ffmpeg = ffmpeg_bin / "ffmpeg.exe"
        ffprobe = ffmpeg_bin / "ffprobe.exe"
        missing = [str(path) for path in (node, npm_cli, npx_cli, ffmpeg, ffprobe) if not path.is_file()]
        if missing:
            raise RuntimeError("First Render runtime is incomplete: " + ", ".join(missing))

        def render(project_dir: Path, output_path: Path, **kwargs):
            project_dir = self._safe_project_dir(project_dir)
            output_path = Path(output_path)
            if not output_path.is_absolute():
                output_path = project_dir / output_path
            if output_path.is_symlink() or not output_path.resolve().is_relative_to(project_dir):
                raise RuntimeError("First Render output path is unsafe or escapes the project directory.")
            for protected in (
                project_dir / "package.json",
                project_dir / "package-lock.json",
                project_dir / "npm-shrinkwrap.json",
                project_dir / ".npmrc-user-empty",
                project_dir / ".npmrc-global-empty",
                project_dir / "node_modules",
                project_dir / "node_modules" / "remotion",
                project_dir / ".npm-cache",
                project_dir / ".render_work",
            ):
                if protected.is_symlink():
                    raise RuntimeError(f"First Render protected path cannot be a symbolic link: {protected}")
            npm_cache = project_dir / ".npm-cache"
            user_npm_config = project_dir / ".npmrc-user-empty"
            global_npm_config = project_dir / ".npmrc-global-empty"
            temp_dir = project_dir / ".tmp"
            appdata_dir = project_dir / ".appdata"
            localappdata_dir = project_dir / ".localappdata"
            for directory in (npm_cache, temp_dir, appdata_dir, localappdata_dir):
                if directory.is_symlink():
                    raise RuntimeError(f"First Render runtime directory cannot be a symbolic link: {directory}")
                directory.mkdir(parents=True, exist_ok=True)
            for npm_config in (user_npm_config, global_npm_config):
                if npm_config.is_symlink():
                    raise RuntimeError("First Render npm config paths cannot be symbolic links.")
                npm_config.touch(exist_ok=True)
            system_root = os.environ.get("SystemRoot") or os.environ.get("SYSTEMROOT") or ""
            env = {
                "PATH": str(node.parent) + os.pathsep + str(ffmpeg_bin) + os.pathsep + os.environ.get("PATH", ""),
                "SYSTEMROOT": system_root,
                "SystemRoot": system_root,
                "WINDIR": os.environ.get("WINDIR", system_root),
                "TEMP": str(temp_dir),
                "TMP": str(temp_dir),
                "HOME": str(project_dir),
                "USERPROFILE": str(project_dir),
                "APPDATA": str(appdata_dir),
                "LOCALAPPDATA": str(localappdata_dir),
                "npm_config_cache": str(npm_cache),
                "npm_config_userconfig": str(user_npm_config),
                "npm_config_globalconfig": str(global_npm_config),
                "CI": "1",
            }
            def runner(command, **run_kwargs):
                return subprocess.run(command, env=env, **run_kwargs)

            if not (project_dir / "node_modules" / "remotion").is_dir():
                install = runner(
                    [str(node), str(npm_cli), "install", "--ignore-scripts", "--no-audit", "--no-fund"],
                    cwd=str(project_dir), capture_output=True, text=True,
                    timeout=900, check=False,
                )
                if install.returncode != 0:
                    details = (install.stderr or install.stdout or "npm install failed").strip()
                    raise RuntimeError("Remotion dependency installation failed: " + details[-3000:])

            npm_cache = Path(env["npm_config_cache"])
            # Remotion uses a loopback WebSocket between Node and its headless
            # Chrome process. Node 25+ blocks all sockets under --permission unless
            # --allow-net is present; Chrome separately blocks external hostnames.
            permission_flags = build_node_permission_flags(
                project_dir, node.parent, ffmpeg_bin, npm_cache, temp_dir,
                allow_net=True,
            )

            # Download Remotion's pinned Chrome Headless Shell before rendering.
            browser_setup_flags = permission_flags
            env["NODE_OPTIONS"] = subprocess.list2cmdline(browser_setup_flags)
            browser_setup = runner(
                [str(node), *browser_setup_flags, str(npx_cli), "remotion", "browser", "ensure"],
                cwd=str(project_dir), capture_output=True, text=True,
                timeout=900, check=False,
            )
            if browser_setup.returncode != 0:
                details = (browser_setup.stderr or browser_setup.stdout or "Remotion browser setup failed").strip()
                raise RuntimeError("Remotion browser provisioning failed: " + details[-3000:])

            # Rendering inherits filesystem/process permissions but deliberately
            # does not inherit network access after the browser is provisioned.
            env["NODE_OPTIONS"] = subprocess.list2cmdline(permission_flags)
            def sandboxed_runner(command, **run_kwargs):
                return subprocess.run(command, env=env, **run_kwargs)

            return render_remotion_project(
                project_dir,
                output_path,
                remotion_command=[str(node), *permission_flags, str(npx_cli)],
                ffmpeg_command=str(ffmpeg),
                video_encoder="h264_mf",
                chromium_flags={
                    "disable-background-networking": True,
                    "host-resolver-rules": "MAP * ~NOTFOUND, EXCLUDE localhost",
                },
                runner=sandboxed_runner,
                **kwargs,
            )

        def probe(path: Path, **kwargs):
            env = os.environ.copy()
            env["PATH"] = str(node.parent) + os.pathsep + str(ffmpeg_bin) + os.pathsep + env.get("PATH", "")
            return probe_video_file(
                path,
                ffprobe_command=str(ffprobe),
                runner=lambda command, **run_kwargs: subprocess.run(command, env=env, **run_kwargs),
                **kwargs,
            )

        return run_next_render_job(self.render_store, render=render, probe=probe)
