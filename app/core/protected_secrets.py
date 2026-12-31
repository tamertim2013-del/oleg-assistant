from __future__ import annotations

"""OS-protected storage for external knowledge-provider credentials.

On Windows, secrets are protected with DPAPI (CurrentUser scope). On other
platforms the default backend fails closed; tests may inject a deterministic
protector. Only encrypted bytes are written to disk.
"""

import base64
import ctypes
import ctypes.wintypes
import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class SecretStoreError(RuntimeError):
    pass


class SecretProtector(Protocol):
    def protect(self, value: bytes) -> bytes: ...
    def unprotect(self, value: bytes) -> bytes: ...


class WindowsDPAPIProtector:
    """Current-user DPAPI wrapper. No machine-wide or plaintext fallback."""

    class _Blob(ctypes.Structure):
        _fields_ = [("cbData", ctypes.wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

    def __init__(self) -> None:
        if os.name != "nt":
            raise SecretStoreError("DPAPI credential storage is available only on Windows.")
        self._crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._crypt32.CryptProtectData.argtypes = [
            ctypes.POINTER(self._Blob), ctypes.c_wchar_p, ctypes.POINTER(self._Blob),
            ctypes.c_void_p, ctypes.c_void_p, ctypes.wintypes.DWORD,
            ctypes.POINTER(self._Blob),
        ]
        self._crypt32.CryptProtectData.restype = ctypes.wintypes.BOOL
        self._crypt32.CryptUnprotectData.argtypes = [
            ctypes.POINTER(self._Blob), ctypes.POINTER(ctypes.c_wchar_p),
            ctypes.POINTER(self._Blob), ctypes.c_void_p, ctypes.c_void_p,
            ctypes.wintypes.DWORD, ctypes.POINTER(self._Blob),
        ]
        self._crypt32.CryptUnprotectData.restype = ctypes.wintypes.BOOL
        self._kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        self._kernel32.LocalFree.restype = ctypes.c_void_p

    @classmethod
    def _input_blob(cls, value: bytes):
        buffer = ctypes.create_string_buffer(value)
        blob = cls._Blob(len(value), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)))
        return blob, buffer

    def _call(self, value: bytes, *, decrypt: bool) -> bytes:
        source, keepalive = self._input_blob(value)
        target = self._Blob()
        if decrypt:
            ok = self._crypt32.CryptUnprotectData(
                ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)
            )
        else:
            ok = self._crypt32.CryptProtectData(
                ctypes.byref(source), "Oleg Knowledge Provider Credential", None,
                None, None, 1, ctypes.byref(target)
            )
        if not ok:
            raise SecretStoreError("Windows DPAPI could not process the credential.")
        try:
            return ctypes.string_at(target.pbData, target.cbData)
        finally:
            self._kernel32.LocalFree(target.pbData)

    def protect(self, value: bytes) -> bytes:
        return self._call(value, decrypt=False)

    def unprotect(self, value: bytes) -> bytes:
        return self._call(value, decrypt=True)


@dataclass(frozen=True)
class ProtectedSecretStore:
    path: Path
    protector: SecretProtector

    @classmethod
    def for_user(cls, path: Path) -> "ProtectedSecretStore":
        return cls(Path(path), WindowsDPAPIProtector())

    def _read_payload(self) -> dict[str, str]:
        if not self.path.exists():
            return {}
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise SecretStoreError("Protected credential store is unreadable.") from exc
        if not isinstance(payload, dict) or payload.get("schema") != 1 or not isinstance(payload.get("items"), dict):
            raise SecretStoreError("Protected credential store has an unsupported format.")
        return payload["items"]

    def _write_payload(self, items: dict[str, str]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps({"schema": 1, "items": items}, separators=(",", ":")).encode("utf-8")
        fd, name = tempfile.mkstemp(prefix=".oleg-secrets-", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self.path)
        except OSError as exc:
            try:
                os.unlink(name)
            except OSError:
                pass
            raise SecretStoreError("Could not atomically update protected credential store.") from exc

    @staticmethod
    def _validate_key(key: str) -> str:
        normalized = str(key or "").strip().lower()
        if not normalized or len(normalized) > 80 or any(ch not in "abcdefghijklmnopqrstuvwxyz0123456789-_" for ch in normalized):
            raise ValueError("Credential key must be a short provider identifier.")
        return normalized

    def set(self, key: str, secret: str) -> None:
        normalized = self._validate_key(key)
        value = str(secret or "")
        if not value.strip():
            raise ValueError("Credential cannot be empty.")
        try:
            encrypted = self.protector.protect(value.encode("utf-8"))
        except Exception as exc:
            raise SecretStoreError("Could not protect provider credential.") from exc
        items = self._read_payload()
        items[normalized] = base64.b64encode(encrypted).decode("ascii")
        self._write_payload(items)

    def get(self, key: str) -> str | None:
        normalized = self._validate_key(key)
        encoded = self._read_payload().get(normalized)
        if encoded is None:
            return None
        try:
            encrypted = base64.b64decode(encoded, validate=True)
            clear = self.protector.unprotect(encrypted)
            return clear.decode("utf-8")
        except Exception as exc:
            raise SecretStoreError("Could not unprotect provider credential.") from exc

    def delete(self, key: str) -> bool:
        normalized = self._validate_key(key)
        items = self._read_payload()
        if normalized not in items:
            return False
        del items[normalized]
        self._write_payload(items)
        return True
