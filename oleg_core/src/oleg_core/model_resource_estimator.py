from __future__ import annotations

import json
import math
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .resource_manager import ResourceRequest


class RunningModelInfo(Protocol):
    name: str
    size_bytes: int
    size_vram_bytes: int


@dataclass(frozen=True, slots=True)
class ModelResourceObservation:
    model: str
    ram_bytes: int
    vram_bytes: int
    samples: int


class ModelResourceEstimator:
    """Learns resident model footprints from Ollama telemetry using conservative high-water marks."""

    _SCHEMA_VERSION = 1
    _MIB = 1024 * 1024

    def __init__(
        self,
        *,
        overhead_ratio: float = 1.15,
        calibration_path: str | Path | None = None,
    ) -> None:
        if not math.isfinite(overhead_ratio) or overhead_ratio < 1.0:
            raise ValueError("overhead_ratio must be a finite number >= 1.0")
        self.overhead_ratio = overhead_ratio
        self.calibration_path = Path(calibration_path) if calibration_path else None
        self._observations: dict[str, ModelResourceObservation] = {}
        if self.calibration_path is not None:
            self._load()

    def _load(self) -> None:
        assert self.calibration_path is not None
        try:
            payload = json.loads(self.calibration_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Unable to read model calibration data: {exc}") from exc
        if not isinstance(payload, dict) or payload.get("schema_version") != self._SCHEMA_VERSION:
            raise ValueError("Unsupported model calibration data format")
        raw = payload.get("models")
        if not isinstance(raw, dict):
            raise TypeError("Invalid model calibration data")
        for name, item in raw.items():
            if not isinstance(name, str) or not isinstance(item, dict):
                raise TypeError("Invalid model calibration entry")
            try:
                ram_bytes = int(item["ram_bytes"])
                vram_bytes = int(item["vram_bytes"])
                samples = int(item["samples"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"Invalid calibration values for model {name}") from exc
            if min(ram_bytes, vram_bytes) < 0 or samples < 1:
                raise ValueError(f"Invalid calibration values for model {name}")
            self._observations[name] = ModelResourceObservation(
                name, ram_bytes, vram_bytes, samples
            )

    def _save(self) -> None:
        if self.calibration_path is None:
            return
        path = self.calibration_path
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": self._SCHEMA_VERSION,
            "models": {
                name: {
                    "ram_bytes": item.ram_bytes,
                    "vram_bytes": item.vram_bytes,
                    "samples": item.samples,
                }
                for name, item in sorted(self._observations.items())
            },
        }
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(path)

    def observe_running_models(self, models: Iterable[RunningModelInfo]) -> None:
        changed = False
        for model in models:
            if not model.name.strip():
                continue
            try:
                total_bytes = int(model.size_bytes)
                vram_bytes = int(model.size_vram_bytes)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid memory telemetry for model {model.name}") from exc
            if total_bytes < 0 or vram_bytes < 0:
                raise ValueError(f"Negative memory telemetry for model {model.name}")
            ram_bytes = max(0, total_bytes - vram_bytes)
            previous = self._observations.get(model.name)
            observation = ModelResourceObservation(
                model=model.name,
                ram_bytes=max(ram_bytes, previous.ram_bytes if previous else 0),
                vram_bytes=max(vram_bytes, previous.vram_bytes if previous else 0),
                samples=(previous.samples + 1) if previous else 1,
            )
            self._observations[model.name] = observation
            changed = True
        if changed:
            self._save()

    def estimate_load(self, model: str, fallback: ResourceRequest) -> ResourceRequest:
        observation = self._observations.get(model)
        if observation is None:
            return fallback
        ram_mb = math.ceil(observation.ram_bytes * self.overhead_ratio / self._MIB)
        vram_mb = math.ceil(observation.vram_bytes * self.overhead_ratio / self._MIB)
        return ResourceRequest(
            ram_mb=max(fallback.ram_mb, ram_mb),
            vram_mb=max(fallback.vram_mb, vram_mb),
            cpu_slots=fallback.cpu_slots,
        )

    def get_observation(self, model: str) -> ModelResourceObservation | None:
        return self._observations.get(model)

    def snapshot(self) -> dict[str, ModelResourceObservation]:
        return dict(self._observations)