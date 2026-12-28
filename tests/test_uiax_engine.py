from __future__ import annotations

from pathlib import Path
import pytest

from app.skills.desktop_agent.uiax_engine import UIAX_ALLOWED_TOOLS, UIAXEngine, UIAXEngineError


class FakeClient:
    def __init__(self, executable, **kwargs):
        self.executable, self.kwargs = executable, kwargs
        self.pid, self.calls, self.closed = None, [], False

    def start(self):
        self.pid = 123
        return {"success": True, "server_info": {"name": "uia-x"}, "protocol_version": "2024-11-05"}

    def list_tools(self):
        names = ["process_list", "select_window", "uia_inspect", "uia_get_text",
                 "uia_invoke", "uia_set_value", "uia_send_keys", "uia_legacy_invoke",
                 "uia_mouse_click", "untrusted_extra_tool"]
        return [{"name": name, "inputSchema": {"type": "object"}} for name in names]

    def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        return {"content": [{"type": "text", "text": "ok"}]}

    def close(self):
        self.closed, self.pid = True, None


def make_engine(tmp_path: Path):
    clients = []
    def factory(executable, **kwargs):
        client = FakeClient(executable, **kwargs)
        clients.append(client)
        return client
    return UIAXEngine(python_executable=tmp_path / "python.exe", working_directory=tmp_path,
                      client_factory=factory), clients


def test_engine_starts_and_exposes_only_allowlisted_tools(tmp_path):
    engine, clients = make_engine(tmp_path)
    result = engine.start()
    assert result["success"] is True
    assert set(engine.health()["tool_names"]) == UIAX_ALLOWED_TOOLS
    assert "untrusted_extra_tool" not in engine.health()["tool_names"]
    assert clients[0].kwargs["env"]["UIAX_AUTH"] == "none"
    assert clients[0].kwargs["env"]["UIAX_BACKEND"] == "real"
    engine.stop()


def test_read_only_tool_can_be_called_without_mutation_approval(tmp_path):
    engine, clients = make_engine(tmp_path)
    result = engine.call_tool("uia_inspect", {"target": {}})
    assert result["content"][0]["text"] == "ok"
    assert clients[0].calls == [("uia_inspect", {"target": {}})]
    engine.stop()


@pytest.mark.parametrize("name", ["uia_invoke", "uia_set_value", "uia_send_keys", "uia_mouse_click"])
def test_mutating_tools_require_explicit_approval(tmp_path, name):
    engine, _ = make_engine(tmp_path)
    with pytest.raises(PermissionError):
        engine.call_tool(name, {})
    engine.stop()


def test_approved_mutating_tool_is_dispatched(tmp_path):
    engine, clients = make_engine(tmp_path)
    engine.call_tool("uia_invoke", {"target": {"by": "name", "value": "Save"}}, authorized=True)
    assert clients[0].calls[0][0] == "uia_invoke"
    engine.stop()


def test_unknown_tool_is_rejected_even_when_authorized(tmp_path):
    engine, _ = make_engine(tmp_path)
    with pytest.raises(UIAXEngineError):
        engine.call_tool("delete_everything", {}, authorized=True)
    engine.stop()


def test_stop_closes_child_process(tmp_path):
    engine, clients = make_engine(tmp_path)
    engine.start()
    engine.stop()
    assert clients[0].closed is True
    assert engine.health()["running"] is False
