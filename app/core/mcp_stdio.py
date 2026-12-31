from __future__ import annotations

import json
import os
import subprocess
import threading
from concurrent.futures import Future, TimeoutError as FutureTimeout
from pathlib import Path
from typing import Any, Mapping, Sequence


class _WindowsProcessJob:
    """Own a Windows Job Object that terminates the complete child process tree."""

    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
    JobObjectExtendedLimitInformation = 9

    def __init__(self, process: subprocess.Popen[str]) -> None:
        if os.name != "nt":
            raise OSError("Windows Job Objects are only available on Windows")
        import ctypes
        from ctypes import wintypes

        class BASIC_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_longlong),
                ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [(name, ctypes.c_ulonglong) for name in (
                "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                "ReadTransferCount", "WriteTransferCount", "OtherTransferCount",
            )]

        class EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", BASIC_LIMIT_INFORMATION),
                ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.SetInformationJobObject.argtypes = [
            wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
        ]
        kernel32.SetInformationJobObject.restype = wintypes.BOOL
        kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        handle = kernel32.CreateJobObjectW(None, None)
        if not handle:
            raise OSError(ctypes.get_last_error(), "CreateJobObjectW failed")
        self._kernel32 = kernel32
        self._handle = handle
        try:
            limits = EXTENDED_LIMIT_INFORMATION()
            limits.BasicLimitInformation.LimitFlags = self.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not kernel32.SetInformationJobObject(
                handle, self.JobObjectExtendedLimitInformation,
                ctypes.byref(limits), ctypes.sizeof(limits),
            ):
                raise OSError(ctypes.get_last_error(), "SetInformationJobObject failed")
            process_handle = wintypes.HANDLE(int(process._handle))
            if not kernel32.AssignProcessToJobObject(handle, process_handle):
                raise OSError(ctypes.get_last_error(), "AssignProcessToJobObject failed")
        except Exception:
            kernel32.CloseHandle(handle)
            self._handle = None
            raise

    def close(self) -> None:
        handle = self._handle
        self._handle = None
        if handle:
            self._kernel32.CloseHandle(handle)


class McpTransportError(RuntimeError):
    """MCP stdio process or JSON-RPC transport failure."""


