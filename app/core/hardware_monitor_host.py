from __future__ import annotations

import asyncio
import threading
from typing import Any


class HardwareMonitorHost:
    """Own an asyncio HardwareMonitorService from the synchronous desktop runtime.

    A dedicated daemon thread isolates telemetry from Qt and agent-dispatcher
    event loops. Shutdown is cooperative and bounded; the monitor never owns
    the database, dispatcher, or Ollama process lifecycle.
    """

    def __init__(self, service: Any, *, startup_timeout: float = 5.0) -> None:
        self.service = service
        self.startup_timeout = max(0.1, float(startup_timeout))
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._ready = threading.Event()
        self._startup_error: BaseException | None = None
        self._stop_requested = threading.Event()
        self._loop_active = False

    @property
    def running(self) -> bool:
        thread = self._thread
        return bool(thread and thread.is_alive() and self._loop and self._loop.is_running())

    def start(self) -> None:
        with self._lock:
            if self.running:
                return
            thread = self._thread
            if thread is not None and thread.is_alive():
                ready = self._ready
                created = False
            else:
                self._ready = threading.Event()
                self._startup_error = None
                self._stop_requested.clear()
                self._loop_active = False
                self._thread = threading.Thread(
                    target=self._thread_main,
                    name="oleg-hardware-monitor-host",
                    daemon=True,
                )
                thread = self._thread
                ready = self._ready
                created = True
                thread.start()
        if not ready.wait(self.startup_timeout):
            if created:
                self.stop(timeout=self.startup_timeout)
            raise TimeoutError("Hardware monitor host did not start in time")
        if self._startup_error is not None:
            raise RuntimeError("Hardware monitor host failed to start") from self._startup_error
        if not self.running:
            raise RuntimeError("Hardware monitor host stopped during startup")

    def _thread_main(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        try:
            # Establish the first usable budget before the dispatcher can schedule
            # model work; if telemetry fails, the service preserves the last budget.
            loop.run_until_complete(self.service.run_once())
            loop.run_until_complete(self.service.start())
        except BaseException as exc:
            self._startup_error = exc
            self._ready.set()
            loop.close()
            with self._lock:
                self._loop_active = False
                self._loop = None
            return
        with self._lock:
            run_loop = not self._stop_requested.is_set()
            self._loop_active = run_loop
        try:
            if run_loop:
                # Signal readiness from inside the running loop to avoid a
                # start()/stop() race between the event and run_forever().
                loop.call_soon(self._ready.set)
                loop.run_forever()
            else:
                # stop() may arrive while the initial telemetry sample is
                # awaiting I/O. Do not report a successful start after that
                # request; let start() fail deterministically and release the
                # service on its owning event loop.
                self._startup_error = RuntimeError(
                    "Hardware monitor host stopped during startup"
                )
                self._ready.set()
        finally:
            try:
                loop.run_until_complete(self.service.stop())
            except Exception:
                pass
            pending = asyncio.all_tasks(loop)
            for task in pending:
                task.cancel()
            if pending:
                loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            loop.close()
            with self._lock:
                self._loop_active = False
                self._loop = None

    def stop(self, timeout: float = 5.0) -> bool:
        timeout = max(0.0, float(timeout))
        with self._lock:
            thread = self._thread
            loop = self._loop
            self._stop_requested.set()
            if thread is None or not thread.is_alive():
                self._thread = None
                return True
            if loop is not None and self._loop_active and loop.is_running():
                loop.call_soon_threadsafe(loop.stop)
        thread.join(timeout)
        stopped = not thread.is_alive()
        if stopped:
            with self._lock:
                self._thread = None
        return stopped
