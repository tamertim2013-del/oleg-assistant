from __future__ import annotations

"""External knowledge adapters for Oleg.

The adapters are deliberately independent of AgentRuntime and ToolRegistry.  They
provide bounded, source-attributed reads; runtime wiring and write operations are
separate, approval-gated follow-up work.
"""

import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class KnowledgeIntegrationError(RuntimeError):
    """Base error for external knowledge integrations."""


class KnowledgeAccessDenied(KnowledgeIntegrationError):
    """Raised when a path or operation is outside the configured boundary."""


class KnowledgeProviderError(KnowledgeIntegrationError):
    """Raised when a provider request fails or returns an invalid response."""


@dataclass(frozen=True)
class KnowledgeDocument:
    provider: str
    document_id: str
    title: str
    content: str
    source_uri: str
    revision: str = ""

    def as_context(self, max_chars: int = 12000) -> str:
        body = self.content[: max(1, min(int(max_chars), 50000))]
        return (
            f"[Источник знаний: {self.provider}; ID: {self.document_id}; "
            f"заголовок: {self.title}; ссылка: {self.source_uri}]\n{body}"
        )


def _safe_relative_markdown_path(value: str) -> Path:
    raw = str(value or "").strip().replace("\\", "/")
    candidate = Path(raw)
    if not raw or candidate.is_absolute() or any(part in {"", ".", ".."} for part in raw.split("/")):
        raise KnowledgeAccessDenied("Путь должен быть относительным Markdown-путём внутри хранилища.")
    if candidate.suffix.lower() != ".md":
        raise KnowledgeAccessDenied("Obsidian adapter разрешает только Markdown-файлы (.md).")
    return candidate


class ObsidianVaultAdapter:
    """Local-first, vault-contained Markdown access with symlink/path traversal guards."""

    provider = "obsidian"

    def __init__(self, vault_path: Path, max_document_bytes: int = 2_000_000) -> None:
        self.vault_path = Path(vault_path).expanduser().resolve()
        self.max_document_bytes = max(1024, min(int(max_document_bytes), 10_000_000))

    def _resolve(self, relative_path: str, *, must_exist: bool) -> Path:
        relative = _safe_relative_markdown_path(relative_path)
        target = self.vault_path.joinpath(relative)
        # Resolve existing ancestors as well: a symlink inside the vault must not
        # redirect reads or writes outside the configured root.
        resolved = target.resolve(strict=must_exist)
        try:
            resolved.relative_to(self.vault_path)
        except ValueError as exc:
            raise KnowledgeAccessDenied("Путь выходит за пределы Obsidian vault.") from exc
        return resolved

    def list_documents(self, limit: int = 200) -> list[str]:
        if not self.vault_path.is_dir():
            raise KnowledgeProviderError("Obsidian vault не найден или недоступен.")
        cap = max(1, min(int(limit), 1000))
        results: list[str] = []
        for path in sorted(
            self.vault_path.rglob("*.md"),
            key=lambda item: (
                len(item.relative_to(self.vault_path).parts),
                item.relative_to(self.vault_path).as_posix().casefold(),
            ),
        ):
            try:
                resolved = path.resolve(strict=True)
                resolved.relative_to(self.vault_path)
            except (OSError, ValueError):
                continue
            if not resolved.is_file() or resolved.stat().st_size > self.max_document_bytes:
                continue
            results.append(resolved.relative_to(self.vault_path).as_posix())
            if len(results) >= cap:
                break
        return results

    def read_document(self, relative_path: str) -> KnowledgeDocument:
        path = self._resolve(relative_path, must_exist=True)
        if not path.is_file() or path.stat().st_size > self.max_document_bytes:
            raise KnowledgeAccessDenied("Файл отсутствует, не является обычным файлом или превышает лимит.")
        try:
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise KnowledgeProviderError("Не удалось прочитать Markdown-файл Obsidian.") from exc
        title = path.stem
        match = re.search(r"(?m)^#\s+(.+?)\s*$", content)
        if match:
            title = match.group(1).strip()
        stat = path.stat()
        return KnowledgeDocument(
            provider=self.provider,
            document_id=path.relative_to(self.vault_path).as_posix(),
            title=title,
            content=content,
            source_uri=f"obsidian://open?vault={self.vault_path.name}&file={path.stem}",
            revision=f"{stat.st_mtime_ns}:{stat.st_size}",
        )

    def write_document(self, relative_path: str, content: str, *, approved: bool = False) -> str:
        """Write only after an upstream exact-payload approval has been supplied."""
        if approved is not True:
            raise KnowledgeAccessDenied("Запись в Obsidian требует отдельного подтверждения.")
        path = self._resolve(relative_path, must_exist=False)
        payload = str(content)
        encoded = payload.encode("utf-8")
        if len(encoded) > self.max_document_bytes:
            raise KnowledgeAccessDenied("Документ превышает допустимый размер.")
        path.parent.mkdir(parents=True, exist_ok=True)
        # Re-resolve after directory creation to catch symlinked parent directories.
        path = self._resolve(relative_path, must_exist=False)
        fd, temporary_name = tempfile.mkstemp(prefix=".oleg-", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_name, path)
        except OSError as exc:
            try:
                os.unlink(temporary_name)
            except OSError:
                pass
            raise KnowledgeProviderError("Не удалось атомарно сохранить Markdown-файл.") from exc
        return path.relative_to(self.vault_path).as_posix()


