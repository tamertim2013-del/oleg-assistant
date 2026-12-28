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
