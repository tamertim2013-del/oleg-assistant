from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.core.knowledge_integrations import (
    KnowledgeAccessDenied,
    KnowledgeIntegrationRegistry,
    KnowledgeProviderError,
    NotionReadOnlyAdapter,
    ObsidianVaultAdapter,
)


def test_obsidian_lists_and_reads_only_markdown_inside_vault(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "Project.md").write_text("# Project Atlas\n\nLocal-first knowledge.", encoding="utf-8")
    (vault / "ignore.txt").write_text("not markdown", encoding="utf-8")
    (vault / "nested").mkdir()
    (vault / "nested" / "Plan.md").write_text("# Plan\nNext steps", encoding="utf-8")

    adapter = ObsidianVaultAdapter(vault)
    assert adapter.list_documents() == ["Project.md", "nested/Plan.md"]
    document = adapter.read_document("Project.md")
    assert document.provider == "obsidian"
    assert document.title == "Project Atlas"
    assert "Local-first knowledge." in document.content
    assert "obsidian://" in document.source_uri


@pytest.mark.parametrize("path", ["../outside.md", "/outside.md", "nested/../../outside.md", "notes.txt", ""])
def test_obsidian_rejects_unsafe_or_non_markdown_paths(tmp_path: Path, path: str):
    adapter = ObsidianVaultAdapter(tmp_path / "vault")
    with pytest.raises(KnowledgeAccessDenied):
        adapter.read_document(path)


def test_obsidian_write_requires_approval_and_is_atomic(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    adapter = ObsidianVaultAdapter(vault)
    with pytest.raises(KnowledgeAccessDenied):
        adapter.write_document("Notes/Approved.md", "# no", approved=False)

    saved = adapter.write_document("Notes/Approved.md", "# Approved\nSafe write", approved=True)
    assert saved == "Notes/Approved.md"
    assert (vault / saved).read_text(encoding="utf-8") == "# Approved\nSafe write"
    assert not list((vault / "Notes").glob(".oleg-*.tmp"))


def test_obsidian_rejects_symlink_escape(tmp_path: Path):
    vault = tmp_path / "vault"
    outside = tmp_path / "outside"
    vault.mkdir()
    outside.mkdir()
    (outside / "secret.md").write_text("private", encoding="utf-8")
    link = vault / "linked"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is unavailable in this environment.")

    adapter = ObsidianVaultAdapter(vault)
    with pytest.raises(KnowledgeAccessDenied):
        adapter.read_document("linked/secret.md")
    with pytest.raises(KnowledgeAccessDenied):
        adapter.write_document("linked/new.md", "no", approved=True)


def test_notion_search_and_read_page_use_injected_token_and_bound_results():
    calls = []

    def transport(method, url, headers, payload):
        calls.append((method, url, headers, payload))
        if url.endswith("/search"):
            return {
                "object": "list",
                "results": [{
                    "object": "page",
                    "id": "01234567-89ab-cdef-0123-456789abcdef",
                    "url": "https://www.notion.so/Project-0123456789abcdef0123456789abcdef",
                    "last_edited_time": "2026-12-31T10:00:00.000Z",
                    "properties": {"Name": {"type": "title", "title": [{"plain_text": "Project Atlas"}]}},
                }],
                "has_more": False,
            }
        if "/pages/" in url:
            return {
                "object": "page",
                "url": "https://www.notion.so/Project-0123456789abcdef0123456789abcdef",
                "last_edited_time": "2026-12-31T10:00:00.000Z",
                "properties": {"Name": {"type": "title", "title": [{"plain_text": "Project Atlas"}]}},
            }
        if "/blocks/" in url:
            return {
                "object": "list",
                "results": [
                    {"type": "heading_1", "heading_1": {"rich_text": [{"plain_text": "Architecture"}]}},
                    {"type": "paragraph", "paragraph": {"rich_text": [{"plain_text": "Keep Oleg local-first."}]}},
                ],
                "has_more": False,
            }
        raise AssertionError(url)

    adapter = NotionReadOnlyAdapter("secret-token", transport=transport)
    pages = adapter.search_pages("Project", limit=5)
    assert pages[0]["title"] == "Project Atlas"
    document = adapter.read_page(pages[0]["id"])
    assert document.title == "Project Atlas"
    assert "Keep Oleg local-first." in document.content
    assert all(call[2]["Authorization"] == "Bearer secret-token" for call in calls)
    assert all(call[2]["Notion-Version"] == "2022-06-28" for call in calls)


def test_notion_rejects_invalid_page_ids_and_empty_credentials():
    with pytest.raises(KnowledgeAccessDenied):
        NotionReadOnlyAdapter("")
    adapter = NotionReadOnlyAdapter("token", transport=lambda *_: {})
    with pytest.raises(KnowledgeAccessDenied):
        adapter.read_page("not-a-page-id")


def test_notion_provider_errors_do_not_expose_token():
    def failed_transport(*_args):
        raise KnowledgeProviderError("Notion API request failed: HTTPError")

    adapter = NotionReadOnlyAdapter("do-not-log-this-token", transport=failed_transport)
    with pytest.raises(KnowledgeProviderError) as error:
        adapter.search_pages("secret")
    assert "do-not-log-this-token" not in str(error.value)


def test_registry_accepts_only_explicit_matching_provider_adapters(tmp_path: Path):
    registry = KnowledgeIntegrationRegistry()
    obsidian = ObsidianVaultAdapter(tmp_path / "vault")
    registry.register("obsidian", obsidian)
    assert registry.providers() == ("obsidian",)
    assert registry.get("obsidian") is obsidian
    with pytest.raises(KnowledgeAccessDenied):
        registry.register("notion", obsidian)
    with pytest.raises(KnowledgeAccessDenied):
        registry.register("obsidian", obsidian)
    with pytest.raises(KnowledgeAccessDenied):
        registry.get("notion")
