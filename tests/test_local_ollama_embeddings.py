from app.core.database import Database
from app.core.local_ollama_embeddings import LocalOllamaEmbeddingProvider


class FakeEmbeddingClient:
    def __init__(self):
        self.calls = []

    def embed(self, model, input_text):
        self.calls.append((model, input_text))
        vectors = {
            "oleg memory": [1.0, 0.0],
            "memory system": [1.0, 0.0],
            "unrelated topic": [0.0, 1.0],
        }
        return vectors[input_text.casefold()]


def test_local_ollama_embeddings_cache_vectors_and_compute_cosine(tmp_path):
    database = Database(tmp_path / "oleg.sqlite3")
    client = FakeEmbeddingClient()
    provider = LocalOllamaEmbeddingProvider(database, "nomic-embed-text", client)

    assert provider.similarity("oleg memory", "memory system") == 1.0
    assert provider.similarity("oleg memory", "unrelated topic") == 0.0
    assert provider.similarity("oleg memory", "memory system") == 1.0
    assert len(client.calls) == 3

    with database.connection() as connection:
        count = connection.execute(
            "SELECT COUNT(*) n FROM oleg_knowledge_embeddings"
        ).fetchone()["n"]
    assert count == 3


def test_local_embedding_provider_rejects_non_loopback_ollama(tmp_path):
    from app.core.ollama_client import OllamaClient

    database = Database(tmp_path / "oleg.sqlite3")
    remote = OllamaClient(base_url="https://example.com:11434")
    try:
        LocalOllamaEmbeddingProvider(database, "nomic-embed-text", remote)
    except ValueError as exc:
        assert "loopback" in str(exc)
    else:
        raise AssertionError("remote embedding endpoint must be rejected")


def test_memory_manager_can_opt_in_to_cached_local_embeddings(tmp_path):
    from app.core.knowledge_core import OlegKnowledgeCore
    from app.core.memory import MemoryManager

    database = Database(tmp_path / "oleg.sqlite3")
    core = OlegKnowledgeCore(database)
    core.upsert_document(
        "Settlement plan", "A village grows through families and workshops.",
        source_type="manual", source_ref="settlement-plan",
    )

    class SemanticFakeClient:
        def embed(self, model, input_text):
            return [1.0, 0.0]

    manager = MemoryManager(database, knowledge_core=core)
    manager.configure_local_embeddings("nomic-embed-text", SemanticFakeClient())
    context = manager.first_party_knowledge_context_for("community development")

    assert "Settlement plan" in context
    assert "settlement-plan" in context


def test_document_indexing_is_idempotent_and_prunes_stale_index_entries(tmp_path):
    from app.core.knowledge_core import OlegKnowledgeCore

    database = Database(tmp_path / "oleg.sqlite3")
    core = OlegKnowledgeCore(database)
    first = core.upsert_document(
        "First document", "Initial content", source_type="manual", source_ref="first"
    )
    second = core.upsert_document(
        "Second document", "Other content", source_type="manual", source_ref="second"
    )
    client = FakeEmbeddingClient()
    client.embed = lambda model, text: [1.0, 0.0]
    provider = LocalOllamaEmbeddingProvider(database, "nomic-embed-text", client)

    first_run = provider.index_documents(core, batch_size=1)
    assert first_run["documents"] == 2
    assert first_run["embedded"] == 2
    assert provider.index_status(core) == {
        "documents": 2, "indexed": 2, "missing": 0, "stale": 0,
    }

    second_run = provider.index_documents(core)
    assert second_run["embedded"] == 0
    assert second_run["cached"] == 2

    core.upsert_document(
        "First document", "Revised content", source_type="manual", source_ref="first"
    )
    core.set_document_status(second["id"], status="archived")
    third_run = provider.index_documents(core)

    assert third_run["documents"] == 1
    assert third_run["embedded"] == 1
    assert third_run["stale_removed"] == 2
    assert provider.index_status(core) == {
        "documents": 1, "indexed": 1, "missing": 0, "stale": 0,
    }
    # Query/cache vectors are separate from the active-document index and are retained.
    with database.connection() as connection:
        vector_count = connection.execute(
            "SELECT COUNT(*) n FROM oleg_knowledge_embeddings WHERE model=?",
            ("nomic-embed-text",),
        ).fetchone()["n"]
        index_count = connection.execute(
            "SELECT COUNT(*) n FROM oleg_knowledge_embedding_index WHERE model=?",
            ("nomic-embed-text",),
        ).fetchone()["n"]
    assert vector_count == 3
    assert index_count == 1


def test_memory_manager_exposes_embedding_index_status_and_rebuild(tmp_path):
    from app.core.knowledge_core import OlegKnowledgeCore
    from app.core.memory import MemoryManager

    database = Database(tmp_path / "oleg.sqlite3")
    core = OlegKnowledgeCore(database)
    core.upsert_document("Oleg memory", "Knowledge is stored locally.")
    manager = MemoryManager(database, knowledge_core=core)

    assert manager.local_embedding_index_status()["missing"] == 0
    assert manager.rebuild_local_embedding_index()["documents"] == 0

    class AnyTextClient:
        def embed(self, model, input_text):
            return [1.0, 0.0]

    manager.configure_local_embeddings("nomic-embed-text", AnyTextClient())
    assert manager.local_embedding_index_status()["missing"] == 1
    rebuilt = manager.rebuild_local_embedding_index(batch_size=1)
    assert rebuilt["embedded"] == 1
    assert manager.local_embedding_index_status()["indexed"] == 1
