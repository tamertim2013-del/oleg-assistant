from app.core.database import Database
from app.core.event_bus import AppEvent
from app.core.trace_analytics import TraceAnalytics


def test_trace_analytics_summarizes_local_inference_latency(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    db.save_event(AppEvent("agent.inference_completed", "agent_runtime", {
        "model": "qwen2.5:7b", "latency_ms": 100.0,
    }))
    db.save_event(AppEvent("agent.inference_completed", "agent_runtime", {
        "model": "qwen2.5:7b", "latency_ms": 300.0,
    }))
    db.save_event(AppEvent("agent.tool_completed", "agent_runtime", {"tool": "calculator"}))

    result = TraceAnalytics(db).summary()

    assert result["inference_samples"] == 2
    assert result["latency_ms"]["mean"] == 200.0
    assert result["latency_ms"]["median"] == 200.0
    assert result["models"]["qwen2.5:7b"]["samples"] == 2
    assert result["privacy"] == "local_only"
