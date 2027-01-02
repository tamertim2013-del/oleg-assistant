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


def test_coordinated_client_routes_tool_chat_through_model_router():
    import asyncio

    from app.core.ollama_client import CoordinatedOllamaClient
    from oleg_core import ModelProfile, ModelRouter, OllamaProvider

    captured = []

    async def get_transport(url, timeout):
        assert url.endswith("/api/tags")
        return {"models": [{"name": "qwen3.5:4b"}]}

    async def transport(url, payload, timeout):
        captured.append((url, dict(payload), timeout))
        return {
            "message": {
                "content": "",
                "tool_calls": [{
                    "function": {"name": "create_note", "arguments": {"title": "Тест"}}
                }],
            },
            "prompt_eval_count": 12,
            "eval_count": 4,
        }

    provider = OllamaProvider(transport=transport, get_transport=get_transport)
    profile = ModelProfile(
        name="desktop-default",
        model="qwen2.5:7b",
        capabilities=frozenset({"chat"}),
        think=True,
    )
    router = ModelRouter(provider, (profile,))
    client = CoordinatedOllamaClient(router, "qwen3.5:4b")

    response = client.chat_with_tools(
        "qwen3.5:4b",
        [{"role": "user", "content": "Создай заметку"}],
        tools=[{"type": "function", "function": {"name": "create_note"}}],
        options={"temperature": 0.15, "num_ctx": 4096, "num_predict": 128},
    )

    assert response["message"]["tool_calls"][0]["function"]["name"] == "create_note"
    chat_url, payload, timeout = captured[-1]
    assert chat_url.endswith("/api/chat")
    assert payload["model"] == "qwen3.5:4b"
    assert payload["tools"][0]["function"]["name"] == "create_note"
    assert payload["options"]["num_ctx"] == 4096
    assert payload["options"]["num_predict"] == 128
    assert payload["options"]["temperature"] == 0.15
    assert payload["think"] is True
    assert timeout == 180.0


def test_coordinated_client_preserves_tool_call_and_tool_result_messages():
    from app.core.ollama_client import CoordinatedOllamaClient
    from oleg_core import ModelProfile, ModelRouter, OllamaProvider

    captured = {}

    async def get_transport(url, timeout):
        assert url.endswith("/api/tags")
        return {"models": [{"name": "qwen3.5:4b"}]}

    async def transport(url, payload, timeout):
        captured["payload"] = dict(payload)
        return {"message": {"content": "Готово"}}

    provider = OllamaProvider(transport=transport, get_transport=get_transport)
    profile = ModelProfile(
        name="desktop-default",
        model="qwen3.5:4b",
        capabilities=frozenset({"chat"}),
    )
    client = CoordinatedOllamaClient(ModelRouter(provider, (profile,)), "qwen3.5:4b")
    tool_calls = [{
        "function": {
            "name": "create_note",
            "arguments": {"title": "Проверка"},
        }
    }]
    messages = [
        {"role": "user", "content": "Создай заметку"},
        {"role": "assistant", "content": "", "tool_calls": tool_calls},
        {"role": "tool", "tool_name": "create_note", "content": "{\"success\": true}"},
    ]

    result = client.chat_with_tools(
        "qwen3.5:4b",
        messages,
        tools=[{"type": "function", "function": {"name": "create_note"}}],
    )

    assert result["message"]["content"] == "Готово"
    routed_messages = captured["payload"]["messages"]
    assert routed_messages[1]["tool_calls"] == tool_calls
    assert routed_messages[2] == {
        "role": "tool",
        "tool_name": "create_note",
        "content": "{\"success\": true}",
    }


def test_generation_request_inherits_profile_thinking_mode_by_default():
    import asyncio

    from oleg_core import ChatMessage, GenerationRequest, ModelProfile, OllamaProvider

    captured = {}

    async def transport(url, payload, timeout):
        captured.update(payload)
        return {"message": {"content": "ok"}}

    provider = OllamaProvider(transport=transport)
    profile = ModelProfile(
        name="thinking-default",
        model="qwen3.5:4b",
        capabilities=frozenset({"chat"}),
        think=True,
    )
    request = GenerationRequest(
        capability="chat",
        messages=(ChatMessage(role="user", content="Проверь задачу"),),
    )

    asyncio.run(provider.generate(profile.model, request, profile))

    assert request.think is None
    assert captured["think"] is True
