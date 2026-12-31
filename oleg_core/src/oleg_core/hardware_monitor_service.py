from __future__ import annotations

import asyncio
import inspect
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from .hardware_monitor import HardwareMonitor, HardwareSnapshot


@dataclass(frozen=True, slots=True)
class HardwareHealth:
    status: str
    message: str
    snapshot: HardwareSnapshot | None = None
    telemetry_error: str | None = None


HealthCallback = Callable[[HardwareHealth], object | Awaitable[object]]


class HardwareMonitorService:
    """Periodic, non-overlapping hardware sampling with health transitions and retry backoff."""

    def __init__(
        self,
        monitor: HardwareMonitor,
        *,
        interval_seconds: float = 5.0,
        max_backoff_seconds: float = 60.0,
        warning_free_ratio: float = 0.15,
        critical_free_ratio: float = 0.08,
        warning_cpu_percent: float = 85.0,
        critical_cpu_percent: float = 95.0,
        on_health_change: HealthCallback | None = None,
        on_sample: HealthCallback | None = None,
    ) -> None:
        if interval_seconds <= 0 or max_backoff_seconds < interval_seconds:
            raise ValueError("Intervals must be positive and max_backoff >= interval")
        if not 0 < critical_free_ratio < warning_free_ratio < 1:
            raise ValueError("Free-memory thresholds must satisfy 0 < critical < warning < 1")
        if not 0 < warning_cpu_percent < critical_cpu_percent <= 100:
            raise ValueError("CPU thresholds must satisfy 0 < warning < critical <= 100")
        self.monitor = monitor
        self.interval_seconds = interval_seconds
        self.max_backoff_seconds = max_backoff_seconds
        self.warning_free_ratio = warning_free_ratio
        self.critical_free_ratio = critical_free_ratio
        self.warning_cpu_percent = warning_cpu_percent
        self.critical_cpu_percent = critical_cpu_percent
        self.on_health_change = on_health_change
        self.on_sample = on_sample
        self.health = HardwareHealth("unknown", "Hardware telemetry has not run yet")
        self.last_snapshot: HardwareSnapshot | None = None
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self.last_notification_error: str | None = None
        self.last_sample_notification_error: str | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def start(self) -> None:
        if self.running:
            return
        self._stop_event = asyncio.Event()
        self._task = asyncio.create_task(self._run(), name="oleg-hardware-monitor")

    async def stop(self) -> None:
        task = self._task
        if task is None:
            return
        self._stop_event.set()
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        self._task = None

    async def _notify(self, health: HardwareHealth) -> None:
        if self.on_health_change is None:
            return
        try:
            result = self.on_health_change(health)
            if inspect.isawaitable(result):
                await result
            self.last_notification_error = None
        except Exception as exc:  # noqa: BLE001 - notification failures must not stop monitoring
            self.last_notification_error = str(exc)

    async def _notify_sample(self, health: HardwareHealth) -> None:
        """Notify resource consumers after every sample, not only health transitions."""
        if self.on_sample is None:
            return
        try:
            result = self.on_sample(health)
            if inspect.isawaitable(result):
                await result
            self.last_sample_notification_error = None
        except Exception as exc:  # noqa: BLE001 - consumers must not stop telemetry
            self.last_sample_notification_error = str(exc)

    def _assess(self, snapshot: HardwareSnapshot) -> HardwareHealth:
        warnings: list[str] = []
        critical: list[str] = []
        for label, reading in (("RAM", snapshot.ram), ("VRAM", snapshot.vram)):
            # Missing device telemetry is unknown, not zero free memory.
            if reading.total_mb <= 0:
                continue
            free_ratio = reading.available_mb / reading.total_mb
            if free_ratio <= self.critical_free_ratio:
                critical.append(f"{label}: critically low free memory ({free_ratio:.0%})")
            elif free_ratio <= self.warning_free_ratio:
                warnings.append(f"{label}: low free memory ({free_ratio:.0%})")
        cpu = snapshot.cpu_usage_percent
        if cpu is not None:
            if cpu >= self.critical_cpu_percent:
                critical.append(f"CPU: critical utilization ({cpu:.0f}%)")
            elif cpu >= self.warning_cpu_percent:
                warnings.append(f"CPU: high utilization ({cpu:.0f}%)")
        if critical:
            return HardwareHealth("critical", "; ".join(critical), snapshot)
        if warnings:
            return HardwareHealth("warning", "; ".join(warnings), snapshot)
        return HardwareHealth(
            "healthy", "Hardware resources are within configured thresholds", snapshot
        )

    async def run_once(self) -> HardwareHealth:
        try:
            snapshot = await self.monitor.refresh()
        except Exception as exc:  # noqa: BLE001 - telemetry failure must not kill the service
            health = HardwareHealth(
                "degraded",
                "Hardware telemetry failed; keeping the last known resource budget",
                self.last_snapshot,
                str(exc),
            )
        else:
            self.last_snapshot = snapshot
            health = self._assess(snapshot)
        previous = self.health
        self.health = health
        if health.status != previous.status or health.message != previous.message:
            await self._notify(health)
        await self._notify_sample(health)
        return health

    async def _run(self) -> None:
        failures = 0
        while not self._stop_event.is_set():
            health = await self.run_once()
            failures = failures + 1 if health.status == "degraded" else 0
            delay = min(
                self.interval_seconds * (2 ** max(0, failures - 1)),
                self.max_backoff_seconds,
            )
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=delay)
            except TimeoutError:
                continue
