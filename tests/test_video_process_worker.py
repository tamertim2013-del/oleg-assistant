from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

from app.core.engine_contracts import EngineState
from app.core.engine_manager import EngineManager
from app.skills.video_agent.process_worker import (
    VideoAgentProcessWorker,
    VideoWorkerProcessError,
)


FAKE_VIDEO_WORKER = r"""
import json
import sys

for line in sys.stdin:
    message = json.loads(line)
    method = message.get("method")
    request_id = message.get("id")
    params = message.get("params", {})
    if method in {"notifications/initialized", "exit"}:
        if method == "exit":
            break
        continue
    if method == "initialize":
        result = {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "fake-video-worker", "version": "test"},
        }
    elif method == "tools/list":
        result = {"tools": [{"name": "video.invoke", "inputSchema": {"type": "object"}}]}
    elif method == "ping":
        result = {}
    elif method == "shutdown":
        result = {}
    elif method == "tools/call":
        args = params.get("arguments", {})
        capability = args.get("capability")
        if capability == "video.runtime_preflight":
            payload = {"state": "running", "checked_at": "2026-12-29T00:00:00+00:00", "message": "", "details": {"fake": True}}
        else:
            payload = {"capability": capability, "arguments": args.get("arguments"), "request_id": args.get("request_id"), "correlation_id": args.get("correlation_id")}
        result = {"content": [{"type": "text", "text": json.dumps(payload)}], "isError": False}
    else:
        result = {}
    if request_id is not None:
        print(json.dumps({"jsonrpc": "2.0", "id": request_id, "result": result}), flush=True)
"""


def make_worker(tmp_path: Path) -> VideoAgentProcessWorker:
    return VideoAgentProcessWorker(
        tmp_path,
        data_dir=tmp_path / "data",
        runtime_root=tmp_path,
        executable=sys.executable,
        args=("-u", "-c", FAKE_VIDEO_WORKER),
        request_timeout=3,
    )


def test_video_worker_process_starts_checks_contract_and_dispatches(tmp_path: Path) -> None:
    worker = make_worker(tmp_path)
    try:
        worker.start()
        assert worker.health().state == EngineState.RUNNING
        assert worker.health().details["process_alive"] is True
        if os.name == "nt":
            assert worker.health().details["process_tree_managed"] is True

        result = worker.invoke(
            "video.project.list",
            {"limit": 5},
            request_id="request-123",
            correlation_id="run-456",
        )
        assert result == {
            "capability": "video.project.list",
            "arguments": {"limit": 5},
            "request_id": "request-123",
            "correlation_id": "run-456",
        }
        assert worker.health().details["process_alive"] is True
    finally:
        worker.stop()

    assert worker.health().details["process_alive"] is False


def test_video_worker_process_rejects_unlisted_capability_before_start(tmp_path: Path) -> None:
    worker = make_worker(tmp_path)
    with pytest.raises(VideoWorkerProcessError, match="not allow-listed"):
        worker.invoke(
            "video.admin",
            {},
            request_id="request-1",
            correlation_id="run-1",
        )
    assert worker.health().details["process_alive"] is False


def test_video_worker_process_can_restart_after_stop(tmp_path: Path) -> None:
    worker = make_worker(tmp_path)
    worker.start()
    first_pid = worker.health().details["pid"]
    worker.stop()
    worker.start()
    second_pid = worker.health().details["pid"]
    assert first_pid is not None
    assert second_pid is not None
    worker.stop()


def test_real_video_worker_server_exposes_only_video_invoke(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    worker = VideoAgentProcessWorker(
        root,
        data_dir=tmp_path / "data",
        runtime_root=root,
        request_timeout=5,
    )
    try:
        worker.start()
        assert worker.health().details["process_alive"] is True
        assert worker.health().state in {EngineState.RUNNING, EngineState.DEGRADED}
        if os.name == "nt":
            assert worker.health().details["process_tree_managed"] is True
    finally:
        worker.stop()


def test_unmanaged_capability_call_reaps_its_temporary_process(tmp_path: Path) -> None:
    worker = make_worker(tmp_path)
    result = worker.invoke(
        "video.project.list",
        {"limit": 1},
        request_id="request-transient",
        correlation_id="run-transient",
    )
    assert result["capability"] == "video.project.list"
    assert worker.health().details["process_alive"] is False


def test_engine_manager_owns_video_worker_lifecycle(tmp_path: Path) -> None:
    manager = EngineManager()
    worker = make_worker(tmp_path)
    manager.register(worker)
    assert manager.start("video-agent") is True
    assert manager.health("video-agent")["state"] == "running"
    assert manager.stop("video-agent", timeout=3) is True
    assert worker.health().details["process_alive"] is False



def test_video_worker_heartbeat_restarts_crashed_managed_process(tmp_path: Path) -> None:
    worker = VideoAgentProcessWorker(
        tmp_path,
        data_dir=tmp_path / "data",
        runtime_root=tmp_path,
        executable=sys.executable,
        args=("-u", "-c", FAKE_VIDEO_WORKER),
        request_timeout=1,
        health_timeout=1,
        heartbeat_interval=2,
    )
    try:
        worker.start()
        first_pid = worker.health().details["pid"]
        assert first_pid is not None
        assert worker._client is not None
        assert worker._client._process is not None
        worker._client._process.kill()

        deadline = __import__("time").monotonic() + 8
        replacement_pid = None
        while __import__("time").monotonic() < deadline:
            health = worker.health()
            replacement_pid = health.details.get("pid")
            if replacement_pid and replacement_pid != first_pid:
                break
            __import__("time").sleep(0.1)

        assert replacement_pid is not None
        assert replacement_pid != first_pid
        assert worker.health().state == EngineState.RUNNING
    finally:
        worker.stop()
    assert worker._monitor_thread is None


def test_video_worker_start_failure_releases_managed_state(tmp_path: Path) -> None:
    worker = VideoAgentProcessWorker(
        tmp_path,
        data_dir=tmp_path / "data",
        runtime_root=tmp_path,
        executable=tmp_path / "missing-video-worker.exe",
        request_timeout=1,
    )
    with pytest.raises(VideoWorkerProcessError, match="not found"):
        worker.start()

    assert worker._managed is False
    assert worker.health().state == EngineState.DEGRADED
    worker.stop()
    assert worker._monitor_thread is None
