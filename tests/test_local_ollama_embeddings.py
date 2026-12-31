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
