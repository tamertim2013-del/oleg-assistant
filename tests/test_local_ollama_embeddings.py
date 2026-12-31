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
