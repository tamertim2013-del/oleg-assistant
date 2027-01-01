import asyncio
import pytest
from oleg_core.audit_store import AuditStore
from oleg_core.models import ActionRisk, ToolSpec
from oleg_core.policy import PolicyEngine
from oleg_core.tool_broker import ToolBroker, ToolRegistry

@pytest.mark.asyncio
async def test_broker_blocks_missing_capability_and_audits(tmp_path):
    registry = ToolRegistry()
    async def handler(args, context):
        raise AssertionError("must not execute")
    registry.register(ToolSpec("read_doc", "Read document", "fs.read"), handler)
    audit = AuditStore(tmp_path / "audit.sqlite3")
    broker = ToolBroker(registry, PolicyEngine(), audit)
    result = await broker.execute("read_doc", {}, granted_capabilities=frozenset())
    assert not result.ok and not result.requires_approval
    assert audit.list_recent()[0].status == "denied"

@pytest.mark.asyncio
async def test_broker_requires_approval_before_external_side_effect(tmp_path):
    registry = ToolRegistry()
    called = False
    async def handler(args, context):
        nonlocal called
        called = True
        return "sent"
    registry.register(ToolSpec("send_mail", "Send mail", "mail.send", ActionRisk.EXTERNAL), handler)
    broker = ToolBroker(registry, PolicyEngine(), AuditStore(tmp_path / "audit.sqlite3"))
    result = await broker.execute("send_mail", {}, granted_capabilities=frozenset({"mail.send"}))
    assert not result.ok and result.requires_approval and not called
    approved = await broker.execute("send_mail", {}, granted_capabilities=frozenset({"mail.send"}), approval_granted=True)
    assert approved.ok and called

@pytest.mark.asyncio
async def test_broker_redacts_secrets_from_audit(tmp_path):
    registry = ToolRegistry()
    async def handler(args, context):
        return {"ok": True}
    registry.register(ToolSpec("inspect", "Inspect", "data.read"), handler)
    audit = AuditStore(tmp_path / "audit.sqlite3")
    broker = ToolBroker(registry, PolicyEngine(), audit)
    await broker.execute("inspect", {"api_key": "do-not-log", "nested": {"password": "hidden", "safe": 1}},
                         granted_capabilities=frozenset({"data.read"}))
    started = next(item for item in audit.list_recent() if item.status == "started")
    assert started.details["args"]["api_key"] == "[REDACTED]"
    assert started.details["args"]["nested"]["password"] == "[REDACTED]"
    assert started.details["args"]["nested"]["safe"] == 1

@pytest.mark.asyncio
async def test_broker_handles_timeout_and_handler_errors(tmp_path):
    registry = ToolRegistry()
    async def slow(args, context):
        await asyncio.sleep(0.05)
    async def broken(args, context):
        raise RuntimeError("boom")
    registry.register(ToolSpec("slow", "Slow", "test.run", timeout_seconds=0.005), slow)
    registry.register(ToolSpec("broken", "Broken", "test.run"), broken)
    broker = ToolBroker(registry, PolicyEngine(), AuditStore(tmp_path / "audit.sqlite3"))
    caps = frozenset({"test.run"})
    timed = await broker.execute("slow", {}, granted_capabilities=caps)
    failed = await broker.execute("broken", {}, granted_capabilities=caps)
    assert not timed.ok and "timed out" in timed.error
    assert not failed.ok and "RuntimeError" in failed.error

@pytest.mark.asyncio
async def test_broker_unknown_tool_is_denied(tmp_path):
    broker = ToolBroker(ToolRegistry(), PolicyEngine(), AuditStore(tmp_path / "audit.sqlite3"))
    result = await broker.execute("not_registered", {}, granted_capabilities=frozenset())
    assert not result.ok and "Unknown tool" in result.error
