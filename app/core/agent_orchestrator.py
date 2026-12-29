from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from dataclasses import asdict, dataclass, field
from typing import Any, TYPE_CHECKING
from uuid import uuid4

from app.core.event_bus import AppEvent, EventBus
if TYPE_CHECKING:
    from app.core.task_engine import TaskEngine
from app.core.tool_registry import ToolExecutionError, ToolRegistry
from app.core.task_spec import TaskSpec
from app.core.agent_dispatcher import AgentTaskDispatcher


@dataclass(frozen=True, slots=True)
class PlanStep:
    """One declarative, allow-listed tool invocation in an agent plan."""

    tool: str
    arguments: dict[str, Any] = field(default_factory=dict)
    label: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class PlanValidationError(ValueError):
    pass


class AgentOrchestrator:
    """Persistent, checkpointed executor for bounded multi-step agent plans.

    Plans can invoke only tools already registered in ToolRegistry. The registry
    remains the security boundary: permissions and approval requirements are
    checked again at execution time, not trusted from the plan.
    """

    PLAN_CHECKPOINT = "agent_plan_v1"
    STEP_CHECKPOINT_PREFIX = "agent_plan_step_"
    MAX_STEPS = 20
    PLAN_MANAGEMENT_TOOLS = frozenset({"create_agent_plan", "inspect_agent_plan", "execute_agent_plan", "resolve_agent_plan_step", "cancel_agent_plan"})

    def __init__(self, task_engine: TaskEngine, tools: ToolRegistry, event_bus: EventBus | None = None) -> None:
        self.task_engine = task_engine
        self.db = task_engine.db
        self.tools = tools
        self.event_bus = event_bus or task_engine.event_bus
        self._execution_lock = threading.RLock()
        self._schemas = {
            item["function"]["name"]: item["function"]["parameters"]
            for item in tools.definitions()
        }
        self.dispatcher = AgentTaskDispatcher(self, max_concurrent=1)

    def validate_steps(self, steps: list[PlanStep | dict[str, Any]]) -> list[PlanStep]:
        if not isinstance(steps, list) or not steps:
            raise PlanValidationError("План должен содержать хотя бы один шаг.")
        if len(steps) > self.MAX_STEPS:
            raise PlanValidationError(f"В одном плане допускается не более {self.MAX_STEPS} шагов.")
        validated: list[PlanStep] = []
        for index, raw in enumerate(steps, start=1):
            if isinstance(raw, PlanStep):
                step = raw
            elif isinstance(raw, dict):
                step = PlanStep(
                    tool=str(raw.get("tool", "")),
                    arguments=raw.get("arguments", {}),
                    label=str(raw.get("label", "")),
                )
            else:
                raise PlanValidationError(f"Шаг {index}: ожидался объект.")
            if step.tool not in self._schemas:
                raise PlanValidationError(f"Шаг {index}: инструмент «{step.tool}» отсутствует в allow-list.")
            if step.tool in self.PLAN_MANAGEMENT_TOOLS:
                raise PlanValidationError(f"Шаг {index}: вложенное управление планами запрещено.")
            if not isinstance(step.arguments, dict):
                raise PlanValidationError(f"Шаг {index}: arguments должен быть объектом.")
            self._validate_arguments(index, step.tool, step.arguments, self._schemas[step.tool])
            try:
                json.dumps(step.arguments, ensure_ascii=False)
            except (TypeError, ValueError) as exc:
                raise PlanValidationError(f"Шаг {index}: аргументы должны быть JSON-совместимыми.") from exc
            validated.append(step)
        return validated

    @staticmethod
    def _validate_arguments(index: int, tool: str, args: dict[str, Any], schema: dict[str, Any]) -> None:
        properties = schema.get("properties", {})
        required = schema.get("required", [])
        missing = [key for key in required if key not in args]
        unknown = [key for key in args if key not in properties]
        if missing:
            raise PlanValidationError(f"Шаг {index} ({tool}): отсутствуют обязательные поля: {', '.join(missing)}.")
        if unknown:
            raise PlanValidationError(f"Шаг {index} ({tool}): неизвестные поля: {', '.join(unknown)}.")
        for key, value in args.items():
            spec = properties[key]
            expected = spec.get("type")
            valid = {
                "string": lambda v: isinstance(v, str),
                "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
                "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
                "boolean": lambda v: isinstance(v, bool),
                "object": lambda v: isinstance(v, dict),
                "array": lambda v: isinstance(v, list),
            }.get(expected, lambda _v: True)(value)
            if not valid:
                raise PlanValidationError(f"Шаг {index} ({tool}): поле «{key}» должно иметь тип {expected}.")
            if "enum" in spec and value not in spec["enum"]:
                raise PlanValidationError(f"Шаг {index} ({tool}): недопустимое значение поля «{key}».")

    def draft_plan(self, goal: str, model: str, client: Any | None = None) -> dict[str, Any]:
        """Ask a local model for a JSON-only draft; validate it without executing tools."""
        goal = str(goal).strip()
        if not goal or len(goal) > 4000:
            raise PlanValidationError("Цель должна содержать от 1 до 4000 символов.")
        if client is None:
            from app.core.ollama_client import OllamaClient
            client = OllamaClient()
        tool_catalog = []
        for item in self.tools.definitions():
            function = item.get("function", {})
            if function.get("name") in self.PLAN_MANAGEMENT_TOOLS:
                continue
            tool_catalog.append({
                "name": function.get("name"),
                "description": function.get("description", ""),
                "parameters": function.get("parameters", {}),
            })
        messages = [
            {"role": "system", "content": (
                "Ты — планировщик локального агента Олег. Составь безопасный и минимальный план. "
                "Верни только один JSON-объект без Markdown и пояснений: "
                '{"title":"...","goal":"...","steps":[{"tool":"точное_имя_инструмента",'
                '"arguments":{},"label":"краткое описание"}]}. '
                "Используй только инструменты из каталога. Не выдумывай инструменты или аргументы. "
                "Семантика инструментов обязательна: create_agent_task только создаёт запись задачи в списке Олега; "
                "create_note только сохраняет заметку во внутренней базе; open_path только открывает уже существующий путь. "
                "Для создания папки используй create_directory, для записи обычного текстового файла — write_file. "
                "Не заменяй файловые операции созданием задач, заметок или открытием пути. "
                "Перед изменением проекта изучи его через list_workspace_files, read_workspace_file и search_workspace_text. "
                "Пути указывай относительно рабочей папки Олега; не пытайся выйти за её пределы. "
                "Для создания вложенного файла сначала создай его родительскую папку через create_directory, "
                "затем вызови write_file с относительным путём и полным содержимым. "
                "После изменений используй check_python_syntax, workspace_git_status и workspace_git_diff. "
                "run_workspace_tests запускает код проекта и требует отдельного подтверждения пользователя. "
                "Если цель нельзя выполнить имеющимися инструментами, верни steps=[] и объясни ограничение в goal. "
                "Не включай публикацию, оплату, отправку сообщений или удаление данных без отдельного шага подтверждения."
            )},
            {"role": "user", "content": json.dumps({"goal": goal, "available_tools": tool_catalog}, ensure_ascii=False)},
        ]
        raw = client.chat(model, messages)
        text = str(raw or "").strip()
        if text.startswith("```json"):
            text = text[7:]
        elif text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        try:
            draft = json.loads(text.strip())
        except json.JSONDecodeError as exc:
            raise PlanValidationError("Локальная модель вернула невалидный JSON-план.") from exc
        if not isinstance(draft, dict) or not isinstance(draft.get("steps"), list):
            raise PlanValidationError("Ответ модели не содержит корректный список шагов.")
        steps = self.validate_steps(draft["steps"]) if draft["steps"] else []
        return {
            "title": str(draft.get("title") or "План Олега").strip()[:200],
            "goal": str(draft.get("goal") or goal).strip()[:4000],
            "steps": [step.to_dict() for step in steps],
            "validated": True,
            "executable": bool(steps),
        }

    def create_plan(
        self, title: str, goal: str, steps: list[PlanStep | dict[str, Any]], priority: str = "normal",
    ) -> str:
        title = str(title).strip()
        goal = str(goal).strip()
        if not title or len(title) > 200:
            raise PlanValidationError("Название плана должно содержать от 1 до 200 символов.")
        if not goal or len(goal) > 4000:
            raise PlanValidationError("Цель плана должна содержать от 1 до 4000 символов.")
        if priority not in {"low", "normal", "high"}:
            raise PlanValidationError("Недопустимый приоритет плана.")
        validated = self.validate_steps(steps)
        plan_id = str(uuid4())
        task_id = self.task_engine.create_agent_task(
            title=title, description=goal, priority=priority,
            idempotency_key=f"agent-plan:{plan_id}", max_retries=0,
        )
        task_spec = TaskSpec.from_plan(title, goal, [step.to_dict() for step in validated])
        self.db.save_agent_task_payload(task_id, "task_spec", task_spec.to_dict())
        payload = {
            "schema_version": 1,
            "plan_id": plan_id,
            "goal": goal,
            "steps": [step.to_dict() for step in validated],
            "created_by": "agent_orchestrator",
        }
        self.db.save_task_checkpoint(task_id, self.PLAN_CHECKPOINT, payload)
        self._emit("agent_plan.created", task_id, {"plan_id": plan_id, "step_count": len(validated), "title": title})
        return task_id

    def inspect_plan(self, task_id: str) -> dict[str, Any]:
        task = self.db.get_agent_task(task_id)
        if not task:
            raise ValueError("План не найден.")
        checkpoint = self._get_plan_checkpoint(task_id)
        completed = []
        for index, step in enumerate(checkpoint["steps"], start=1):
            state = self._get_step_checkpoint(task_id, index)
            completed.append({
                "index": index,
                "tool": step["tool"],
                "label": step.get("label") or step["tool"],
                "status": state.get("status", "pending") if state else "pending",
                "result": state.get("result") if state else None,
            })
        saved_spec = self.db.get_agent_task_payload(task_id).get("task_spec")
        if isinstance(saved_spec, dict):
            task_spec = TaskSpec.from_dict(saved_spec).to_dict()
        else:
            # Backward compatibility for plans created before TaskSpec persistence.
            task_spec = TaskSpec.from_plan(
                task["title"], checkpoint["goal"], checkpoint["steps"],
            ).to_dict()
        return {
            "task_id": task_id, "plan_id": checkpoint["plan_id"], "title": task["title"],
            "goal": checkpoint["goal"], "status": task["status"], "steps": completed,
            "task_spec": task_spec,
        }

    def execute_plan(
        self, task_id: str, *, max_steps: int | None = None,
        cancel_event: threading.Event | None = None,
        pause_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        # Prevent two chat requests in this process from executing the same plan concurrently.
        with self._execution_lock:
            return self._execute_plan_locked(
                task_id, max_steps=max_steps, cancel_event=cancel_event,
                pause_event=pause_event,
            )

    def mark_ambiguous_steps_interrupted(self, task_id: str) -> list[int]:
        """Normalize persisted running checkpoints before requiring user reconciliation."""
        with self._execution_lock:
            task = self.db.get_agent_task(task_id)
            if not task or task["status"] != "waiting_resource":
                return []
            plan = self._get_plan_checkpoint(task_id)
            interrupted: list[int] = []
            for index, step in enumerate(plan["steps"], start=1):
                previous = self._get_step_checkpoint(task_id, index)
                if not previous or previous.get("status") not in {"running", "interrupted"}:
                    continue
                if previous.get("status") == "running":
                    checkpoint = dict(previous)
                    checkpoint.update({
                        "status": "interrupted",
                        "interrupted_at": datetime.now(timezone.utc).isoformat(),
                        "message": (
                            "Процесс завершился во время шага. Результат действия неизвестен; "
                            "автоматический повтор запрещён до явного решения пользователя."
                        ),
                    })
                    self.db.save_task_checkpoint(
                        task_id, f"{self.STEP_CHECKPOINT_PREFIX}{index}", checkpoint,
                    )
                    self._emit("agent_plan.step_interrupted", task_id, {
                        "step": index, "tool": step["tool"],
                    }, "high")
                interrupted.append(index)
            return interrupted


    def resolve_interrupted_step(
        self, task_id: str, step_index: int, resolution: str,
    ) -> dict[str, Any]:
        """Resolve an ambiguous in-flight step only after explicit user review."""
        with self._execution_lock:
            task = self.db.get_agent_task(task_id)
            if not task:
                raise ValueError("План не найден.")
            if task["status"] != "waiting_resource":
                raise ValueError("Разрешить прерванный шаг можно только у плана, ожидающего возобновления.")
            if isinstance(step_index, bool) or not isinstance(step_index, int):
                raise ValueError("Номер шага должен быть целым числом.")
            plan = self._get_plan_checkpoint(task_id)
            if not 1 <= step_index <= len(plan["steps"]):
                raise ValueError("Номер шага выходит за границы плана.")
            if not isinstance(resolution, str) or resolution not in {"retry", "mark_completed"}:
                raise ValueError("resolution должен быть retry или mark_completed.")
            step = plan["steps"][step_index - 1]
            previous = self._get_step_checkpoint(task_id, step_index)
            if not previous or previous.get("status") != "interrupted":
                raise ValueError("Указанный шаг не находится в состоянии interrupted.")
            checkpoint = {
                "status": "pending" if resolution == "retry" else "completed",
                "tool": step["tool"],
                "label": step.get("label", ""),
                "resolution": resolution,
                "reconciled_by_user": True,
                "resolved_at": datetime.now(timezone.utc).isoformat(),
                **({"attempt_id": str(uuid4())} if resolution == "retry" else {}),
            }
            if resolution == "mark_completed":
                checkpoint["result"] = {"reconciled_by_user": True}
            self.db.save_task_checkpoint(
                task_id, f"{self.STEP_CHECKPOINT_PREFIX}{step_index}", checkpoint,
            )
            self._emit("agent_plan.step_reconciled", task_id, {
                "step": step_index, "tool": step["tool"], "resolution": resolution,
            }, "high")
            return {
                "status": "resolved", "task_id": task_id, "step": step_index,
                "tool": step["tool"], "resolution": resolution,
                "message": "Состояние шага обновлено по решению пользователя. План можно продолжить.",
            }

    def _execute_plan_locked(
        self, task_id: str, *, max_steps: int | None = None,
        cancel_event: threading.Event | None = None,
        pause_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        plan = self._get_plan_checkpoint(task_id)
        task = self.db.get_agent_task(task_id)
        if not task:
            raise ValueError("План не найден.")
        if task["status"] == "completed":
            return {"status": "completed", "task_id": task_id, "completed_steps": len(plan["steps"])}
        if task["status"] in {"cancelled", "failed"}:
            raise ValueError(f"План нельзя продолжить из статуса «{task['status']}».")

        # A crash after the "running" checkpoint leaves the side effect ambiguous.
        # Never repeat it automatically: pause for inspection and an explicit resolution.
        for index, step in enumerate(plan["steps"], start=1):
            previous = self._get_step_checkpoint(task_id, index)
            if not previous or previous.get("status") not in {"running", "interrupted"}:
                continue
            if previous.get("status") == "running":
                if task["status"] == "running":
                    self.task_engine.set_waiting_resource(task_id)
                elif task["status"] != "waiting_resource":
                    raise ValueError("Состояние плана и контрольной точки противоречиво; требуется ручная проверка.")
                interrupted = dict(previous)
                interrupted.update({
                    "status": "interrupted",
                    "interrupted_at": datetime.now(timezone.utc).isoformat(),
                    "message": "Процесс завершился во время шага. Результат действия неизвестен; автоматический повтор запрещён.",
                })
                self.db.save_task_checkpoint(
                    task_id, f"{self.STEP_CHECKPOINT_PREFIX}{index}", interrupted,
                )
                self._emit("agent_plan.step_interrupted", task_id, {
                    "step": index, "tool": step["tool"],
                }, "high")
            return {
                "status": "interrupted", "task_id": task_id, "interrupted_step": index,
                "tool": step["tool"],
                "message": "Шаг был прерван. Проверь его результат и явно выбери: отметить выполненным или разрешить повтор.",
            }

        # The task may have crashed before the first step checkpoint or after all
        # step checkpoints were saved but before the task itself was completed.
        if task["status"] == "running":
            self.task_engine.set_waiting_resource(task_id)
        self.task_engine.start_agent_task(task_id)
        correlation_id = plan["plan_id"]
        limit = len(plan["steps"]) if max_steps is None else max(1, min(int(max_steps), self.MAX_STEPS))
        completed_now = 0
        self._emit("agent_plan.started", task_id, {"plan_id": plan["plan_id"]})
        for index, step in enumerate(plan["steps"], start=1):
            previous = self._get_step_checkpoint(task_id, index)
            if previous and previous.get("status") == "completed":
                continue
            if cancel_event is not None and cancel_event.is_set():
                self.task_engine.cancel_agent_task(task_id)
                self._emit("agent_plan.cancelled", task_id, {"next_step": index}, "high")
                return {
                    "status": "cancelled", "task_id": task_id,
                    "completed_steps": completed_now, "next_step": index,
                }
            if pause_event is not None and pause_event.is_set():
                self.task_engine.set_waiting_resource(task_id)
                self._emit("agent_plan.paused_for_shutdown", task_id, {"next_step": index}, "high")
                return {
                    "status": "paused", "task_id": task_id,
                    "completed_steps": completed_now, "next_step": index,
                    "message": "Остановлено на безопасной границе для завершения приложения.",
                }
            if completed_now >= limit:
                self.task_engine.set_waiting_resource(task_id)
                return {"status": "paused", "task_id": task_id, "completed_steps": completed_now,
                        "next_step": index, "message": "Достигнут лимит шагов за один запуск."}
            attempt_id = str(previous.get("attempt_id") or uuid4()) if previous else str(uuid4())
            self.task_engine.save_checkpoint(task_id, f"{self.STEP_CHECKPOINT_PREFIX}{index}", {
                "status": "running", "tool": step["tool"], "label": step.get("label", ""),
                "attempt_id": attempt_id,
            })
            self._emit("agent_plan.step_started", task_id, {"step": index, "tool": step["tool"]})
            try:
                # Each plan step gets a distinct idempotency scope. Identical calls
                # in two different steps must not collapse into one cached result.
                result = self.tools.execute(
                    step["tool"], step["arguments"],
                    correlation_id=f"{correlation_id}:step:{index}:{attempt_id}", call_index=index,
                )
            except (ToolExecutionError, ValueError, TypeError) as exc:
                self.task_engine.save_checkpoint(task_id, f"{self.STEP_CHECKPOINT_PREFIX}{index}", {
                    "status": "failed", "tool": step["tool"], "error": str(exc), "attempt_id": attempt_id,
                })
                if cancel_event is not None and cancel_event.is_set():
                    self.task_engine.cancel_agent_task(task_id)
                    self._emit("agent_plan.cancelled", task_id, {
                        "next_step": index, "failed_step": index,
                        "reason": "cancellation_requested_during_tool_failure",
                    }, "high")
                    return {
                        "status": "cancelled", "task_id": task_id,
                        "failed_step": index, "error": str(exc),
                        "message": "Инструмент завершился с явной ошибкой; дальнейшие шаги и повторы отменены.",
                    }
                self.task_engine.fail_agent_task(task_id, str(exc))
                self._emit("agent_plan.step_failed", task_id, {"step": index, "error": str(exc)}, "high")
                return {"status": "failed", "task_id": task_id, "failed_step": index, "error": str(exc)}
            except Exception as exc:
                # An unexpected handler/transport exception may happen after an
                # external side effect. Preserve the running attempt as ambiguous;
                # never turn this into an ordinary failed step that can be retried.
                self.task_engine.set_waiting_resource(task_id)
                self.task_engine.save_checkpoint(task_id, f"{self.STEP_CHECKPOINT_PREFIX}{index}", {
                    "status": "interrupted", "tool": step["tool"],
                    "error": str(exc), "attempt_id": attempt_id,
                    "interrupted_at": datetime.now(timezone.utc).isoformat(),
                    "message": "Инструмент завершился с неожиданной ошибкой. Внешнее действие могло произойти; автоматический повтор запрещён до проверки.",
                })
                self._emit("agent_plan.step_interrupted", task_id, {
                    "step": index, "tool": step["tool"], "error": str(exc),
                    "reason": "unexpected_dispatch_exception",
                }, "high")
                return {
                    "status": "interrupted", "task_id": task_id,
                    "interrupted_step": index, "tool": step["tool"],
                    "message": "Неожиданная ошибка при выполнении инструмента; требуется ручная сверка результата перед повтором.",
                }

            if result.get("status") == "approval_required":
                if cancel_event is not None and cancel_event.is_set():
                    self.task_engine.save_checkpoint(task_id, f"{self.STEP_CHECKPOINT_PREFIX}{index}", {
                        "status": "cancelled", "tool": step["tool"], "attempt_id": attempt_id,
                    })
                    self.task_engine.cancel_agent_task(task_id)
                    self._emit("agent_plan.cancelled", task_id, {"next_step": index}, "high")
                    return {"status": "cancelled", "task_id": task_id, "next_step": index}
                self.task_engine.save_checkpoint(task_id, f"{self.STEP_CHECKPOINT_PREFIX}{index}", {
                    "status": "waiting_approval", "tool": step["tool"], "attempt_id": attempt_id,
                    "approval_id": result.get("approval_id"), "message": result.get("message", ""),
                })
                self.task_engine.set_waiting_approval(task_id)
                self._emit("agent_plan.waiting_approval", task_id, {
                    "step": index, "tool": step["tool"], "approval_id": result.get("approval_id"),
                }, "high")
                return {"status": "waiting_approval", "task_id": task_id, "step": index,
                        "approval_id": result.get("approval_id"), "message": result.get("message", "")}

            if result.get("success") is False:
                error = str(result.get("message") or result.get("error") or "Инструмент сообщил, что действие не выполнено.")
                self.task_engine.save_checkpoint(task_id, f"{self.STEP_CHECKPOINT_PREFIX}{index}", {
                    "status": "failed", "tool": step["tool"], "error": error, "result": result, "attempt_id": attempt_id,
                })
                if cancel_event is not None and cancel_event.is_set():
                    self.task_engine.cancel_agent_task(task_id)
                    self._emit("agent_plan.cancelled", task_id, {
                        "next_step": index, "failed_step": index,
                        "reason": "cancellation_requested_during_tool_failure",
                    }, "high")
                    return {
                        "status": "cancelled", "task_id": task_id,
                        "failed_step": index, "error": error,
                        "message": "Инструмент сообщил об ошибке; дальнейшие шаги и повторы отменены.",
                    }
                self.task_engine.fail_agent_task(task_id, error)
                self._emit("agent_plan.step_failed", task_id, {"step": index, "error": error}, "high")
                return {"status": "failed", "task_id": task_id, "failed_step": index, "error": error}

            self.task_engine.save_checkpoint(task_id, f"{self.STEP_CHECKPOINT_PREFIX}{index}", {
                "status": "completed", "tool": step["tool"], "result": result, "attempt_id": attempt_id,
            })
            completed_now += 1
            self._emit("agent_plan.step_completed", task_id, {"step": index, "tool": step["tool"]})
            # Cancellation requested while the tool was in flight cannot undo
            # its side effect. Persist the completed step, then stop the plan
            # before dispatching another step (including when this was final).
            if cancel_event is not None and cancel_event.is_set():
                self.task_engine.cancel_agent_task(task_id)
                self._emit("agent_plan.cancelled", task_id, {
                    "next_step": index + 1, "completed_step": index,
                    "reason": "cancellation_requested_during_tool_execution",
                }, "high")
                return {
                    "status": "cancelled", "task_id": task_id,
                    "completed_steps": completed_now, "next_step": index + 1,
                    "completed_step": index,
                    "message": "Текущий инструмент завершился и сохранён; дальнейшие шаги отменены.",
                }

        # Linearize completion against cancel(): whichever acquires the
        # dispatcher lock first determines whether the task completes or cancels.
        if not self.dispatcher.complete_if_not_cancelled(task_id, cancel_event):
            self.task_engine.cancel_agent_task(task_id)
            self._emit("agent_plan.cancelled", task_id, {
                "completed_steps": completed_now,
                "reason": "cancellation_requested_at_completion_gate",
            }, "high")
            return {
                "status": "cancelled", "task_id": task_id,
                "completed_steps": completed_now,
                "message": "Отмена поступила до фиксации завершения; план остановлен.",
            }
        self._emit("agent_plan.completed", task_id, {"plan_id": plan["plan_id"]})
        return {"status": "completed", "task_id": task_id, "completed_steps": len(plan["steps"])}


    def _get_plan_checkpoint(self, task_id: str) -> dict[str, Any]:
        for item in self.db.get_task_checkpoints(task_id):
            if item["key"] == self.PLAN_CHECKPOINT:
                data = item["data"]
                if data.get("schema_version") != 1:
                    raise ValueError("Версия сохранённого плана не поддерживается.")
                self.validate_steps(data.get("steps", []))
                return data
        raise ValueError("У задачи нет сохранённого плана агента.")

    def _get_step_checkpoint(self, task_id: str, index: int) -> dict[str, Any] | None:
        key = f"{self.STEP_CHECKPOINT_PREFIX}{index}"
        for item in self.db.get_task_checkpoints(task_id):
            if item["key"] == key:
                return item["data"]
        return None

    def _emit(self, event_type: str, task_id: str, payload: dict[str, Any], priority: str = "normal") -> None:
        self.event_bus.publish(AppEvent(event_type, "agent_orchestrator", {"task_id": task_id, **payload}, priority))
