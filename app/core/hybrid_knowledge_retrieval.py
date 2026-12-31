"""Provider-neutral hybrid retrieval over Oleg's first-party Knowledge Core.

The initial ranker combines lexical relevance with confirmed graph-neighbour boosts.
An optional local embedding scorer can be injected; no cloud calls are performed.
"""
from __future__ import annotations

import math
import re
from typing import Any, Callable


_TOKEN = re.compile(r"[a-zа-яё0-9]{2,}", re.IGNORECASE)


def _tokens(value: str) -> list[str]:
    return _TOKEN.findall(str(value or "").casefold())


def _lexical_score(query_tokens: list[str], text: str) -> float:
    """Small BM25-style score with bounded term frequency and document length."""
    tokens = _tokens(text)
    if not tokens or not query_tokens:
        return 0.0
    counts: dict[str, int] = {}
    for token in tokens:
        counts[token] = counts.get(token, 0) + 1
    average_length = 48.0
    length_norm = 1.0 - 0.75 + 0.75 * len(tokens) / average_length
    score = 0.0
    for term in set(query_tokens):
        frequency = counts.get(term, 0)
        if frequency:
            score += (frequency * 2.2) / (frequency + 1.2 * length_norm)
    return score


class HybridKnowledgeRetriever:
    """Return ranked, provenance-preserving facts, documents and graph entities."""

    def __init__(
        self,
        knowledge_core: Any,
        *,
        embedding_similarity: Callable[[str, str], float] | None = None,
        embedding_weight: float = 0.0,
    ) -> None:
        self.core = knowledge_core
        self.embedding_similarity = embedding_similarity
        self.embedding_weight = max(0.0, min(float(embedding_weight), 0.5))

    @classmethod
    def with_local_ollama(
        cls, knowledge_core: Any, database: Any, model: str, *,
        client: Any = None, embedding_weight: float = 0.35,
    ) -> "HybridKnowledgeRetriever":
        """Construct a retriever backed by cached loopback Ollama embeddings."""
        from app.core.local_ollama_embeddings import LocalOllamaEmbeddingProvider

        provider = LocalOllamaEmbeddingProvider(database, model, client)
        return cls(
            knowledge_core, embedding_similarity=provider.similarity,
            embedding_weight=embedding_weight,
        )

    def search(self, query: str, *, limit: int = 10) -> list[dict[str, Any]]:
        query = str(query or "").strip()
        query_tokens = _tokens(query)
        if not query_tokens:
            return []
        limit = max(1, min(int(limit), 50))
        snapshot = self.core.graph_snapshot(limit=1000)
        entities = {str(item["id"]): item for item in snapshot.get("entities", [])}
        confirmed_neighbors: set[str] = set()
        direct_entity_scores: dict[str, float] = {}
        for entity_id, entity in entities.items():
            label = " ".join((str(entity.get("canonical_name") or ""),
                              str(entity.get("description") or "")))
            lexical = _lexical_score(query_tokens, label)
            if lexical > 0:
                direct_entity_scores[entity_id] = lexical
        for relation in snapshot.get("relations", []):
            source = str(relation.get("source_entity_id") or "")
            target = str(relation.get("target_entity_id") or "")
            if source in direct_entity_scores and target in entities:
                confirmed_neighbors.add(target)
            if target in direct_entity_scores and source in entities:
                confirmed_neighbors.add(source)

        results: list[dict[str, Any]] = []

        def add(kind: str, identifier: str, title: str, body: str, provenance: dict[str, Any],
                base_score: float, graph_boost: float = 0.0) -> None:
            score = base_score + graph_boost
            if self.embedding_similarity is not None and self.embedding_weight:
                try:
                    similarity = float(self.embedding_similarity(query, title + " " + body))
                    if math.isfinite(similarity):
                        score += max(0.0, min(1.0, similarity)) * self.embedding_weight
                except (TypeError, ValueError, RuntimeError):
                    # Optional local embedding failures degrade to lexical+graph retrieval.
                    pass
            if score <= 0:
                return
            results.append({
                "kind": kind, "id": identifier, "title": title, "content": body,
                "score": round(score, 6), "provenance": provenance,
            })

        for document in self.core.list_documents(limit=500):
            title = str(document.get("title") or "")
            body = str(document.get("content") or "")
            score = _lexical_score(query_tokens, title + " " + body)
            metadata = document.get("metadata") or {}
            source_rows = self.core.get_document(str(document["id"])) or {}
            sources = source_rows.get("sources") or []
            provenance = {
                "document_id": str(document["id"]),
                "sources": [{
                    "source_type": str(source.get("source_type") or ""),
                    "source_ref": str(source.get("source_ref") or ""),
                    "source_uri": str(source.get("source_uri") or ""),
                    "source_revision": str(source.get("source_revision") or ""),
                } for source in sources],
                "group": metadata.get("group"),
            }
            add("document", str(document["id"]), title, body[:1200], provenance, score)

        for fact in self.core.search_facts(query, limit=200):
            title = str(fact.get("subject") or "")
            body = f"{fact.get('subject', '')} — {fact.get('predicate', '')} — {fact.get('object_value', '')}"
            score = _lexical_score(query_tokens, body)
            add("fact", str(fact["id"]), title, body, {
                "document_id": fact.get("document_id"),
                "confidence": fact.get("confidence"),
            }, score)

        for entity_id, entity in entities.items():
            title = str(entity.get("canonical_name") or "")
            body = str(entity.get("description") or "")
            lexical = direct_entity_scores.get(entity_id, 0.0)
            graph_boost = 0.35 if entity_id in confirmed_neighbors else 0.0
            add("entity", entity_id, title, body, {
                "entity_type": entity.get("entity_type"),
                "group": entity.get("group_key"),
                "confirmed_graph_neighbor": entity_id in confirmed_neighbors,
            }, lexical, graph_boost)

        results.sort(key=lambda item: (item["score"], item["kind"], item["id"]), reverse=True)
        return results[:limit]
