from __future__ import annotations

import threading
from contextlib import contextmanager
from pathlib import Path

import portalocker


class CrossProcessMaintenanceLock:
    """Reentrant per-thread lock shared by processes for one SQLite database."""

    def __init__(self, lock_path: Path, timeout: float = 120) -> None:
        self.lock_path = lock_path
        self.timeout = timeout
        self._thread_lock = threading.RLock()
        self._local = threading.local()

    @contextmanager
    def hold(self):
        with self._thread_lock:
            depth = getattr(self._local, "depth", 0)
            if depth == 0:
                file_lock = portalocker.Lock(
                    str(self.lock_path),
                    mode="a",
                    timeout=self.timeout,
                    flags=portalocker.LOCK_EX | portalocker.LOCK_NB,
                )
                file_lock.acquire()
                self._local.file_lock = file_lock
            self._local.depth = depth + 1
            try:
                yield
            finally:
                self._local.depth -= 1
                if self._local.depth == 0:
                    file_lock = self._local.file_lock
                    del self._local.file_lock
                    file_lock.release()


_registry_guard = threading.Lock()
_registry: dict[str, CrossProcessMaintenanceLock] = {}


def maintenance_lock_for(database_path: str | Path) -> CrossProcessMaintenanceLock:
    canonical = Path(database_path).expanduser().resolve()
    key = str(canonical)
    with _registry_guard:
        return _registry.setdefault(
            key,
            CrossProcessMaintenanceLock(
                canonical.with_name(canonical.name + ".maintenance.lock")
            ),
        )
