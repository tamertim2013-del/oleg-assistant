from __future__ import annotations

from statistics import mean, median
from typing import Any


class TraceAnalytics:
    """Local, privacy-preserving performance summaries over the event journal.

    Correlation IDs already tie together model calls, tool calls and task events.
    This first analytics layer deliberately reads the existing SQLite journal;
    it does not send telemetry anywhere or infer quality from latency alone.
    """

    def __init__(self, database: Any) -> None:
        self.database = database

    @staticmethod
    def _percentile(values: list[float], percentile: float) -> float | None:
        if not values:
            return None
        ordered = sorted(values)
        index = round((len(ordered) - 1) * percentile)
        return round(ordered[index], 2)

    def summary(self, limit: int = 5000) -> dict[str, Any]:
        events = self.database.list_events(max(1, min(int(limit), 20000)))
        completed = [
            event for event in events
            if event.get("event_type") == "agent.inference_completed"
            and isinstance(event.get("payload", {}).get("latency_ms"), (int, float))
        ]
        latencies = [float(event["payload"]["latency_ms"]) for event in completed]
        by_model: dict[str, list[float]] = {}
        for event in completed:
            model = str(event.get("payload", {}).get("model") or "unknown")
            by_model.setdefault(model, []).append(float(event["payload"]["latency_ms"]))
        return {
            "events_analyzed": len(events),
            "inference_samples": len(latencies),
            "latency_ms": {
                "mean": round(mean(latencies), 2) if latencies else None,
                "median": round(median(latencies), 2) if latencies else None,
                "p95": self._percentile(latencies, 0.95),
            },
            "models": {
                model: {
                    "samples": len(values),
                    "median_latency_ms": round(median(values), 2),
                }
                for model, values in sorted(by_model.items())
            },
            "privacy": "local_only",
        }
