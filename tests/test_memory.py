from app.core.database import Database
from app.core.memory import MemoryManager


def test_explicit_memory_is_saved_and_retrievable(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    memory = MemoryManager(db)

    saved = memory.try_save_explicit("Запомни: мой любимый проект — разработка персонального ИИ-ассистента Олег")

    assert saved is not None
    assert saved["category"] in {"projects", "preferences"}
    # Повторное открытие базы имитирует перезапуск приложения.
    reopened_db = Database(tmp_path / "oleg.sqlite3")
    reopened_memory = MemoryManager(reopened_db)
    matches = reopened_memory.search("Как называется мой любимый проект?", limit=3)
    assert matches
    assert "ИИ-ассистента Олег" in matches[0]["content"]
    assert "ИИ-ассистента Олег" in reopened_memory.context_for("Как называется мой любимый проект?")


def test_ordinary_message_is_not_automatically_saved(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    memory = MemoryManager(db)

    assert memory.try_save_explicit("Мне нравится разрабатывать приложения") is None
    assert db.list_memories() == []


def test_chat_context_includes_only_relevant_explicit_graph_neighbors(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    anchor = db.upsert_knowledge_node(
        "project", "CROWN REALM", "Historical simulation project",
        source_type="manual", source_id="project-crown",
    )
    accepted_neighbor = db.upsert_knowledge_node(
        "decision", "Construction simulation", "Workers install individual building elements",
        source_type="decision", source_id="decision-build",
    )
    pending_neighbor = db.upsert_knowledge_node(
        "idea", "Unreviewed diplomacy model", "Potential future system",
        source_type="idea", source_id="idea-diplomacy",
    )
    finance_node = db.upsert_knowledge_node(
        "finance_transaction", "CROWN REALM budget", "CROWN REALM expense 999999 RUB",
        source_type="finance", source_id="finance-secret",
    )
    db.create_knowledge_edge(
        anchor, accepted_neighbor, "uses",
        "Source: explicit user-created relationship.",
    )
    db.add_knowledge_edge_suggestion(
        source_id=anchor,
        target_id=pending_neighbor,
        relation_type="related_to",
        evidence_text="Unreviewed AI hypothesis",
        evidence_source_type="test",
        evidence_source_id="pending-1",
        confidence=0.5,
    )

    context = MemoryManager(db).graph_context_for("Tell me about CROWN REALM")

    assert "CROWN REALM" in context
    assert "Construction simulation" in context
    assert "explicit user-created relationship" in context
    assert "manual/project-crown" in context
    assert "decision/decision-build" in context
    assert "Unreviewed diplomacy model" not in context
    assert "Unreviewed AI hypothesis" not in context
    assert "999999" not in context
    assert "finance-secret" not in context


def test_graph_context_is_bounded_and_appended_separately_from_long_term_memory(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    memory = MemoryManager(db)
    saved = memory.try_save_explicit(
        "Запомни: проект CROWN REALM использует локальную историческую симуляцию"
    )
    assert saved is not None
    anchor = db.upsert_knowledge_node(
        "project", "CROWN REALM", "Historical simulation project",
        source_type="memory", source_id="project-crown",
    )
    for index in range(8):
        neighbor = db.upsert_knowledge_node(
            "decision", f"Decision {index}", f"Details for decision {index}",
            source_type="decision", source_id=f"decision-{index}",
        )
        db.create_knowledge_edge(anchor, neighbor, "related")

    graph_context = memory.graph_context_for("CROWN REALM", max_neighbors=2, max_chars=900)
    full_context = memory.context_for("CROWN REALM")

    assert graph_context.count("[источник: decision/") <= 2
    assert len(graph_context) <= 900
    assert "Проверенные записи долговременной памяти пользователя" in full_context
    assert "Связанный контекст графа" in full_context
    assert "неподтверждённые предложения исключены" in full_context


def test_graph_context_does_not_inject_unrelated_nodes_without_query_match(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    db.upsert_knowledge_node("project", "Oleg assistant", "Local desktop assistant")
    db.upsert_knowledge_node("project", "CROWN REALM", "Historical strategy simulation")

    assert MemoryManager(db).graph_context_for("Tell me about astronomy") == ""


def test_chat_context_refreshes_source_projection_without_opening_graph_page(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    db.create_note("CROWN REALM architecture", "The project uses visible construction stages.")
    context = MemoryManager(db).context_for("Explain CROWN REALM")

    assert "CROWN REALM architecture" in context
    assert "visible construction stages" in context
    assert "note/" in context


def test_chat_graph_context_excludes_stale_source_nodes(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    db.create_note("CROWN REALM architecture", "The project uses visible construction stages.")
    note_id = db.list_notes()[0]["id"]
    from app.core.knowledge_graph import KnowledgeGraphManager
    KnowledgeGraphManager(db).sync_sources()

    note = next(
        node for node in db.list_knowledge_nodes()
        if node["source_type"] == "note" and node["source_id"] == note_id
    )
    db.delete_note(note_id)
    KnowledgeGraphManager(db).sync_sources()

    stale_note = next(node for node in db.list_knowledge_nodes() if node["id"] == note["id"])
    assert stale_note["metadata"]["projection_status"] == "stale"
    assert MemoryManager(db).graph_context_for("CROWN REALM") == ""


def test_chat_graph_context_excludes_financial_source_even_with_generic_node_type(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    anchor = db.upsert_knowledge_node(
        "project", "Oleg assistant", "Local desktop assistant",
        source_type="manual", source_id="oleg-project",
    )
    financial = db.upsert_knowledge_node(
        "project", "Private finance balance 987654", "Sensitive finance record",
        source_type="finance", source_id="private-finance-record",
    )
    db.create_knowledge_edge(anchor, financial, "related_to")

    context = MemoryManager(db).graph_context_for("Tell me about Oleg assistant")

    assert "Oleg assistant" in context
    assert "987654" not in context
    assert "Sensitive finance record" not in context
    assert "private-finance-record" not in context


def test_archived_memory_is_not_injected_from_graph_context(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    archived_id = db.create_memory(
        "Old project decision",
        "Archived decision should not influence current answers",
        category="projects",
    )
    db.archive_memory(archived_id)
    from app.core.knowledge_graph import KnowledgeGraphManager
    KnowledgeGraphManager(db).sync_sources()

    context = MemoryManager(db).graph_context_for("Old project decision")

    assert "Old project decision" not in context
    assert "Archived decision should not influence" not in context


def test_first_party_knowledge_context_retrieves_active_facts_and_documents(tmp_path):
    from app.core.knowledge_core import OlegKnowledgeCore

    db = Database(tmp_path / "oleg.sqlite3")
    core = OlegKnowledgeCore(db)
    document = core.upsert_document(
        "Knowledge Core architecture",
        "Oleg owns its first-party knowledge storage and provenance history.",
        source_type="manual", source_ref="knowledge-architecture",
    )
    active = core.add_fact("Oleg", "owns", "Knowledge Core", document_id=document["id"])
    stale = core.add_fact("Oleg", "uses", "External vault")
    conflict = core.list_fact_conflicts()[0]
    core.resolve_fact_conflict(conflict["id"], resolution="keep_existing")
    memory = MemoryManager(db, knowledge_core=core)

    context = memory.context_for("How does Oleg own Knowledge Core?")

    assert "Oleg — owns — Knowledge Core" in context
    assert document["id"] in context
    assert "Knowledge Core architecture" in context
    assert "External vault" not in context
    assert active["id"] in [fact["id"] for fact in core.search_facts("Knowledge Core")]
    assert stale["id"] not in [fact["id"] for fact in core.search_facts("Oleg uses")]
