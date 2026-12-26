from __future__ import annotations

import asyncio
import ctypes
import os
import subprocess
from dataclasses import dataclass
from typing import Protocol

from .resource_manager import ResourceBudget, ResourceManager


class HardwareProbeError(RuntimeError):
    """Raised when hardware telemetry cannot be collected safely."""


@dataclass(frozen=True, slots=True)
class MemoryReading:
    total_mb: int
    available_mb: int

    def __post_init__(self) -> None:
        if self.total_mb < 0 or self.available_mb < 0 or self.available_mb > self.total_mb:
            raise ValueError("Invalid memory reading")


@dataclass(frozen=True, slots=True)
class HardwareSnapshot:
    ram: MemoryReading
    vram: MemoryReading
    cpu_count: int


class MemoryProbe(Protocol):
    def read(self) -> MemoryReading: ...


class GpuMemoryProbe(Protocol):
    def read(self) -> MemoryReading: ...


class WindowsMemoryProbe:
    """Reads physical RAM using the Windows GlobalMemoryStatusEx API."""

    def read(self) -> MemoryReading:
        if os.name != "nt":
            raise HardwareProbeError("Windows memory probe is only available on Windows")

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MEMORYSTATUSEX()
        status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            raise HardwareProbeError("GlobalMemoryStatusEx failed")
        return MemoryReading(
            total_mb=int(status.ullTotalPhys // (1024 * 1024)),
            available_mb=int(status.ullAvailPhys // (1024 * 1024)),
        )


class NvidiaSmiProbe:
    """Reads one NVIDIA GPU's VRAM using nvidia-smi, without invoking a shell."""

    def __init__(self, gpu_index: int = 0, timeout_seconds: float = 2.0) -> None:
        if gpu_index < 0 or timeout_seconds <= 0:
            raise ValueError("gpu_index must be non-negative and timeout positive")
        self.gpu_index = gpu_index
        self.timeout_seconds = timeout_seconds

    def read(self) -> MemoryReading:
        try:
            result = subprocess.run(
                ["nvidia-smi", "--query-gpu=memory.total,memory.free",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, check=True,
                timeout=self.timeout_seconds, shell=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise HardwareProbeError(f"Unable to query NVIDIA GPU memory: {exc}") from exc
        rows = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        if self.gpu_index >= len(rows):
            raise HardwareProbeError(f"NVIDIA GPU index {self.gpu_index} was not found")
        try:
            total, free = (int(part.strip()) for part in rows[self.gpu_index].split(",", 1))
            return MemoryReading(total_mb=total, available_mb=free)
        except (ValueError, TypeError) as exc:
            raise HardwareProbeError("nvidia-smi returned an invalid memory row") from exc


class HardwareMonitor:
    """Collects telemetry and translates it into a conservative scheduler budget."""

    def __init__(
        self, resource_manager: ResourceManager, *,
        memory_probe: MemoryProbe | None = None, gpu_probe: GpuMemoryProbe | None = None,
        ram_reserve_mb: int = 2048, vram_reserve_mb: int = 512, cpu_reserve: int = 1,
    ) -> None:
        if min(ram_reserve_mb, vram_reserve_mb, cpu_reserve) < 0:
            raise ValueError("Reserves must be non-negative")
        self.resource_manager = resource_manager
        self.memory_probe = memory_probe or WindowsMemoryProbe()
        self.gpu_probe = gpu_probe or NvidiaSmiProbe()
        self.ram_reserve_mb = ram_reserve_mb
        self.vram_reserve_mb = vram_reserve_mb
        self.cpu_reserve = cpu_reserve

    def sample(self) -> HardwareSnapshot:
        return HardwareSnapshot(
            ram=self.memory_probe.read(), vram=self.gpu_probe.read(),
            cpu_count=os.cpu_count() or 1,
        )

    def budget_for(self, snapshot: HardwareSnapshot) -> ResourceBudget:
        return ResourceBudget(
            ram_mb=max(0, snapshot.ram.available_mb - self.ram_reserve_mb),
            vram_mb=max(0, snapshot.vram.available_mb - self.vram_reserve_mb),
            cpu_slots=max(1, snapshot.cpu_count - self.cpu_reserve),
        )

    async def refresh(self) -> HardwareSnapshot:
        snapshot = await asyncio.to_thread(self.sample)
        await self.resource_manager.update_budget(self.budget_for(snapshot))
        return snapshot
