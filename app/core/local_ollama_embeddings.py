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
