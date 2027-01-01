from __future__ import annotations

from typing import Any


class ShutdownCoordinator:
    """Tear down shared resources only after workers and engines have stopped.

    The coordinator does not own scheduling or permissions. It sequences the
    existing dispatcher, EngineManager and ToolRegistry during application exit.
    """

    def __init__(self, dispatcher: Any, engine_manager: Any, tool_registry: Any, *, supervisors: tuple[Any, ...] = ()) -> None:
        self.dispatcher = dispatcher
        self.engine_manager = engine_manager
        self.tool_registry = tool_registry
        self.supervisors = tuple(item for item in supervisors if item is not None)

    def shutdown(self, timeout: float = 2.0) -> dict[str, Any]:
        timeout = max(0.0, min(float(timeout), 60.0))
        # Stop schedulers/monitors before the dispatcher so no supervisor can
        # enqueue new work while worker shutdown is in progress.
        for index, supervisor in enumerate(self.supervisors):
            try:
                stop = getattr(supervisor, "stop", None)
                stopped = True if not callable(stop) else bool(stop(timeout=timeout))
            except Exception as exc:
                return {
                    "ready": False,
                    "stage": "supervisor",
                    "supervisor_index": index,
                    "error": f"{type(exc).__name__}: {exc}"[:500],
                }
            if not stopped:
                return {
                    "ready": False,
                    "stage": "supervisor",
                    "supervisor_index": index,
                    "message": "A runtime supervisor is still active; dependent resources were not closed.",
                }

        try:
            dispatcher_stopped = bool(self.dispatcher.stop(timeout=timeout))
        except Exception as exc:
            return {
                "ready": False,
                "stage": "dispatcher",
                "error": f"{type(exc).__name__}: {exc}"[:500],
            }
        if not dispatcher_stopped:
            return {
                "ready": False,
                "stage": "dispatcher",
                "message": "Agent workers are still active; dependent resources were not closed.",
            }

        try:
            engine_results = self.engine_manager.stop_all(timeout=timeout)
        except Exception as exc:
            return {
                "ready": False,
                "stage": "engines",
                "error": f"{type(exc).__name__}: {exc}"[:500],
            }
        pending = [name for name, stopped in engine_results.items() if not stopped]
        if pending:
            return {
                "ready": False,
                "stage": "engines",
                "pending_engines": pending,
                "message": "One or more engines are still stopping or failed; dependent resources were not closed.",
            }

        try:
            self.tool_registry.shutdown()
        except Exception as exc:
            return {
                "ready": False,
                "stage": "tool_registry",
                "error": f"{type(exc).__name__}: {exc}"[:500],
            }
        return {"ready": True, "stage": "complete", "engines": engine_results}
