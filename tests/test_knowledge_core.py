from pathlib import Path
import pytest
from app.core.database import Database
from app.core.knowledge_core import KnowledgeCoreError, OlegKnowledgeCore


def make(tmp_path: Path) -> OlegKnowledgeCore:
    return OlegKnowledgeCore(Database(tmp_path / "oleg.sqlite3"))


def test_document_uses_oleg_id_and_keeps_source_provenance(tmp_path):
    k = make(tmp_path)
    item = k.upsert_document("Research", "Source text", source_type="notion",
                             source_ref="page-1", source_uri="https://notion.so/page-1")
    stored = k.get_document(item["id"])
    assert item["id"].startswith("okd_")
    assert stored["content"] == "Source text"
    assert stored["sources"][0]["source_ref"] == "page-1"


def test_external_source_mapping_reuses_oleg_document_id(tmp_path):
    k = make(tmp_path)
    first = k.upsert_document("Imported", "v1", source_type="notion", source_ref="page-9")
    second = k.upsert_document("Imported", "v2", source_type="notion", source_ref="page-9")
    assert first["id"] == second["id"]
    assert second["changed"] is True
    assert k.get_document(first["id"])["content"] == "v2"


def test_document_revision_history_preserves_previous_content(tmp_path):
    k = make(tmp_path)
    item = k.upsert_document("Title", "v1", document_id="stable")
    k.upsert_document("Title", "v2", document_id="stable", source_revision="rev-2")
    stored = k.get_document(item["id"])
    assert stored["content"] == "v2"
    assert len(stored["revisions"]) == 1
    assert stored["revisions"][0]["content"] == "v1"
    assert stored["revisions"][0]["revision_no"] == 1


def test_identical_document_import_does_not_create_revision(tmp_path):
    k = make(tmp_path)
    item = k.upsert_document("Title", "same", document_id="stable")
    k.upsert_document("Title", "same", document_id="stable")
    assert k.get_document(item["id"])["revisions"] == []


def test_fact_dedup_and_conflict_detection(tmp_path):
    k = make(tmp_path)
    first = k.add_fact("Oleg", "owns", "Knowledge Core")
    duplicate = k.add_fact("Oleg", "owns", "Knowledge Core", confidence=.8)
    contradictory = k.add_fact("Oleg", "owns", "External Vault")
    assert first["id"] == duplicate["id"]
    assert contradictory["conflicts"] == [first["id"]]
    conflicts = k.list_fact_conflicts()
    assert len(conflicts) == 1
    assert conflicts[0]["existing_object_value"] == "Knowledge Core"
    assert conflicts[0]["proposed_object_value"] == "External Vault"
    assert conflicts[0]["existing_predicate"] == "owns"
    k.resolve_fact_conflict(conflicts[0]["id"], resolution="keep_existing")
    assert k.list_fact_conflicts() == []


def test_entities_dedup_and_grouped_graph(tmp_path):
    k = make(tmp_path)
    first = k.upsert_entity("Knowledge Core", entity_type="project", group_key="Oleg")
    second = k.upsert_entity(" knowledge   core ", entity_type="project", group_key="Oleg")
    assert first == second
    snap = k.graph_snapshot(group="Oleg")
    assert len(snap["entities"]) == 1
    assert snap["groups"] == ["Oleg"]


def test_relation_suggestion_requires_review_before_graph_activation(tmp_path):
    k = make(tmp_path)
    a = k.upsert_entity("Memory")
    b = k.upsert_entity("RAG")
    suggestion = k.suggest_relation(a, b, "related_to", confidence=.82,
                                    evidence_text="Both are Oleg knowledge subsystems.")
    replay = k.suggest_relation(a, b, "related_to", confidence=.82, evidence_text="Updated evidence")
    assert replay == suggestion
    snap = k.graph_snapshot()
    assert len(snap["suggestions"]) == 1
    assert snap["relations"] == []
    assert k.review_relation_suggestion(suggestion, accept=True) == "accepted"
    snap = k.graph_snapshot()
    assert len(snap["relations"]) == 1
    assert snap["suggestions"] == []


def test_relation_suggestion_can_be_rejected(tmp_path):
    k = make(tmp_path)
    a = k.upsert_entity("A")
    b = k.upsert_entity("B")
    suggestion = k.suggest_relation(a, b, "related_to", confidence=.4, evidence_text="Weak evidence")
    assert k.review_relation_suggestion(suggestion, accept=False) == "rejected"
    assert k.graph_snapshot()["relations"] == []


def test_invalid_relations_and_confidence_are_rejected(tmp_path):
    k = make(tmp_path)
    a = k.upsert_entity("A")
    b = k.upsert_entity("B")
    with pytest.raises(KnowledgeCoreError):
        k.suggest_relation(a, a, "related_to", confidence=.5, evidence_text="self")
    with pytest.raises(KnowledgeCoreError):
        k.suggest_relation(a, b, "invented", confidence=.5, evidence_text="unknown")
    with pytest.raises(KnowledgeCoreError):
        k.add_fact("Oleg", "owns", "Core", confidence=1.2)


