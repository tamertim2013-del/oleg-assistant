"""Cached local Ollama embeddings for first-party Knowledge Core retrieval."""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any
from urllib.parse import urlparse

from app.core.ollama_client import OllamaClient


class LocalOllamaEmbeddingProvider:
    """SQLite-cached cosine similarity backed by a loopback-only Ollama endpoint."""

    def __init__(self, database: Any, model: str, client: OllamaClient | None = None) -> None:
        self.db = database
        self.model = str(model or "").strip()
        if not self.model:
            raise ValueError("An embedding model is required.")
        self.client = client or OllamaClient()
        host = (urlparse(self.client.base_url).hostname or "").casefold()
        if host not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("Local embeddings require a loopback Ollama endpoint.")
        with self.db.connection() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS oleg_knowledge_embeddings(
                    model TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    vector_json TEXT NOT NULL,
                    dimensions INTEGER NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(model, content_hash)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS oleg_knowledge_embedding_index(
                    model TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    document_id TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(model, content_hash, document_id)
                )
            """)

    @staticmethod
    def _hash(text: str) -> str:
        return hashlib.sha256(str(text).encode("utf-8")).hexdigest()

    def _vector(self, text: str) -> list[float]:
        value = str(text or "").strip()
        if not value:
            raise ValueError("Embedding input cannot be empty.")
        digest = self._hash(value)
        with self.db.connection() as connection:
            row = connection.execute(
                "SELECT vector_json FROM oleg_knowledge_embeddings WHERE model=? AND content_hash=?",
                (self.model, digest),
            ).fetchone()
        if row:
            try:
                vector = [float(item) for item in json.loads(row["vector_json"])]
                if vector and all(math.isfinite(item) for item in vector):
                    return vector
            except (TypeError, ValueError, json.JSONDecodeError):
                pass
        vector = self.client.embed(self.model, value)
        if not vector or any(not math.isfinite(item) for item in vector):
            raise ValueError("Embedding provider returned an invalid vector.")
        now = self.db.now() if callable(getattr(self.db, "now", None)) else ""
        with self.db.connection() as connection:
            connection.execute("""
                INSERT INTO oleg_knowledge_embeddings(model,content_hash,vector_json,dimensions,updated_at)
                VALUES(?,?,?,?,?)
                ON CONFLICT(model,content_hash) DO UPDATE SET
                    vector_json=excluded.vector_json,dimensions=excluded.dimensions,
                    updated_at=excluded.updated_at
            """, (self.model, digest, json.dumps(vector), len(vector), now))
        return vector

    def index_documents(self, knowledge_core: Any, *, batch_size: int = 16) -> dict[str, int]:
        """Embed active documents in bounded batches and prune stale document vectors.

        The query vector cache is retained separately; only vectors whose hashes match
        active document title/content payloads are considered part of this index.
        """
        batch_size = max(1, min(int(batch_size), 128))
        documents = knowledge_core.list_documents(limit=500)
        indexed_hashes: set[str] = set()
        embedded = 0
        cached = 0
        for offset in range(0, len(documents), batch_size):
            for document in documents[offset:offset + batch_size]:
                text = " ".join((
                    str(document.get("title") or "").strip(),
                    str(document.get("content") or "").strip(),
                )).strip()
                if not text:
                    continue
                digest = self._hash(text)
                indexed_hashes.add(digest)
                with self.db.connection() as connection:
                    exists = connection.execute(
                        "SELECT 1 FROM oleg_knowledge_embeddings WHERE model=? AND content_hash=?",
                        (self.model, digest),
                    ).fetchone()
                if exists:
                    cached += 1
                else:
                    self._vector(text)
                    embedded += 1
                now = self.db.now() if callable(getattr(self.db, "now", None)) else ""
                with self.db.connection() as connection:
                    connection.execute("""
                        INSERT INTO oleg_knowledge_embedding_index(model,content_hash,document_id,updated_at)
                        VALUES(?,?,?,?)
                        ON CONFLICT(model,content_hash,document_id)
                        DO UPDATE SET updated_at=excluded.updated_at
                    """, (self.model, digest, str(document["id"]), now))
        with self.db.connection() as connection:
            rows = connection.execute(
                "SELECT content_hash,document_id FROM oleg_knowledge_embedding_index WHERE model=?",
                (self.model,),
            ).fetchall()
            active_pairs = {
                (self._hash(" ".join((
                    str(item.get("title") or "").strip(),
                    str(item.get("content") or "").strip(),
                )).strip()), str(item["id"]))
                for item in documents
            }
            stale = [
                (str(row["content_hash"]), str(row["document_id"])) for row in rows
                if (str(row["content_hash"]), str(row["document_id"])) not in active_pairs
            ]
            if stale:
                connection.executemany(
                    "DELETE FROM oleg_knowledge_embedding_index WHERE model=? AND content_hash=? AND document_id=?",
                    [(self.model, digest, doc_id) for digest, doc_id in stale],
                )
        return {
            "documents": len(documents), "embedded": embedded,
            "cached": cached, "stale_removed": len(stale),
        }

    def index_status(self, knowledge_core: Any) -> dict[str, int]:
        """Report active-document coverage for this model without generating vectors."""
        documents = knowledge_core.list_documents(limit=500)
        expected = {
            self._hash(" ".join((
                str(item.get("title") or "").strip(),
                str(item.get("content") or "").strip(),
            )).strip())
            for item in documents
            if str(item.get("title") or "").strip() or str(item.get("content") or "").strip()
        }
        with self.db.connection() as connection:
            rows = connection.execute(
                "SELECT content_hash,document_id FROM oleg_knowledge_embedding_index WHERE model=?",
                (self.model,),
            ).fetchall()
        present = {(str(row["content_hash"]), str(row["document_id"])) for row in rows}
        expected_pairs = {
            (self._hash(" ".join((
                str(item.get("title") or "").strip(),
                str(item.get("content") or "").strip(),
            )).strip()), str(item["id"]))
            for item in documents
        }
        return {
            "documents": len(expected_pairs),
            "indexed": len(expected_pairs & present),
            "missing": len(expected_pairs - present),
            "stale": len(present - expected_pairs),
        }

    def similarity(self, query: str, candidate: str) -> float:
        left = self._vector(query)
        right = self._vector(candidate)
        if len(left) != len(right):
            return 0.0
        dot = sum(a * b for a, b in zip(left, right))
        norm_left = math.sqrt(sum(value * value for value in left))
        norm_right = math.sqrt(sum(value * value for value in right))
        if not norm_left or not norm_right:
            return 0.0
        return max(0.0, min(1.0, dot / (norm_left * norm_right)))
