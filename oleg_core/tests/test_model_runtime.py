import pytest
from oleg_core.model_runtime import (
    ChatMessage, GenerationRequest, ModelProfile, ModelRouter,
    ModelUnavailableError, OllamaProvider,
)

@pytest.mark.asyncio
async def test_ollama_provider_lists_models_and_generates():
    calls = []
    async def transport(url, payload, timeout):
        calls.append((url, payload, timeout))
        if url.endswith("/api/tags"):
            return {"models": [{"name": "qwen2.5:3b"}]}
        return {"message": {"content": "Привет"}, "prompt_eval_count": 4, "eval_count": 2}
    provider = OllamaProvider(transport=transport)
    assert await provider.list_models() == ("qwen2.5:3b",)
    request = GenerationRequest("chat", (ChatMessage("user", "Привет"),))
    profile = ModelProfile("fast", "qwen2.5:3b", frozenset({"chat"}))
    result = await provider.generate(profile.model, request, profile)
    assert result.text == "Привет" and result.prompt_tokens == 4
    assert calls[-1][1]["stream"] is False

@pytest.mark.asyncio
async def test_router_falls_back_when_primary_model_is_missing():
    async def transport(url, payload, timeout):
        if url.endswith("/api/tags"):
            return {"models": [{"name": "qwen2.5:3b"}]}
        return {"message": {"content": "fallback answer"}}
    router = ModelRouter(OllamaProvider(transport=transport), (
        ModelProfile("primary", "qwen2.5:14b", frozenset({"chat"}), priority=1),
        ModelProfile("fallback", "qwen2.5:3b", frozenset({"chat"}), priority=2),
    ))
    result = await router.generate(GenerationRequest("chat", (ChatMessage("user", "test"),)))
    assert result.model == "qwen2.5:3b"
    assert result.text == "fallback answer"

@pytest.mark.asyncio
async def test_router_reports_missing_capability_or_models():
    async def transport(url, payload, timeout):
        return {"models": []}
    router = ModelRouter(OllamaProvider(transport=transport), (
        ModelProfile("chat", "qwen2.5:3b", frozenset({"chat"})),
    ))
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
