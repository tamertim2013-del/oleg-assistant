from __future__ import annotations

import json
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from app.agents.video.visual_style import (
    AspectRatio,
    DEFAULT_VISUAL_STYLES,
    Resolution,
    VisualStylePreset,
)

_STYLE_ID = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
_VERSION = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$")
_ALLOWED_KEYS = {
    "schema_version", "style_id", "version", "category", "tags",
    "name_ru", "name_en", "description_ru", "description_en",
    "rendering_direction", "prompt_suffix", "preview", "supported_aspect_ratios",
    "supported_resolutions", "supported_fps", "required_assets", "required_models",
    "resource_estimate", "license", "provenance", "safety_notes",
}


class StylePackError(ValueError):
    """Invalid, incompatible or unsafe style-pack manifest."""


@dataclass(frozen=True, slots=True)
class StylePack:
    style: VisualStylePreset
    version: str
    category: str
    tags: tuple[str, ...]
    preview: str | None
    supported_aspect_ratios: tuple[str, ...]
    supported_resolutions: tuple[str, ...]
    supported_fps: tuple[int, ...]
    required_assets: tuple[str, ...]
    required_models: tuple[str, ...]
    resource_estimate: str
    license: str
    provenance: str
    safety_notes: tuple[str, ...]
    installed: bool = False
    manifest_path: Path | None = None

    @property
    def style_id(self) -> str:
        return self.style.style_id

    def to_dict(self) -> dict[str, Any]:
        return {
            "style_id": self.style_id,
            "version": self.version,
            "category": self.category,
            "tags": list(self.tags),
            "name_ru": self.style.name_ru,
            "name_en": self.style.name_en,
            "description_ru": self.style.description_ru,
            "description_en": self.style.description_en,
            "preview": self.preview,
            "supported_aspect_ratios": list(self.supported_aspect_ratios),
            "supported_resolutions": list(self.supported_resolutions),
            "supported_fps": list(self.supported_fps),
            "required_assets": list(self.required_assets),
            "required_models": list(self.required_models),
            "resource_estimate": self.resource_estimate,
            "license": self.license,
            "provenance": self.provenance,
            "safety_notes": list(self.safety_notes),
            "installed": self.installed,
        }


