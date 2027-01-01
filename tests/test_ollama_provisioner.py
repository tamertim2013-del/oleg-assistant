from __future__ import annotations

import json
import urllib.error

import pytest

from app.core.ollama_provisioner import (
    ModelPullProgress,
    OllamaModelProvisioner,
    OllamaProvisioningError,
)


class FakeResponse:
    def __init__(self, payload=b""):
        self.payload = payload if isinstance(payload, bytes) else json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self.payload

    def readline(self):
        if not hasattr(self, "_lines"):
            self._lines = iter(self.payload.splitlines(keepends=True))
        return next(self._lines, b"")


def test_pull_requires_explicit_approval_before_any_request():
    def opener(*_args, **_kwargs):
        raise AssertionError("network must not be used without approval")

    provisioner = OllamaModelProvisioner(opener=opener)
    with pytest.raises(PermissionError, match="Explicit user approval"):
        provisioner.pull("qwen3.5:4b", approved=False)


def test_pull_streams_progress_and_verifies_model():
    requests = []
    progress = []

    def opener(request, timeout):
        requests.append(request)
        if request.full_url.endswith("/api/pull"):
            assert request.method == "POST"
            assert json.loads(request.data) == {"name": "qwen3.5:4b", "stream": True}
            stream = (
                b'{"status":"pulling manifest"}\n'
                b'{"status":"downloading","completed":50,"total":100}\n'
                b'{"status":"success"}\n'
            )
            return FakeResponse(stream)
        return FakeResponse({"models": [{"name": "qwen3.5:4b"}]})

    result = OllamaModelProvisioner(opener=opener).pull(
        "qwen3.5:4b", approved=True, on_progress=progress.append
    )

    assert result.verified
    assert result.progress_events == 3
    assert len(requests) == 2
    assert progress[1] == ModelPullProgress("downloading", 50, 100)
    assert progress[1].fraction == 0.5


def test_pull_rejects_invalid_model_tag():
    provisioner = OllamaModelProvisioner(opener=lambda *_a, **_k: None)
    with pytest.raises(ValueError, match="Invalid Ollama model tag"):
        provisioner.pull("../remote", approved=True)


def test_pull_reports_server_error():
    def opener(request, timeout):
        return FakeResponse(b'{"status":"error","error":"not found"}\n')

    with pytest.raises(OllamaProvisioningError, match="not found"):
        OllamaModelProvisioner(opener=opener).pull("qwen3.5:4b", approved=True)


def test_pull_does_not_claim_success_when_stream_ends_early():
    def opener(request, timeout):
        return FakeResponse(b'{"status":"downloading","completed":1,"total":10}\n')

    with pytest.raises(OllamaProvisioningError, match="may still be running"):
        OllamaModelProvisioner(opener=opener).pull("qwen3.5:4b", approved=True)


def test_pull_fails_when_successful_server_response_is_not_verifiable():
    def opener(request, timeout):
        if request.full_url.endswith("/api/pull"):
            return FakeResponse(b'{"status":"success"}\n')
        return FakeResponse({"models": []})

    with pytest.raises(OllamaProvisioningError, match="not found during verification"):
        OllamaModelProvisioner(opener=opener).pull("qwen3.5:4b", approved=True)


def test_provisioner_rejects_non_loopback_endpoint():
    with pytest.raises(ValueError, match="loopback HTTP endpoint"):
        OllamaModelProvisioner("http://192.168.1.5:11434")


def test_provisioner_accepts_ipv6_loopback():
    manager = OllamaModelProvisioner("http://[::1]:11434")
    assert manager.ollama_url == "http://[::1]:11434"
