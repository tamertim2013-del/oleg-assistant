from __future__ import annotations

import json

import pytest

from app.core.protected_secrets import ProtectedSecretStore, SecretStoreError


class TestProtector:
    def protect(self, value: bytes) -> bytes:
        return bytes(byte ^ 0x5A for byte in value)

    def unprotect(self, value: bytes) -> bytes:
        return bytes(byte ^ 0x5A for byte in value)


def test_secret_round_trip_never_persists_plaintext(tmp_path):
    path = tmp_path / "credentials.json"
    store = ProtectedSecretStore(path, TestProtector())
    store.set("notion", "secret-token-value")
    raw = path.read_text(encoding="utf-8")
    assert "secret-token-value" not in raw
    assert store.get("notion") == "secret-token-value"


def test_secret_delete_and_missing(tmp_path):
    store = ProtectedSecretStore(tmp_path / "credentials.json", TestProtector())
    assert store.get("notion") is None
    store.set("notion", "token")
    assert store.delete("notion") is True
    assert store.delete("notion") is False
    assert store.get("notion") is None


def test_secret_key_validation(tmp_path):
    store = ProtectedSecretStore(tmp_path / "credentials.json", TestProtector())
    with pytest.raises(ValueError):
        store.set("../notion", "token")


def test_corrupt_store_fails_closed(tmp_path):
    path = tmp_path / "credentials.json"
    path.write_text(json.dumps({"schema": 99, "items": {}}), encoding="utf-8")
    store = ProtectedSecretStore(path, TestProtector())
    with pytest.raises(SecretStoreError):
        store.get("notion")


def test_unprotect_failure_is_redacted(tmp_path):
    class BrokenProtector:
        def protect(self, value: bytes) -> bytes:
            return b"cipher"

        def unprotect(self, value: bytes) -> bytes:
            raise RuntimeError("never expose secret details")

    path = tmp_path / "credentials.json"
    ProtectedSecretStore(path, BrokenProtector()).set("notion", "token")
    with pytest.raises(SecretStoreError) as error:
        ProtectedSecretStore(path, BrokenProtector()).get("notion")
    assert "never expose" not in str(error.value)