def validate_style_manifest(data: Mapping[str, Any], *, pack_root: Path | None = None) -> StylePack:
    """Validate declarative JSON only. Style packs never load or execute Python/JS code."""
    if not isinstance(data, Mapping):
        raise StylePackError("style manifest must be a JSON object")
    unknown = set(data) - _ALLOWED_KEYS
    if unknown:
        raise StylePackError(f"unknown style manifest fields: {', '.join(sorted(map(str, unknown)))}")
    if data.get("schema_version") != 1:
        raise StylePackError("unsupported style manifest schema_version; expected 1")

    def required_text(key: str, limit: int = 2000) -> str:
        value = data.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise StylePackError(f"{key} must be a non-empty string of at most {limit} characters")
        return value.strip()

    def string_list(key: str, *, maximum: int = 32, item_limit: int = 160) -> tuple[str, ...]:
        value = data.get(key, [])
        if not isinstance(value, list) or len(value) > maximum:
            raise StylePackError(f"{key} must be a list with at most {maximum} entries")
        if any(not isinstance(item, str) or not item.strip() or len(item) > item_limit for item in value):
            raise StylePackError(f"{key} contains an invalid entry")
        cleaned = tuple(item.strip() for item in value)
        if len(set(cleaned)) != len(cleaned):
            raise StylePackError(f"{key} entries must be unique")
        return cleaned

    style_id = required_text("style_id", 64)
    if not _STYLE_ID.fullmatch(style_id):
        raise StylePackError("style_id must use lowercase letters, digits and underscores")
    version = required_text("version", 48)
    if not _VERSION.fullmatch(version):
        raise StylePackError("version must use semantic versioning, e.g. 1.0.0")

    category = required_text("category", 64)
    preview = data.get("preview")
    if preview is not None:
        if not isinstance(preview, str) or not preview.strip() or len(preview) > 240:
            raise StylePackError("preview must be a relative asset path or null")
        preview_path = Path(preview)
        if preview_path.is_absolute() or ".." in preview_path.parts or "\\" in preview:
            raise StylePackError("preview path must stay inside the style-pack directory")
        if pack_root is not None:
            root = pack_root.resolve()
            lexical_candidate = root / preview_path
            current = root
            for part in preview_path.parts:
                current = current / part
                if current.is_symlink():
                    raise StylePackError("preview asset cannot be a symbolic link")
            candidate = lexical_candidate.resolve()
            if not candidate.is_relative_to(root) or not candidate.is_file():
                raise StylePackError("preview asset must exist inside the style-pack directory")

    ratios = string_list("supported_aspect_ratios", maximum=16, item_limit=16) or tuple(x.value for x in AspectRatio)
    allowed_ratios = {x.value for x in AspectRatio}
    if set(ratios) - allowed_ratios:
        raise StylePackError("supported_aspect_ratios contains an unsupported ratio")
    resolutions = string_list("supported_resolutions", maximum=8, item_limit=16) or tuple(x.value for x in Resolution)
    allowed_resolutions = {x.value for x in Resolution}
    if set(resolutions) - allowed_resolutions:
        raise StylePackError("supported_resolutions contains an unsupported resolution")
    fps = data.get("supported_fps", [24, 25, 30, 50, 60])
    if not isinstance(fps, list) or not fps or len(fps) > 5 or any(type(x) is not int or x not in {24, 25, 30, 50, 60} for x in fps):
        raise StylePackError("supported_fps must contain supported integer FPS values")
    if len(set(fps)) != len(fps):
        raise StylePackError("supported_fps values must be unique")

    resource = data.get("resource_estimate", "standard")
    if not isinstance(resource, str) or resource not in {"low", "standard", "high", "very_high"}:
        raise StylePackError("resource_estimate must be low, standard, high or very_high")

    style = VisualStylePreset(
        style_id=style_id,
        name_ru=required_text("name_ru", 120),
        name_en=required_text("name_en", 120),
        description_ru=required_text("description_ru", 500),
        description_en=required_text("description_en", 500),
        rendering_direction=required_text("rendering_direction", 240),
        prompt_suffix=required_text("prompt_suffix", 1200),
    )
    return StylePack(
        style=style,
        version=version,
        category=category,
        tags=string_list("tags"),
        preview=preview,
        supported_aspect_ratios=ratios,
        supported_resolutions=resolutions,
        supported_fps=tuple(fps),
        required_assets=string_list("required_assets"),
        required_models=string_list("required_models"),
        resource_estimate=resource,
        license=required_text("license", 300),
        provenance=required_text("provenance", 500),
        safety_notes=string_list("safety_notes"),
        installed=pack_root is not None,
        manifest_path=(pack_root / "manifest.json") if pack_root is not None else None,
    )


