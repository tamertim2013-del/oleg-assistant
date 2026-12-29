from __future__ import annotations

import json
import os
from math import isfinite
import re
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

_JOB_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{2,63}$")
_STATES = {"queued", "running", "failed", "completed"}


@dataclass(frozen=True, slots=True)
class RenderJob:
    job_id: str
    project_dir: str
    output_path: str
    duration_frames: int
    fps: int
    width: int
    height: int
    status: str
    attempts: int
    created_at: float
    updated_at: float
    error: str | None = None
    verification: dict[str, Any] | None = None
    history: tuple[dict[str, Any], ...] = ()

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RenderJob":
        # Older queue records predate history; keep them readable without a migration.
        normalized = dict(data)
        normalized.setdefault("history", ())
        if isinstance(normalized.get("history"), list):
            normalized["history"] = tuple(normalized["history"])
        return cls(**normalized)


class RenderJobStore:
    """Single-process durable JSON queue for explicitly approved local renders."""

    def __init__(self, queue_dir: Path) -> None:
        self.queue_dir = Path(queue_dir).expanduser().resolve()
        self.queue_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _job_path(self, job_id: str) -> Path:
        if not isinstance(job_id, str) or not _JOB_ID.fullmatch(job_id):
            raise ValueError("job_id must be a 3-64 character lowercase slug")
        candidate = self.queue_dir / f"{job_id}.json"
        if candidate.is_symlink():
            raise ValueError("render job record cannot be a symbolic link")
        path = candidate.resolve()
        try:
            path.relative_to(self.queue_dir)
        except ValueError as exc:
            raise ValueError("job path escapes queue directory") from exc
        return path

    def _read(self, job_id: str) -> RenderJob:
        path = self._job_path(job_id)
        if not path.is_file():
            raise KeyError(f"unknown render job: {job_id}")
        try:
            job = RenderJob.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise ValueError(f"render job record is corrupt: {job_id}") from exc
        if not isinstance(job, RenderJob):
            raise ValueError(f"render job record is invalid: {job_id}")
        if job.job_id != job_id:
            raise ValueError(f"render job id does not match its record filename: {job_id}")
        if not isinstance(job.status, str) or job.status not in _STATES:
            raise ValueError(f"render job has an unknown state: {job.status}")
        for name, value in (
            ("duration_frames", job.duration_frames),
            ("fps", job.fps),
            ("width", job.width),
            ("height", job.height),
        ):
            if not isinstance(value, int) or isinstance(value, bool) or value < 1:
                raise ValueError(f"render job has invalid {name}: {job_id}")
        if not isinstance(job.attempts, int) or isinstance(job.attempts, bool) or job.attempts < 0:
            raise ValueError(f"render job has invalid attempts: {job_id}")
        for name, value in (("created_at", job.created_at), ("updated_at", job.updated_at)):
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not isfinite(value) or value <= 0:
                raise ValueError(f"render job has invalid {name}: {job_id}")
        if not isinstance(job.project_dir, str) or not job.project_dir.strip():
            raise ValueError(f"render job has invalid project directory: {job_id}")
        if not isinstance(job.output_path, str) or not job.output_path.strip():
            raise ValueError(f"render job has invalid output path: {job_id}")
        project = Path(job.project_dir)
        output = Path(job.output_path)
        if not project.is_absolute() or not output.is_absolute():
            raise ValueError(f"render job paths must be absolute: {job_id}")
        if project.is_symlink() or output.is_symlink():
            raise ValueError(f"render job paths cannot be symbolic links: {job_id}")
        if not output.resolve().is_relative_to(project.resolve()):
            raise ValueError(f"render output escapes its project directory: {job_id}")
        if job.error is not None and not isinstance(job.error, str):
            raise ValueError(f"render job has invalid error field: {job_id}")
        if job.verification is not None and not isinstance(job.verification, dict):
            raise ValueError(f"render job has invalid verification field: {job_id}")
        return job

    def _write(self, job: RenderJob) -> None:
        path = self._job_path(job.job_id)
        temp = path.with_suffix(".json.tmp")
        if path.is_symlink() or temp.is_symlink():
            raise ValueError("render job and temporary records cannot be symbolic links")
        if not temp.resolve().is_relative_to(self.queue_dir):
            raise ValueError("render job temporary path escapes queue directory")
        # A hard crash can leave the atomic-write staging file behind. Recover
        # only an ordinary, single-link file; never unlink a symlink or a
        # hard-linked path that could be protecting an external target.
        if temp.exists():
            if not temp.is_file() or temp.stat().st_nlink != 1:
                raise FileExistsError("stale render job temporary record is not safe to remove")
            temp.unlink()
        try:
            with temp.open("x", encoding="utf-8", newline="\n") as stream:
                json.dump(asdict(job), stream, ensure_ascii=False, indent=2, sort_keys=True)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, path)
        finally:
            if temp.exists():
                temp.unlink()

    def enqueue(self, job_id: str, *, project_dir: Path, output_path: Path,
                duration_frames: int, fps: int, width: int, height: int) -> RenderJob:
        self._job_path(job_id)
        for name, value in (("duration_frames", duration_frames), ("fps", fps), ("width", width), ("height", height)):
            if not isinstance(value, int) or isinstance(value, bool) or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        project = Path(project_dir).expanduser().resolve()
        output = Path(output_path).expanduser()
        output = (project / output).resolve() if not output.is_absolute() else output.resolve()
        try:
            output.relative_to(project)
        except ValueError as exc:
            raise ValueError("render output must stay inside the project directory") from exc
        if not project.is_dir():
            raise FileNotFoundError(f"video project directory does not exist: {project}")
        now = time.time()
        job = RenderJob(job_id, str(project), str(output), duration_frames, fps, width, height,
                        "queued", 0, now, now)
        with self._lock:
            if self._job_path(job_id).exists():
                raise FileExistsError(f"render job already exists: {job_id}")
            self._write(job)
        return job

    def get(self, job_id: str) -> RenderJob:
        with self._lock:
            return self._read(job_id)

    def list_jobs(self, *, status: str | None = None) -> tuple[RenderJob, ...]:
        if status is not None and (not isinstance(status, str) or status not in _STATES):
            raise ValueError(f"unknown render status: {status}")
        with self._lock:
            jobs = [self._read(path.stem) for path in self.queue_dir.glob("*.json")]
        return tuple(sorted((job for job in jobs if status is None or job.status == status),
                            key=lambda job: (job.created_at, job.job_id)))

    def claim_next(self) -> RenderJob | None:
        with self._lock:
            pending = self.list_jobs(status="queued")
            if not pending:
                return None
            current = pending[0]
            claimed = RenderJob(**{**asdict(current), "status": "running",
                                   "attempts": current.attempts + 1,
                                   "updated_at": time.time(), "error": None})
            self._write(claimed)
            return claimed

    def complete(self, job_id: str, *, verification: dict[str, Any] | None = None) -> RenderJob:
        if verification is not None and not isinstance(verification, dict):
            raise TypeError("verification must be a dictionary")
        return self._transition(job_id, "running", "completed", None, verification=verification)

    def fail(self, job_id: str, error: str) -> RenderJob:
        return self._transition(job_id, "running", "failed",
                                str(error).strip()[:4000] or "Unknown render error")

    def retry(self, job_id: str) -> RenderJob:
        with self._lock:
            current = self._read(job_id)
            if current.status != "failed":
                raise ValueError("only failed render jobs can be retried")
            retried = RenderJob(**{**asdict(current), "status": "queued",
                                   "updated_at": time.time(), "error": None,
                                   "verification": None})
            self._write(retried)
            return retried

    def recover_interrupted(self) -> tuple[RenderJob, ...]:
        recovered = []
        with self._lock:
            for current in self.list_jobs(status="running"):
                queued = RenderJob(**{**asdict(current), "status": "queued",
                                      "updated_at": time.time(),
                                      "error": "Worker stopped before recording a terminal state; queued for safe retry."})
                self._write(queued)
                recovered.append(queued)
        return tuple(recovered)

    @staticmethod\n    def _append_history(job: RenderJob, event: str, at: float, detail: str | None = None) -> tuple[dict[str, Any], ...]:\n        item: dict[str, Any] = {"event": event, "at": at}\n        if detail:\n            item["detail"] = detail[:500]\n        return (*job.history, item)[-100:]\n\n    def _transition(self, job_id: str, expected: str, status: str, error: str | None,
                    *, verification: dict[str, Any] | None = None) -> RenderJob:
        with self._lock:
            current = self._read(job_id)
            if current.status != expected:
                raise ValueError(f"job {job_id} must be {expected}, not {current.status}")
            updated = RenderJob(**{**asdict(current), "status": status,
                                   "updated_at": time.time(), "error": error,
                                   "verification": verification})
            self._write(updated)
            return updated
