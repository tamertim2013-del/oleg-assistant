from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


_SKILL_NAME = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
_ALLOWED_PERMISSIONS = {
    "read_local", "write_workspace", "network", "desktop_control", "external_side_effect",
}


class SkillRegistryError(ValueError):
    pass


class SkillRegistry:
    """Discover declarative skill manifests; never imports or executes manifest entrypoints."""

    def __init__(self, skills_dir: str | Path, settings_store: Any) -> None:
        self.skills_dir = Path(skills_dir).expanduser().resolve()
        self.settings_store = settings_store
        self._skills: dict[str, dict[str, Any]] = {}
        self._tool_map: dict[str, str] = {}
        self._errors: list[str] = []
        self.refresh()

    def refresh(self) -> None:
        self._skills.clear()
        self._tool_map.clear()
        self._errors.clear()
        if not self.skills_dir.is_dir():
            self._errors.append("Каталог skills не найден.")
            return
        for directory in sorted(self.skills_dir.iterdir()):
            manifest_path = directory / "manifest.json"
            if not directory.is_dir() or not manifest_path.is_file():
                continue
            try:
                resolved_dir = directory.resolve(strict=True)
                if not resolved_dir.is_relative_to(self.skills_dir):
                    raise SkillRegistryError("Каталог skill выходит за пределы skills root.")
                resolved_manifest = manifest_path.resolve(strict=True)
                if not resolved_manifest.is_relative_to(resolved_dir):
                    raise SkillRegistryError("Manifest не может ссылаться за пределы каталога skill.")
                raw = json.loads(resolved_manifest.read_text(encoding="utf-8"))
                skill = self._validate_manifest(raw, directory.name)
                duplicates = [tool for tool in skill["tools"] if tool in self._tool_map]
                if duplicates:
                    raise SkillRegistryError(
                        "Инструмент объявлен более чем одним skill: " + ", ".join(duplicates)
                    )
                self._skills[skill["name"]] = skill
                for tool_name in skill["tools"]:
                    self._tool_map[tool_name] = skill["name"]
            except Exception as exc:
                self._errors.append(f"{directory.name}: {exc}")

    @staticmethod
    def _validate_manifest(raw: Any, directory_name: str) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise SkillRegistryError("Manifest должен быть JSON-объектом.")
        name = raw.get("name")
        if not isinstance(name, str) or not _SKILL_NAME.fullmatch(name) or name != directory_name:
            raise SkillRegistryError("Имя skill должно совпадать с именем каталога и соответствовать slug.")
        version = raw.get("version")
        description = raw.get("description")
        entrypoint = raw.get("entrypoint")
        tools = raw.get("tools", [])
        permissions = raw.get("permissions", [])
        if not isinstance(version, str) or not version.strip() or len(version) > 40:
            raise SkillRegistryError("Некорректная версия skill.")
        if not isinstance(description, str) or not description.strip() or len(description) > 500:
            raise SkillRegistryError("Некорректное описание skill.")
        if not isinstance(entrypoint, str) or not entrypoint.strip() or len(entrypoint) > 240:
            raise SkillRegistryError("Некорректный entrypoint.")
        if not isinstance(tools, list) or any(
            not isinstance(tool, str) or not re.fullmatch(r"[a-z][a-z0-9_]{1,95}", tool)
            for tool in tools
        ) or len(tools) != len(set(tools)):
            raise SkillRegistryError("Список tools содержит некорректные или повторяющиеся имена.")
        if not isinstance(permissions, list) or any(
            permission not in _ALLOWED_PERMISSIONS for permission in permissions
        ) or len(permissions) != len(set(permissions)):
            raise SkillRegistryError("Manifest содержит неизвестные или повторяющиеся permissions.")
        return {
            "name": name, "version": version, "description": description.strip(),
            "entrypoint": entrypoint.strip(), "tools": list(tools),
            "permissions": list(permissions), "default_enabled": raw.get("enabled", True) is True,
        }

    def is_enabled(self, name: str) -> bool:
        skill = self._skills.get(name)
        if skill is None:
            raise SkillRegistryError(f"Skill не найден: {name}")
        stored = self.settings_store.get_setting(f"skill_enabled:{name}", "")
        if stored == "1":
            return True
        if stored == "0":
            return False
        return bool(skill["default_enabled"])

    def set_enabled(self, name: str, enabled: bool) -> dict[str, Any]:
        if name not in self._skills:
            raise SkillRegistryError(f"Skill не найден: {name}")
        if not isinstance(enabled, bool):
            raise SkillRegistryError("enabled должен быть boolean.")
        self.settings_store.set_setting(f"skill_enabled:{name}", "1" if enabled else "0")
        return {"name": name, "enabled": enabled}

    def skill_for_tool(self, tool_name: str) -> str | None:
        return self._tool_map.get(tool_name)

    def list_skills(self) -> dict[str, Any]:
        items = []
        for name, skill in sorted(self._skills.items()):
            items.append({
                "name": name, "version": skill["version"], "description": skill["description"],
                "tools": list(skill["tools"]), "permissions": list(skill["permissions"]),
                "enabled": self.is_enabled(name),
            })
        return {"skills": items, "count": len(items), "discovery_errors": list(self._errors)}
