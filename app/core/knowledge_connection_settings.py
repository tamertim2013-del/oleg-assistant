from __future__ import annotations

"""User-selected provider configuration; secrets stay in ProtectedSecretStore."""

from pathlib import Path
from typing import Any

from app.core.protected_secrets import ProtectedSecretStore, SecretStoreError


class KnowledgeConnectionSettings:
    OBSIDIAN_PATH_KEY = "knowledge.obsidian.vault_path"
    NOTION_SECRET_KEY = "notion"

    def __init__(self, database: Any, secrets: ProtectedSecretStore) -> None:
        self.database = database
        self.secrets = secrets

    def connect_obsidian(self, vault_path: str | Path) -> Path:
        candidate = Path(vault_path).expanduser()
        if not candidate.is_absolute():
            raise ValueError("Obsidian vault path must be absolute.")
        resolved = candidate.resolve(strict=True)
        if not resolved.is_dir():
            raise ValueError("Selected Obsidian vault is not a directory.")
        self.database.set_setting(self.OBSIDIAN_PATH_KEY, str(resolved))
        return resolved

    def obsidian_vault_path(self) -> Path | None:
        value = self.database.get_setting(self.OBSIDIAN_PATH_KEY)
        if not value:
            return None
        path = Path(value).expanduser()
        try:
            resolved = path.resolve(strict=True)
        except OSError:
            return None
        return resolved if resolved.is_dir() else None

    def disconnect_obsidian(self) -> bool:
        # Settings table has no delete helper in all supported DB versions;
        # an empty value is an explicit disconnected state, not a path.
        existed = bool(self.database.get_setting(self.OBSIDIAN_PATH_KEY))
        self.database.set_setting(self.OBSIDIAN_PATH_KEY, "")
        return existed

    def connect_notion(self, token: str) -> None:
        # Validate non-empty before protecting; never send credentials to SQLite.
        if not str(token or "").strip():
            raise ValueError("Notion token cannot be empty.")
        self.secrets.set(self.NOTION_SECRET_KEY, token)

    def notion_token(self) -> str | None:
        return self.secrets.get(self.NOTION_SECRET_KEY)

    def disconnect_notion(self) -> bool:
        return self.secrets.delete(self.NOTION_SECRET_KEY)

    def status(self) -> dict[str, bool]:
        return {
            "obsidian_configured": self.obsidian_vault_path() is not None,
            "notion_credential_configured": self.notion_token() is not None,
        }
