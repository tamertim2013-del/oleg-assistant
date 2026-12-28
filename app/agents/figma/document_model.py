"""Format-neutral editable design document graph for Figma/PSD exporters.

This module stores source structure; it does not claim that a target exporter
can preserve every feature. Exporters must run a capability check first.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import StrEnum
import json
import math
from typing import Any


class LayerKind(StrEnum):
    FRAME = "frame"
    GROUP = "group"
    TEXT = "text"
    IMAGE = "image"
    SHAPE = "shape"
    VECTOR = "vector"
    RASTER_OVERLAY = "raster_overlay"


class EffectKind(StrEnum):
    DROP_SHADOW = "drop_shadow"
    INNER_SHADOW = "inner_shadow"
    BLUR = "blur"
    BACKGROUND_BLUR = "background_blur"
    STROKE = "stroke"
    FILL = "fill"
    GRADIENT = "gradient"
    CUSTOM = "custom"


@dataclass(frozen=True, slots=True)
class Transform:
    x: float = 0
    y: float = 0
    width: float = 0
    height: float = 0
    rotation: float = 0
    scale_x: float = 1
    scale_y: float = 1

    def __post_init__(self) -> None:
        values = (self.x, self.y, self.width, self.height, self.rotation, self.scale_x, self.scale_y)
        if not all(math.isfinite(value) for value in values):
            raise ValueError("transform values must be finite")
        if self.width < 0 or self.height < 0:
            raise ValueError("transform dimensions cannot be negative")


@dataclass(frozen=True, slots=True)
class LayerEffect:
    id: str
    kind: EffectKind
    enabled: bool = True
    parameters: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("effect id must not be empty")
        _assert_json_value(self.parameters, "effect parameters")


@dataclass(frozen=True, slots=True)
class LayerMask:
    id: str
    asset_id: str | None = None
    linked_layer_id: str | None = None
    inverted: bool = False
    enabled: bool = True

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("mask id must not be empty")
        if not self.asset_id and not self.linked_layer_id:
            raise ValueError("mask must reference an asset or a layer")


@dataclass(frozen=True, slots=True)
class DocumentAsset:
    id: str
    uri: str
    media_type: str
    embedded: bool = False
    checksum_sha256: str | None = None

    def __post_init__(self) -> None:
        if not self.id.strip() or not self.uri.strip() or not self.media_type.strip():
            raise ValueError("asset id, uri and media_type are required")


@dataclass(frozen=True, slots=True)
class DocumentLayer:
    id: str
    name: str
    kind: LayerKind
    transform: Transform = field(default_factory=Transform)
    parent_id: str | None = None
    z_index: int = 0
    visible: bool = True
    locked: bool = False
    opacity: float = 1.0
    blend_mode: str = "normal"
    asset_id: str | None = None
    text: str | None = None
    mask_ids: tuple[str, ...] = ()
    effects: tuple[LayerEffect, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.id.strip() or not self.name.strip():
            raise ValueError("layer id and name are required")
        if not math.isfinite(self.opacity) or not 0 <= self.opacity <= 1:
            raise ValueError("layer opacity must be between 0 and 1")
        if self.kind == LayerKind.TEXT and self.text is None:
            raise ValueError("text layers must contain text")
        if self.kind == LayerKind.IMAGE and not self.asset_id:
            raise ValueError("image layers must reference an asset")
        _assert_json_value(self.metadata, "layer metadata")


@dataclass(frozen=True, slots=True)
class EditableDocument:
    id: str
    name: str
    width: int
    height: int
    layers: tuple[DocumentLayer, ...]
    assets: tuple[DocumentAsset, ...] = ()
    masks: tuple[LayerMask, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)
    schema_version: int = 1

    def __post_init__(self) -> None:
        if not self.id.strip() or not self.name.strip():
            raise ValueError("document id and name are required")
        if self.width <= 0 or self.height <= 0:
            raise ValueError("document dimensions must be positive")
        if self.schema_version != 1:
            raise ValueError("unsupported document schema version")
        _assert_json_value(self.metadata, "document metadata")
        _validate_unique("layer", [item.id for item in self.layers])
        _validate_unique("asset", [item.id for item in self.assets])
        _validate_unique("mask", [item.id for item in self.masks])
        layer_ids = {item.id for item in self.layers}
        asset_ids = {item.id for item in self.assets}
        mask_ids = {item.id for item in self.masks}
        for layer in self.layers:
            if layer.parent_id and layer.parent_id not in layer_ids:
                raise ValueError(f"unknown parent layer: {layer.parent_id}")
            if layer.parent_id == layer.id:
                raise ValueError("a layer cannot parent itself")
            if layer.asset_id and layer.asset_id not in asset_ids:
                raise ValueError(f"unknown asset: {layer.asset_id}")
            if any(mask_id not in mask_ids for mask_id in layer.mask_ids):
                raise ValueError(f"layer {layer.id} references an unknown mask")
        for mask in self.masks:
            if mask.asset_id and mask.asset_id not in asset_ids:
                raise ValueError(f"unknown mask asset: {mask.asset_id}")
            if mask.linked_layer_id and mask.linked_layer_id not in layer_ids:
                raise ValueError(f"unknown mask layer: {mask.linked_layer_id}")
        _validate_parent_graph(self.layers)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent, sort_keys=True)

    @classmethod
    def from_json(cls, source: str) -> "EditableDocument":
        raw = json.loads(source)
        if not isinstance(raw, dict):
            raise ValueError("document JSON root must be an object")
        layers = []
        for item in raw.get("layers", []):
            layer = dict(item)
            layer["kind"] = LayerKind(layer["kind"])
            layer["transform"] = Transform(**layer.get("transform", {}))
            layer["mask_ids"] = tuple(layer.get("mask_ids", ()))
            layer["effects"] = tuple(
                LayerEffect(**{**effect, "kind": EffectKind(effect["kind"])})
                for effect in layer.get("effects", ())
            )
            layers.append(DocumentLayer(**layer))
        return cls(
            id=raw["id"], name=raw["name"], width=raw["width"], height=raw["height"],
            layers=tuple(layers),
            assets=tuple(DocumentAsset(**item) for item in raw.get("assets", ())),
            masks=tuple(LayerMask(**item) for item in raw.get("masks", ())),
            metadata=raw.get("metadata", {}), schema_version=raw.get("schema_version", 1),
        )


@dataclass(frozen=True, slots=True)
class ExportCapability:
    feature: str
    supported: bool
    strategy: str
    notes: str = ""


@dataclass(frozen=True, slots=True)
class ExportCapabilityReport:
    target_format: str
    capabilities: tuple[ExportCapability, ...]

    @property
    def fully_supported(self) -> bool:
        return all(item.supported for item in self.capabilities)

    @property
    def unsupported_features(self) -> tuple[str, ...]:
        return tuple(item.feature for item in self.capabilities if not item.supported)

    def require_supported(self) -> None:
        if not self.fully_supported:
            raise ValueError(
                f"{self.target_format} exporter cannot preserve: "
                + ", ".join(self.unsupported_features)
            )


def _assert_json_value(value: Any, label: str) -> None:
    try:
        json.dumps(value, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must contain JSON-compatible finite values") from exc


def _validate_unique(label: str, values: list[str]) -> None:
    if len(values) != len(set(values)):
        raise ValueError(f"{label} ids must be unique")


def _validate_parent_graph(layers: tuple[DocumentLayer, ...]) -> None:
    parents = {layer.id: layer.parent_id for layer in layers}
    for layer_id in parents:
        seen: set[str] = set()
        current: str | None = layer_id
        while current is not None:
            if current in seen:
                raise ValueError("layer parent relationships contain a cycle")
            seen.add(current)
            current = parents.get(current)
