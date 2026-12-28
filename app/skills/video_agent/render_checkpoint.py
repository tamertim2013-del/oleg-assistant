from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


RENDER_STAGES = (
    "voice", "timeline", "draft", "visual_qa", "final_picture",
    "audio_mix", "output_probe",
)


class RenderCheckpointError(RuntimeError):
    """Invalid or unsafe render checkpoint state."""


class RenderCheckpointStore:
    """Atomic render execution journal; records progress but never skips work."""

    FILE_NAME = "render_state.json"
    SCHEMA_VERSION = 1

    def __init__(self, project_dir: str | Path) -> None:
        raw_project_dir = Path(project_dir).expanduser()
        if raw_project_dir.is_symlink():
            raise RenderCheckpointError("Render project directory is unavailable or unsafe.")
        self.project_dir = raw_project_dir.resolve()
        if not self.project_dir.is_dir():
            raise RenderCheckpointError("Render project directory is unavailable or unsafe.")
        self.path = self.project_dir / self.FILE_NAME
        if self.path.is_symlink() or self.path.resolve().parent != self.project_dir:
            raise RenderCheckpointError("Render checkpoint path is unsafe.")

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return {
                "schema_version": self.SCHEMA_VERSION,
                "status": "not_started",
                "attempt": 0,
                "stages": {name: {"status": "pending"} for name in RENDER_STAGES},
            }
        try:
            state = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RenderCheckpointError("Render checkpoint is unreadable; refusing to overwrite it.") from exc
        if not isinstance(state, dict) or state.get("schema_version") != self.SCHEMA_VERSION:
            raise RenderCheckpointError("Unsupported render checkpoint schema.")
        stages = state.get("stages")
        if not isinstance(stages, dict) or set(stages) != set(RENDER_STAGES):
            raise RenderCheckpointError("Render checkpoint stage list is invalid.")
        if any(not isinstance(item, dict) or item.get("status") not in {"pending", "running", "completed", "failed"} for item in stages.values()):
            raise RenderCheckpointError("Render checkpoint contains an invalid stage state.")
        return state

    def _write(self, state: dict[str, Any]) -> dict[str, Any]:
        temporary = self.project_dir / f".{self.FILE_NAME}.{uuid4().hex}.tmp"
        try:
            with temporary.open("x", encoding="utf-8", newline="\n") as stream:
                json.dump(state, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
        except OSError as exc:
            raise RenderCheckpointError(f"Could not persist render checkpoint: {exc}") from exc
        finally:
            temporary.unlink(missing_ok=True)
        return state

    def fail(self, error: str) -> dict[str, Any]:
        """Mark the overall attempt failed, including any stage left running by an exception."""
        state = self._read()
        message = str(error).strip() or "render attempt failed"
        message = message[-2000:]
        already_failed = state.get("status") == "failed"
        first_error = str(state.get("last_error") or message)[-2000:]
        for stage_state in state["stages"].values():
            if stage_state.get("status") == "running":
                stage_state.update({
                    "status": "failed",
                    "updated_at": self._now(),
                    "error": first_error if already_failed else message,
                })
        if already_failed:
            # Preserve the first failure and its timestamp when a wrapper or
            # cleanup path calls fail() again for the same attempt.
            if not state.get("last_error"):
                state["last_error"] = first_error
            if not state.get("finished_at"):
                state["finished_at"] = self._now()
            return self._write(state)
        state["status"] = "failed"
        state["last_error"] = message
        state["finished_at"] = self._now()
        return self._write(state)

    def snapshot(self) -> dict[str, Any]:
        return self._read()

    def start(self, quality: str) -> dict[str, Any]:
        if quality not in {"draft", "final"}:
            raise RenderCheckpointError("Render quality must be draft or final.")
        state = self._read()
        state["attempt"] = int(state.get("attempt", 0)) + 1
        state["status"] = "running"
        state["quality"] = quality
        state["started_at"] = self._now()
        state.pop("finished_at", None)
        state["last_error"] = None
        state["stages"] = {name: {"status": "pending"} for name in RENDER_STAGES}
        return self._write(state)

    def mark(self, stage: str, status: str, **details: Any) -> dict[str, Any]:
        if stage not in RENDER_STAGES or status not in {"running", "completed", "failed"}:
            raise RenderCheckpointError("Unknown render stage or transition.")
        state = self._read()
        state["stages"][stage] = {
            "status": status,
            "updated_at": self._now(),
            **details,
        }
        if status == "failed":
            state["status"] = "failed"
            state["last_error"] = str(details.get("error", "render stage failed"))[:2000]
            state["finished_at"] = self._now()
        elif stage == RENDER_STAGES[-1] and status == "completed":
            # The output probe is terminal only after every earlier stage has
            # reached a terminal state. A synthetic or partial journal must not
            # become "completed" merely because its final stage was marked.
            has_failed_stage = any(
                item.get("status") == "failed"
                for item in state["stages"].values()
            )
            all_stages_completed = all(
                item.get("status") == "completed"
                for item in state["stages"].values()
            )
            if has_failed_stage:
                state["status"] = "failed"
                state["finished_at"] = self._now()
            elif all_stages_completed:
                state["status"] = "completed"
                state["finished_at"] = self._now()
            else:
                state["status"] = "running"
                state.pop("finished_at", None)
        return self._write(state)
