from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from app.core.engine_contracts import EngineHealth, EngineManifest, EngineState


@dataclass(frozen=True, slots=True)
class VideoRuntimeLayout:
    """Expected portable runtime layout relative to the Oleg installation root."""

    root: Path

    @property
    def node_candidates(self) -> tuple[Path, ...]:
        # explainer-video supports Node 24+; prefer the project's pinned local Node 26,
        # while allowing the compatible Node 24 portable runtime.
        return (
            self.root / "tools" / "node26" / "node.exe",
            self.root / "tools" / "node24" / "node.exe",
        )

    @property
    def node(self) -> Path:
        return next((candidate for candidate in self.node_candidates if candidate.is_file()),
                    self.node_candidates[0])

    @property
    def ffmpeg(self) -> Path:
        return self.root / "tools" / "ffmpeg" / "ffmpeg.exe"

    @property
    def python(self) -> Path:
        return self.root / "tools" / "video-python" / "Scripts" / "python.exe"

    @property
    def explainer_video(self) -> Path:
        return self.root / "third_party" / "explainer-video"

    @property
    def make_skill(self) -> Path:
        return self.explainer_video / "skills" / "make"

    def inspect(self) -> dict[str, object]:
        checks = {
            "node": any(candidate.is_file() for candidate in self.node_candidates),
            "ffmpeg": self.ffmpeg.is_file(),
            "video_python": self.python.is_file(),
            "explainer_video_repository": self.explainer_video.is_dir(),
            "make_skill": self.make_skill.is_dir(),
        }
        missing = [name for name, available in checks.items() if not available]
        return {
            "root": str(self.root.resolve()),
            "node_path": str(self.node) if checks["node"] else None,
            "checks": checks,
            "missing": missing,
            "ready": not missing,
        }


class VideoAgentEngine:
    """Portable-runtime readiness engine for the Video Agent.

    Rendering is intentionally not exposed until the imported dev24 renderer
    and its exact CLI/API contract have been reconciled. This prevents a
    guessed command line from being treated as a working renderer.
    """

    def __init__(self, install_root: str | Path) -> None:
        self.layout = VideoRuntimeLayout(Path(install_root).expanduser().resolve())
        self.manifest = EngineManifest(
            name="video-agent",
            version="0.1.0",
            runtime="python",
            capabilities=("video.runtime_preflight",),
            optional=True,
            metadata={"renderer": "explainer-video", "render_api": "pending source reconciliation"},
        )
        self._started = False

    def start(self) -> None:
        status = self.layout.inspect()
        if not status["ready"]:
            self._started = False
            missing = ", ".join(status["missing"])
            raise RuntimeError(f"Video runtime is incomplete: {missing}")
        self._started = True

    def stop(self) -> None:
        self._started = False

    def health(self) -> EngineHealth:
        details = self.layout.inspect()
        ready = bool(details["ready"])
        return EngineHealth(
            state=EngineState.RUNNING if self._started and ready else EngineState.DEGRADED,
            checked_at=datetime.now(timezone.utc).isoformat(),
            message="" if self._started and ready else "Video runtime is not fully provisioned.",
            details=details,
        )
