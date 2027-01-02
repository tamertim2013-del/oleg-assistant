from __future__ import annotations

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
    assert [item.name for item in report.missing_required] == ["Ollama"]
    model_check = next(item for item in report.checks if item.name == "Модель")
    assert model_check.available is None
    assert "невозможна" in model_check.details
    assert report.ollama_version is None


def test_dependency_manager_normalizes_base_url():
    manager = DependencyManager("http://127.0.0.1:11434/")

    assert manager.ollama_url == "http://127.0.0.1:11434"



def test_dependency_manager_rejects_non_loopback_endpoints():
    import pytest

    for url in (
        "https://127.0.0.1:11434",
        "http://192.168.1.20:11434",
        "http://example.com:11434",
        "http://user:pass@127.0.0.1:11434",
        "http://127.0.0.1:11434/api",
    ):
        with pytest.raises(ValueError, match="loopback HTTP endpoint"):
            DependencyManager(url)


def test_dependency_manager_accepts_ipv6_loopback():
    manager = DependencyManager("http://[::1]:11434/")

    assert manager.ollama_url == "http://[::1]:11434"


def test_dependency_manager_detects_installed_ollama_when_api_is_offline(monkeypatch):
    monkeypatch.setattr("app.core.dependency_manager.shutil.which", lambda name: "/opt/ollama")

    def opener(_request, timeout):
        raise OSError("connection refused")

    report = DependencyManager(opener=opener).inspect("qwen3.5:4b")
    installed = next(item for item in report.checks if item.name == "Ollama installation")

    assert installed.available is True
    assert "Запустите установленную Ollama" in installed.remediation
    assert report.ready_for_chat is False



def test_dependency_manager_detects_piper_python_runtime_and_local_voice(monkeypatch, tmp_path):
    from app.core.dependency_manager import DependencyManager

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    model = tmp_path / "OlegAssistant" / "models" / "piper" / "ru_RU-dmitri-medium.onnx"
    model.parent.mkdir(parents=True)
    model.write_bytes(b"onnx-model")
    model.with_suffix(".onnx.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(
        "app.core.dependency_manager.importlib.util.find_spec",
        lambda name: object() if name == "piper_tts" else None,
    )

    def opener(request, timeout):
        if request.full_url.endswith("/api/version"):
            return FakeResponse({"version": "0.5.7"})
        return FakeResponse({"models": [{"name": "qwen3.5:4b"}]})

    report = DependencyManager(opener=opener).inspect("qwen3.5:4b")
    piper_check = next(item for item in report.checks if item.name == "Piper TTS")

    assert piper_check.available is True
    assert "runtime and Russian Dmitri voice model" in piper_check.details


def test_dependency_manager_does_not_report_piper_ready_without_model_files(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(
        "app.core.dependency_manager.importlib.util.find_spec",
        lambda name: object() if name == "piper_tts" else None,
    )

    def opener(request, timeout):
        if request.full_url.endswith("/api/version"):
            return FakeResponse({"version": "0.5.7"})
        return FakeResponse({"models": [{"name": "qwen3.5:4b"}]})

    report = DependencyManager(opener=opener).inspect("qwen3.5:4b")
    piper_check = next(item for item in report.checks if item.name == "Piper TTS")

    assert piper_check.available is False
    assert "Russian Dmitri ONNX model/config" in piper_check.details
    assert "no downloads are started" in piper_check.remediation
