import pytest

from oleg_core.model_performance import ModelPerformanceTracker
from oleg_core.model_runtime import (
    ChatMessage,
    GenerationRequest,
    GenerationResult,
    ModelProfile,
    ModelRouter,
    ModelUnavailableError,
    OllamaProvider,
)


def test_performance_tracker_uses_ema_for_latency_and_throughput():
    tracker = ModelPerformanceTracker(alpha=0.5, reference_tokens_per_second=40)
    tracker.observe(
        GenerationResult(
            "first", "model-a", "ollama", completion_tokens=40,
            raw={"total_duration": 2_000_000_000, "eval_count": 40, "eval_duration": 1_000_000_000},
        )
    )
    tracker.observe(
        GenerationResult(
            "second", "model-a", "ollama", completion_tokens=80,
            raw={"total_duration": 1_000_000_000, "eval_count": 80, "eval_duration": 1_000_000_000},
        )
    )

    performance = tracker.get("model-a")
    assert performance.samples == 2
    assert performance.average_latency_ms == 1500
    assert performance.average_tokens_per_second == 60
    assert tracker.speed_score("model-a") == pytest.approx(0.6)


@pytest.mark.asyncio
async def test_router_prefers_quality_when_weighted_score_is_higher():
    calls = []

    async def get_transport(url, timeout):
        assert url.endswith("/api/tags")
        return {"models": [{"name": "quality-model"}, {"name": "speed-model"}]}

    async def transport(url, payload, timeout):
        calls.append(payload["model"])
        return {"message": {"content": payload["model"]}}

    profiles = (
        ModelProfile(
            "fast", "speed-model", frozenset({"chat"}), priority=1,
            quality_score=0.65, speed_score=0.8,
        ),
        ModelProfile(
            "quality", "quality-model", frozenset({"chat"}), priority=2,
            quality_score=0.95, speed_score=0.1,
        ),
    )
    router = ModelRouter(OllamaProvider(transport=transport, get_transport=get_transport), profiles)

    result = await router.generate(
        GenerationRequest("chat", (ChatMessage("user", "hello"),))
    )

    assert result.model == "quality-model"
    assert calls == ["quality-model"]


@pytest.mark.asyncio
async def test_router_learns_speed_and_reorders_profiles_on_next_request():
    calls = []

    async def get_transport(url, timeout):
        assert url.endswith("/api/tags")
        return {"models": [{"name": "slow-model"}, {"name": "fast-model"}]}

    async def transport(url, payload, timeout):
        calls.append(payload["model"])
        if payload["model"] == "slow-model":
            return {
                "message": {"content": "slow"},
                "eval_count": 10,
                "eval_duration": 1_000_000_000,
                "total_duration": 1_100_000_000,
            }
        return {
            "message": {"content": "fast"},
            "eval_count": 80,
            "eval_duration": 1_000_000_000,
            "total_duration": 1_100_000_000,
        }

    profiles = (
        ModelProfile("slow", "slow-model", frozenset({"chat"}), priority=1),
        ModelProfile("fast", "fast-model", frozenset({"chat"}), priority=2),
    )
    router = ModelRouter(OllamaProvider(transport=transport, get_transport=get_transport), profiles)
    request = GenerationRequest("chat", (ChatMessage("user", "hello"),))

    first = await router.generate(request)
    second = await router.generate(request)

    assert first.model == "slow-model"
    assert second.model == "fast-model"
    assert calls == ["slow-model", "fast-model"]


@pytest.mark.asyncio
async def test_router_filters_models_that_cannot_fit_required_context():
    calls = []

    async def get_transport(url, timeout):
        assert url.endswith("/api/tags")
        return {"models": [{"name": "small-context"}, {"name": "large-context"}]}

    async def transport(url, payload, timeout):
        calls.append(payload["model"])
        return {"message": {"content": "ok"}}

    profiles = (
        ModelProfile("small", "small-context", frozenset({"chat"}), context_window=4096),
        ModelProfile("large", "large-context", frozenset({"chat"}), context_window=8192),
    )
    router = ModelRouter(OllamaProvider(transport=transport, get_transport=get_transport), profiles)

    result = await router.generate(
        GenerationRequest(
            "chat", (ChatMessage("user", "long prompt"),), required_context_tokens=6000
        )
    )

    assert result.model == "large-context"
    assert calls == ["large-context"]


@pytest.mark.asyncio
async def test_router_rejects_request_when_no_profile_has_enough_context():
    async def transport(url, payload, timeout):
        raise AssertionError("provider must not be queried when no profile fits the context")

    router = ModelRouter(
        OllamaProvider(transport=transport),
        (ModelProfile("small", "small-context", frozenset({"chat"}), context_window=2048),),
    )
    with pytest.raises(ModelUnavailableError, match="sufficient context"):
        await router.generate(
            GenerationRequest(
                "chat", (ChatMessage("user", "long prompt"),), required_context_tokens=4096
            )
        )


def test_model_profile_rejects_invalid_selection_scores():
    with pytest.raises(ValueError, match="quality_score"):
        ModelProfile("bad", "model", frozenset({"chat"}), quality_score=1.1)
    with pytest.raises(ValueError, match="speed_score"):
        ModelProfile("bad", "model", frozenset({"chat"}), speed_score=-0.1)

@pytest.mark.asyncio
async def test_router_prefers_smaller_sufficient_context_when_other_scores_tie():
    calls = []

    async def get_transport(url, timeout):
        assert url.endswith("/api/tags")
        return {"models": [{"name": "large-context"}, {"name": "small-context"}]}

    async def transport(url, payload, timeout):
        calls.append(payload["model"])
        return {"message": {"content": "ok"}}

    profiles = (
        ModelProfile("large", "large-context", frozenset({"chat"}), priority=1, context_window=8192),
        ModelProfile("small", "small-context", frozenset({"chat"}), priority=2, context_window=4096),
    )
    router = ModelRouter(OllamaProvider(transport=transport, get_transport=get_transport), profiles)

    result = await router.generate(
        GenerationRequest(
            "chat", (ChatMessage("user", "prompt"),), required_context_tokens=2048
        )
    )

    assert result.model == "small-context"
    assert calls == ["small-context"]