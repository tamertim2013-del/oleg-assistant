from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from app.core.engine_contracts import EngineState
from app.skills.video_agent.process_worker import VideoAgentProcessWorker


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--install-root", required=True)
    args = parser.parse_args()
    install_root = Path(args.install_root).expanduser().resolve()
    if not install_root.is_dir():
        raise FileNotFoundError(f"Packaged Oleg folder is missing: {install_root}")

    with tempfile.TemporaryDirectory(prefix="oleg-video-worker-smoke-") as temp:
        root = Path(temp)
        worker = VideoAgentProcessWorker(
            install_root,
            workspace_dir=root / "workspace",
            data_dir=root / "data",
            runtime_root=install_root / "_internal",
            request_timeout=20,
            health_timeout=20,
            heartbeat_interval=300,
        )
        try:
            worker.start()
            health = worker.health()
            if health.state is not EngineState.RUNNING:
                raise RuntimeError(
                    f"Packaged Video Agent Worker health is {health.state.value}: {health.message}"
                )
            details = health.details
            if not details.get("process_alive"):
                raise RuntimeError("Packaged Video Agent Worker process is not alive.")
            print(json.dumps({
                "success": True,
                "state": health.state.value,
                "pid": details.get("pid"),
                "server_info": details.get("server_info", {}),
                "runtime": details.get("runtime", {}),
            }, ensure_ascii=False))
            return 0
        finally:
            worker.stop()


if __name__ == "__main__":
    raise SystemExit(main())
