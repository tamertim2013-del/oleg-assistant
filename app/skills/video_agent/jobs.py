from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.skills.video_agent.engine import VideoRenderCancelled


class VideoRenderJobManager:
    """Persistent job records and cooperative render cancellation for one worker."""

    JOB_ID_PATTERN = re.compile(r"^video-[0-9a-f]{32}$")
    MAX_RECORD_BYTES = 2 * 1024 * 1024

    def __init__(self, engine: Any, data_dir: str | Path) -> None:
        self.engine = engine
        self.jobs_dir = Path(data_dir).expanduser().resolve() / "video-jobs"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._events: dict[str, threading.Event] = {}
        self._threads: dict[str, threading.Thread] = {}
        self._recover_interrupted_jobs()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def _path(self, job_id: str) -> Path:
        if not isinstance(job_id, str) or not self.JOB_ID_PATTERN.fullmatch(job_id):
            raise ValueError("Invalid Video Agent render job ID.")
        return self.jobs_dir / f"{job_id}.json"

    def _persist(self, record: dict[str, Any]) -> None:
        path = self._path(str(record["job_id"]))
        payload = json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False)
        if len(payload.encode("utf-8")) > self.MAX_RECORD_BYTES:
            raise ValueError("Video render job record exceeds the storage limit.")
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(payload, encoding="utf-8")
        temporary.replace(path)

    def _recover_interrupted_jobs(self) -> None:
        for path in sorted(self.jobs_dir.glob("video-*.json")):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(record, dict):
                    continue
                job_id = str(record.get("job_id") or "")
                if not self.JOB_ID_PATTERN.fullmatch(job_id) or path.name != f"{job_id}.json":
                    continue
                if record.get("status") in {"queued", "running", "cancel_requested"}:
                    record.update({
                        "status": "interrupted",
                        "progress": int(record.get("progress") or 0),
                        "stage": "Worker restarted",
                        "message": "Worker stopped before the render job could be confirmed complete.",
                        "updated_at": self._now(),
                    })
                    self._persist(record)
                self._jobs[job_id] = record
            except (OSError, ValueError, json.JSONDecodeError):
                continue

    def submit(
        self,
        project_id: str,
        *,
        quality: str = "final",
        generate_voice: bool = True,
    ) -> dict[str, Any]:
        if not isinstance(project_id, str) or not project_id.strip() or len(project_id) > 200:
            raise ValueError("project_id must be a non-empty string up to 200 characters.")
        if quality not in {"draft", "final"}:
            raise ValueError("quality must be draft or final.")
        if not isinstance(generate_voice, bool):
            raise ValueError("generate_voice must be a boolean.")
        job_id = f"video-{uuid4().hex}"
        now = self._now()
        record = {
            "job_id": job_id,
            "project_id": project_id,
            "status": "queued",
            "progress": 0,
            "stage": "Queued",
            "quality": quality,
            "generate_voice": generate_voice,
            "created_at": now,
            "started_at": None,
            "updated_at": now,
            "completed_at": None,
            "message": "Render job accepted.",
            "result": None,
            "error": None,
        }
        event = threading.Event()
        thread = threading.Thread(
            target=self._run,
            args=(job_id, event),
            name=f"oleg-video-job-{job_id[-8:]}",
            daemon=True,
        )
        with self._lock:
            active_jobs = [
                item_id for item_id, item in self._jobs.items()
                if item.get("status") in {"queued", "running", "cancel_requested"}
            ]
            if active_jobs:
                raise RuntimeError(
                    "Video render engine is busy; wait for the active job before submitting another render."
                )
            self._jobs[job_id] = record
            self._events[job_id] = event
            self._threads[job_id] = thread
            self._persist(record)
            try:
                thread.start()
            except Exception as exc:
                self._events.pop(job_id, None)
                self._threads.pop(job_id, None)
                record.update({
                    "status": "failed",
                    "stage": "Failed to start render thread",
                    "completed_at": self._now(),
                    "message": "Render job could not be started.",
                    "error": f"{type(exc).__name__}: {str(exc)[:500]}",
                })
                self._persist(record)
                raise
        return {
            "success": True,
            "job_id": job_id,
            "status": "queued",
            "message": "Рендер запущен как фоновая задача. Проверяй статус по job_id.",
        }

    def _update(self, job_id: str, **changes: Any) -> None:
        with self._lock:
            record = self._jobs[job_id]
            record.update(changes)
            record["updated_at"] = self._now()
            self._persist(record)

    def _progress(self, job_id: str, percent: int, stage: str) -> None:
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None or record.get("status") in {"cancel_requested", "cancelled", "interrupted"}:
                return
            record.update({
                "status": "running",
                "progress": max(int(record.get("progress") or 0), max(0, min(99, int(percent)))),
                "stage": str(stage)[:160],
                "updated_at": self._now(),
            })
            self._persist(record)

    def _run(self, job_id: str, cancel_event: threading.Event) -> None:
        with self._lock:
            record = self._jobs[job_id]
            record.update({
                "status": "running",
                "started_at": self._now(),
                "stage": "Starting renderer",
                "message": "Render is running.",
                "updated_at": self._now(),
            })
            self._persist(record)
            project_id = str(record["project_id"])
            quality = str(record["quality"])
            generate_voice = bool(record["generate_voice"])
        try:
            result = self.engine.render_project(
                project_id,
                quality=quality,
                generate_voice=generate_voice,
                progress_callback=lambda percent, stage: self._progress(job_id, percent, stage),
                cancel_event=cancel_event,
            )
            self._update(
                job_id,
                status="completed",
                progress=100,
                stage="Completed",
                completed_at=self._now(),
                message="Render completed and output verified.",
                result=result,
                error=None,
            )
        except VideoRenderCancelled as exc:
            self._update(
                job_id,
                status="cancelled",
                stage="Cancelled",
                completed_at=self._now(),
                message=str(exc)[:500],
                error=None,
            )
        except Exception as exc:
            self._update(
                job_id,
                status="failed",
                stage="Failed",
                completed_at=self._now(),
                message="Render failed.",
                error=f"{type(exc).__name__}: {str(exc)[:1000]}",
            )
        finally:
            with self._lock:
                self._events.pop(job_id, None)
                self._threads.pop(job_id, None)

    def status(self, job_id: str) -> dict[str, Any]:
        self._path(job_id)
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                path = self._path(job_id)
                if not path.is_file():
                    raise KeyError(f"Unknown Video Agent render job: {job_id}")
                record = json.loads(path.read_text(encoding="utf-8"))
            return dict(record)

    def cancel(self, job_id: str) -> dict[str, Any]:
        self._path(job_id)
        with self._lock:
            record = self._jobs.get(job_id)
            event = self._events.get(job_id)
            if record is None:
                raise KeyError(f"Unknown Video Agent render job: {job_id}")
            status = str(record.get("status"))
            if status in {"completed", "failed", "cancelled", "interrupted"}:
                return {
                    "success": False,
                    "job_id": job_id,
                    "status": status,
                    "message": "Job is already in a terminal state.",
                }
            if event is None:
                return {
                    "success": False,
                    "job_id": job_id,
                    "status": status,
                    "message": "No active render worker owns this job.",
                }
            event.set()
            record.update({
                "status": "cancel_requested",
                "stage": "Cancellation requested",
                "message": "Cancellation will be applied at the next renderer process boundary.",
                "updated_at": self._now(),
            })
            self._persist(record)
            return {
                "success": True,
                "job_id": job_id,
                "status": "cancel_requested",
                "message": "Cancellation requested.",
            }

    def shutdown(self, timeout: float = 8.0) -> dict[str, Any]:
        timeout = max(0.0, min(float(timeout), 30.0))
        with self._lock:
            active = list(self._threads.items())
            for job_id, event in self._events.items():
                event.set()
                record = self._jobs.get(job_id)
                if record and record.get("status") not in {"completed", "failed", "cancelled", "interrupted"}:
                    record.update({
                        "status": "cancel_requested",
                        "stage": "Worker shutdown requested cancellation",
                        "message": "Worker is shutting down; render cancellation requested.",
                        "updated_at": self._now(),
                    })
                    self._persist(record)
        deadline = time.monotonic() + timeout
        for _, thread in active:
            thread.join(max(0.0, deadline - time.monotonic()))
        pending = [job_id for job_id, thread in active if thread.is_alive()]
        return {"success": not pending, "pending_jobs": pending}