def test_document_group_filter_and_input_validation(tmp_path):
    k = make(tmp_path)
    k.upsert_document("A", "body", metadata={"group": "alpha"})
    k.upsert_document("B", "body", metadata={"group": "beta"})
    assert [x["title"] for x in k.list_documents(group="alpha")] == ["A"]
    with pytest.raises(KnowledgeCoreError):
        k.upsert_document("", "body")


def test_document_lifecycle_archive_restore_and_stale_are_non_destructive(tmp_path):
    k = make(tmp_path)
    item = k.upsert_document("Lifecycle", "important source", source_type="manual", source_ref="lifecycle-1")
    assert k.set_document_status(item["id"], status="stale") is True
    assert k.list_documents() == []
    assert k.list_documents_by_status("stale")[0]["id"] == item["id"]
    assert k.set_document_status(item["id"], status="archived") is True
    assert k.set_document_status(item["id"], status="active") is True
    restored = k.get_document(item["id"])
    assert restored["content"] == "important source"
    assert restored["sources"][0]["source_ref"] == "lifecycle-1"
    assert k.set_document_status("missing", status="archived") is False


def test_document_lifecycle_rejects_unknown_state(tmp_path):
    k = make(tmp_path)
    item = k.upsert_document("Lifecycle", "body")
    with pytest.raises(KnowledgeCoreError):
        k.set_document_status(item["id"], status="deleted")


def test_fact_search_is_bounded_and_excludes_superseded_by_default(tmp_path):
    k = make(tmp_path)
    first = k.add_fact("Oleg", "owns", "Knowledge Core")
    second = k.add_fact("Oleg", "owns", "External Vault")
    conflict = k.list_fact_conflicts()[0]
    k.resolve_fact_conflict(conflict["id"], resolution="keep_existing")
    assert [x["id"] for x in k.search_facts("Knowledge Core")] == [first["id"]]
    assert second["id"] not in [x["id"] for x in k.search_facts("Oleg owns")]
    assert second["id"] in [x["id"] for x in k.search_facts("Oleg owns", include_superseded=True)]
    assert k.search_facts("   ") == []


def test_replayed_relation_suggestion_does_not_reopen_reviewed_decision(tmp_path):
    k = make(tmp_path)
    a = k.upsert_entity("Source")
    b = k.upsert_entity("Target")
    suggestion = k.suggest_relation(a, b, "supports", confidence=.5, evidence_text="Evidence from source document.")
    assert k.review_relation_suggestion(suggestion, accept=True) == "accepted"
    replay = k.suggest_relation(a, b, "supports", confidence=.7, evidence_text="New replay evidence.")
    assert replay == suggestion
    snapshot = k.graph_snapshot()
    assert snapshot["suggestions"] == []
    assert len(snapshot["relations"]) == 1
    assert snapshot["relations"][0]["confidence"] == .5


def test_document_search_finds_documents_older_than_previous_500_limit(tmp_path):
    k = make(tmp_path)
    older = k.upsert_document("Historical architecture", "distinctive knowledge retrieval sentinel")
    for index in range(510):
        k.upsert_document(f"Recent document {index}", f"ordinary content {index}")
    results = k.search_documents("distinctive knowledge retrieval")
    assert [item["id"] for item in results] == [older["id"]]


def test_document_search_index_tracks_updates_and_active_status(tmp_path):
    k = make(tmp_path)
    item = k.upsert_document("Initial title", "old searchable phrase", document_id="stable-search")
    assert [x["id"] for x in k.search_documents("old searchable")] == [item["id"]]
    k.upsert_document("Updated title", "new searchable phrase", document_id="stable-search")
    assert k.search_documents("old searchable") == []
    assert [x["id"] for x in k.search_documents("new searchable")] == [item["id"]]
    assert k.set_document_status(item["id"], status="archived") is True
    assert k.search_documents("new searchable") == []
    assert k.set_document_status(item["id"], status="active") is True
    assert [x["id"] for x in k.search_documents("new searchable")] == [item["id"]]


def test_document_search_uses_unicode_tokens_and_preserves_source_metadata(tmp_path):
    k = make(tmp_path)
    item = k.upsert_document(
        "Архитектура Олега",
        "Полнотекстовый поиск документов SQLite FTS5",
        metadata={"group": "engineering"},
        source_type="manual",
        source_ref="fts5-design",
    )
    results = k.search_documents("полнотекстовый SQLite")
    assert len(results) == 1
    assert results[0]["id"] == item["id"]
    assert results[0]["metadata"] == {"group": "engineering"}
    assert results[0]["sources"][0]["source_ref"] == "fts5-design"
