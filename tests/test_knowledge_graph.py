from app.core.database import Database
from app.core.knowledge_graph import KnowledgeGraphManager


def test_graph_schema_is_available_and_manual_nodes_can_be_linked(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    project_id = db.upsert_knowledge_node(
        "project", "Oleg", "Personal AI assistant", metadata={"status": "active"}
    )
    decision_id = db.upsert_knowledge_node(
        "decision", "Keep memory local", "SQLite remains the source of truth"
    )

    edge_id = db.create_knowledge_edge(project_id, decision_id, "contains")

    nodes = db.list_knowledge_nodes()
    edges = db.list_knowledge_edges()
    assert {node["id"] for node in nodes} == {project_id, decision_id}
    assert next(node for node in nodes if node["id"] == project_id)["metadata"]["status"] == "active"
    assert any(edge["id"] == edge_id and edge["relation_type"] == "contains" for edge in edges)


def test_graph_source_sync_is_idempotent_and_tracks_existing_records(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    memory_id = db.create_memory("CROWN & REALM", "Game project architecture", "projects")
    reminder_id = db.create_task("Review milestone", "2026-12-30T12:00:00+05:00")
    agent_task_id = db.create_agent_task(
        "Build project map", "Create a visual knowledge graph", idempotency_key="kg-test-task"
    )
    graph = KnowledgeGraphManager(db)

    first = graph.sync_sources()
    first_snapshot = graph.snapshot()
    second = graph.sync_sources()
    second_snapshot = graph.snapshot()

    assert first == {"memories": 1, "reminders": 1, "agent_tasks": 1, "documents": 0}
    assert second == first
    assert len(first_snapshot["knowledge_nodes"]) == 3
    assert len(second_snapshot["knowledge_nodes"]) == 3
    source_ids = {(node["source_type"], node["source_id"]) for node in second_snapshot["knowledge_nodes"]}
    assert {("memory", memory_id), ("reminder", reminder_id), ("agent_task", agent_task_id)} <= source_ids


def test_graph_rejects_self_links_and_deleting_node_cascades_edges(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    left = db.upsert_knowledge_node("project", "Project A")
    right = db.upsert_knowledge_node("idea", "Idea B")
    db.create_knowledge_edge(left, right, "inspires")

    try:
        db.create_knowledge_edge(left, left, "related")
    except ValueError:
        pass
    else:
        raise AssertionError("Self-links must be rejected")

    db.delete_knowledge_node(left)
    assert [node["id"] for node in db.list_knowledge_nodes()] == [right]
    assert db.list_knowledge_edges() == []


def test_document_mentions_are_reviewable_and_never_auto_create_edges(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    project_id = db.upsert_knowledge_node("project", "CROWN & REALM", "Game project")
    db.save_rag_document(
        doc_id="doc-1", path="/library/architecture.md", title="Architecture notes",
        sha256="abc", indexed_at="2026-12-27T10:00:00+00:00",
        chunks=[{"chunk_id": "chunk-1", "ordinal": 0,
                 "text": "The CROWN & REALM project uses a detailed construction simulation.",
                 "vector": b"", "model": "test", "dim": 0}],
    )
    graph = KnowledgeGraphManager(db)
    counts = graph.sync_sources()
    assert counts["documents"] == 1
    assert any(node["source_type"] == "rag_document" for node in db.list_knowledge_nodes())

    created = graph.propose_document_mentions()
    suggestions = db.list_knowledge_edge_suggestions()
    assert created == 1
    assert len(suggestions) == 1
    suggestion = suggestions[0]
    assert suggestion["target_id"] == project_id
    assert suggestion["evidence_source_type"] == "rag_chunk"
    assert suggestion["evidence_source_id"] == "chunk-1"
    assert "CROWN & REALM" in suggestion["evidence_text"]
    assert suggestion["confidence"] == 0.92
    assert db.list_knowledge_edges() == []

    assert db.review_knowledge_edge_suggestion(suggestion["id"], True)
    assert db.list_knowledge_edge_suggestions() == []
    assert len(db.list_knowledge_edges()) == 1
    assert db.list_knowledge_edge_suggestions(status="accepted")[0]["id"] == suggestion["id"]


def test_rejected_document_mention_does_not_create_edge_and_proposals_are_idempotent(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    db.upsert_knowledge_node("idea", "Local-first memory")
    db.save_rag_document(
        doc_id="doc-2", path="/library/memory.md", title="Memory notes",
        sha256="def", indexed_at="2026-12-27T10:00:00+00:00",
        chunks=[{"chunk_id": "chunk-2", "ordinal": 0,
                 "text": "Local-first memory keeps user data on this device.",
                 "vector": b"", "model": "test", "dim": 0}],
    )
    graph = KnowledgeGraphManager(db)
    graph.sync_sources()
    assert graph.propose_document_mentions() == 1
    assert graph.propose_document_mentions() == 1
    pending = db.list_knowledge_edge_suggestions()
    assert len(pending) == 1
    assert db.review_knowledge_edge_suggestion(pending[0]["id"], False)
    assert db.list_knowledge_edges() == []
    assert db.list_knowledge_edge_suggestions() == []
    assert db.list_knowledge_edge_suggestions(status="rejected")[0]["id"] == pending[0]["id"]
