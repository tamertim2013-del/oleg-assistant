from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path
from threading import RLock
from typing import Mapping, Sequence


class ManagedProcessError(RuntimeError):
    """A managed external process could not be started or stopped safely."""


class ManagedProcess:
    """Small, explicit supervisor for a bundled executable.

    Commands are always passed as argv (never through a shell). The executable
    must be an existing file and the working directory must exist. This class
    deliberately does not implement a protocol over stdin/stdout; protocol
    adapters must own that layer separately.
    """

    def __init__(
        self,
        executable: str | Path,
        *,
        args: Sequence[str] = (),
        cwd: str | Path | None = None,
        env: Mapping[str, str] | None = None,
        startup_grace: float = 0.25,
        stop_timeout: float = 3.0,
    ) -> None:
        self.executable = Path(executable).expanduser().resolve()
        self.args = tuple(str(value) for value in args)
        if any("\x00" in value for value in self.args):
            raise ValueError("Process arguments must not contain NUL characters")
        self.cwd = Path(cwd).expanduser().resolve() if cwd is not None else self.executable.parent
        self.env = dict(env) if env is not None else None
        self.startup_grace = max(0.0, min(float(startup_grace), 10.0))
        self.stop_timeout = max(0.1, min(float(stop_timeout), 30.0))
        self._process: subprocess.Popen[bytes] | None = None
        self._lock = RLock()

    @property
    def pid(self) -> int | None:
        with self._lock:
            process = self._process
            return process.pid if process is not None and process.poll() is None else None

    def start(self) -> int:
        with self._lock:
            if self._process is not None and self._process.poll() is None:
                return self._process.pid
            if not self.executable.is_file():
                raise ManagedProcessError(f"Executable not found: {self.executable}")
            if not self.cwd.is_dir():
                raise ManagedProcessError(f"Working directory not found: {self.cwd}")
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
            try:
                process = subprocess.Popen(
                    [str(self.executable), *self.args],
                    cwd=str(self.cwd),
                    env=self.env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    shell=False,
                    close_fds=True,
                    creationflags=creationflags,
                )
            except OSError as exc:
                raise ManagedProcessError(f"Could not start bundled process: {exc}") from exc
            self._process = process

        if self.startup_grace:
            time.sleep(self.startup_grace)
        code = process.poll()
        if code is not None:
            with self._lock:
                if self._process is process:
                    self._process = None
            raise ManagedProcessError(f"Process exited during startup (exit code {code})")
        return process.pid

    def is_running(self) -> bool:
        with self._lock:
            return self._process is not None and self._process.poll() is None

    def stop(self) -> bool:
        with self._lock:
            process = self._process
            if process is None:
                return True
            if process.poll() is not None:
                self._process = None
                return True
            try:
                process.terminate()
            except (ProcessLookupError, OSError):
                pass
            try:
                process.wait(timeout=self.stop_timeout)
            except subprocess.TimeoutExpired:
                try:
                    process.kill()
                except (ProcessLookupError, OSError):
                    pass
                process.wait(timeout=self.stop_timeout)
            self._process = None
            return process.poll() is not None
