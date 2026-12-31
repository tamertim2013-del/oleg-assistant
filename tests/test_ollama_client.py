from app.core.ollama_client import OllamaClient


def test_plain_chat_sets_stable_generation_options(monkeypatch):
    client = OllamaClient()
    captured = {}

    def fake_request(endpoint, payload):
        captured["endpoint"] = endpoint
        captured["payload"] = payload
        return {"message": {"content": "Привет!"}}

    monkeypatch.setattr(client, "_request", fake_request)
    result = client.chat("qwen2.5:3b", [{"role": "user", "content": "Привет"}])

    assert result == "Привет!"
    assert captured["endpoint"] == "/api/chat"
    assert "tools" not in captured["payload"]
    assert captured["payload"]["think"] is False
    assert captured["payload"]["options"]["temperature"] == 0.20
    assert captured["payload"]["options"]["num_ctx"] == 4096
    assert captured["payload"]["options"]["num_predict"] == 384
    assert captured["payload"]["options"]["num_batch"] == 64


def test_tool_chat_uses_lower_temperature(monkeypatch):
    client = OllamaClient()
    captured = {}

    def fake_request(endpoint, payload):
        captured["payload"] = payload
        return {"message": {"content": ""}}

    monkeypatch.setattr(client, "_request", fake_request)
    client.chat_with_tools(
        "qwen2.5:3b", [{"role": "user", "content": "Создай заметку"}],
        tools=[{"type": "function", "function": {"name": "create_note"}}],
        options={"temperature": 0.15, "num_ctx": 8192},
    )

    assert captured["payload"]["options"]["temperature"] == 0.15
    assert captured["payload"]["tools"]
    assert captured["payload"]["think"] is False


def test_plain_chat_uses_memory_friendly_settings_for_7b_model(monkeypatch):
    client = OllamaClient()
    captured = {}

    def fake_request(endpoint, payload):
        captured["payload"] = payload
        return {"message": {"content": "Олег готов к работе."}}

    monkeypatch.setattr(client, "_request", fake_request)
    client.chat("qwen2.5:7b", [{"role": "user", "content": "Привет"}])

    options = captured["payload"]["options"]
    assert options["num_ctx"] == 4096
    assert options["num_batch"] == 64
    assert options["temperature"] == 0.20
    assert options["num_predict"] == 384


def test_tool_chat_can_explicitly_enable_model_thinking(monkeypatch):
    client = OllamaClient()
    captured = {}

    def fake_request(endpoint, payload):
        captured["payload"] = payload
        return {"message": {"content": "Ответ"}}

    monkeypatch.setattr(client, "_request", fake_request)
    client.chat_with_tools(
        "qwen3.5:4b", [{"role": "user", "content": "Объясни подробно"}],
        think=True,
    )

    assert captured["payload"]["think"] is True


def test_embed_uses_local_ollama_embedding_endpoint(monkeypatch):
    client = OllamaClient()
    captured = {}

    def fake_request(endpoint, payload):
        captured["endpoint"] = endpoint
        captured["payload"] = payload
        return {"embeddings": [[0.25, -0.5, 0.75]]}

    monkeypatch.setattr(client, "_request", fake_request)
    vector = client.embed("nomic-embed-text", "Oleg knowledge")

    assert vector == [0.25, -0.5, 0.75]
    assert captured["endpoint"] == "/api/embed"
    assert captured["payload"] == {
        "model": "nomic-embed-text", "input": "Oleg knowledge"
    }


def test_embed_rejects_invalid_vector_payload(monkeypatch):
    client = OllamaClient()
    monkeypatch.setattr(client, "_request", lambda endpoint, payload: {"embeddings": [[]]})

    try:
        client.embed("nomic-embed-text", "Oleg knowledge")
    except Exception as exc:
        assert "empty" in str(exc).lower()
    else:
        raise AssertionError("empty embedding must be rejected")