class StylePackRegistry:
    """Versioned registry for built-in styles and declarative, user-installed JSON packs."""

    def __init__(self, install_root: Path):
        self.install_root = Path(install_root).expanduser().resolve()
        self._packs: dict[str, StylePack] = {}
        for preset in DEFAULT_VISUAL_STYLES:
            self._packs[preset.style_id] = StylePack(
                style=preset,
                version="1.0.0",
                category="built-in",
                tags=("built-in",),
                preview=None,
                supported_aspect_ratios=tuple(x.value for x in AspectRatio),
                supported_resolutions=tuple(x.value for x in Resolution),
                supported_fps=(24, 25, 30, 50, 60),
                required_assets=(),
                required_models=(),
                resource_estimate="standard",
                license="Oleg built-in prompt preset",
                provenance="Oleg Video Agent",
                safety_notes=("Provider and model availability must be checked at render time.",),
                installed=False,
            )
        self.reload_installed()

    def reload_installed(self) -> tuple[StylePack, ...]:
        self._packs = {
            preset.style_id: StylePack(
                style=preset,
                version="1.0.0",
                category="built-in",
                tags=("built-in",),
                preview=None,
                supported_aspect_ratios=tuple(x.value for x in AspectRatio),
                supported_resolutions=tuple(x.value for x in Resolution),
                supported_fps=(24, 25, 30, 50, 60),
                required_assets=(),
                required_models=(),
                resource_estimate="standard",
                license="Oleg built-in prompt preset",
                provenance="Oleg Video Agent",
                safety_notes=("Provider and model availability must be checked at render time.",),
                installed=False,
            )
            for preset in DEFAULT_VISUAL_STYLES
        }
        self.install_root.mkdir(parents=True, exist_ok=True)
        for folder in sorted(self.install_root.iterdir()):
            if not folder.is_dir() or folder.is_symlink():
                continue
            manifest = folder / "manifest.json"
            if not manifest.is_file() or manifest.is_symlink():
                continue
            try:
                if manifest.stat().st_size > 256 * 1024:
                    continue
                data = json.loads(manifest.read_text(encoding="utf-8"))
                pack = validate_style_manifest(data, pack_root=folder)
                if pack.style_id not in self._packs:
                    self._packs[pack.style_id] = pack
            except (OSError, ValueError, json.JSONDecodeError):
                # One damaged optional pack must not prevent the rest of the library loading.
                continue
        return self.list_packs()

    def list_packs(self, *, category: str | None = None, tags: tuple[str, ...] = ()) -> tuple[StylePack, ...]:
        packs = sorted(self._packs.values(), key=lambda item: (item.category, item.style.name_en.casefold(), item.style_id))
        if category is not None:
            packs = [item for item in packs if item.category == category]
        if tags:
            packs = [item for item in packs if set(tags).issubset(item.tags)]
        return tuple(packs)

    def get_pack(self, style_id: str, version: str | None = None) -> StylePack:
        pack = self._packs.get(style_id)
        if pack is None or (version is not None and pack.version != version):
            raise KeyError(f"style pack not found: {style_id}@{version or '*'}")
        return pack

    def get_style(self, style_id: str, version: str | None = None) -> VisualStylePreset:
        return self.get_pack(style_id, version).style

    def install_pack(self, source_dir: Path) -> StylePack:
        raw_source = Path(source_dir).expanduser()
        if raw_source.is_symlink():
            raise StylePackError("source must not be a symbolic link")
        source = raw_source.resolve()
        if not source.is_dir():
            raise StylePackError("source must be a real style-pack directory")
        for item in source.rglob("*"):
            if item.is_symlink():
                raise StylePackError("style packs cannot contain symbolic links")
            if item.is_file() and item.stat().st_size > 20 * 1024 * 1024:
                raise StylePackError("style-pack assets are limited to 20 MB per file")
        manifest = source / "manifest.json"
        if not manifest.is_file():
            raise StylePackError("style pack must contain manifest.json")
        if manifest.stat().st_size > 256 * 1024:
            raise StylePackError("style manifest exceeds 256 KB")
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise StylePackError(f"cannot read style manifest: {exc}") from exc
        pack = validate_style_manifest(data, pack_root=source)
        if pack.style_id in self._packs:
            raise StylePackError(f"style_id already exists: {pack.style_id}")
        self.install_root.mkdir(parents=True, exist_ok=True)
        destination = self.install_root / pack.style_id
        if destination.exists():
            raise StylePackError(f"installation directory already exists: {pack.style_id}")
        staging = Path(tempfile.mkdtemp(prefix=".style-install-", dir=self.install_root))
        try:
            shutil.copytree(source, staging / "pack", dirs_exist_ok=True)
            validate_style_manifest(
                json.loads((staging / "pack" / "manifest.json").read_text(encoding="utf-8")),
                pack_root=staging / "pack",
            )
            (staging / "pack").replace(destination)
            installed = validate_style_manifest(
                json.loads((destination / "manifest.json").read_text(encoding="utf-8")),
                pack_root=destination,
            )
            self._packs[installed.style_id] = installed
            return installed
        finally:
            shutil.rmtree(staging, ignore_errors=True)

    def remove_pack(self, style_id: str) -> None:
        pack = self.get_pack(style_id)
        if not pack.installed or pack.manifest_path is None:
            raise StylePackError("built-in styles cannot be removed")
        folder = pack.manifest_path.parent.resolve()
        if folder.parent != self.install_root or folder.is_symlink():
            raise StylePackError("refusing to remove a pack outside the managed install directory")
        shutil.rmtree(folder)
        del self._packs[style_id]
