from dataclasses import FrozenInstanceError

import pytest

from app.core.tool_domains.contracts import (
    ToolCall,
    ToolContext,
    ToolDomain,
    ToolHandler,
)


class FakeHandler:
    def execute(self, arguments, context):
        return {"success": True, "value": arguments["value"], "call": context.call_index}


class FakeDomain:
    def __init__(self):
        self._handler = FakeHandler()

    def definitions(self):
        return ({"type": "function", "function": {"name": "example"}},)

    def handlers(self):
        return {"example": self._handler}


def test_tool_call_carries_invocation_identity_and_arguments():
    call = ToolCall(
        name="example",
        arguments={"value": 42},
        correlation_id="corr-1",
        call_index=3,
    )

    assert call.name == "example"
    assert call.arguments["value"] == 42
    assert call.correlation_id == "corr-1"
    assert call.call_index == 3


def test_tool_call_is_frozen():
    call = ToolCall("example", {}, "corr-1", 1)

    with pytest.raises(FrozenInstanceError):
        call.name = "other"


def test_tool_context_contains_only_invocation_scoped_capabilities():
    context = ToolContext(
        correlation_id="corr-2",
        call_index=4,
        call_fingerprint="fingerprint",
        deadline_monotonic=123.5,
    )

    assert context.correlation_id == "corr-2"
    assert context.call_index == 4
    assert context.call_fingerprint == "fingerprint"
    assert context.deadline_monotonic == 123.5
    assert context.cancellation is None
    assert context.events is None
    assert not hasattr(context, "security_manager")
    assert not hasattr(context, "database")
    assert not hasattr(context, "approval_store")


def test_tool_context_is_frozen():
    context = ToolContext("corr-3", 1, "fingerprint")

    with pytest.raises(FrozenInstanceError):
        context.call_index = 2


def test_domain_contract_exposes_ordered_definitions_and_explicit_handlers():
    domain: ToolDomain = FakeDomain()

    definitions = domain.definitions()
    handlers = domain.handlers()

    assert [item["function"]["name"] for item in definitions] == ["example"]
    assert set(handlers) == {"example"}
    assert callable(getattr(handlers["example"], "execute", None))


def test_handler_receives_arguments_and_invocation_context():
    handler: ToolHandler = FakeHandler()
    context = ToolContext("corr-4", 7, "fingerprint")

    result = handler.execute({"value": "ok"}, context)

    assert result == {"success": True, "value": "ok", "call": 7}
