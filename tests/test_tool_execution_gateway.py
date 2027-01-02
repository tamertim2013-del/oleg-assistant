from types import SimpleNamespace

import pytest

from app.core.tool_execution_gateway import ToolExecutionError, ToolExecutionGateway


class FakeSecurity:
    def __init__(self, status="allowed"):
        self.status = status
        self.audit = []

    def authorize_tool(self, name, arguments, correlation_id):
        return SimpleNamespace(
            status=self.status,
            approval_id="approval-1",
            risk_level="dangerous" if self.status == "approval_required" else "safe",
            reason="denied by test",
        )

    def record_audit(self, *args, **kwargs):
        self.audit.append((args, kwargs))


class FakeEventBus:
    def __init__(self):
        self.events = []

    def publish(self, event):
        self.events.append(event)


class FakeSkillRegistry:
    def skill_for_tool(self, name):
        return None

    def is_enabled(self, name):
        return True


def make_gateway():
    schemas = [
        {"function": {"name": "run"}},
        {"function": {"name": "observe"}},
    ]
    security = FakeSecurity()
    bus = FakeEventBus()
    skill_registry = FakeSkillRegistry()
    cache = {}
    calls = []

    def dispatch(name, arguments, *, correlation_id, call_index, call_fingerprint):
        calls.append((name, dict(arguments), correlation_id, call_index, call_fingerprint))
        return {"success": True, "sequence": len(calls)}

    gateway = ToolExecutionGateway(
        schemas_provider=lambda: schemas,
        security_provider=lambda: security,
        event_bus_provider=lambda: bus,
        skill_registry_provider=lambda: skill_registry,
        completed_calls_provider=lambda: cache,
        non_cacheable_tools_provider=lambda: {"observe"},
        dispatch=dispatch,
    )
    return gateway, schemas, security, bus, cache, calls


@pytest.mark.parametrize(
    ("correlation_id", "call_index"),
    [
        ("", 0), ("   ", 0), (None, 0), (7, 0), ("x" * 257, 0),
        ("valid", -1), ("valid", True), ("valid", 1.5), ("valid", "1"),
    ],
)
def test_gateway_rejects_invalid_call_identity_before_dispatch(correlation_id, call_index):
    gateway, _schemas, _security, _bus, _cache, calls = make_gateway()
    with pytest.raises(ToolExecutionError):
        gateway.execute("run", {}, correlation_id=correlation_id, call_index=call_index)
    assert calls == []


def test_gateway_unknown_authorization_status_is_default_deny_before_dispatch():
    gateway, _schemas, security, _bus, _cache, calls = make_gateway()
    security.status = "indeterminate"
    with pytest.raises(ToolExecutionError, match="неизвестное решение"):
        gateway.execute("run", {}, correlation_id="gateway-unknown", call_index=0)
    assert calls == []
    assert any(args[3] == "denied" for args, _kwargs in security.audit)


def test_gateway_pending_approval_publishes_event_without_dispatch():
    gateway, _schemas, security, bus, _cache, calls = make_gateway()
    security.status = "approval_required"
    result = gateway.execute("run", {}, correlation_id="gateway-approval", call_index=0)
    assert result["status"] == "approval_required"
    assert calls == []
    assert len(bus.events) == 1
    assert bus.events[0].event_type == "security.approval_required"


def test_gateway_caches_only_successful_terminal_replay_safe_results():
    gateway, _schemas, _security, _bus, cache, calls = make_gateway()
    first = gateway.execute("run", {"value": 1}, correlation_id="cache", call_index=0)
    second = gateway.execute("run", {"value": 1}, correlation_id="cache", call_index=0)
    assert first == second
    assert len(calls) == 1

    gateway.execute("observe", {}, correlation_id="cache", call_index=1)
    gateway.execute("observe", {}, correlation_id="cache", call_index=1)
    assert len(calls) == 3

    outcomes = iter([
        {"success": False, "status": "waiting_resource"},
        {"success": True, "status": "completed"},
    ])
    gateway._dispatch = lambda *args, **kwargs: next(outcomes)
    failed = gateway.execute("run", {}, correlation_id="retry", call_index=0)
    recovered = gateway.execute("run", {}, correlation_id="retry", call_index=0)
    assert failed["status"] == "waiting_resource"
    assert recovered["status"] == "completed"
    assert len(cache) == 2


def test_gateway_uses_live_schema_and_security_providers():
    gateway, schemas, security, _bus, _cache, calls = make_gateway()
    schemas[:] = [{"function": {"name": "observe"}}]
    with pytest.raises(ToolExecutionError, match="не зарегистрирован"):
        gateway.execute("run", {}, correlation_id="live-schema", call_index=0)
    assert calls == []

    schemas[:] = [{"function": {"name": "run"}}]
    security.status = "denied"
    with pytest.raises(ToolExecutionError, match="denied by test"):
        gateway.execute("run", {}, correlation_id="live-security", call_index=0)
    assert calls == []