HttpTransport = Callable[[str, str, dict[str, str], dict[str, Any] | None], dict[str, Any]]


def _default_http_transport(method: str, url: str, headers: dict[str, str], payload: dict[str, Any] | None) -> dict[str, Any]:
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = Request(url, data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=20) as response:
            raw = response.read(2_000_001)
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise KnowledgeProviderError(f"Notion API request failed: {type(exc).__name__}") from exc
    if len(raw) > 2_000_000:
        raise KnowledgeProviderError("Notion API response exceeded the configured size limit.")
    try:
        result = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise KnowledgeProviderError("Notion API returned invalid JSON.") from exc
    if not isinstance(result, dict):
        raise KnowledgeProviderError("Notion API returned an unexpected response shape.")
    return result


class NotionReadOnlyAdapter:
    """Notion API reader. Token is injected by a secret provider; never persisted here."""

    provider = "notion"
    API_BASE = "https://api.notion.com/v1"
    API_VERSION = "2022-06-28"

    def __init__(
        self,
        token: str,
        *,
        transport: HttpTransport = _default_http_transport,
        max_pages: int = 50,
        max_blocks_per_page: int = 500,
    ) -> None:
        secret = str(token or "").strip()
        if not secret:
            raise KnowledgeAccessDenied("Notion integration token is not configured.")
        self._token = secret
        self._transport = transport
        self.max_pages = max(1, min(int(max_pages), 100))
        self.max_blocks_per_page = max(1, min(int(max_blocks_per_page), 1000))

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Notion-Version": self.API_VERSION,
            "Content-Type": "application/json",
        }
        result = self._transport(method, f"{self.API_BASE}{path}", headers, payload)
        if result.get("object") == "error" or result.get("status", 200) >= 400:
            code = str(result.get("code") or "provider_error")
            raise KnowledgeProviderError(f"Notion API rejected the request ({code}).")
        return result

    @staticmethod
    def _plain_text(rich_text: Any) -> str:
        if not isinstance(rich_text, list):
            return ""
        return "".join(
            str(item.get("plain_text") or "")
            for item in rich_text if isinstance(item, dict)
        )

    @classmethod
    def _block_text(cls, block: dict[str, Any]) -> str:
        kind = str(block.get("type") or "")
        payload = block.get(kind)
        if not isinstance(payload, dict):
            return ""
        if kind == "child_page":
            return str(payload.get("title") or "")
        if kind == "child_database":
            return str(payload.get("title") or "")
        text = cls._plain_text(payload.get("rich_text"))
        if kind == "bookmark":
            return text or str(payload.get("url") or "")
        if kind == "code":
            language = str(payload.get("language") or "")
            return f"```{language}\n{text}\n```" if text else ""
        return text

    def search_pages(self, query: str, limit: int = 20) -> list[dict[str, str]]:
        cap = max(1, min(int(limit), self.max_pages))
        results: list[dict[str, str]] = []
        cursor: str | None = None
        while len(results) < cap:
            payload: dict[str, Any] = {"page_size": min(100, cap - len(results))}
            if str(query or "").strip():
                payload["query"] = str(query).strip()[:200]
            if cursor:
                payload["start_cursor"] = cursor
            response = self._request("POST", "/search", payload)
            for item in response.get("results", []):
                if not isinstance(item, dict) or item.get("object") != "page":
                    continue
                props = item.get("properties") or {}
                title = ""
                for prop in props.values():
                    if isinstance(prop, dict) and prop.get("type") == "title":
                        title = self._plain_text(prop.get("title"))
                        break
                results.append({
                    "id": str(item.get("id") or ""),
                    "title": title or "Untitled",
                    "url": str(item.get("url") or ""),
                    "last_edited_time": str(item.get("last_edited_time") or ""),
                })
                if len(results) >= cap:
                    break
            if not response.get("has_more") or not response.get("next_cursor"):
                break
            cursor = str(response["next_cursor"])
        return results

    def read_page(self, page_id: str) -> KnowledgeDocument:
        normalized = str(page_id or "").strip()
        if not re.fullmatch(r"[0-9a-fA-F-]{32,36}", normalized):
            raise KnowledgeAccessDenied("Invalid Notion page ID.")
        page = self._request("GET", f"/pages/{normalized}")
        title = "Untitled"
        for prop in (page.get("properties") or {}).values():
            if isinstance(prop, dict) and prop.get("type") == "title":
                title = self._plain_text(prop.get("title")) or title
                break
        blocks: list[str] = []
        cursor: str | None = None
        while len(blocks) < self.max_blocks_per_page:
            suffix = f"?page_size={min(100, self.max_blocks_per_page-len(blocks))}"
            if cursor:
                suffix += f"&start_cursor={cursor}"
            response = self._request("GET", f"/blocks/{normalized}/children{suffix}")
            for block in response.get("results", []):
                if isinstance(block, dict):
                    value = self._block_text(block)
                    if value:
                        blocks.append(value)
                if len(blocks) >= self.max_blocks_per_page:
                    break
            if not response.get("has_more") or not response.get("next_cursor"):
                break
            cursor = str(response["next_cursor"])
        return KnowledgeDocument(
            provider=self.provider,
            document_id=normalized,
            title=title,
            content="\n\n".join(blocks),
            source_uri=str(page.get("url") or f"notion://page/{normalized}"),
            revision=str(page.get("last_edited_time") or ""),
        )


class KnowledgeIntegrationRegistry:
    """Small explicit registry; it never discovers or executes provider code dynamically."""

    def __init__(self) -> None:
        self._providers: dict[str, Any] = {}

    def register(self, provider: str, adapter: Any) -> None:
        key = str(provider or "").strip().lower()
        if key not in {"obsidian", "notion"}:
            raise KnowledgeAccessDenied("Unknown knowledge provider.")
        if key in self._providers:
            raise KnowledgeAccessDenied("Knowledge provider is already registered.")
        if getattr(adapter, "provider", None) != key:
            raise KnowledgeAccessDenied("Adapter identity does not match provider.")
        self._providers[key] = adapter

    def get(self, provider: str) -> Any:
        key = str(provider or "").strip().lower()
        try:
            return self._providers[key]
        except KeyError as exc:
            raise KnowledgeAccessDenied("Knowledge provider is not connected.") from exc

    def providers(self) -> tuple[str, ...]:
        return tuple(sorted(self._providers))
