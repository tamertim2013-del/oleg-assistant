from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol


class GenerationTelemetry(Protocol):
    model: str
    completion_tokens: int | None
    raw: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class ModelPerformance:
    samples: int
    average_latency_ms: float | None
    average_tokens_per_second: float | None


class ModelPerformanceTracker:
    """Tracks observed Ollama latency and throughput with an exponential moving average."""

    def __init__(self, *, alpha: float = 0.3, reference_tokens_per_second: float = 40.0) -> None:
        if not math.isfinite(alpha) or not 0 < alpha <= 1:
            raise ValueError("alpha must be in the interval (0, 1]")
        if not math.isfinite(reference_tokens_per_second) or reference_tokens_per_second <= 0:
            raise ValueError("reference_tokens_per_second must be positive")
        self.alpha = alpha
        self.reference_tokens_per_second = reference_tokens_per_second
        self._values: dict[str, ModelPerformance] = {}

    def observe(self, result: GenerationTelemetry) -> None:
        raw = result.raw
        total_ns = raw.get("total_duration")
        eval_ns = raw.get("eval_duration")
        token_count = raw.get("eval_count", result.completion_tokens)
        latency = (
            float(total_ns) / 1_000_000
            if isinstance(total_ns, (int, float)) and total_ns > 0
            else None
        )
        throughput = (
            float(token_count) * 1_000_000_000 / float(eval_ns)
            if isinstance(token_count, (int, float))
            and token_count > 0
            and isinstance(eval_ns, (int, float))
            and eval_ns > 0
            else None
        )
        if latency is None and throughput is None:
            return

        previous = self._values.get(result.model)
        if previous is None:
            self._values[result.model] = ModelPerformance(1, latency, throughput)
            return

        alpha = self.alpha

        def average(old: float | None, new: float | None) -> float | None:
            if new is None:
                return old
            if old is None:
                return new
            return old + alpha * (new - old)

        self._values[result.model] = ModelPerformance(
            samples=previous.samples + 1,
            average_latency_ms=average(previous.average_latency_ms, latency),
            average_tokens_per_second=average(previous.average_tokens_per_second, throughput),
        )

    def get(self, model: str) -> ModelPerformance | None:
        return self._values.get(model)

    def speed_score(self, model: str, fallback: float = 0.5) -> float:
        performance = self.get(model)
        if performance is None or performance.average_tokens_per_second is None:
            return fallback
        speed = performance.average_tokens_per_second
        return speed / (speed + self.reference_tokens_per_second)

    def snapshot(self) -> dict[str, ModelPerformance]:
        return dict(self._values)