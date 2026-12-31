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

    assert first == {
        "memories": 1, "reminders": 1, "agent_tasks": 1, "documents": 0,
        "notes": 0, "conversations": 0, "dependencies": 0,
    }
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


def test_graph_sync_projects_notes_conversations_and_explicit_task_dependencies(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    db.create_note("Project brief", "Keep the architecture local and auditable.")
    note = db.list_notes()[0]
    conversation_id = db.create_conversation("Discuss project architecture")
    db.add_message(conversation_id, "user", "A private message body must not be copied into graph metadata.")
    prerequisite_id = db.create_agent_task(
        "Prepare architecture", "Write the initial architecture", idempotency_key="kg-prereq"
    )
    dependent_id = db.create_agent_task(
        "Implement graph", "Implement graph projection", idempotency_key="kg-dependent"
    )
    db.add_task_dependency(dependent_id, prerequisite_id)

    graph = KnowledgeGraphManager(db)
    counts = graph.sync_sources()
    snapshot = graph.snapshot()
    nodes = {(node["source_type"], node["source_id"]): node for node in snapshot["knowledge_nodes"]}

    assert counts["notes"] == 1
    assert counts["conversations"] == 1
    assert counts["dependencies"] == 1
    assert ("note", note["id"]) in nodes
    assert nodes[("note", note["id"])]["description"] == "Keep the architecture local and auditable."
    conversation = nodes[("conversation", conversation_id)]
    assert conversation["title"] == "Discuss project architecture"
    assert "private message body" not in str(conversation)
    agent_nodes = {key[1]: value for key, value in nodes.items() if key[0] == "agent_task"}
    dependency_edge = next(edge for edge in snapshot["knowledge_edges"]
                           if edge["relation_type"] == "depends_on")
    assert dependency_edge["source_id"] == agent_nodes[dependent_id]["id"]
    assert dependency_edge["target_id"] == agent_nodes[prerequisite_id]["id"]

    second = graph.sync_sources()
    assert second["notes"] == 1 and second["conversations"] == 1
    assert second["dependencies"] == 1
    assert len([edge for edge in db.list_knowledge_edges() if edge["relation_type"] == "depends_on"]) == 1


def test_source_reconciliation_marks_missing_projection_stale_without_deleting_edges(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    db.create_note("Project note", "Original source content")
    note_id = db.list_notes()[0]["id"]
    graph = KnowledgeGraphManager(db)
    graph.sync_sources()

    projected = next(
        node for node in db.list_knowledge_nodes()
        if node["source_type"] == "note" and node["source_id"] == note_id
    )
    manual = db.upsert_knowledge_node(
        "project", "Manual project link", "User-authored graph node",
        source_type="manual", source_id="manual-project",
    )
    edge_id = db.create_knowledge_edge(
        projected["id"], manual, "related_to", "User-authored relationship",
    )

    db.delete_note(note_id)
    graph.sync_sources()

    stale = next(node for node in db.list_knowledge_nodes() if node["id"] == projected["id"])
    assert stale["metadata"]["projection_status"] == "stale"
    assert stale["metadata"]["stale_since"]
    assert any(edge["id"] == edge_id for edge in db.list_knowledge_edges())
    assert next(node for node in db.list_knowledge_nodes() if node["id"] == manual)["source_type"] == "manual"


def test_source_reconciliation_does_not_mark_conversations_outside_sidebar_limit_stale(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    conversation_ids = [db.create_conversation() for _ in range(105)]
    graph = KnowledgeGraphManager(db)
    old_id = conversation_ids[0]
    old_node_id = db.upsert_knowledge_node(
        "conversation", "Older conversation", "",
        source_type="conversation", source_id=old_id,
    )
    graph.sync_sources()

    old_node = next(node for node in db.list_knowledge_nodes() if node["id"] == old_node_id)
    assert old_node["metadata"].get("projection_status") != "stale"

    db.mark_stale_knowledge_nodes("conversation", db.list_all_conversation_ids())
    refreshed = next(node for node in db.list_knowledge_nodes() if node["id"] == old_node["id"])
    assert refreshed["metadata"].get("projection_status") != "stale"

def test_reappearing_projected_source_clears_stale_state(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    db.create_note("Recoverable note", "Original source content")
    note_id = db.list_notes()[0]["id"]
    graph = KnowledgeGraphManager(db)
    graph.sync_sources()

    projected = next(
        node for node in db.list_knowledge_nodes()
        if node["source_type"] == "note" and node["source_id"] == note_id
    )
    db.delete_note(note_id)
    graph.sync_sources()
    stale = next(node for node in db.list_knowledge_nodes() if node["id"] == projected["id"])
    assert stale["metadata"]["projection_status"] == "stale"

    restored_id = db.upsert_knowledge_node(
        "note", "Recoverable note", "Restored source content",
        source_type="note", source_id=note_id,
        metadata={"updated_at": "2026-12-27T20:00:00+00:00"},
    )
    assert restored_id == projected["id"]
    restored = next(node for node in db.list_knowledge_nodes() if node["id"] == projected["id"])
    assert restored["metadata"] == {"updated_at": "2026-12-27T20:00:00+00:00"}



def test_document_mentions_exclude_financial_archived_and_stale_nodes(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    public_id = db.upsert_knowledge_node("project", "Public Atlas project")
    finance_id = db.upsert_knowledge_node(
        "project", "Private finance balance 987654",
        source_type="finance", source_id="private-finance",
    )
    archived_id = db.create_memory(
        "Archived strategic plan", "Confidential archived project details", category="projects"
    )
    db.archive_memory(archived_id)
    db.create_note("Deleted temporary record", "This source will be removed")
    stale_note_id = db.list_notes()[0]["id"]
    db.save_rag_document(
        doc_id="privacy-doc", path="/library/privacy.md", title="Privacy document",
        sha256="privacy-hash", indexed_at="2026-12-28T10:00:00+00:00",
        chunks=[{
            "chunk_id": "privacy-chunk", "ordinal": 0,
            "text": (
                "Public Atlas project references Private finance balance 987654, "
                "Archived strategic plan, and Deleted temporary record."
            ),
            "vector": b"", "model": "test", "dim": 0,
        }],
    )
    graph = KnowledgeGraphManager(db)
    graph.sync_sources()
    stale_node = next(
        node for node in db.list_knowledge_nodes()
        if node["source_type"] == "note" and node["source_id"] == stale_note_id
    )
    archived_node = next(
        node for node in db.list_knowledge_nodes()
        if node["source_type"] == "memory" and node["source_id"] == archived_id
    )
    db.delete_note(stale_note_id)
    graph.sync_sources()

    created = graph.propose_document_mentions()
    suggestions = db.list_knowledge_edge_suggestions()

    assert created == 1
    assert len(suggestions) == 1
    assert suggestions[0]["target_id"] == public_id
    assert suggestions[0]["target_id"] != finance_id
    assert suggestions[0]["target_id"] != stale_node["id"]
    assert suggestions[0]["target_id"] != archived_node["id"]
    assert suggestions[0]["target_title"] == "Public Atlas project"


def test_first_party_knowledge_projects_into_existing_graph_idempotently(tmp_path):
    from app.core.knowledge_core import OlegKnowledgeCore

    db = Database(tmp_path / "oleg.sqlite3")
    core = OlegKnowledgeCore(db)
    document = core.upsert_document(
        "Oleg architecture", "Memory Engine depends on Knowledge Core.",
        source_type="oleg", source_ref="architecture-note",
    )
    memory = core.upsert_entity("Memory Engine", entity_type="concept", group_key="Oleg")
    knowledge = core.upsert_entity("Knowledge Core", entity_type="project", group_key="Oleg")
    suggestion = core.suggest_relation(
        memory, knowledge, "depends_on", confidence=.9,
        evidence_text="Memory Engine depends on Knowledge Core.",
        evidence_document_id=document["id"],
    )
    assert core.review_relation_suggestion(suggestion, accept=True) == "accepted"

    graph = KnowledgeGraphManager(db, knowledge_core=core)
    graph.sync_sources()
    first_nodes = db.list_knowledge_nodes()
    first_edges = db.list_knowledge_edges()
    graph.sync_sources()
    second_nodes = db.list_knowledge_nodes()
    second_edges = db.list_knowledge_edges()

    assert len(first_nodes) == 3
    assert len(second_nodes) == 3
    assert len(first_edges) == 1
    assert len(second_edges) == 1
    assert {node["source_type"] for node in second_nodes} == {
        "oleg_knowledge_document", "oleg_knowledge_entity"
    }
    assert any(edge["relation_type"] == "depends_on" for edge in second_edges)


def test_first_party_projection_keeps_user_graph_nodes_and_edges(tmp_path):
    from app.core.knowledge_core import OlegKnowledgeCore

    db = Database(tmp_path / "oleg.sqlite3")
    manual_a = db.upsert_knowledge_node("project", "Manual project")
    manual_b = db.upsert_knowledge_node("decision", "Manual decision")
    manual_edge = db.create_knowledge_edge(manual_a, manual_b, "contains")
    core = OlegKnowledgeCore(db)
    core.upsert_entity("First-party entity")
    KnowledgeGraphManager(db, knowledge_core=core).sync_sources()

    assert {node["id"] for node in db.list_knowledge_nodes()} >= {manual_a, manual_b}
    assert any(edge["id"] == manual_edge for edge in db.list_knowledge_edges())



def test_first_party_relation_suggestions_are_reviewed_through_graph_snapshot(tmp_path):
    from app.core.knowledge_core import OlegKnowledgeCore

    db = Database(tmp_path / "oleg.sqlite3")
    core = OlegKnowledgeCore(db)
    document = core.upsert_document(
        "Architecture", "Memory Engine depends on Knowledge Core.",
        source_type="oleg", source_ref="architecture",
    )
    source_id = core.upsert_entity("Memory Engine", entity_type="concept")
    target_id = core.upsert_entity("Knowledge Core", entity_type="project")
    suggestion_id = core.suggest_relation(
        source_id, target_id, "depends_on", confidence=0.91,
        evidence_text="Memory Engine depends on Knowledge Core.",
        evidence_document_id=document["id"],
    )
    graph = KnowledgeGraphManager(db, knowledge_core=core)
    graph.sync_sources()

    before = graph.snapshot()
    pending = next(item for item in before["knowledge_suggestions"] if item["id"] == suggestion_id)
    assert pending["first_party_core"] is True
    assert pending["source_id"] != source_id
    assert pending["target_id"] != target_id
    assert not before["knowledge_edges"]

    assert graph.review_first_party_suggestion(suggestion_id, True) is True
    after = graph.snapshot()
    assert all(item["id"] != suggestion_id for item in after["knowledge_suggestions"])
    assert len(after["knowledge_edges"]) == 1
    assert after["knowledge_edges"][0]["relation_type"] == "depends_on"
    assert graph.review_first_party_suggestion(suggestion_id, True) is False
