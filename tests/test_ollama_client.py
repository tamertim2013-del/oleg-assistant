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



def test_generation_request_carries_tool_schemas_and_provider_options():
    from oleg_core import ChatMessage, GenerationRequest

    request = GenerationRequest(
        capability="chat",
        messages=(ChatMessage(role="user", content="Создай заметку"),),
        max_output_tokens=384,
        temperature=0.15,
        options={"num_ctx": 4096, "top_p": 0.85},
        tools=({"type": "function", "function": {"name": "create_note"}},),
        think=False,
    )

    assert request.max_output_tokens == 384
    assert request.options["num_ctx"] == 4096
    assert request.tools[0]["function"]["name"] == "create_note"
    assert request.think is False
