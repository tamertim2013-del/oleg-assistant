from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from app.core.security import AuthorizationDecision


WORKER_API_VERSION = "1.0"
DEFAULT_MAX_REQUEST_BYTES = 1024 * 1024
DEFAULT_MAX_RESPONSE_BYTES = 1024 * 1024


class WorkerInvocationError(RuntimeError):
    """A worker call was rejected or failed before a trusted result was returned."""


@dataclass(frozen=True, slots=True)
class WorkerCall:
    worker: str
    capability: str
    arguments: dict[str, Any] = field(default_factory=dict)
    request_id: str = field(default_factory=lambda: str(uuid4()))
    correlation_id: str = ""
    idempotency_key: str | None = None

    def __post_init__(self) -> None:
        if not self.worker or len(self.worker) > 96:
            raise ValueError("Worker name must contain 1..96 characters.")
        if not self.capability or len(self.capability) > 128:
            raise ValueError("Capability must contain 1..128 characters.")
        if not self.request_id or len(self.request_id) > 128:
            raise ValueError("Request ID must contain 1..128 characters.")
        if len(self.correlation_id) > 128:
            raise ValueError("Correlation ID must not exceed 128 characters.")
        if self.idempotency_key is not None and (
            not self.idempotency_key or len(self.idempotency_key) > 255
        ):
            raise ValueError("Idempotency key must contain 1..255 characters.")
        if not isinstance(self.arguments, dict):
            raise TypeError("Worker arguments must be a JSON object.")
        try:
            json.dumps(self.arguments, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("Worker arguments must contain finite JSON values only.") from exc


@dataclass(frozen=True, slots=True)
class WorkerResponse:
    request_id: str
    worker: str
    capability: str
    result: dict[str, Any]
    api_version: str = WORKER_API_VERSION


class WorkerGateway:
    """In-process gateway enforcing authorization, capability and payload boundaries.

    The gateway is deliberately transport-neutral. The first adapter is an
    in-process Python engine; a process/MCP transport can implement the same
    invoke contract later without changing ToolRegistry's public tool schemas.
    """

    def __init__(
        self,
        engine_manager: Any,
        *,
        max_request_bytes: int = DEFAULT_MAX_REQUEST_BYTES,
        max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
    ) -> None:
        if max_request_bytes < 1 or max_response_bytes < 1:
            raise ValueError("Worker payload limits must be positive.")
        self._engine_manager = engine_manager
        self._max_request_bytes = max_request_bytes
        self._max_response_bytes = max_response_bytes

    def invoke(self, call: WorkerCall, *, authorization: Any) -> WorkerResponse:
        if not isinstance(authorization, AuthorizationDecision) or authorization.status != "allowed":
            raise WorkerInvocationError("Worker invocation requires an allowed Core authorization decision.")

        try:
            payload = json.dumps(
                call.arguments, ensure_ascii=False, separators=(",", ":"), allow_nan=False,
            ).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise WorkerInvocationError("Worker arguments are not valid JSON.") from exc
        if len(payload) > self._max_request_bytes:
            raise WorkerInvocationError("Worker request exceeds the configured payload limit.")

        try:
            worker = self._engine_manager.get_engine(call.worker)
        except (KeyError, LookupError) as exc:
            raise WorkerInvocationError(f"Worker is not registered: {call.worker}") from exc

        manifest = worker.manifest
        if call.capability not in manifest.capabilities:
            raise WorkerInvocationError(
                f"Worker '{call.worker}' does not declare capability '{call.capability}'."
            )
        invoke = getattr(worker, "invoke", None)
        if not callable(invoke):
            raise WorkerInvocationError(f"Worker '{call.worker}' does not implement the invocation contract.")

        try:
            invoke_kwargs = {
                "request_id": call.request_id,
                "correlation_id": call.correlation_id,
            }
            declared_idempotency = manifest.metadata.get("idempotency_capabilities", ())
            if (
                call.idempotency_key is not None
                and isinstance(declared_idempotency, (list, tuple, set))
                and call.capability in declared_idempotency
            ):
                invoke_kwargs["idempotency_key"] = call.idempotency_key
            result = invoke(call.capability, dict(call.arguments), **invoke_kwargs)
        except Exception as exc:
            raise WorkerInvocationError(f"{type(exc).__name__}: {str(exc)[:500]}") from exc

        if not isinstance(result, dict):
            raise WorkerInvocationError("Worker result must be a JSON object.")
        try:
            response_payload = json.dumps(
                result, ensure_ascii=False, separators=(",", ":"), allow_nan=False,
            ).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise WorkerInvocationError("Worker returned a non-JSON result.") from exc
        if len(response_payload) > self._max_response_bytes:
            raise WorkerInvocationError("Worker response exceeds the configured payload limit.")

        return WorkerResponse(
            request_id=call.request_id,
            worker=call.worker,
            capability=call.capability,
            result=result,
        )
