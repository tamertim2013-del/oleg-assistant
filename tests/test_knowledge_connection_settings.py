from __future__ import annotations

import pytest

from app.core.knowledge_connection_settings import KnowledgeConnectionSettings
from app.core.protected_secrets import ProtectedSecretStore


class MemoryDatabase:
    def __init__(self):
        self.values = {}

    def set_setting(self, key, value):
        self.values[key] = value

    def get_setting(self, key, default=None):
        return self.values.get(key, default)


class TestProtector:
    def protect(self, value: bytes) -> bytes:
        return value[::-1]

    def unprotect(self, value: bytes) -> bytes:
        return value[::-1]


def make_settings(tmp_path):
    return KnowledgeConnectionSettings(
        MemoryDatabase(),
        ProtectedSecretStore(tmp_path / "secrets.json", TestProtector()),
    )


def test_obsidian_path_is_explicit_and_must_exist(tmp_path):
    settings = make_settings(tmp_path)
    vault = tmp_path / "Vault"
    vault.mkdir()
    assert settings.connect_obsidian(vault) == vault.resolve()
    assert settings.obsidian_vault_path() == vault.resolve()
    assert settings.disconnect_obsidian() is True
    assert settings.obsidian_vault_path() is None


def test_obsidian_rejects_relative_and_missing_paths(tmp_path):
    settings = make_settings(tmp_path)
    with pytest.raises(ValueError):
        settings.connect_obsidian("relative-vault")
    with pytest.raises((ValueError, FileNotFoundError)):
        settings.connect_obsidian(tmp_path / "missing")


def test_notion_token_is_stored_only_in_protected_store(tmp_path):
    settings = make_settings(tmp_path)
    settings.connect_notion("notion-secret-token")
    assert settings.notion_token() == "notion-secret-token"
    assert "notion-secret-token" not in (tmp_path / "secrets.json").read_text(encoding="utf-8")
    assert settings.disconnect_notion() is True
    assert settings.notion_token() is None


def test_status_does_not_expose_credentials(tmp_path):
    settings = make_settings(tmp_path)
    vault = tmp_path / "Vault"
    vault.mkdir()
    settings.connect_obsidian(vault)
    settings.connect_notion("secret")
    assert settings.status() == {
        "obsidian_configured": True,
        "notion_credential_configured": True,
    }
