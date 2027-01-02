from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from PySide6.QtCore import QObject, QTimer, Signal

from app.core.database import Database
from app.core.event_bus import AppEvent, EventBus


class TaskEngine(QObject):
    """Планировщик напоминаний и безопасный фундамент DAG-задач агента."""

    reminder_due = Signal(str, str)
    agent_tasks_changed = Signal()

    ALLOWED_TRANSITIONS = {
        "created": {"scheduled", "running", "waiting_dependency", "waiting_approval", "cancelled"},
        "scheduled": {"running", "waiting_dependency", "waiting_resource", "waiting_approval", "cancelled"},
        "running": {"waiting_resource", "waiting_approval", "completed", "failed", "cancelled"},
        "waiting_resource": {"scheduled", "running", "cancelled"},
        "waiting_approval": {"scheduled", "running", "cancelled"},
        "waiting_dependency": {"scheduled", "running", "cancelled"},
        "failed": {"scheduled", "running", "cancelled"},
        "completed": set(),
        "cancelled": set(),
    }

    def __init__(self, db: Database, event_bus: EventBus) -> None:
        super().__init__()
        self.db = db
        self.event_bus = event_bus
        self._timer = QTimer(self)
        self._timer.setInterval(15000)
        self._timer.timeout.connect(self.check_due_tasks)
        # MainWindow starts the scheduler only after notification handlers are connected.
        self._started = False
        recovered_now = self.db.recover_interrupted_agent_tasks()
        pending_notifications = self.db.list_pending_agent_task_recoveries()
        self._recovered_task_ids = list(dict.fromkeys(recovered_now + pending_notifications))

    def _emit(self, event_type: str, payload: dict, priority: str = "normal") -> None:
        self.event_bus.publish(AppEvent(event_type, "task_engine", payload, priority))

    def start(self) -> None:
        """Start reminder polling after the host has connected its delivery handlers."""
        if self._started:
            return
        # Stable per-task event IDs prevent already-delivered recovery notices
        # from being sent twice if a later task's subscriber fails mid-batch.
        for task_id in self._recovered_task_ids:
            recovery_payload = self.db.get_agent_task_payload(task_id)
            recovery_event_id = recovery_payload.get("recovery_event_id") or f"agent-task-recovered:{task_id}"
            self.event_bus.publish(AppEvent(
                "agent_task.recovered",
                "task_engine",
                {"task_id": task_id, "note": "Требуется безопасное возобновление."},
                event_id=recovery_event_id,
            ))
            self.db.mark_agent_task_recovery_event_delivered(task_id, recovery_event_id)
        self._recovered_task_ids.clear()
        self._timer.start()
        self._started = True
        # Deliver overdue reminders immediately instead of waiting for the first interval.
        self.check_due_tasks()

    def stop(self) -> None:
        """Stop periodic reminder polling during an orderly shutdown."""
        self._started = False
        self._timer.stop()

    # Existing reminders
    def check_due_tasks(self) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self.db.claim_due_reminders(now)
        # Deliver pending outbox entries as well, including entries left by a previous crash.
        for delivery in self.db.list_pending_reminder_deliveries():
            event = AppEvent(
                "task.reminder_due",
                "task_engine",
                {"task_id": delivery["task_id"], "title": delivery["title"]},
                "high",
                event_id=delivery["id"],
                occurred_at=delivery["created_at"],
            )
            published = self.event_bus.publish(event)
            # If a prior attempt already reached all EventBus subscribers but failed
            # while acknowledging the outbox row, do not emit the UI signal twice.
            if published:
                self.reminder_due.emit(delivery["task_id"], delivery["title"])
            self.db.mark_reminder_delivery_delivered(delivery["id"])



    # Agent tasks / DAG
    def create_agent_task(
        self, title: str, description: str = "", priority: str = "normal",
        dependencies: list[str] | None = None, idempotency_key: str | None = None,
        max_retries: int = 3,
    ) -> str:
        if not title.strip():
            raise ValueError("Название задачи не может быть пустым.")
        task_key = idempotency_key or str(uuid4())
        existing = self.db.get_agent_task_by_idempotency_key(task_key)
        if existing:
            return existing["id"]
        for dependency_id in dict.fromkeys(dependencies or []):
            dependency = self.db.get_agent_task(dependency_id)
            if not dependency:
                raise ValueError(f"Зависимая задача не найдена: {dependency_id}")
            if dependency["status"] == "cancelled":
                raise ValueError("Нельзя создать задачу с зависимостью от отменённой задачи.")
        task_id = self.db.create_agent_task(
            title.strip(), description.strip(), priority,
            idempotency_key=task_key, max_retries=max_retries,
            dependencies=list(dict.fromkeys(dependencies or [])),
        )
        all_dependencies = self.db.get_task_dependencies(task_id)
        status = "waiting_dependency" if all_dependencies and not self.db.dependencies_completed(task_id) else "created"
        current = self.db.get_agent_task(task_id)
        if current and current["status"] == "created" and status != "created":
            self.db.update_agent_task(task_id, status)
        self._emit("agent_task.created", {"task_id": task_id, "title": title, "dependencies": all_dependencies})
        self.agent_tasks_changed.emit()
        return task_id

    def add_task_dependency(self, task_id: str, depends_on_task_id: str) -> None:
        result = self.db.add_task_dependency_guarded(task_id, depends_on_task_id)
        if result == "missing_task":
            raise ValueError(f"Задача не найдена: {task_id}")
        if result == "missing_dependency":
            raise ValueError(f"Зависимая задача не найдена: {depends_on_task_id}")
        if result == "cancelled_dependency":
            raise ValueError("Нельзя добавить зависимость от отменённой задачи.")
        if result == "cycle":
            raise ValueError("Зависимости образуют цикл. Создать такую связь нельзя.")
        if result.startswith("invalid_task_state:"):
            state = result.split(":", 1)[1]
            raise ValueError(
                f"Изменять зависимости можно только до начала выполнения задачи (текущее состояние: {state})."
            )
        if result not in {"added", "exists"}:
            raise RuntimeError(f"Неизвестный результат добавления зависимости: {result}")
        self._emit("agent_task.dependency_added", {
            "task_id": task_id, "depends_on_task_id": depends_on_task_id,
        })
        self.agent_tasks_changed.emit()

    def _has_path(self, start_id: str, target_id: str) -> bool:
        """Проверяет, существует ли путь start -> ... -> target в DAG зависимостей."""
        visited: set[str] = set()
        stack = [start_id]
        while stack:
            current = stack.pop()
            if current == target_id:
                return True
            if current in visited:
                continue
            visited.add(current)
            stack.extend(self.db.get_task_dependencies(current))
        return False

    def start_agent_task(self, task_id: str) -> None:
        task = self._require_task(task_id)
        if self.db.get_agent_task_payload(task_id).get("recovery_required"):
            raise ValueError(
                "Задача прервана аварийно. Сначала проверьте внешние действия и явно подтвердите безопасное возобновление."
            )
        retry_at = task.get("next_retry_at")
        if retry_at:
            try:
                retry_datetime = datetime.fromisoformat(retry_at)
            except ValueError as exc:
                raise ValueError("У задачи сохранена некорректная дата следующей попытки.") from exc
            # Legacy naive timestamps are interpreted in the machine's local timezone.
            if retry_datetime.tzinfo is None:
                retry_datetime = retry_datetime.astimezone()
            retry_datetime = retry_datetime.astimezone(timezone.utc)
            if datetime.now(timezone.utc) < retry_datetime:
                raise ValueError(f"Повтор этой задачи разрешён после {retry_datetime.astimezone().strftime('%d.%m.%Y %H:%M:%S')}.")
        result = self.db.start_agent_task_if_dependencies_completed(task_id)
        if result == "blocked_dependency":
            latest = self.db.get_agent_task(task_id)
            if latest and latest["status"] == "waiting_dependency":
                if task["status"] != "waiting_dependency":
                    self._emit("agent_task.waiting_dependency", {
                        "task_id": task_id, "title": task["title"],
                    })
                    self.agent_tasks_changed.emit()
            raise ValueError("Сначала должны завершиться все зависимые задачи.")
        if result == "missing":
            raise ValueError("Задача не найдена.")
        if result != "running":
            state = result.split(":", 1)[1] if result.startswith("invalid_state:") else result
            raise ValueError(f"Задача не может быть запущена из состояния: {state}.")
        self._emit("agent_task.running", {"task_id": task_id, "title": task["title"]})
        self.agent_tasks_changed.emit()

    def acknowledge_recovered_agent_task(self, task_id: str) -> None:
        """Явное подтверждение оператора после проверки возможных внешних эффектов."""
        task = self._require_task(task_id)
        if not self.db.acknowledge_agent_task_recovery(task_id):
            raise ValueError("Для этой задачи нет ожидающего подтверждения восстановления.")
        self._emit("agent_task.recovery_acknowledged", {
            "task_id": task_id, "title": task["title"],
        }, "high")
        self.agent_tasks_changed.emit()

    def complete_agent_task(self, task_id: str) -> None:
        task = self._require_task(task_id)
        if "completed" not in self.ALLOWED_TRANSITIONS.get(task["status"], set()):
            raise ValueError(f"Недопустимый переход задачи: {task['status']} → completed.")
        result, unlocked = self.db.complete_agent_task_and_unlock_dependents(task_id)
        if result == "missing":
            raise ValueError("Задача не найдена.")
        if result != "completed":
            state = result.split(":", 1)[1] if result.startswith("invalid_state:") else result
            raise ValueError(f"Задача не может быть завершена из состояния: {state}.")
        self._emit("agent_task.completed", {"task_id": task_id, "title": task["title"]})
        for dependent_id in unlocked:
            self._emit("agent_task.dependencies_satisfied", {"task_id": dependent_id})
        self.agent_tasks_changed.emit()

    def cancel_agent_task(self, task_id: str) -> None:
        task = self._require_task(task_id)
        result = self.db.cancel_agent_task_if_unreferenced(task_id)
        if result == "has_active_dependents":
            raise ValueError(
                "Нельзя отменить prerequisite: сначала завершите или отмените зависимые задачи."
            )
        if result == "missing":
            raise ValueError("Задача не найдена.")
        if result != "cancelled":
            state = result.split(":", 1)[1] if result.startswith("invalid_state:") else result
            raise ValueError(f"Задача не может быть отменена из состояния: {state}.")
        self._emit("agent_task.cancelled", {"task_id": task_id, "title": task["title"]})
        self.agent_tasks_changed.emit()

    def set_waiting_approval(self, task_id: str) -> None:
        task = self._require_task(task_id)
        self._transition(task, "waiting_approval", priority="high")

    def set_waiting_resource(self, task_id: str) -> None:
        task = self._require_task(task_id)
        self._transition(task, "waiting_resource")

    def fail_agent_task(self, task_id: str, error_message: str) -> None:
        task = self._require_task(task_id)
        if task["status"] != "running":
            raise ValueError("Ошибка можно зафиксировать только у выполняющейся задачи.")
        next_retry = None
        next_status = "failed"
        if task["retry_count"] < task["max_retries"]:
            delay_seconds = min(3600, 2 ** (task["retry_count"] + 1) * 15)
            next_retry = (datetime.now(timezone.utc) + timedelta(seconds=delay_seconds)).isoformat()
            next_status = "scheduled"
        if not self.db.fail_running_agent_task(
            task_id, next_status, error_message, next_retry,
        ):
            raise ValueError("Задача больше не находится в состоянии running; результат ошибки не применён.")
        self._emit("agent_task.failed" if next_status == "failed" else "agent_task.retry_scheduled",
                   {"task_id": task_id, "error": error_message, "next_retry_at": next_retry}, "high")
        self.agent_tasks_changed.emit()

    def save_checkpoint(self, task_id: str, key: str, data: dict) -> None:
        task = self._require_task(task_id)
        if task["status"] != "running":
            raise ValueError("Чекпоинт можно сохранить только для выполняющейся задачи.")
        self.db.save_task_checkpoint(task_id, key, data)
        self._emit("agent_task.checkpoint_saved", {"task_id": task_id, "checkpoint": key})

    def _require_task(self, task_id: str) -> dict:
        task = self.db.get_agent_task(task_id)
        if not task:
            raise ValueError("Задача не найдена.")
        return task

    def _transition(self, task: dict, target: str, priority: str = "normal") -> None:
        current = task["status"]
        if target not in self.ALLOWED_TRANSITIONS.get(current, set()):
            raise ValueError(f"Недопустимый переход задачи: {current} → {target}.")
        self.db.update_agent_task(task["id"], target)
        self._emit(f"agent_task.{target}", {"task_id": task["id"], "title": task["title"]}, priority)
        self.agent_tasks_changed.emit()

    def _unlock_dependents(self, completed_task_id: str) -> None:
        for task in self.db.list_agent_tasks():
            if task["status"] == "waiting_dependency" and completed_task_id in self.db.get_task_dependencies(task["id"]):
                if self.db.dependencies_completed(task["id"]):
                    self.db.update_agent_task(task["id"], "scheduled")
                    self._emit("agent_task.dependencies_satisfied", {"task_id": task["id"]})
        self.agent_tasks_changed.emit()
