from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse


class OllamaInstallerError(RuntimeError):
    """Raised when the official Ollama installer cannot be safely prepared."""


@dataclass(frozen=True, slots=True)
class OllamaInstallerArtifact:
    path: Path
    sha256: str
    size_bytes: int
    source_url: str


class _AllowlistedRedirectHandler(urllib.request.HTTPRedirectHandler):
    _ALLOWED_HOSTS = {
        "ollama.com",
        "github.com",
        "release-assets.githubusercontent.com",
        "objects.githubusercontent.com",
    }

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urlparse(newurl)
        if parsed.scheme != "https" or (parsed.hostname or "").lower() not in self._ALLOWED_HOSTS:
            raise OllamaInstallerError("Installer download redirected to an untrusted host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class OllamaWindowsInstaller:
    """Download and verify the official per-user Ollama Windows installer.

    Download and launch are separate operations. Both require explicit caller
    approval. The installer is never run silently and no PowerShell bootstrap
    script is evaluated. Authenticode must report Valid and the signer must be
    Ollama Inc. before launch is permitted.
    """

    DOWNLOAD_URL = "https://ollama.com/download/OllamaSetup.exe"
    _ALLOWED_HOSTS = _AllowlistedRedirectHandler._ALLOWED_HOSTS
    _MAX_BYTES = 2_500_000_000

    def __init__(
        self,
        *,
        opener: Callable | None = None,
        temp_dir: Path | None = None,
        signature_checker: Callable[[Path], tuple[str, str]] | None = None,
        launcher: Callable = subprocess.Popen,
        platform_name: str | None = None,
    ) -> None:
        self._opener = opener
        self._temp_dir = temp_dir
        self._signature_checker = signature_checker or self._check_authenticode
        self._launcher = launcher
        self._platform_name = platform_name or os.name

    @classmethod
    def _validate_url(cls, url: str) -> None:
        parsed = urlparse(url)
        if parsed.scheme != "https" or (parsed.hostname or "").lower() not in cls._ALLOWED_HOSTS:
            raise OllamaInstallerError("Installer download redirected to an untrusted host")

    def _open(self, request):
        if self._opener is not None:
            return self._opener(request, timeout=60)
        opener = urllib.request.build_opener(_AllowlistedRedirectHandler())
        return opener.open(request, timeout=60)

    @staticmethod
    def _is_trusted_signer(subject: str) -> bool:
        """Match an exact certificate CN field, not an attacker-controlled substring."""
        return re.search(
            r"(?:^|,\\s*)CN\\s*=\\s*Ollama Inc\\.(?=,|$)",
            subject.strip(),
            flags=re.IGNORECASE,
        ) is not None

    @staticmethod
    def _check_authenticode(path: Path) -> tuple[str, str]:
        if os.name != "nt":
            raise OllamaInstallerError("Authenticode verification is available only on Windows")
        escaped = str(path).replace("'", "''")
        script = (
            "$s = Get-AuthenticodeSignature -LiteralPath '" + escaped + "'; "
            "[pscustomobject]@{Status=$s.Status.ToString(); "
            "Subject=$s.SignerCertificate.Subject} | ConvertTo-Json -Compress"
        )
        try:
            completed = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                check=True,
                capture_output=True,
                text=True,
                timeout=30,
            )
            payload = json.loads(completed.stdout)
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
            raise OllamaInstallerError(f"Unable to verify installer Authenticode signature: {exc}") from exc
        return str(payload.get("Status", "")), str(payload.get("Subject", ""))

    def download(self, *, approved: bool) -> OllamaInstallerArtifact:
        if approved is not True:
            raise PermissionError("Explicit user approval is required before downloading Ollama")
        if self._platform_name != "nt":
            raise OllamaInstallerError("The Ollama Windows installer can only be prepared on Windows")

        request = urllib.request.Request(
            self.DOWNLOAD_URL,
            headers={"User-Agent": "Oleg-Assistant-Installer/1.0"},
        )
        destination_dir = self._temp_dir or Path(tempfile.gettempdir()) / "OlegAssistant" / "installers"
        destination_dir.mkdir(parents=True, exist_ok=True)
        destination = destination_dir / "OllamaSetup.exe"
        temporary = destination.with_suffix(".exe.part")
        digest = hashlib.sha256()
        size = 0

        try:
            with self._open(request) as response:
                final_url = response.geturl() if hasattr(response, "geturl") else self.DOWNLOAD_URL
                self._validate_url(final_url)
                with temporary.open("wb") as output:
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        size += len(chunk)
                        if size > self._MAX_BYTES:
                            raise OllamaInstallerError("Ollama installer exceeds the configured size limit")
                        digest.update(chunk)
                        output.write(chunk)
            if size == 0:
                raise OllamaInstallerError("Ollama installer download was empty")

            status, subject = self._signature_checker(temporary)
            if status != "Valid" or not self._is_trusted_signer(subject):
                raise OllamaInstallerError(
                    f"Installer signature rejected (status={status or 'unknown'}, signer={subject or 'unknown'})"
                )
            os.replace(temporary, destination)
        except OllamaInstallerError:
            temporary.unlink(missing_ok=True)
            raise
        except (OSError, TimeoutError, urllib.error.URLError) as exc:
            temporary.unlink(missing_ok=True)
            raise OllamaInstallerError(f"Unable to download official Ollama installer: {exc}") from exc

        return OllamaInstallerArtifact(
            path=destination,
            sha256=digest.hexdigest(),
            size_bytes=size,
            source_url=self.DOWNLOAD_URL,
        )

    @staticmethod
    def _sha256_file(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def launch(self, artifact: OllamaInstallerArtifact, *, approved: bool) -> subprocess.Popen:
        if approved is not True:
            raise PermissionError("Explicit user approval is required before launching the installer")
        if self._platform_name != "nt":
            raise OllamaInstallerError("The Ollama Windows installer can only run on Windows")
        path = artifact.path
        if not path.is_file() or path.name != "OllamaSetup.exe":
            raise OllamaInstallerError("Verified Ollama installer file is missing or has an unexpected name")
        if self._sha256_file(path) != artifact.sha256:
            raise OllamaInstallerError("Ollama installer changed after signature verification")
        status, subject = self._signature_checker(path)
        if status != "Valid" or "cn=ollama inc" not in subject.lower():
            raise OllamaInstallerError("Ollama installer Authenticode signature is no longer valid")
        return self._launcher([str(path)], shell=False)
