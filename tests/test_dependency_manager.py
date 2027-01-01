from __future__ import annotations

import io
import json
import urllib.error

from app.core.dependency_manager import DependencyManager


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self.payload


def test_dependency_manager_detects_ollama_and_selected_model():
    payloads = {
        "/api/version": {"version": "0.5.7"},
        "/api/tags": {"models": [{"name": "qwen3.5:4b"}]},
    }

    def opener(request, timeout):
        assert timeout == 1.0
        return FakeResponse(payloads[request.full_url.removeprefix("http://127.0.0.1:11434")])

    report = DependencyManager(timeout_seconds=1.0, opener=opener).inspect("qwen3.5:4b")

    assert report.ready_for_chat
    assert report.ollama_version == "0.5.7"
    assert report.installed_models == ("qwen3.5:4b",)
    assert not report.missing_required


def test_dependency_manager_reports_missing_model_without_installing_it():
    def opener(request, timeout):
        if request.full_url.endswith("/api/version"):
            return FakeResponse({"version": "0.5.7"})
        return FakeResponse({"models": [{"name": "llama3.2:3b"}]})

    report = DependencyManager(opener=opener).inspect("qwen3.5:4b")

    assert not report.ready_for_chat
    assert [item.name for item in report.missing_required] == ["Модель"]
    assert "явного подтверждения" in report.missing_required[0].remediation


def test_dependency_manager_reports_unavailable_ollama():
    def opener(_request, timeout):
        raise urllib.error.URLError("connection refused")

    report = DependencyManager(opener=opener).inspect("qwen3.5:4b")

    assert not report.ready_for_chat
    assert [item.name for item in report.missing_required] == ["Ollama", "Модель"]
    assert report.ollama_version is None


def test_dependency_manager_normalizes_base_url():
    manager = DependencyManager("http://127.0.0.1:11434/")

    assert manager.ollama_url == "http://127.0.0.1:11434"
