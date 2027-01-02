from __future__ import annotations

import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor, TimeoutError
from datetime import datetime, timezone
from typing import Any


class AgentTaskDispatcher:
    """Persistent, opt-in queue for validated AgentOrchestrator plans."""

    def __init__(
        self, orchestrator: Any, *, max_concurrent: int = 1, poll_interval: float = 0.5,
    ) -> None:
        self.orchestrator = orchestrator
        self.db = orchestrator.db
        self.task_engine = orchestrator.task_engine
        self.max_concurrent = max(1, min(int(max_concurrent), 4))
        self.poll_interval = max(0.1, float(poll_interval))
        self._lock = threading.RLock()
        self._lifecycle_lock = threading.Lock()
        self._executor = ThreadPoolExecutor(
            max_workers=self.max_concurrent, thread_name_prefix="oleg-agent-task",
        )
        self._executor_shutdown = False
        self._accepting = True
        self._futures: dict[str, Future] = {}
        self._cancel_events: dict[str, threading.Event] = {}
        self._pause_events: dict[str, threading.Event] = {}
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _retry_is_due(task: dict[str, Any]) -> bool:
        retry_at = task.get("next_retry_at")
        if not retry_at:
            return False
        try:
            retry_time = datetime.fromisoformat(retry_at)
        except (TypeError, ValueError):
            return False
        if retry_time.tzinfo is None:
            retry_time = retry_time.astimezone()
        return datetime.now(timezone.utc) >= retry_time.astimezone(timezone.utc)

    def start(self) -> None:
        # Serialize start/stop so a concurrent restart cannot race executor shutdown.
        with self._lifecycle_lock:
            with self._lock:
                if self._thread and self._thread.is_alive():
                    if self._stop_event.is_set():
                        raise RuntimeError("Agent dispatcher is still stopping.")
                    return
                if self._executor_shutdown:
                    self._executor = ThreadPoolExecutor(
                        max_workers=self.max_concurrent,
                        thread_name_prefix="oleg-agent-task",
                    )
                    self._executor_shutdown = False
                self._accepting = True
                self._stop_event.clear()
                self._thread = threading.Thread(
                    target=self._poll_loop, name="oleg-agent-dispatcher", daemon=True,
                )
                self._thread.start()

    def stop(self, timeout: float = 2.0) -> bool:
        timeout = max(0.0, float(timeout))
        deadline = time.monotonic() + timeout
        with self._lifecycle_lock:
            with self._lock:
                self._accepting = False
                self._stop_event.set()
                thread = self._thread
            if thread and thread.is_alive():
                thread.join(max(0.0, deadline - time.monotonic()))
            active: list[Future] = []
            with self._lock:
                for task_id, future in self._futures.items():
                    if future.cancel():
                        # Work that never began is safe to pick up on the next launch.
                        self._set_dispatch_state(task_id, "queued")
                    elif not future.done():
                        pause_event = self._pause_events.get(task_id)
                        if pause_event:
                            pause_event.set()
                        active.append(future)
            for future in active:
                remaining = max(0.0, deadline - time.monotonic())
                if remaining <= 0:
                    break
                try:
                    future.result(timeout=remaining)
                except TimeoutError:
                    break
                except Exception:
                    pass
            with self._lock:
                if not self._executor_shutdown:
                    self._executor.shutdown(wait=False, cancel_futures=True)
                    self._executor_shutdown = True
                # A timeout is not proof that workers have exited. The caller
                # must keep dependent resources alive while this returns False.
                return (
                    not (self._thread and self._thread.is_alive())
                    and all(future.done() for future in self._futures.values())
                )

    def _poll_loop(self) -> None:
        while not self._stop_event.wait(self.poll_interval):
            try:
                self.dispatch_once()
            except Exception as exc:
                self.orchestrator._emit("agent_dispatcher.error", "", {"error": str(exc)}, "high")

    def enqueue(self, task_id: str, *, max_steps: int | None = None) -> dict[str, Any]:
        task = self.db.get_agent_task(task_id)
        if not task:
            raise ValueError("Задача не найдена.")
        if task["status"] not in {"created", "scheduled", "waiting_resource", "waiting_approval"}:
            raise ValueError("Задача пока не может быть поставлена в очередь.")
        plan = self.orchestrator._get_plan_checkpoint(task_id)
        payload = self.db.get_agent_task_payload(task_id)
        state = payload.get("dispatcher_state")
        if state in {"queued", "running"}:
            with self._lock:
                active_future = self._futures.get(task_id)
            if active_future is not None and not active_future.done():
                return {"task_id": task_id, "status": state}
            if state == "running" and task["status"] == "running":
                raise ValueError("Задача ещё числится выполняющейся; дождись восстановления состояния после перезапуска.")
            # A stale queued/running marker with no local worker is recoverable only
            # when no step has an ambiguous side effect; the checks below enforce it.
        if state == "retry_wait" and not self._retry_is_due(task):
            return {
                "task_id": task_id, "status": "retry_wait",
                "retry_at": task.get("next_retry_at"),
            }
        if state in {"completed", "cancelled", "failed"}:
            raise ValueError(f"Задача уже имеет конечное состояние диспетчера: {state}.")
        if task["status"] == "waiting_resource":
            self.orchestrator.mark_ambiguous_steps_interrupted(task_id)
            step_states = [
                self.orchestrator._get_step_checkpoint(task_id, index)
                for index in range(1, len(plan["steps"]) + 1)
            ]
            if any(item and item.get("status") == "interrupted" for item in step_states):
                raise ValueError("Сначала проверь неоднозначный шаг и явно разреши его через inspect/resolve.")
        if max_steps is not None:
            max_steps = max(1, min(int(max_steps), self.orchestrator.MAX_STEPS))
        payload["dispatcher_state"] = "queued"
        payload["dispatcher_enqueued_at"] = self._now()
        payload["dispatcher_max_steps"] = max_steps
        self._save_payload(task_id, payload)
        self.orchestrator._emit("agent_dispatcher.queued", task_id, {
            "title": task["title"], "max_steps": max_steps,
        })
        self.dispatch_once()
        return {"task_id": task_id, "status": "queued"}

    def dispatch_once(self) -> list[str]:
        started: list[str] = []

        blocked_events: list[tuple[str, list[int]]] = []

        # Recover the narrow crash window where the dispatcher persisted
        # "running" but the worker had not yet transitioned the task to running.
        # Such a task has no in-flight side effect unless a running/interrupted
        # step checkpoint proves otherwise.
        for candidate in self.db.list_agent_tasks():
            if candidate["status"] in {"running", "waiting_resource"}:
                continue
            candidate_id = candidate["id"]
            candidate_payload = self.db.get_agent_task_payload(candidate_id)
            if candidate_payload.get("dispatcher_state") != "running":
                continue
            with self._lock:
                active_future = self._futures.get(candidate_id)
                if active_future is not None and not active_future.done():
                    continue
                current = self.db.get_agent_task(candidate_id)
                payload = self.db.get_agent_task_payload(candidate_id)
                if (
                    not current or current["status"] == "running"
                    or payload.get("dispatcher_state") != "running"
                ):
                    continue
                if current["status"] == "waiting_approval":
                    payload["dispatcher_state"] = "waiting_approval"
                elif current["status"] in {"created", "scheduled"}:
                    try:
                        plan = self.orchestrator._get_plan_checkpoint(candidate_id)
                        checkpoints = [
                            self.orchestrator._get_step_checkpoint(candidate_id, index)
                            for index, _step in enumerate(plan["steps"], start=1)
                        ]
                        states = [item.get("status") for item in checkpoints if item]
                    except Exception:
                        states = ["interrupted"]
                    if any(state in {"running", "interrupted"} for state in states):
                        # Corrupt/inconsistent durable state is quarantined, never replayed.
                        payload["dispatcher_state"] = "interrupted"
                        payload["dispatcher_recovery_error"] = (
                            "A running dispatcher marker had an ambiguous step checkpoint."
                        )
                    elif (
                        current["status"] == "scheduled"
                        and current.get("next_retry_at")
                        and "failed" in states
                    ):
                        payload["dispatcher_state"] = "retry_wait"
                    else:
                        # No tool step could have started before TaskEngine marked
                        # the task running, so this is a safe queue recovery.
                        payload["dispatcher_state"] = "queued"
                else:
                    # Preserve non-runnable states; never infer permission to execute.
                    payload["dispatcher_state"] = "interrupted"
                payload["dispatcher_recovered_at"] = self._now()
                self._save_payload(candidate_id, payload)

        # Reconcile durable waiting_resource checkpoints before taking the
        # dispatcher lock. Orchestrator reconciliation acquires its execution
        # lock; keeping that call outside _lock avoids lock inversion with the
        # execution path, which takes execution_lock before the completion gate.
        for candidate in self.db.list_agent_tasks():
            if candidate["status"] != "waiting_resource":
                continue
            candidate_id = candidate["id"]
            candidate_payload = self.db.get_agent_task_payload(candidate_id)
            candidate_state = candidate_payload.get("dispatcher_state")
            if candidate_state not in {"running", "queued"}:
                continue
            with self._lock:
                active_future = self._futures.get(candidate_id)
                if active_future is not None and not active_future.done():
                    continue

            try:
                interrupted = self.orchestrator.mark_ambiguous_steps_interrupted(candidate_id)
                plan = self.orchestrator._get_plan_checkpoint(candidate_id)
                states = [
                    self.orchestrator._get_step_checkpoint(candidate_id, index)
                    for index in range(1, len(plan["steps"]) + 1)
                ]
                ambiguous_steps = interrupted or [
                    index for index, item in enumerate(states, start=1)
                    if item and item.get("status") == "interrupted"
                ]
            except Exception:
                # A failed reconciliation must never make this task runnable.
                ambiguous_steps = [-1]

            with self._lock:
                active_future = self._futures.get(candidate_id)
                if active_future is not None and not active_future.done():
                    continue
                current = self.db.get_agent_task(candidate_id)
                if not current or current["status"] != "waiting_resource":
                    continue
                payload = self.db.get_agent_task_payload(candidate_id)
                if payload.get("dispatcher_state") != candidate_state:
                    continue
                if ambiguous_steps:
                    payload["dispatcher_state"] = "interrupted"
                    self._save_payload(candidate_id, payload)
                    blocked_events.append((candidate_id, ambiguous_steps))
                elif candidate_state == "running":
                    # No in-flight or ambiguous step remains; safe to requeue.
                    payload["dispatcher_state"] = "queued"
                    self._save_payload(candidate_id, payload)

        for blocked_task_id, blocked_steps in blocked_events:
            try:
                self.orchestrator._emit(
                    "agent_dispatcher.blocked_ambiguous_step", blocked_task_id,
                    {"steps": blocked_steps}, "high",
                )
            except Exception:
                pass

        # Recover a retry marker if the task engine durably scheduled the retry
        # but a transient DB read prevented _execute from recording retry_wait.
        # Only a definitive failed checkpoint with no ambiguous step is eligible.
        for retry_task in self.db.list_agent_tasks():
            if retry_task["status"] != "scheduled" or not retry_task.get("next_retry_at"):
                continue
            retry_id = retry_task["id"]
            retry_payload = self.db.get_agent_task_payload(retry_id)
            if retry_payload.get("dispatcher_state") != "interrupted":
                continue
            try:
                plan = self.orchestrator._get_plan_checkpoint(retry_id)
                checkpoint_states = [
                    self.orchestrator._get_step_checkpoint(retry_id, index)
                    for index, _step in enumerate(plan["steps"], start=1)
                ]
                statuses = [
                    item.get("status") for item in checkpoint_states if item
                ]
                safe_retry = (
                    "failed" in statuses
                    and all(status in {"completed", "failed"} for status in statuses)
                )
            except Exception:
                safe_retry = False
            if safe_retry:
                with self._lock:
                    current = self.db.get_agent_task(retry_id)
                    payload = self.db.get_agent_task_payload(retry_id)
                    if (
                        current and current["status"] == "scheduled"
                        and current.get("next_retry_at")
                        and payload.get("dispatcher_state") == "interrupted"
                    ):
                        payload["dispatcher_state"] = "retry_wait"
                        payload["dispatcher_retry_recovered_at"] = self._now()
                        self._save_payload(retry_id, payload)

        # Release scheduled retries only after their durable backoff deadline.
        for retry_task in self.db.list_agent_tasks():
            if retry_task["status"] != "scheduled":
                continue
            retry_id = retry_task["id"]
            retry_payload = self.db.get_agent_task_payload(retry_id)
            if retry_payload.get("dispatcher_state") != "retry_wait" or not self._retry_is_due(retry_task):
                continue
            with self._lock:
                current = self.db.get_agent_task(retry_id)
                if not current or current["status"] != "scheduled" or not self._retry_is_due(current):
                    continue
                payload = self.db.get_agent_task_payload(retry_id)
                if payload.get("dispatcher_state") != "retry_wait":
                    continue
                payload["dispatcher_state"] = "queued"
                payload["dispatcher_retry_released_at"] = self._now()
                self._save_payload(retry_id, payload)

        with self._lock:
            if not self._accepting:
                return started
            active = sum(not future.done() for future in self._futures.values())
            slots = max(0, self.max_concurrent - active)
            if not slots:
                return started
            for task in self.db.list_agent_tasks():
                if slots <= 0:
                    break
                task_id = task["id"]
                if task["status"] not in {"created", "scheduled", "waiting_resource", "waiting_approval"}:
                    continue
                active_future = self._futures.get(task_id)
                if active_future is not None and not active_future.done():
                    continue
                payload = self.db.get_agent_task_payload(task_id)
                if payload.get("dispatcher_state") != "queued":
                    continue
                if not self.db.dependencies_completed(task_id):
                    continue
                cancel_event = threading.Event()
                pause_event = threading.Event()
                payload["dispatcher_state"] = "running"
                payload["dispatcher_started_at"] = self._now()
                self._save_payload(task_id, payload)
                future = self._executor.submit(
                    self._execute, task_id, payload.get("dispatcher_max_steps"),
                    cancel_event, pause_event,
                )
                self._futures[task_id] = future
                self._cancel_events[task_id] = cancel_event
                self._pause_events[task_id] = pause_event
                started.append(task_id)
                slots -= 1
        return started

    def _execute(
        self, task_id: str, max_steps: int | None,
        cancel_event: threading.Event, pause_event: threading.Event,
    ) -> dict[str, Any]:
        try:
            result = self.orchestrator.execute_plan(
                task_id, max_steps=max_steps, cancel_event=cancel_event,
                pause_event=pause_event,
            )
        except Exception as exc:
            # An exception at the dispatcher boundary is not automatically a
            # failed action: the tool may have completed and its checkpoint may
            # already be durable. Reconcile from persisted task/step state.
            task_lookup_error: str | None = None
            try:
                task = self.db.get_agent_task(task_id)
            except Exception as lookup_exc:
                # The database may be unavailable precisely while reconciling an
                # execution failure. Preserve a recoverable result for the caller;
                # do not let the Future itself fail with a secondary DB exception.
                task = None
                task_lookup_error = str(lookup_exc)
            if task and task["status"] in {"completed", "cancelled", "failed"}:
                result = {"status": task["status"], "task_id": task_id, "error": str(exc)}
            else:
                ambiguous: list[int] = [-1] if task_lookup_error else []
                try:
                    if not ambiguous:
                        plan = self.orchestrator._get_plan_checkpoint(task_id)
                        for index, _step in enumerate(plan["steps"], start=1):
                            checkpoint = self.orchestrator._get_step_checkpoint(task_id, index)
                            if checkpoint and checkpoint.get("status") in {"running", "interrupted"}:
                                ambiguous.append(index)
                except Exception:
                    # If the checkpoint store itself is unavailable, fail closed.
                    ambiguous = [-1]

                if task and task["status"] == "running":
                    try:
                        self.task_engine.set_waiting_resource(task_id)
                    except Exception:
                        # Keep the durable running marker; startup recovery will
                        # require reconciliation rather than silently retrying.
                        pass

                if ambiguous and ambiguous != [-1]:
                    for index in ambiguous:
                        if index < 1:
                            continue
                        try:
                            checkpoint = self.orchestrator._get_step_checkpoint(task_id, index) or {}
                            checkpoint.update({
                                "status": "interrupted",
                                "interrupted_at": self._now(),
                                "message": (
                                    "Ошибка на границе диспетчера. Внешнее действие могло "
                                    "произойти; автоматический повтор запрещён до проверки."
                                ),
                                "dispatcher_error": str(exc),
                            })
                            self.db.save_task_checkpoint(
                                task_id, f"{self.orchestrator.STEP_CHECKPOINT_PREFIX}{index}", checkpoint,
                            )
                        except Exception:
                            # A still-running checkpoint is intentionally left
                            # durable for startup recovery if this write fails.
                            pass
                if (
                    task and task["status"] == "scheduled"
                    and task.get("next_retry_at") and not ambiguous
                ):
                    # The task engine may have durably scheduled a retry before
                    # event delivery failed. A failed checkpoint is definitive;
                    # preserve the retry deadline instead of quarantining it.
                    result = {
                        "status": "failed", "task_id": task_id,
                        "retry_at": task["next_retry_at"], "error": str(exc),
                        "message": "Повтор сохранён в очереди и будет доступен после установленной задержки.",
                    }
                else:
                    result = {
                        "status": "interrupted", "task_id": task_id,
                        "ambiguous_steps": ambiguous,
                        "error": str(exc),
                        **({"task_state_lookup_error": task_lookup_error} if task_lookup_error else {}),
                        "message": (
                            "Ошибка при обработке результата диспетчером. Сверь сохранённые "
                            "контрольные точки; автоматический повтор неоднозначного действия запрещён."
                        ),
                    }

        state = {
            "completed": "completed",
            "waiting_approval": "waiting_approval",
            "paused": "paused",
            "interrupted": "interrupted",
            "cancelled": "cancelled",
            "failed": "failed",
        }.get(str(result.get("status")), "interrupted")
        if result.get("status") == "failed":
            try:
                persisted_task = self.db.get_agent_task(task_id)
                if (
                    persisted_task
                    and persisted_task["status"] == "scheduled"
                    and persisted_task.get("next_retry_at")
                ):
                    state = "retry_wait"
            except Exception:
                # A DB read failure must not make a retry immediately runnable.
                state = "interrupted"
        try:
            payload = self.db.get_agent_task_payload(task_id)
            payload["dispatcher_state"] = state
            payload["dispatcher_finished_at"] = self._now()
            payload["dispatcher_result"] = result
            self._save_payload(task_id, payload)
        except Exception as persistence_error:
            # Do not replace the original outcome with a false "failed" status.
            # A running DB task is recovered conservatively on next startup.
            result = {
                **result,
                "dispatcher_persistence_error": str(persistence_error),
                "message": (
                    str(result.get("message") or "") +
                    " Сохранить итог диспетчера не удалось; требуется восстановление состояния."
                ).strip(),
            }
        try:
            self.orchestrator._emit("agent_dispatcher.finished", task_id, {
                "status": state, "result": result,
            }, "high" if state in {"failed", "interrupted", "waiting_approval"} else "normal")
        except Exception:
            # Event delivery must not rewrite a durable task outcome.
            pass
        return result

    def complete_if_not_cancelled(
        self, task_id: str, cancel_event: threading.Event | None,
    ) -> bool:
        """Commit task completion atomically with respect to dispatcher cancellation."""
        with self._lock:
            if cancel_event is not None and cancel_event.is_set():
                return False
            self.task_engine.complete_agent_task(task_id)
            return True

    def run_and_wait(
        self, task_id: str, *, max_steps: int | None = None, timeout: float | None = None,
    ) -> dict[str, Any]:
        queued = self.enqueue(task_id, max_steps=max_steps)
        with self._lock:
            future = self._futures.get(task_id)
        if future is None:
            self.dispatch_once()
            with self._lock:
                future = self._futures.get(task_id)
        if future is None:
            return {"status": queued["status"], "task_id": task_id}
        try:
            return future.result(timeout=timeout)
        except TimeoutError:
            return {"status": "running", "task_id": task_id, "message": "Задача продолжает выполняться в фоне."}

    def cancel(self, task_id: str) -> dict[str, Any]:
        # Keep the no-Future fallback under the same lock as scheduling. Otherwise
        # dispatch_once can create a Future after the initial lookup but before
        # the fallback cancels the durable task, leaving an uncancelled tool call.
        with self._lock:
            future = self._futures.get(task_id)
            cancel_event = self._cancel_events.get(task_id)
            if future and future.cancel():
                task = self.db.get_agent_task(task_id)
                if task and task["status"] in {"created", "scheduled", "waiting_resource", "waiting_approval"}:
                    self.task_engine.cancel_agent_task(task_id)
                self._set_dispatch_state(task_id, "cancelled")
                return {"task_id": task_id, "status": "cancelled"}
            if cancel_event and future and not future.done():
                task = self.db.get_agent_task(task_id)
                if task and task["status"] in {"completed", "cancelled", "failed"}:
                    return {"task_id": task_id, "status": "not_cancellable"}
                cancel_event.set()
                return {"task_id": task_id, "status": "cancellation_requested"}

            # No worker was visible at the first lookup. Recheck and transition
            # while holding _lock so a concurrent dispatch cannot slip between
            # the check and the durable cancellation.
            task = self.db.get_agent_task(task_id)
            if task and task["status"] in {"created", "scheduled", "waiting_resource", "waiting_approval"}:
                self.orchestrator._get_plan_checkpoint(task_id)
                self.task_engine.cancel_agent_task(task_id)
                self._set_dispatch_state(task_id, "cancelled")
                return {"task_id": task_id, "status": "cancelled"}
            return {"task_id": task_id, "status": "not_cancellable"}

    def wait_for_task(self, task_id: str, timeout: float | None = None) -> dict[str, Any]:
        with self._lock:
            future = self._futures.get(task_id)
        if future:
            try:
                return future.result(timeout=timeout)
            except TimeoutError:
                return {"task_id": task_id, "status": "running"}
        payload = self.db.get_agent_task_payload(task_id)
        result = payload.get("dispatcher_result")
        if isinstance(result, dict):
            return result
        return {"task_id": task_id, "status": payload.get("dispatcher_state", "not_queued")}

    def _set_dispatch_state(self, task_id: str, state: str) -> None:
        payload = self.db.get_agent_task_payload(task_id)
        payload["dispatcher_state"] = state
        payload["dispatcher_finished_at"] = self._now()
        self._save_payload(task_id, payload)

    def _save_payload(self, task_id: str, payload: dict[str, Any]) -> None:
        # Atomic merge preserves TaskSpec and concurrent task metadata updates.
        self.db.merge_agent_task_payload(task_id, payload)
