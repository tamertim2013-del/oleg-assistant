from app.core.database import Database
from app.core.knowledge_core import OlegKnowledgeCore
from app.core.knowledge_extraction import KnowledgeExtractionError, KnowledgeRelationExtractor
import pytest


def make(tmp_path):
    return OlegKnowledgeCore(Database(tmp_path / "knowledge.sqlite3"))


def test_extracts_explicit_relation_as_pending_suggestion(tmp_path):
    core = make(tmp_path)
    source = core.upsert_entity("Memory Engine")
    target = core.upsert_entity("Knowledge Core")
    doc = core.upsert_document(
        "Architecture",
        "Memory Engine depends on Knowledge Core for context retrieval.",
    )
    result = KnowledgeRelationExtractor(core).extract_document(doc["id"])
    graph = core.graph_snapshot()
    assert result["suggestions_created"] == 1
    assert graph["relations"] == []
    assert graph["suggestions"][0]["source_entity_id"] == source
    assert graph["suggestions"][0]["target_entity_id"] == target
    assert graph["suggestions"][0]["relation_type"] == "depends_on"


def test_extracts_supported_russian_relation(tmp_path):
    core = make(tmp_path)
    source = core.upsert_entity("Модуль памяти")
    target = core.upsert_entity("Ядро знаний")
    doc = core.upsert_document("Описание", "Модуль памяти зависит от Ядро знаний.")
    result = KnowledgeRelationExtractor(core).extract_document(doc["id"])
    assert result["suggestions_created"] == 1
    assert core.graph_snapshot()["suggestions"][0]["relation_type"] == "depends_on"


def test_ignores_unsupported_or_ambiguous_language(tmp_path):
    core = make(tmp_path)
    core.upsert_entity("Memory Engine")
    core.upsert_entity("Knowledge Core")
    doc = core.upsert_document("Notes", "Memory Engine works with Knowledge Core.")
    result = KnowledgeRelationExtractor(core).extract_document(doc["id"])
    assert result["suggestions_created"] == 0
    assert core.graph_snapshot()["suggestions"] == []


def test_requires_existing_document_and_bounded_confidence(tmp_path):
    core = make(tmp_path)
    extractor = KnowledgeRelationExtractor(core)
    with pytest.raises(KnowledgeExtractionError):
        extractor.extract_document("missing")
    doc = core.upsert_document("Notes", "Nothing to extract.")
    with pytest.raises(KnowledgeExtractionError):
        extractor.extract_document(doc["id"], confidence=1.1)


def test_does_not_link_entities_across_sentence_boundary(tmp_path):
    core = make(tmp_path)
    core.upsert_entity("Memory Engine")
    core.upsert_entity("Knowledge Core")
    doc = core.upsert_document("Notes", "Memory Engine is important. Knowledge Core depends on other systems.")
    result = KnowledgeRelationExtractor(core).extract_document(doc["id"])
    assert result["suggestions_created"] == 0
