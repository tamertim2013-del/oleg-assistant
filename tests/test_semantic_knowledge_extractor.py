import json

from app.core.database import Database
from app.core.knowledge_graph import KnowledgeGraphManager
from app.core.semantic_knowledge_extractor import SemanticKnowledgeExtractor


class FakeOllama:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def chat(self, model, messages):
        self.calls.append((model, messages))
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def _seed_graph(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    project_id = db.upsert_knowledge_node("project", "CROWN & REALM", "Game project")
    db.save_rag_document(
        doc_id="semantic-doc", path="/library/game.md", title="Game architecture",
        sha256="abc", indexed_at="2026-12-27T10:00:00+00:00",
        chunks=[{"chunk_id": "semantic-chunk", "ordinal": 0,
                 "text": "CROWN & REALM uses a deterministic construction simulation with persistent workers.",
                 "vector": b"", "model": "test", "dim": 0}],
    )
    KnowledgeGraphManager(db).sync_sources()
    return db, project_id


def test_semantic_extractor_creates_only_reviewable_evidence_backed_suggestions(tmp_path):
    db, project_id = _seed_graph(tmp_path)
    quote = "uses a deterministic construction simulation"
    client = FakeOllama(json.dumps({"links": [{
        "target_node_id": project_id, "relation_type": "implements", "evidence_quote": quote,
    }]}))
    result = SemanticKnowledgeExtractor(db, client).propose("qwen2.5:7b")

    suggestions = db.list_knowledge_edge_suggestions()
    assert result == {
        "chunks_considered": 1, "model_candidates": 1,
        "suggestions_created": 1, "model_errors": 0,
    }
    assert len(client.calls) == 1
    assert client.calls[0][0] == "qwen2.5:7b"
    assert suggestions[0]["target_id"] == project_id
    assert suggestions[0]["relation_type"] == "implements"
    assert quote in suggestions[0]["evidence_text"]
    assert suggestions[0]["evidence_source_id"] == "semantic-chunk"
    assert suggestions[0]["evidence_source_type"] == "rag_chunk_ai"
    assert suggestions[0]["confidence"] == 0.5
    assert db.list_knowledge_edges() == []


def test_semantic_extractor_rejects_unknown_nodes_relations_and_nonverbatim_evidence(tmp_path):
    db, project_id = _seed_graph(tmp_path)
    client = FakeOllama(json.dumps({"links": [
        {"target_node_id": "invented-id", "relation_type": "related_to",
         "evidence_quote": "CROWN & REALM uses a deterministic"},
        {"target_node_id": project_id, "relation_type": "executes_shell",
         "evidence_quote": "CROWN & REALM uses a deterministic"},
        {"target_node_id": project_id, "relation_type": "related_to",
         "evidence_quote": "The project is obviously about games"},
    ]}))
    result = SemanticKnowledgeExtractor(db, client).propose("qwen2.5:7b")
    assert result["model_candidates"] == 0
    assert result["suggestions_created"] == 0
    assert db.list_knowledge_edge_suggestions() == []
    assert db.list_knowledge_edges() == []


def test_semantic_extractor_is_idempotent_and_requires_review(tmp_path):
    db, project_id = _seed_graph(tmp_path)
    client = FakeOllama(json.dumps({"links": [{
        "target_node_id": project_id, "relation_type": "related_to",
        "evidence_quote": "persistent workers",
    }]}))
    extractor = SemanticKnowledgeExtractor(db, client)
    extractor.propose("qwen2.5:7b")
    extractor.propose("qwen2.5:7b")
    pending = db.list_knowledge_edge_suggestions()
    assert len(pending) == 1
    assert db.list_knowledge_edges() == []
    assert db.review_knowledge_edge_suggestion(pending[0]["id"], False)
    assert db.list_knowledge_edges() == []


def test_semantic_extractor_handles_local_model_failure_without_creating_edges(tmp_path):
    db, _ = _seed_graph(tmp_path)
    result = SemanticKnowledgeExtractor(db, FakeOllama(RuntimeError("offline"))).propose("qwen2.5:7b")
    assert result["chunks_considered"] == 1
    assert result["model_errors"] == 1
    assert result["suggestions_created"] == 0
    assert db.list_knowledge_edges() == []


def test_semantic_extractor_rejects_empty_model_name(tmp_path):
    db, _ = _seed_graph(tmp_path)
    try:
        SemanticKnowledgeExtractor(db, FakeOllama("{}")).propose("")
    except ValueError:
        pass
    else:
        raise AssertionError("An explicit local model is required")


def test_semantic_extractor_never_sends_financial_or_archived_nodes_to_model(tmp_path):
    db, project_id = _seed_graph(tmp_path)
    finance_id = db.upsert_knowledge_node(
        "project", "Private finance balance 987654", "Sensitive finance record",
        source_type="finance", source_id="private-finance",
    )
    archived_memory_id = db.create_memory(
        "Archived decision", "Do not use this archived information", category="projects"
    )
    db.archive_memory(archived_memory_id)
    db.create_note("Temporary private note", "This source will be deleted")
    stale_note_id = db.list_notes()[0]["id"]
    graph = KnowledgeGraphManager(db)
    graph.sync_sources()
    db.delete_note(stale_note_id)
    graph.sync_sources()
    stale_node = next(
        node for node in db.list_knowledge_nodes()
        if node["source_type"] == "note" and node["source_id"] == stale_note_id
    )

    client = FakeOllama(json.dumps({"links": []}))
    SemanticKnowledgeExtractor(db, client).propose("qwen2.5:7b")

    payload = json.loads(client.calls[0][1][1]["content"])
    candidate_ids = {item["id"] for item in payload["candidate_nodes"]}
    candidate_titles = {item["title"] for item in payload["candidate_nodes"]}

    assert project_id in candidate_ids
    assert finance_id not in candidate_ids
    assert stale_node["id"] not in candidate_ids
    assert "Private finance balance 987654" not in candidate_titles
    assert not any("Archived decision" in title for title in candidate_titles)
    assert not any("Temporary private note" in title for title in candidate_titles)


def test_semantic_extractor_skips_stale_rag_document_sources(tmp_path):
    db, _ = _seed_graph(tmp_path)
    db.mark_stale_knowledge_nodes("rag_document", set())
    client = FakeOllama(json.dumps({"links": []}))

    result = SemanticKnowledgeExtractor(db, client).propose("qwen2.5:7b")

    assert result == {
        "chunks_considered": 0, "model_candidates": 0,
        "suggestions_created": 0, "model_errors": 0,
    }
    assert client.calls == []
    assert db.list_knowledge_edge_suggestions() == []


def test_first_party_semantic_extractor_writes_only_core_review_suggestions(tmp_path):
    from app.core.knowledge_core import OlegKnowledgeCore

    db = Database(tmp_path / "oleg.sqlite3")
    core = OlegKnowledgeCore(db)
    source_entity = core.upsert_entity("Knowledge Core", entity_type="project", group_key="Oleg")
    target_entity = core.upsert_entity("RAG Engine", entity_type="concept", group_key="Oleg")
    db.save_rag_document(
        doc_id="first-party-semantic-doc", path="/library/knowledge.md", title="Knowledge architecture",
        sha256="def", indexed_at="2026-12-31T08:00:00+05:00",
        chunks=[{"chunk_id": "first-party-semantic-chunk", "ordinal": 0,
                 "text": "Knowledge Core supports the RAG Engine through evidence-backed retrieval.",
                 "vector": b"", "model": "test", "dim": 0}],
    )
    graph = KnowledgeGraphManager(db, knowledge_core=core)
    graph.sync_sources()
    projected = {
        str(node["source_id"]): str(node["id"])
        for node in db.list_knowledge_nodes()
        if node.get("source_type") == "oleg_knowledge_entity"
    }
    quote = "Knowledge Core supports the RAG Engine"
    client = FakeOllama(json.dumps({"links": [{
        "source_node_id": projected[source_entity],
        "target_node_id": projected[target_entity],
        "relation_type": "supports",
        "evidence_quote": quote,
    }]}))
    result = graph.propose_first_party_semantic_relations("qwen3.5:4b", client=client)

    pending = core.graph_snapshot()["suggestions"]
    assert result == {
        "chunks_considered": 1, "model_candidates": 1,
        "suggestions_created": 1, "model_errors": 0,
    }
    assert len(pending) == 1
    assert pending[0]["source_entity_id"] == source_entity
    assert pending[0]["target_entity_id"] == target_entity
    assert pending[0]["evidence_document_id"].startswith("okd_")
    assert quote in pending[0]["evidence_text"]
    assert core.graph_snapshot()["relations"] == []
    assert db.list_knowledge_edge_suggestions() == []


def test_first_party_semantic_extractor_rejects_unknown_or_self_entities(tmp_path):
    from app.core.knowledge_core import OlegKnowledgeCore

    db = Database(tmp_path / "oleg.sqlite3")
    core = OlegKnowledgeCore(db)
    entity = core.upsert_entity("Only entity", entity_type="concept")
    second_entity = core.upsert_entity("Second entity", entity_type="concept")
    db.save_rag_document(
        doc_id="first-party-invalid-doc", path="/library/invalid.md", title="Invalid",
        sha256="ghi", indexed_at="2026-12-31T08:00:00+05:00",
        chunks=[{"chunk_id": "first-party-invalid-chunk", "ordinal": 0,
                 "text": "Only entity is a stable and useful concept in this document.",
                 "vector": b"", "model": "test", "dim": 0}],
    )
    graph = KnowledgeGraphManager(db, knowledge_core=core)
    graph.sync_sources()
    projected = {
        str(node["source_id"]): str(node["id"])
        for node in db.list_knowledge_nodes()
        if node.get("source_type") == "oleg_knowledge_entity"
    }
    client = FakeOllama(json.dumps({"links": [
        {"source_node_id": projected[entity], "target_node_id": projected[entity],
         "relation_type": "related_to", "evidence_quote": "Only entity is a stable"},
        {"source_node_id": "invented", "target_node_id": projected[second_entity],
         "relation_type": "related_to", "evidence_quote": "Only entity is a stable"},
    ]}))
    result = SemanticKnowledgeExtractor(db, client, knowledge_core=core).propose_first_party_relations("qwen3.5:4b")
    assert result["model_candidates"] == 0
    assert result["suggestions_created"] == 0
    assert core.graph_snapshot()["suggestions"] == []
    assert core.graph_snapshot()["relations"] == []
