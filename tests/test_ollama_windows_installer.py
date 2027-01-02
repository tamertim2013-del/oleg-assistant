from __future__ import annotations

import hashlib
import urllib.request

import pytest

from app.core.ollama_windows_installer import (
    OllamaInstallerArtifact,
    OllamaInstallerError,
    OllamaWindowsInstaller,
    _AllowlistedRedirectHandler,
)


class FakeResponse:
    def __init__(self, data: bytes, url: str = "https://ollama.com/download/OllamaSetup.exe"):
        self.data = data
        self.url = url
        self.offset = 0

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def geturl(self):
        return self.url

    def read(self, size=-1):
        if size < 0:
            size = len(self.data)
        chunk = self.data[self.offset:self.offset + size]
        self.offset += len(chunk)
        return chunk


def test_download_requires_explicit_approval(tmp_path):
    installer = OllamaWindowsInstaller(
        opener=lambda *_a, **_k: pytest.fail("unexpected network"),
        temp_dir=tmp_path,
        platform_name="nt",
    )
    with pytest.raises(PermissionError, match="Explicit user approval"):
        installer.download(approved=False)


def test_download_checks_official_host_and_authenticode(tmp_path):
    payload = b"fake executable bytes"
    installer = OllamaWindowsInstaller(
        opener=lambda *_a, **_k: FakeResponse(payload),
        temp_dir=tmp_path,
        signature_checker=lambda _path: ("Valid", "CN=Ollama Inc., O=Ollama Inc."),
        platform_name="nt",
    )

    artifact = installer.download(approved=True)

    assert artifact.path.read_bytes() == payload
    assert artifact.sha256 == hashlib.sha256(payload).hexdigest()
    assert artifact.size_bytes == len(payload)


def test_redirect_handler_blocks_untrusted_host_before_following():
    handler = _AllowlistedRedirectHandler()
    request = urllib.request.Request("https://ollama.com/download/OllamaSetup.exe")
    with pytest.raises(OllamaInstallerError, match="untrusted host"):
        handler.redirect_request(
            request, None, 302, "Found", {}, "https://evil.example/OllamaSetup.exe"
        )


def test_download_rejects_untrusted_final_host(tmp_path):
    installer = OllamaWindowsInstaller(
        opener=lambda *_a, **_k: FakeResponse(b"data", "https://evil.example/OllamaSetup.exe"),
        temp_dir=tmp_path,
        signature_checker=lambda _path: ("Valid", "CN=Ollama Inc."),
        platform_name="nt",
    )
    with pytest.raises(OllamaInstallerError, match="untrusted host"):
        installer.download(approved=True)


@pytest.mark.parametrize(
    "signature",
    [
        ("HashMismatch", "CN=Ollama Inc."),
        ("Valid", "CN=Unknown Publisher"),
        ("NotSigned", ""),
    ],
)
def test_download_rejects_invalid_or_untrusted_signature(tmp_path, signature):
    installer = OllamaWindowsInstaller(
        opener=lambda *_a, **_k: FakeResponse(b"payload"),
        temp_dir=tmp_path,
        signature_checker=lambda _path: signature,
        platform_name="nt",
    )
    with pytest.raises(OllamaInstallerError, match="signature rejected"):
        installer.download(approved=True)
    assert not (tmp_path / "OllamaSetup.exe").exists()



@pytest.mark.parametrize(
    "subject",
    [
        "CN=Ollama Inc. Evil, O=Attacker",
        "CN=Not Ollama Inc., O=Attacker",
        "OU=Ollama Inc., O=Attacker",
        "CN=Ollama IncX, O=Attacker",
        "CN=Ollama Inc.\\nCN=Attacker",
    ],
)
def test_download_rejects_signer_subject_that_only_contains_ollama_name(tmp_path, subject):
    installer = OllamaWindowsInstaller(
        opener=lambda *_a, **_k: FakeResponse(b"payload"),
        temp_dir=tmp_path,
        signature_checker=lambda _path: ("Valid", subject),
        platform_name="nt",
    )

    with pytest.raises(OllamaInstallerError, match="signature rejected"):
        installer.download(approved=True)
    assert not (tmp_path / "OllamaSetup.exe").exists()


def test_signer_match_is_case_insensitive_and_accepts_exact_cn_field():
    assert OllamaWindowsInstaller._is_trusted_signer("CN=Ollama Inc., O=Ollama Inc.")
    assert OllamaWindowsInstaller._is_trusted_signer("O=Ollama Inc., CN=ollama inc.")
    assert not OllamaWindowsInstaller._is_trusted_signer("CN=Ollama Inc. Fake, O=Attacker")

def test_download_rejects_non_windows(tmp_path):
    installer = OllamaWindowsInstaller(temp_dir=tmp_path, platform_name="posix")
    with pytest.raises(OllamaInstallerError, match="only be prepared on Windows"):
        installer.download(approved=True)


def test_launch_requires_approval_and_rechecks_file_and_signature(tmp_path):
    payload = b"verified installer"
    path = tmp_path / "OllamaSetup.exe"
    path.write_bytes(payload)
    calls = []
    installer = OllamaWindowsInstaller(
        temp_dir=tmp_path,
        signature_checker=lambda _path: ("Valid", "CN=Ollama Inc."),
        launcher=lambda args, shell: calls.append((args, shell)) or "started",
        platform_name="nt",
    )
    artifact = OllamaInstallerArtifact(
        path=path,
        sha256=hashlib.sha256(payload).hexdigest(),
        size_bytes=len(payload),
        source_url=OllamaWindowsInstaller.DOWNLOAD_URL,
    )

    with pytest.raises(PermissionError, match="Explicit user approval"):
        installer.launch(artifact, approved=False)
    assert installer.launch(artifact, approved=True) == "started"
    assert calls == [([str(path)], False)]


def test_launch_rejects_file_modified_after_download(tmp_path):
    path = tmp_path / "OllamaSetup.exe"
    path.write_bytes(b"modified")
    installer = OllamaWindowsInstaller(
        signature_checker=lambda _path: ("Valid", "CN=Ollama Inc."),
        platform_name="nt",
    )
    artifact = OllamaInstallerArtifact(
        path=path,
        sha256="0" * 64,
        size_bytes=8,
        source_url=OllamaWindowsInstaller.DOWNLOAD_URL,
    )
    with pytest.raises(OllamaInstallerError, match="changed after"):
        installer.launch(artifact, approved=True)