class McpStdioClient:
    """Minimal MCP stdio client with bounded requests and process shutdown.

    Implements the MCP initialize handshake and JSON-RPC request/notification
    framing. Tool calls remain data-only: callers must validate tool names,
    arguments and authorization before invoking call_tool().
    """

    MAX_MESSAGE_BYTES = 4 * 1024 * 1024

    def __init__(
        self,
        executable: str | Path,
        *,
        args: Sequence[str] = (),
        cwd: str | Path | None = None,
        env: Mapping[str, str] | None = None,
        request_timeout: float = 10.0,
    ) -> None:
        self.executable = Path(executable).expanduser().resolve()
        self.args = tuple(str(arg) for arg in args)
        if any("\x00" in arg for arg in self.args):
            raise ValueError("MCP arguments must not contain NUL characters")
        self.cwd = Path(cwd).expanduser().resolve() if cwd is not None else self.executable.parent
        self.env = dict(env) if env is not None else None
        self.request_timeout = max(0.1, min(float(request_timeout), 60.0))
        self._process: subprocess.Popen[str] | None = None
        self._process_job: _WindowsProcessJob | None = None
        self._reader: threading.Thread | None = None
        self._stderr_reader: threading.Thread | None = None
        self._write_lock = threading.Lock()
        self._state_lock = threading.RLock()
        self._next_id = 1
        self._pending: dict[int, Future[dict[str, Any]]] = {}
        self._stderr_tail: list[str] = []
        self._initialized = False

    @property
    def pid(self) -> int | None:
        with self._state_lock:
            process = self._process
            return process.pid if process is not None and process.poll() is None else None

    @property
    def process_tree_managed(self) -> bool:
        with self._state_lock:
            return os.name == "nt" and self._process_job is not None

    @property
    def stderr_tail(self) -> tuple[str, ...]:
        with self._state_lock:
            return tuple(self._stderr_tail)

    def start(self) -> dict[str, Any]:
        with self._state_lock:
            if self._initialized and self._process is not None and self._process.poll() is None:
                return {"success": True, "already_running": True}
            if not self.executable.is_file():
                raise McpTransportError(f"MCP executable not found: {self.executable}")
            if not self.cwd.is_dir():
                raise McpTransportError(f"MCP working directory not found: {self.cwd}")
            try:
                process = subprocess.Popen(
                    [str(self.executable), *self.args],
                    cwd=str(self.cwd),
                    env=self.env,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                    shell=False,
                    close_fds=True,
                )
            except OSError as exc:
                raise McpTransportError(f"Could not start MCP server: {exc}") from exc
            if os.name == "nt":
                try:
                    self._process_job = _WindowsProcessJob(process)
                except Exception as exc:
                    try:
                        process.terminate()
                        process.wait(timeout=2.0)
                    except Exception:
                        try:
                            process.kill()
                            process.wait(timeout=2.0)
                        except Exception:
                            pass
                    raise McpTransportError(
                        f"Could not assign MCP process to a Windows Job Object: {exc}"
                    ) from exc
            self._process = process
            self._reader = threading.Thread(
                target=self._read_stdout, name="OlegMcpStdout", daemon=True,
            )
            self._stderr_reader = threading.Thread(
                target=self._read_stderr, name="OlegMcpStderr", daemon=True,
            )
            self._reader.start()
            self._stderr_reader.start()

        try:
            initialized = self.request(
                "initialize",
                {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "Oleg", "version": "4.3.0-dev"},
                },
            )
            if not isinstance(initialized.get("protocolVersion"), str):
                raise McpTransportError("MCP initialize response has no protocolVersion")
            self.notify("notifications/initialized", {})
            with self._state_lock:
                self._initialized = True
            return {"success": True, "server_info": initialized.get("serverInfo", {}),
                    "protocol_version": initialized["protocolVersion"]}
        except Exception:
            self.close()
            raise

    def request(
        self, method: str, params: Mapping[str, Any] | None = None, *, timeout: float | None = None,
    ) -> dict[str, Any]:
        with self._state_lock:
            process = self._process
            if process is None or process.poll() is not None:
                raise McpTransportError("MCP server process is not running")
            request_id = self._next_id
            self._next_id += 1
            future: Future[dict[str, Any]] = Future()
            self._pending[request_id] = future

        message = {"jsonrpc": "2.0", "id": request_id, "method": method,
                   "params": dict(params or {})}
        try:
            self._write(message)
            request_timeout = self.request_timeout if timeout is None else max(0.1, min(float(timeout), 60.0))
            return future.result(timeout=request_timeout)
        except FutureTimeout as exc:
            with self._state_lock:
                self._pending.pop(request_id, None)
            raise McpTransportError(f"MCP request timed out: {method}") from exc
        except Exception:
            with self._state_lock:
                self._pending.pop(request_id, None)
            raise

    def notify(self, method: str, params: Mapping[str, Any] | None = None) -> None:
        self._write({"jsonrpc": "2.0", "method": method, "params": dict(params or {})})

    def list_tools(self) -> list[dict[str, Any]]:
        result = self.request("tools/list", {})
        tools = result.get("tools", [])
        if not isinstance(tools, list):
            raise McpTransportError("MCP tools/list response is malformed")
        return [item for item in tools if isinstance(item, dict)]

    def call_tool(
        self, name: str, arguments: Mapping[str, Any], *, timeout: float | None = None,
    ) -> dict[str, Any]:
        if not isinstance(name, str) or not name.strip() or len(name) > 128:
            raise ValueError("Invalid MCP tool name")
        result = self.request("tools/call", {"name": name, "arguments": dict(arguments)}, timeout=timeout)
        if not isinstance(result, dict):
            raise McpTransportError("MCP tools/call response is malformed")
        return result

    def _write(self, message: dict[str, Any]) -> None:
        process = self._process
        if process is None or process.poll() is not None or process.stdin is None:
            raise McpTransportError("MCP server process is not available")
        payload = json.dumps(message, ensure_ascii=False, separators=(",", ":"))
        if len(payload.encode("utf-8")) > self.MAX_MESSAGE_BYTES:
            raise McpTransportError("MCP message exceeds the configured size limit")
        try:
            with self._write_lock:
                process.stdin.write(payload + "\n")
                process.stdin.flush()
        except (OSError, BrokenPipeError) as exc:
            raise McpTransportError(f"Could not write to MCP server: {exc}") from exc

    def _read_stdout(self) -> None:
        process = self._process
        if process is None or process.stdout is None:
            return
        try:
            for line in process.stdout:
                if len(line.encode("utf-8", errors="replace")) > self.MAX_MESSAGE_BYTES:
                    self._fail_pending("MCP server sent an oversized message")
                    continue
                try:
                    message = json.loads(line)
                except (json.JSONDecodeError, TypeError):
                    self._fail_pending("MCP server emitted non-JSON data on stdout")
                    continue
                if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
                    continue
                if "id" not in message:
                    continue
                request_id = message.get("id")
                with self._state_lock:
                    future = self._pending.pop(request_id, None) if isinstance(request_id, int) else None
                if future is None:
                    continue
                if "error" in message:
                    future.set_exception(McpTransportError(
                        f"MCP error: {str(message['error'])[:500]}"
                    ))
                elif isinstance(message.get("result"), dict):
                    future.set_result(message["result"])
                else:
                    future.set_exception(McpTransportError("MCP response has no result object"))
        finally:
            self._fail_pending("MCP server closed stdout")

    def _read_stderr(self) -> None:
        process = self._process
        if process is None or process.stderr is None:
            return
        for line in process.stderr:
            clean = line.rstrip()[:500]
            if clean:
                with self._state_lock:
                    self._stderr_tail.append(clean)
                    del self._stderr_tail[:-20]

    def _fail_pending(self, message: str) -> None:
        with self._state_lock:
            pending = list(self._pending.values())
            self._pending.clear()
        for future in pending:
            if not future.done():
                future.set_exception(McpTransportError(message))

    def close(self) -> None:
        process = self._process
        if process is None:
            return
        if process.poll() is None and self._initialized:
            try:
                self.request("shutdown", {})
            except Exception:
                pass
            try:
                self.notify("exit", {})
            except Exception:
                pass
        if process.poll() is None:
            try:
                process.terminate()
            except (ProcessLookupError, OSError):
                pass
            try:
                process.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                try:
                    process.kill()
                except (ProcessLookupError, OSError):
                    pass
                process.wait(timeout=2.0)
        with self._state_lock:
            self._initialized = False
            self._process = None
            self._pending.clear()
            process_job = self._process_job
            self._process_job = None
        if process_job is not None:
            process_job.close()
        for thread in (self._reader, self._stderr_reader):
            if thread is not None and thread.is_alive():
                thread.join(timeout=0.5)
        self._reader = None
        self._stderr_reader = None
