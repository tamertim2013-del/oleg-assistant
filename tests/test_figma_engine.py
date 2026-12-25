from __future__ import annotations

import json
from urllib.request import urlopen

import pytest

from app.skills.figma.engine import FigmaBridgeServer, FigmaEngineError, FigmaRestClient


def test_figma_rest_client_reports_unconfigured_token(monkeypatch):
    monkeypatch.delenv("FIGMA_ACCESS_TOKEN", raising=False)
    client = FigmaRestClient()
    assert client.configured is False
    with pytest.raises(FigmaEngineError, match="FIGMA_ACCESS_TOKEN"):
        client.get_file("aBc123")


def test_figma_rest_client_rejects_invalid_file_key():
    client = FigmaRestClient(token="test-token")
    with pytest.raises(FigmaEngineError, match="Некорректный"):
        client.get_file("bad/key")


def test_figma_bridge_rejects_arbitrary_operations():
    bridge = FigmaBridgeServer(port=0)
    with pytest.raises(FigmaEngineError, match="разрешённом списке"):
        bridge.submit("run_javascript", {"code": "figma.closePlugin()"})


def test_figma_bridge_token_is_random_and_not_empty():
    first = FigmaBridgeServer()
    second = FigmaBridgeServer()
    assert first.state.token
    assert first.state.token != second.state.token


def test_figma_bridge_health_endpoint_is_loopback_only_and_responds():
    bridge = FigmaBridgeServer(port=0)
    bridge.start()
    try:
        with urlopen(f"http://127.0.0.1:{bridge.port}/health", timeout=2) as response:
            payload = json.loads(response.read().decode("utf-8"))
        assert payload["service"] == "oleg-figma-bridge"
        assert payload["status"] == "ready"
        assert bridge.host == "127.0.0.1"
    finally:
        bridge.shutdown()
