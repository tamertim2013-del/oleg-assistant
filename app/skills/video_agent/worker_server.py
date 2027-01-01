from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path
from typing import Any

MAX_LINE_BYTES = 4 * 1024 * 1024
TOOL_NAME = "video.invoke"
CAPABILITIES = {
    "video.runtime_preflight",
    "video.guide",
    "video.project.create",
    "video.project.write",
    "video.project.read",
    "video.project.inspect",
    "video.project.list",
    "video.render",
    "video.job.submit",
    "video.job.status",
    "video.job.cancel",
    "video.scenario.save",
    "video.scenario.inspect",
    "video.scenario.select",
    "video.scenario.validate",
    "video.animation.generate",
}


def _write(message: dict[str, Any]) -> None:
    payload = json.dumps(message, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    sys.stdout.write(payload + "\n")
    sys.stdout.flush()


_ENGINE = None
_ENGINE_LOCK = threading.RLock()


def _engine():
    global _ENGINE
    with _ENGINE_LOCK:
        if _ENGINE is not None:
            return _ENGINE
        from app.skills.video_agent.runtime import VideoAgentEngine

        install_root = Path(os.environ.get("OLEG_VIDEO_INSTALL_ROOT") or Path(sys.executable).resolve().parent)
        workspace = Path(os.environ.get("OLEG_VIDEO_WORKSPACE") or install_root / "workspace")
        data_dir = Path(os.environ.get("OLEG_VIDEO_DATA_DIR") or Path.home() / ".oleg_assistant")
        runtime_root = Path(os.environ.get("OLEG_VIDEO_RUNTIME_ROOT") or install_root)
        _ENGINE = VideoAgentEngine(
            install_root,
            workspace_dir=workspace,
            data_dir=data_dir,
            runtime_root=runtime_root,
        )
        return _ENGINE

def _tool_result(params: dict[str, Any]) -> dict[str, Any]:
    if params.get("name") != TOOL_NAME:
        raise ValueError("MCP tool is not allow-listed.")
    arguments = params.get("arguments")
    if not isinstance(arguments, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    capability = arguments.get("capability")
    payload = arguments.get("arguments", {})
    request_id = arguments.get("request_id")
    correlation_id = arguments.get("correlation_id", "")
    if capability not in CAPABILITIES:
        raise ValueError("Video capability is not allow-listed.")
    if not isinstance(payload, dict):
        raise ValueError("Capability arguments must be a JSON object.")
    if not isinstance(request_id, str) or not request_id or len(request_id) > 128:
        raise ValueError("Invalid request ID.")
    if not isinstance(correlation_id, str) or len(correlation_id) > 128:
        raise ValueError("Invalid correlation ID.")

    engine = _engine()
    if capability in {"video.render", "video.job.submit"} and not engine._started:
        engine.start()
    result = engine.invoke(
        capability,
        payload,
        request_id=request_id,
        correlation_id=correlation_id,
    )
    encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    if len(encoded.encode("utf-8")) > 1024 * 1024:
        raise ValueError("Video capability response exceeds 1 MiB.")
    return {"content": [{"type": "text", "text": encoded}], "isError": False}


def main() -> int:
    for raw_line in sys.stdin:
        if len(raw_line.encode("utf-8", errors="replace")) > MAX_LINE_BYTES:
            continue
        try:
            message = json.loads(raw_line)
        except json.JSONDecodeError:
            continue
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            continue
        method = message.get("method")
        request_id = message.get("id")
        params = message.get("params") if isinstance(message.get("params"), dict) else {}

        if method == "notifications/initialized":
            continue
        if method == "exit":
            break
        if method == "initialize":
            _write({
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "oleg-video-agent-worker", "version": "0.7.0"},
                },
            })
            continue
        if method == "tools/list":
            _write({
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {"tools": [{
                    "name": TOOL_NAME,
                    "description": "Invoke one Core-authorized, manifest-declared Video Agent capability.",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "capability": {"type": "string", "enum": sorted(CAPABILITIES)},
                            "arguments": {"type": "object"},
                            "request_id": {"type": "string"},
                            "correlation_id": {"type": "string"},
                        },
                        "required": ["capability", "arguments", "request_id", "correlation_id"],
                        "additionalProperties": False,
                    },
                }]},
            })
            continue
        if method == "ping":
            _write({"jsonrpc": "2.0", "id": request_id, "result": {}})
            continue
        if method == "shutdown":
            shutdown_result = {"success": True, "pending_jobs": []}
            if _ENGINE is not None:
                shutdown_result = _ENGINE.jobs.shutdown(timeout=8.0)
            _write({"jsonrpc": "2.0", "id": request_id, "result": shutdown_result})
            continue
        if method == "tools/call":
            try:
                result = _tool_result(params)
                _write({"jsonrpc": "2.0", "id": request_id, "result": result})
            except Exception as exc:
                _write({
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "result": {
                        "content": [{"type": "text", "text": f"{type(exc).__name__}: {str(exc)[:500]}"}],
                        "isError": True,
                    },
                })
            continue
        if request_id is not None:
            _write({
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32601, "message": f"Method not found: {str(method)[:100]}"},
            })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
