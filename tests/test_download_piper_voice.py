from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "download_piper_voice.py"
SPEC = importlib.util.spec_from_file_location("download_piper_voice", SCRIPT)
assert SPEC and SPEC.loader
piper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(piper)


class FakeResponse:
    def __init__(self, payload: bytes, headers: dict[str, str] | None = None):
        self.payload = payload
        self.headers = headers or {}
        self.read_calls = 0

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, size: int) -> bytes:
        self.read_calls += 1
        if self.read_calls == 1:
            return self.payload
        return b""


class FakeOpener:
    def __init__(self, response: FakeResponse):
        self.response = response

    def open(self, _request, timeout: int):
        assert timeout == 60
        return self.response


def test_download_verifies_hash_and_atomically_replaces_target(tmp_path, monkeypatch):
    payload = b"verified-piper-model"
    destination = tmp_path / "voice.onnx"
    destination.write_bytes(b"old-model")
    monkeypatch.setattr(
        piper.urllib.request,
        "build_opener",
        lambda _handler: FakeOpener(FakeResponse(payload, {"Content-Length": str(len(payload))})),
    )

    piper.download(
        "https://huggingface.co/model/resolve/main/voice.onnx",
        destination,
        expected_sha256=hashlib.sha256(payload).hexdigest(),
        max_bytes=1024,
    )

    assert destination.read_bytes() == payload
    assert not destination.with_name(destination.name + ".download").exists()


def test_download_rejects_hash_mismatch_without_destroying_existing_file(tmp_path, monkeypatch):
    destination = tmp_path / "voice.onnx"
    destination.write_bytes(b"known-good")
    monkeypatch.setattr(
        piper.urllib.request,
        "build_opener",
        lambda _handler: FakeOpener(FakeResponse(b"tampered")),
    )

    with pytest.raises(piper.PiperDownloadError, match="SHA-256"):
        piper.download(
            "https://huggingface.co/model/resolve/main/voice.onnx",
            destination,
            expected_sha256="0" * 64,
            max_bytes=1024,
        )

    assert destination.read_bytes() == b"known-good"
    assert not destination.with_name(destination.name + ".download").exists()


def test_download_rejects_oversized_content_length_before_streaming(tmp_path, monkeypatch):
    response = FakeResponse(b"payload", {"Content-Length": "2048"})
    monkeypatch.setattr(
        piper.urllib.request,
        "build_opener",
        lambda _handler: FakeOpener(response),
    )

    with pytest.raises(piper.PiperDownloadError, match="size limit"):
        piper.download(
            "https://huggingface.co/model/resolve/main/voice.onnx",
            tmp_path / "voice.onnx",
            max_bytes=1024,
        )
    assert response.read_calls == 0


def test_download_rejects_stream_that_exceeds_size_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(
        piper.urllib.request,
        "build_opener",
        lambda _handler: FakeOpener(FakeResponse(b"x" * 1025)),
    )

    with pytest.raises(piper.PiperDownloadError, match="size limit"):
        piper.download(
            "https://huggingface.co/model/resolve/main/voice.onnx",
            tmp_path / "voice.onnx",
            max_bytes=1024,
        )
    assert not (tmp_path / "voice.onnx").exists()


@pytest.mark.parametrize(
    "url",
    [
        "http://huggingface.co/model",
        "https://example.com/model",
        "file:///etc/passwd",
    ],
)
def test_download_rejects_untrusted_url_before_network(tmp_path, monkeypatch, url):
    def unexpected_opener(*_args, **_kwargs):
        pytest.fail("network opener must not be constructed for an untrusted URL")

    monkeypatch.setattr(piper.urllib.request, "build_opener", unexpected_opener)
    with pytest.raises(piper.PiperDownloadError, match="HTTPS"):
        piper.download(url, tmp_path / "voice.onnx")


def test_validate_voice_config_accepts_expected_piper_metadata(tmp_path):
    path = tmp_path / "voice.json"
    path.write_text(
        json.dumps(
            {
                "audio": {"sample_rate": 22050},
                "phoneme_type": "espeak",
                "phoneme_id_map": {"a": [1]},
            }
        ),
        encoding="utf-8",
    )
    assert piper.validate_voice_config(path)["audio"]["sample_rate"] == 22050


@pytest.mark.parametrize(
    "config",
    [
        [],
        {"audio": {"sample_rate": 22050}, "phoneme_type": "espeak"},
        {
            "audio": {"sample_rate": 1000},
            "phoneme_type": "espeak",
            "phoneme_id_map": {"a": [1]},
        },
        {
            "audio": {"sample_rate": True},
            "phoneme_type": "espeak",
            "phoneme_id_map": {"a": [1]},
        },
    ],
)
def test_validate_voice_config_rejects_incomplete_or_invalid_metadata(tmp_path, config):
    path = tmp_path / "voice.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(piper.PiperDownloadError, match="required"):
        piper.validate_voice_config(path)


def test_validate_voice_config_rejects_invalid_json(tmp_path):
    path = tmp_path / "voice.json"
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(piper.PiperDownloadError, match="UTF-8 JSON"):
        piper.validate_voice_config(path)
