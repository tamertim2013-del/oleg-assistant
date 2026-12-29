from oleg_core import ActionRisk, PolicyEngine, PolicyRequest, ToolSpec

def test_policy_rejects_non_positive_tool_timeout():
    tool = ToolSpec("read_file", "Read a file", "fs.read", ActionRisk.READ, timeout_seconds=0)
    verdict = PolicyEngine().evaluate(PolicyRequest(tool, frozenset({"fs.read"})))
    assert not verdict.allowed
    assert not verdict.requires_approval
    assert "timeout" in verdict.reason.lower()
