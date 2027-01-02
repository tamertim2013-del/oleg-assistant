from __future__ import annotations

import hashlib
import json
from typing import Any, Callable

from app.core.event_bus import AppEvent


class ToolExecutionError(ValueError):
    """Raised when a tool invocation violates its execution contract."""


class ToolExecutionGateway:
    """Central policy, authorization, idempotency, audit and result-cache boundary.

    Providers are resolved for every call so replacing the live SecurityManager,
    EventBus, SkillRegistry, schema allow-list or completed-call cache remains
    observable without rebuilding ToolRegistry.
    """

    def __init__(
        self,
        *,
        schemas_provider: Callable[[], list[dict[str, Any]]],
        security_provider: Callable[[], Any],
        event_bus_provider: Callable[[], Any],
        skill_registry_provider: Callable[[], Any],
        completed_calls_provider: Callable[[], dict[str, dict[str, Any]]],
        non_cacheable_tools_provider: Callable[[], set[str] | frozenset[str]],
        dispatch: Callable[..., dict[str, Any]],
    ) -> None:
        self._schemas_provider = schemas_provider
        self._security_provider = security_provider
        self._event_bus_provider = event_bus_provider
        self._skill_registry_provider = skill_registry_provider
        self._completed_calls_provider = completed_calls_provider
        self._non_cacheable_tools_provider = non_cacheable_tools_provider
        self._dispatch = dispatch

    def execute(
        self, name: str, arguments: dict[str, Any], *,
        correlation_id: str, call_index: int,
    ) -> dict[str, Any]:
        if not isinstance(arguments, dict):
            raise ToolExecutionError("Аргументы инструмента должны быть объектом.")
        if not isinstance(correlation_id, str) or not correlation_id.strip() or len(correlation_id) > 256:
            raise ToolExecutionError("Идентификатор корреляции должен быть непустой строкой длиной не более 256 символов.")
        if isinstance(call_index, bool) or not isinstance(call_index, int) or call_index < 0:
            raise ToolExecutionError("Индекс вызова инструмента должен быть неотрицательным целым числом.")

        security = self._security_provider()
        allowed_names = {
            item["function"]["name"] for item in self._schemas_provider()
        }
        if name not in allowed_names:
            security.record_audit(
                "tool_invocation", name, "dangerous", "denied",
                "Инструмент отсутствует в локальном allow-list.", correlation_id,
                {"argument_keys": sorted(str(key) for key in arguments)},
            )
            raise ToolExecutionError(f"Инструмент «{name}» не зарегистрирован.")

        skill_registry = self._skill_registry_provider()
        extension_name = skill_registry.skill_for_tool(name)
        if extension_name and not skill_registry.is_enabled(extension_name):
            reason = f"Расширение «{extension_name}» отключено в каталоге Skills & Plugins."
            security.record_audit(
                "tool_invocation", name, "sensitive", "denied", reason,
                correlation_id, {"extension": extension_name},
            )
            raise ToolExecutionError(reason)

        authorization = security.authorize_tool(name, arguments, correlation_id)
        authorization_status = getattr(authorization, "status", None)
        if authorization_status == "denied":
            raise ToolExecutionError(
                getattr(authorization, "reason", "") or "Доступ запрещён политикой безопасности."
            )
        if authorization_status == "approval_required":
            self._event_bus_provider().publish(AppEvent(
                "security.approval_required", "tool_registry",
                {
                    "approval_id": getattr(authorization, "approval_id", None),
                    "tool": name,
                    "risk_level": getattr(authorization, "risk_level", "dangerous"),
                },
                "high", correlation_id=correlation_id,
            ))
            return {
                "success": False, "status": "approval_required",
                "approval_id": getattr(authorization, "approval_id", None),
                "message": "Действие не выполнено: ожидается подтверждение пользователя в разделе «Безопасность».",
            }
        if authorization_status != "allowed":
            reason = "SecurityManager вернул неизвестное решение; выполнение инструмента запрещено."
            security.record_audit(
                "tool_invocation", name, "dangerous", "denied", reason,
                correlation_id, {"authorization_status": str(authorization_status)},
            )
            raise ToolExecutionError(reason)

        canonical_args = json.dumps(
            arguments, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        )
        call_fingerprint = hashlib.sha256(
            f"{correlation_id}:{call_index}:{name}:{canonical_args}".encode("utf-8")
        ).hexdigest()
        completed_calls = self._completed_calls_provider()
        if call_fingerprint in completed_calls:
            return dict(completed_calls[call_fingerprint])

        result = self._dispatch(
            name, arguments, correlation_id=correlation_id,
            call_index=call_index, call_fingerprint=call_fingerprint,
        )
        if not isinstance(result, dict):
            raise ToolExecutionError("Обработчик инструмента должен вернуть объект результата.")

        result_status = str(result.get("status") or "")
        if result_status in {"waiting_approval", "approval_required", "paused", "waiting_resource"}:
            audit_decision = result_status
        else:
            audit_decision = "completed" if result.get("success", True) is not False else "failed"
        audit_reason = (
            "Инструмент завершился успешно."
            if audit_decision == "completed"
            else f"Инструмент завершился со статусом {audit_decision}."
        )
        security.record_audit(
            "tool_executed", name, getattr(authorization, "risk_level", "safe"),
            audit_decision, audit_reason, correlation_id,
            {"argument_keys": sorted(str(key) for key in arguments)},
        )
        # Only terminal successful, replay-safe results enter the cache.
        if audit_decision == "completed" and name not in self._non_cacheable_tools_provider():
            if len(completed_calls) >= 256:
                completed_calls.pop(next(iter(completed_calls)))
            completed_calls[call_fingerprint] = dict(result)
        return result
