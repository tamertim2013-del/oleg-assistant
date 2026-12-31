from app.core.database import Database
from app.core.hybrid_knowledge_retrieval import HybridKnowledgeRetriever
from app.core.knowledge_core import OlegKnowledgeCore


def make(tmp_path):
    core = OlegKnowledgeCore(Database(tmp_path / "oleg.sqlite3"))
    return core


def test_hybrid_search_returns_ranked_documents_facts_and_provenance(tmp_path):
    core = make(tmp_path)
    document = core.upsert_document(
        "Knowledge Core architecture",
        "Oleg owns first-party knowledge storage and source provenance.",
        source_type="manual", source_ref="architecture-note",
        source_uri="file:///knowledge/architecture.md", source_revision="rev-4",
    )
    core.add_fact("Oleg", "owns", "Knowledge Core", document_id=document["id"])
    results = HybridKnowledgeRetriever(core).search("Oleg Knowledge Core", limit=10)

    assert results
    assert results[0]["kind"] in {"document", "fact", "entity"}
    doc = next(item for item in results if item["kind"] == "document")
    assert doc["id"] == document["id"]
    assert doc["provenance"]["sources"][0]["source_ref"] == "architecture-note"
    assert doc["provenance"]["sources"][0]["source_revision"] == "rev-4"
    assert any(item["kind"] == "fact" for item in results)


def test_confirmed_graph_neighbour_receives_boost_but_pending_does_not(tmp_path):
    core = make(tmp_path)
    source = core.upsert_entity("Memory Engine", entity_type="project", group_key="Oleg")
    confirmed = core.upsert_entity("Knowledge Retrieval", entity_type="concept", group_key="Oleg")
    pending = core.upsert_entity("Unreviewed Guess", entity_type="concept", group_key="Oleg")
    core.suggest_relation(source, confirmed, "supports", confidence=.9,
                          evidence_text="Memory Engine supports Knowledge Retrieval.")
    core.suggest_relation(source, pending, "related_to", confidence=.9,
                          evidence_text="Unreviewed possible relation.")
    core.review_relation_suggestion(
        core.graph_snapshot()["suggestions"][0]["id"], accept=True
    )

    results = HybridKnowledgeRetriever(core).search("Memory Engine", limit=10)
    by_title = {item["title"]: item for item in results if item["kind"] == "entity"}

    assert by_title["Knowledge Retrieval"]["provenance"]["confirmed_graph_neighbor"] is True
    assert by_title["Unreviewed Guess"]["provenance"]["confirmed_graph_neighbor"] is False


def test_optional_local_embedding_scorer_is_bounded_and_failure_safe(tmp_path):
    core = make(tmp_path)
    core.upsert_document("Local model", "Ollama embedding retrieval stays local.")
    calls = []

    def similarity(query, candidate):
        calls.append((query, candidate))
        return 10.0

    results = HybridKnowledgeRetriever(
        core, embedding_similarity=similarity, embedding_weight=.5
    ).search("Ollama", limit=5)

    assert results
    assert calls
    assert all(item["score"] <= 10 for item in results)


def test_empty_query_and_embedding_failure_are_safe(tmp_path):
    core = make(tmp_path)
    core.upsert_document("Local model", "Ollama embeddings.")
    assert HybridKnowledgeRetriever(core).search("   ") == []

    def broken(query, candidate):
        raise RuntimeError("local model unavailable")

    results = HybridKnowledgeRetriever(
        core, embedding_similarity=broken, embedding_weight=.5
    ).search("Ollama")
    assert results
