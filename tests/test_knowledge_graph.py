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

    assert first == {"memories": 1, "reminders": 1, "agent_tasks": 1}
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
