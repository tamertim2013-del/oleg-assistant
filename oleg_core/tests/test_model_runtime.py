import pytest

from oleg_core.model_runtime import (
    ChatMessage,
    GenerationRequest,
    ModelProfile,
    ModelRouter,
    ModelUnavailableError,
    OllamaProvider,
)


@pytest.mark.asyncio
async def test_ollama_provider_lists_models_and_generates():
    calls = []

    async def get_transport(url, timeout):
        calls.append(("GET", url, timeout))
        assert url.endswith("/api/tags")
        return {"models": [{"name": "qwen2.5:3b"}]}

    async def transport(url, payload, timeout):
        calls.append(("POST", url, payload, timeout))
        return {"message": {"content": "Привет"}, "prompt_eval_count": 4, "eval_count": 2}

    provider = OllamaProvider(transport=transport, get_transport=get_transport)
    assert await provider.list_models() == ("qwen2.5:3b",)
    request = GenerationRequest("chat", (ChatMessage("user", "Привет"),))
    profile = ModelProfile("fast", "qwen2.5:3b", frozenset({"chat"}), think=False)
    result = await provider.generate(profile.model, request, profile)
    assert result.text == "Привет" and result.prompt_tokens == 4
    post_call = next(call for call in reversed(calls) if call[0] == "POST")
    assert post_call[2]["stream"] is False
    assert post_call[2]["keep_alive"] == "5m"
    assert post_call[2]["think"] is False


@pytest.mark.asyncio
async def test_ollama_provider_lists_models_using_get_endpoint():
    calls = []

    async def get_transport(url, timeout):
        calls.append((url, timeout))
        return {"models": [{"name": "qwen3.5:4b"}]}

    async def transport(url, payload, timeout):
        raise AssertionError("GET /api/tags must not use the POST transport")

    provider = OllamaProvider(transport=transport, get_transport=get_transport)
    assert await provider.list_models() == ("qwen3.5:4b",)
    assert calls == [("http://127.0.0.1:11434/api/tags", 10.0)]


@pytest.mark.asyncio
async def test_router_falls_back_when_primary_model_is_missing():
    async def get_transport(url, timeout):
        assert url.endswith("/api/tags")
        return {"models": [{"name": "qwen2.5:3b"}]}

    async def transport(url, payload, timeout):
        return {"message": {"content": "fallback answer"}}

    router = ModelRouter(
        OllamaProvider(transport=transport, get_transport=get_transport),
        (
            ModelProfile("primary", "qwen2.5:14b", frozenset({"chat"}), priority=1),
            ModelProfile("fallback", "qwen2.5:3b", frozenset({"chat"}), priority=2),
        ),
    )
    result = await router.generate(GenerationRequest("chat", (ChatMessage("user", "test"),)))
    assert result.model == "qwen2.5:3b"
    assert result.text == "fallback answer"


@pytest.mark.asyncio
async def test_router_reports_missing_capability_or_models():
    async def get_transport(url, timeout):
        assert url.endswith("/api/tags")
        return {"models": []}

    async def transport(url, payload, timeout):
        return {"message": {"content": "unused"}}

    router = ModelRouter(
        OllamaProvider(transport=transport, get_transport=get_transport),
        (ModelProfile("chat", "qwen2.5:3b", frozenset({"chat"})),),
    )
    with pytest.raises(ModelUnavailableError, match="No model profile"):
        await router.generate(GenerationRequest("vision", (ChatMessage("user", "x"),)))
    with pytest.raises(ModelUnavailableError, match="not installed"):
        await router.generate(GenerationRequest("chat", (ChatMessage("user", "x"),)))


def test_ollama_provider_rejects_non_loopback_endpoint():
    with pytest.raises(ValueError, match="loopback"):
        OllamaProvider("https://example.com")


def test_model_profile_rejects_invalid_resource_limits():
    with pytest.raises(ValueError, match="positive"):
        ModelProfile("bad", "qwen2.5:3b", frozenset({"chat"}), context_window=0)
    with pytest.raises(ValueError, match="temperature"):
        ModelProfile("bad", "qwen2.5:3b", frozenset({"chat"}), temperature=3)
    with pytest.raises(ValueError, match="think level"):
        ModelProfile("bad", "qwen2.5:3b", frozenset({"chat"}), think="extreme")


@pytest.mark.asyncio
async def test_provider_lists_running_models():
    async def get_transport(url, timeout):
        assert url.endswith("/api/ps")
        return {
            "models": [
                {
                    "name": "qwen3.5:2b",
                    "size": 7_400_000_000,
                    "size_vram": 3_100_000_000,
                    "expires_at": "2026-12-26T12:00:00Z",
                }
            ]
        }

    provider = OllamaProvider(get_transport=get_transport)
    models = await provider.list_running_models()
    assert len(models) == 1
    assert models[0].name == "qwen3.5:2b"
    assert models[0].size_bytes == 7_400_000_000
    assert models[0].size_vram_bytes == 3_100_000_000
    assert models[0].expires_at == "2026-12-26T12:00:00Z"


@pytest.mark.asyncio
async def test_provider_unloads_model_with_empty_chat_and_keep_alive_zero():
    calls = []

    async def transport(url, payload, timeout):
        calls.append((url, payload, timeout))
        return {"done": True, "done_reason": "unload"}

    provider = OllamaProvider(transport=transport)
    result = await provider.unload_model("qwen3.5:2b")
    assert result["done_reason"] == "unload"
    url, payload, _ = calls[0]
    assert url.endswith("/api/chat")
    assert payload == {
        "model": "qwen3.5:2b",
        "messages": [],
        "keep_alive": 0,
        "stream": False,
    }


@pytest.mark.asyncio
async def test_provider_rejects_unconfirmed_unload():
    async def transport(url, payload, timeout):
        return {"done": False}

    provider = OllamaProvider(transport=transport)
    with pytest.raises(RuntimeError, match="did not confirm"):
        await provider.unload_model("qwen3.5:2b")
