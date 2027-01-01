from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app.core.engine_contracts import EngineManifest
from app.core.security import AuthorizationDecision
from app.core.worker_contracts import (
    WorkerCall,
    WorkerGateway,
    WorkerInvocationError,
)
from app.skills.video_agent.runtime import VideoAgentEngine


class _FakeWorker:
    def __init__(
        self, result: dict[str, Any] | None = None,
        idempotency_capabilities: tuple[str, ...] = (),
    ) -> None:
        self.manifest = EngineManifest(
            name="fake-worker",
            version="1.0.0",
            capabilities=("demo.echo",),
            metadata={"idempotency_capabilities": idempotency_capabilities},
        )
        self.result = result if result is not None else {"echo": True}
        self.calls: list[tuple[str, dict[str, Any], str, str]] = []
        self.idempotency_keys: list[str | None] = []

    def invoke(
        self,
        capability: str,
        arguments: dict[str, Any],
        *,
        request_id: str,
        correlation_id: str,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        self.calls.append((capability, arguments, request_id, correlation_id))
        self.idempotency_keys.append(idempotency_key)
        return self.result


class _FakeEngineManager:
    def __init__(self, worker: Any) -> None:
        self.worker = worker

    def get_engine(self, name: str) -> Any:
        if name != self.worker.manifest.name:
            raise KeyError(name)
        return self.worker


def _allowed() -> AuthorizationDecision:
    return AuthorizationDecision(status="allowed", risk_level="safe", reason="test approval")


def test_worker_gateway_requires_core_authorization() -> None:
    worker = _FakeWorker()
    gateway = WorkerGateway(_FakeEngineManager(worker))
    call = WorkerCall("fake-worker", "demo.echo", {"value": 1})

    with pytest.raises(WorkerInvocationError, match="authorization decision"):
        gateway.invoke(call, authorization=AuthorizationDecision(status="approval_required", risk_level="dangerous", reason="approval pending"))

    assert worker.calls == []


def test_worker_gateway_dispatches_declared_capability_and_trace_ids() -> None:
    worker = _FakeWorker()
    gateway = WorkerGateway(_FakeEngineManager(worker))
    call = WorkerCall(
        "fake-worker",
        "demo.echo",
        {"value": "hello"},
        request_id="request-123",
        correlation_id="run-456",
    )

    response = gateway.invoke(call, authorization=_allowed())

    assert response.result == {"echo": True}
    assert response.request_id == "request-123"
    assert response.worker == "fake-worker"
    assert worker.calls == [("demo.echo", {"value": "hello"}, "request-123", "run-456")]


def test_worker_gateway_forwards_idempotency_only_for_explicitly_declared_capability() -> None:
    supported = _FakeWorker(idempotency_capabilities=("demo.echo",))
    gateway = WorkerGateway(_FakeEngineManager(supported))
    gateway.invoke(
        WorkerCall(
            "fake-worker", "demo.echo", {"value": "write"},
            idempotency_key="provider-key-123456789",
        ),
        authorization=_allowed(),
    )
    assert supported.idempotency_keys == ["provider-key-123456789"]

    unsupported = _FakeWorker()
    gateway = WorkerGateway(_FakeEngineManager(unsupported))
    gateway.invoke(
        WorkerCall(
            "fake-worker", "demo.echo", {"value": "write"},
            idempotency_key="provider-key-123456789",
        ),
        authorization=_allowed(),
    )
    assert unsupported.idempotency_keys == [None]


def test_worker_call_rejects_invalid_idempotency_key() -> None:
    with pytest.raises(ValueError, match="Idempotency key"):
        WorkerCall("fake-worker", "demo.echo", {}, idempotency_key="x" * 256)


def test_worker_gateway_rejects_undeclared_capability() -> None:
    gateway = WorkerGateway(_FakeEngineManager(_FakeWorker()))
    call = WorkerCall("fake-worker", "demo.admin", {})

    with pytest.raises(WorkerInvocationError, match="does not declare capability"):
        gateway.invoke(call, authorization=_allowed())


def test_worker_gateway_rejects_oversized_request() -> None:
    gateway = WorkerGateway(_FakeEngineManager(_FakeWorker()), max_request_bytes=8)
    call = WorkerCall("fake-worker", "demo.echo", {"value": "payload-too-large"})

    with pytest.raises(WorkerInvocationError, match="payload limit"):
        gateway.invoke(call, authorization=_allowed())


def test_worker_gateway_rejects_non_json_worker_result() -> None:
    worker = _FakeWorker({"bad": object()})
    gateway = WorkerGateway(_FakeEngineManager(worker))

    with pytest.raises(WorkerInvocationError, match="non-JSON result"):
        gateway.invoke(
            WorkerCall("fake-worker", "demo.echo", {}),
            authorization=_allowed(),
        )


def test_video_agent_invocation_uses_declared_capabilities(tmp_path: Path) -> None:
    engine = VideoAgentEngine(
        tmp_path,
        workspace_dir=tmp_path / "workspace",
        data_dir=tmp_path / "data",
    )

    created = engine.invoke(
        "video.project.create",
        {"title": "Worker contract test", "narration": "Привет"},
        request_id="video-1",
        correlation_id="run-1",
    )

    assert created["success"] is True
    assert created["project_id"]
    assert engine.manifest.capabilities
    assert "video.guide" in engine.manifest.capabilities

    with pytest.raises(ValueError, match="Unsupported Video Agent capability"):
        engine.invoke(
            "video.unlisted",
            {},
            request_id="video-2",
            correlation_id="run-1",
        )
