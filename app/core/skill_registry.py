from __future__ import annotations

import json
import re
import shutil
import uuid
from pathlib import Path
from threading import RLock
from typing import Any


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Build a JSON object while rejecting ambiguous duplicate keys."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise SkillRegistryError(f"Manifest содержит повторяющийся JSON-ключ: {key}")
        result[key] = value
    return result


_EXTENSION_NAME = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
_TOOL_NAME = re.compile(r"^[a-z][a-z0-9_]{1,95}$")
_SENSITIVE_ARGUMENT_KEY = re.compile(r"(password|passwd|secret|token|api[_-]?key|authorization|cookie)", re.IGNORECASE)
_ALLOWED_PERMISSIONS = {
    "read_local", "write_workspace", "network", "desktop_control", "external_side_effect",
}
_RESERVED_EXTENSION_TOOLS = {
    "list_skills", "set_skill_enabled", "create_agent_plan", "inspect_agent_plan",
    "resolve_agent_plan_step", "execute_agent_plan", "cancel_agent_plan",
}
_ALLOWED_MANIFEST_FIELDS = {
    "kind", "name", "version", "description", "provider", "entrypoint",
    "tools", "permissions", "enabled", "steps",
}


class SkillRegistryError(ValueError):
    pass


class SkillRegistry:
    """Discover declarative skills/plugins; manifests are data and are never executed."""

    @staticmethod
    def parse_manifest_json(raw_json: str) -> dict[str, Any]:
        """Parse UI-supplied manifest JSON without accepting duplicate keys."""
        if not isinstance(raw_json, str):
            raise SkillRegistryError("Manifest должен быть JSON-строкой.")
        try:
            raw = json.loads(raw_json, object_pairs_hook=_unique_json_object)
        except (json.JSONDecodeError, TypeError) as exc:
            raise SkillRegistryError("Manifest содержит некорректный JSON.") from exc
        if not isinstance(raw, dict):
            raise SkillRegistryError("Manifest должен быть JSON-объектом.")
        return raw

    @staticmethod
    def _contains_sensitive_argument_key(value: Any) -> bool:
        if isinstance(value, dict):
            for key, child in value.items():
                if _SENSITIVE_ARGUMENT_KEY.search(str(key)):
                    return True
                if SkillRegistry._contains_sensitive_argument_key(child):
                    return True
        elif isinstance(value, list):
            return any(SkillRegistry._contains_sensitive_argument_key(item) for item in value)
        return False

    def __init__(
        self, skills_dir: str | Path, settings_store: Any,
        plugins_dir: str | Path | None = None,
        user_skills_dir: str | Path | None = None,
    ) -> None:
        self.skills_dir = Path(skills_dir).expanduser().resolve()
        data_root = self.skills_dir.parent
        self.plugins_dir = (
            Path(plugins_dir).expanduser().absolute()
            if plugins_dir is not None else (data_root / "plugins").absolute()
        )
        self.user_skills_dir = (
            Path(user_skills_dir).expanduser().absolute()
            if user_skills_dir is not None else (data_root / "user_skills").absolute()
        )
        self.settings_store = settings_store
        self._lock = RLock()
        self._extensions: dict[str, dict[str, Any]] = {}
        self._origins: dict[str, Path] = {}
        self._tool_map: dict[str, str] = {}
        self._errors: list[str] = []
        self._available_tools: set[str] | None = None
        self.refresh()

    def set_available_tools(self, names: set[str] | list[str] | tuple[str, ...]) -> None:
        with self._lock:
            self._available_tools = set(names)
            self.refresh()

    def _roots(self) -> tuple[tuple[Path, str, bool], ...]:
        return (
            (self.skills_dir, "skill", True),
            (self.user_skills_dir, "skill", False),
            (self.plugins_dir, "plugin", False),
        )

    def refresh(self) -> None:
        with self._lock:
            self._extensions.clear()
            self._origins.clear()
            self._tool_map.clear()
            self._errors.clear()
            for root, default_kind, builtin in self._roots():
                if not builtin and root.is_symlink():
                    self._errors.append(f"Пользовательский каталог {default_kind}s не может быть символической ссылкой.")
                    continue
                if not root.is_dir():
                    if default_kind == "skill" and builtin:
                        self._errors.append("Каталог встроенных skills не найден.")
                    continue
                for directory in sorted(root.iterdir()):
                    manifest_path = directory / "manifest.json"
                    if not directory.is_dir() or not manifest_path.is_file():
                        continue
                    try:
                        resolved_root = root.resolve(strict=True)
                        resolved_dir = directory.resolve(strict=True)
                        if not resolved_dir.is_relative_to(resolved_root):
                            raise SkillRegistryError("Каталог расширения выходит за пределы разрешённого root.")
                        resolved_manifest = manifest_path.resolve(strict=True)
                        if not resolved_manifest.is_relative_to(resolved_dir):
                            raise SkillRegistryError("Manifest не может ссылаться за пределы каталога расширения.")
                        if resolved_manifest.stat().st_size > 32_000:
                            raise SkillRegistryError("Manifest не должен превышать 32 КБ.")
                        raw = json.loads(resolved_manifest.read_text(encoding="utf-8"), object_pairs_hook=_unique_json_object)
                        extension = self._validate_manifest(raw, directory.name, default_kind)
                        if not builtin and extension["entrypoint"] != "declarative":
                            raise SkillRegistryError("Пользовательские расширения могут использовать только declarative entrypoint.")
                        name = extension["name"]
                        if name in self._extensions:
                            raise SkillRegistryError(f"Расширение с таким именем уже зарегистрировано: {name}")
                        if self._available_tools is not None:
                            unknown = [tool for tool in extension["tools"] if tool not in self._available_tools]
                            if unknown:
                                raise SkillRegistryError("Расширение ссылается на незарегистрированные инструменты: " + ", ".join(unknown))
                        duplicates = [tool for tool in extension["tools"] if tool in self._tool_map]
                        if duplicates:
                            raise SkillRegistryError(
                                "Инструмент объявлен более чем одним расширением: " + ", ".join(duplicates)
                            )
                        # User-installed manifests are never trusted to grant their own
                        # enablement during discovery. Only the explicit local settings
                        # toggle may enable them after installation.
                        if not builtin:
                            extension["default_enabled"] = False
                        extension["builtin"] = builtin
                        extension["installed"] = True
                        self._extensions[name] = extension
                        self._origins[name] = resolved_dir
                        for tool_name in extension["tools"]:
                            self._tool_map[tool_name] = name
                    except Exception as exc:
                        self._errors.append(f"{directory.name}: {exc}")


    @staticmethod
    def _validate_manifest(raw: Any, directory_name: str, default_kind: str) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise SkillRegistryError("Manifest должен быть JSON-объектом.")
        try:
            serialized = json.dumps(raw, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise SkillRegistryError("Manifest должен быть JSON-совместимым.") from exc
        if len(serialized.encode("utf-8")) > 32_000:
            raise SkillRegistryError("Manifest не должен превышать 32 КБ.")
        unknown_fields = set(raw) - _ALLOWED_MANIFEST_FIELDS
        if unknown_fields:
            raise SkillRegistryError("Manifest содержит неизвестные поля: " + ", ".join(sorted(unknown_fields)))
        name = raw.get("name")
        if not isinstance(name, str) or not _EXTENSION_NAME.fullmatch(name) or name != directory_name:
            raise SkillRegistryError("Имя расширения должно совпадать с именем каталога и соответствовать slug.")
        kind = raw.get("kind", default_kind)
        if kind != default_kind:
            raise SkillRegistryError(f"В каталоге {default_kind} обнаружен manifest другого типа.")
        version = raw.get("version")
        description = raw.get("description")
        enabled = raw.get("enabled", True)
        if not isinstance(enabled, bool):
            raise SkillRegistryError("Поле enabled должно быть boolean.")
        entrypoint = raw.get("entrypoint", "declarative")
        tools = raw.get("tools", [])
        permissions = raw.get("permissions", [])
        steps = raw.get("steps", [])
        if not isinstance(version, str) or not version.strip() or len(version) > 40:
            raise SkillRegistryError("Некорректная версия расширения.")
        if not isinstance(description, str) or not description.strip() or len(description) > 500:
            raise SkillRegistryError("Некорректное описание расширения.")
        if not isinstance(entrypoint, str) or not entrypoint.strip() or len(entrypoint) > 240:
            raise SkillRegistryError("Некорректный entrypoint.")
        if not isinstance(tools, list) or any(
            not isinstance(tool, str) or not _TOOL_NAME.fullmatch(tool) for tool in tools
        ) or len(tools) != len(set(tools)):
            raise SkillRegistryError("Список tools содержит некорректные или повторяющиеся имена.")
        if not isinstance(permissions, list) or any(
            not isinstance(permission, str) or permission not in _ALLOWED_PERMISSIONS
            for permission in permissions
        ) or len(permissions) != len(set(permissions)):
            raise SkillRegistryError("Manifest содержит неизвестные или повторяющиеся permissions.")
        if not isinstance(steps, list) or len(steps) > 20:
            raise SkillRegistryError("Поле steps должно быть списком не более чем из 20 шагов.")
        normalized_steps = []
        for index, step in enumerate(steps, start=1):
            if not isinstance(step, dict) or set(step) - {"tool", "arguments", "label"}:
                raise SkillRegistryError(f"Шаг {index}: manifest допускает только tool, arguments и label.")
            tool = step.get("tool")
            arguments = step.get("arguments", {})
            label = step.get("label", "")
            if not isinstance(tool, str) or tool not in tools:
                raise SkillRegistryError(f"Шаг {index}: tool должен входить в список tools расширения.")
            if not isinstance(arguments, dict):
                raise SkillRegistryError(f"Шаг {index}: arguments должен быть JSON-объектом.")
            if SkillRegistry._contains_sensitive_argument_key(arguments):
                raise SkillRegistryError(f"Шаг {index}: credentials нельзя хранить в manifest; используй локальное защищённое хранилище.")
            if not isinstance(label, str) or len(label) > 200:
                raise SkillRegistryError(f"Шаг {index}: label должен быть строкой до 200 символов.")
            try:
                json.dumps(arguments, ensure_ascii=False, allow_nan=False)
            except (TypeError, ValueError) as exc:
                raise SkillRegistryError(f"Шаг {index}: arguments должен быть JSON-совместимым.") from exc
            normalized_steps.append({"tool": tool, "arguments": dict(arguments), "label": label})
        if kind == "plugin" and normalized_steps:
            raise SkillRegistryError("Plugin manifests не могут содержать исполняемые skill steps.")
        provider = raw.get("provider", "")
        if not isinstance(provider, str) or len(provider) > 120:
            raise SkillRegistryError("Поле provider должно быть строкой длиной до 120 символов.")
        if kind == "plugin" and not provider.strip():
            raise SkillRegistryError("Для plugin требуется непустое поле provider длиной до 120 символов.")
        if kind == "plugin" and not tools:
            raise SkillRegistryError("Plugin должен быть привязан хотя бы к одному зарегистрированному инструменту.")
        if kind == "plugin" and entrypoint.strip() != "declarative":
            raise SkillRegistryError("Plugin поддерживает только declarative entrypoint; исполняемый код запрещён.")
        reserved = sorted(set(tools) & _RESERVED_EXTENSION_TOOLS)
        if reserved:
            raise SkillRegistryError("Расширение не может владеть системными инструментами управления расширениями: " + ", ".join(reserved))
        return {
            "name": name, "kind": kind, "version": version.strip(),
            "description": description.strip(), "entrypoint": entrypoint.strip(),
            "provider": provider.strip(),
            "tools": list(tools), "permissions": list(permissions),
            "steps": normalized_steps, "default_enabled": enabled,
        }

    def _get_extension(self, name: str, kind: str | None = None) -> dict[str, Any]:
        with self._lock:
            extension = self._extensions.get(name)
            if extension is None or (kind is not None and extension["kind"] != kind):
                raise SkillRegistryError(f"Расширение не найдено: {name}")
            return extension

    def is_enabled(self, name: str) -> bool:
        with self._lock:
            extension = self._get_extension(name)
            stored = self.settings_store.get_setting(f"extension_enabled:{name}", "")
            if stored == "" and extension["builtin"] and extension["kind"] == "skill":
                # Migrate legacy enablement only for shipped built-in skills.
                # User-installed manifests must never inherit stale keys from an
                # older installation or a manually copied manifest.
                stored = self.settings_store.get_setting(f"skill_enabled:{name}", "")
            if stored == "1":
                return True
            if stored == "0":
                return False
            return bool(extension["default_enabled"])

    def set_enabled(self, name: str, enabled: bool) -> dict[str, Any]:
        with self._lock:
            self._get_extension(name)
            if not isinstance(enabled, bool):
                raise SkillRegistryError("enabled должен быть boolean.")
            self.settings_store.set_setting(f"extension_enabled:{name}", "1" if enabled else "0")
            return {"name": name, "enabled": enabled}

    def skill_for_tool(self, tool_name: str) -> str | None:
        with self._lock:
            return self._tool_map.get(tool_name)

    def list_extensions(self) -> dict[str, Any]:
        with self._lock:
            items = []
            for name, extension in sorted(self._extensions.items()):
                items.append({
                    **extension,
                    "enabled": self.is_enabled(name),
                    "origin": "builtin" if extension["builtin"] else "user",
                })
            return {"extensions": items, "count": len(items), "discovery_errors": list(self._errors)}

    def list_skills(self) -> dict[str, Any]:
        items = [item for item in self.list_extensions()["extensions"] if item["kind"] == "skill"]
        return {"skills": items, "count": len(items), "discovery_errors": list(self._errors)}

    def list_plugins(self) -> dict[str, Any]:
        items = [item for item in self.list_extensions()["extensions"] if item["kind"] == "plugin"]
        return {"plugins": items, "count": len(items), "discovery_errors": list(self._errors)}

    def install_skill(self, raw: Any) -> dict[str, Any]:
        if not self.user_skills_dir.exists():
            self.user_skills_dir.mkdir(parents=True, exist_ok=True)
        if self.user_skills_dir.is_symlink():
            raise SkillRegistryError("Каталог пользовательских skills не может быть символической ссылкой.")
        if not isinstance(raw, dict):
            raise SkillRegistryError("Skill manifest должен быть JSON-объектом.")
        name = raw.get("name")
        if not isinstance(name, str) or not _EXTENSION_NAME.fullmatch(name):
            raise SkillRegistryError("Некорректный slug skill.")
        if name in self._extensions:
            raise SkillRegistryError(f"Расширение уже установлено: {name}")
        manifest = dict(raw)
        manifest["kind"] = "skill"
        manifest["entrypoint"] = "declarative"
        manifest["enabled"] = False
        validated = self._validate_manifest(manifest, name, "skill")
        if not validated["tools"]:
            raise SkillRegistryError("Skill должен быть привязан хотя бы к одному зарегистрированному инструменту.")
        if self._available_tools is not None:
            unknown = [tool for tool in validated["tools"] if tool not in self._available_tools]
            if unknown:
                raise SkillRegistryError("Skill ссылается на незарегистрированные инструменты: " + ", ".join(unknown))
        duplicates = [tool for tool in validated["tools"] if tool in self._tool_map]
        if duplicates:
            raise SkillRegistryError("Инструменты уже принадлежат другим расширениям: " + ", ".join(duplicates))
        target = self.user_skills_dir / name
        if target.exists():
            raise SkillRegistryError("Целевой каталог skill уже существует.")
        # Persist the disabled gate before the manifest can become discoverable.
        # This overrides stale legacy or extension settings during reinstall.
        self.settings_store.set_setting(f"extension_enabled:{name}", "0")
        target.mkdir(parents=False, exist_ok=False)
        try:
            manifest_path = target / "manifest.json"
            temporary = target / ".manifest.json.tmp"
            temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(manifest_path)
            self.refresh()
            installed = self._extensions.get(name)
            if installed is None or installed["kind"] != "skill" or installed["builtin"]:
                raise SkillRegistryError("Установленный skill не прошёл повторную проверку каталога.")
            return {"success": True, "name": name, "enabled": self.is_enabled(name)}
        except Exception as install_error:
            # The install gate is already closed. Move any partial tree outside
            # discovery before recursive cleanup, so nested leftovers cannot be
            # rediscovered after a failed install.
            if target.exists() and not target.is_symlink() and target.resolve().parent == self.user_skills_dir.resolve():
                quarantine = target.parent.parent / f".oleg-install-failed-{target.parent.name}-{name}-{uuid.uuid4().hex}"
                try:
                    target.rename(quarantine)
                    self.refresh()
                    shutil.rmtree(quarantine)
                except Exception as cleanup_error:
                    try:
                        self.refresh()
                    except Exception:
                        pass
                    raise SkillRegistryError(
                        "Установка не завершилась; каталог расширения изолирован вне discovery root, но очистка не удалась. Расширение оставлено отключённым."
                    ) from cleanup_error
            else:
                self.refresh()
            raise install_error

    def update_skill(self, name: str, raw: Any) -> dict[str, Any]:
        current = self._get_extension(name, "skill")
        if current["builtin"]:
            raise SkillRegistryError("Встроенный skill нельзя обновить через пользовательский каталог.")
        if not isinstance(raw, dict):
            raise SkillRegistryError("Skill manifest должен быть JSON-объектом.")
        manifest = dict(raw)
        manifest["name"] = name
        manifest["kind"] = "skill"
        manifest["entrypoint"] = "declarative"
        manifest["enabled"] = False
        validated = self._validate_manifest(manifest, name, "skill")
        if not validated["tools"]:
            raise SkillRegistryError("Skill должен быть привязан хотя бы к одному зарегистрированному инструменту.")
        if self._available_tools is not None:
            unknown = [tool for tool in validated["tools"] if tool not in self._available_tools]
            if unknown:
                raise SkillRegistryError("Skill ссылается на незарегистрированные инструменты: " + ", ".join(unknown))
        duplicates = [
            tool for tool in validated["tools"]
            if tool in self._tool_map and self._tool_map[tool] != name
        ]
        if duplicates:
            raise SkillRegistryError("Инструменты уже принадлежат другим расширениям: " + ", ".join(duplicates))
        if self.user_skills_dir.is_symlink():
            raise SkillRegistryError("Каталог пользовательских skills не может быть символической ссылкой.")
        target = self.user_skills_dir / name
        if target.is_symlink() or target.resolve().parent != self.user_skills_dir.resolve():
            raise SkillRegistryError("Отказ: каталог skill находится вне пользовательского skills root.")
        manifest_path = target / "manifest.json"
        if not manifest_path.is_file() or manifest_path.is_symlink():
            raise SkillRegistryError("Manifest skill отсутствует или небезопасен.")
        entries = list(target.iterdir())
        if len(entries) != 1 or entries[0] != manifest_path:
            raise SkillRegistryError("Skill содержит дополнительные файлы; автоматическое обновление запрещено.")
        # Close the execution gate before changing the manifest. If the update
        # later fails and the old manifest is restored, keep the extension disabled
        # until the user explicitly re-enables it.
        self.settings_store.set_setting(f"extension_enabled:{name}", "0")
        previous = manifest_path.read_text(encoding="utf-8")
        temporary = target / ".manifest.json.tmp"
        try:
            temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(manifest_path)
            self.refresh()
            updated = self._extensions.get(name)
            if updated is None or updated["kind"] != "skill" or updated["builtin"]:
                raise SkillRegistryError("Обновлённый skill не прошёл повторную проверку каталога.")
            return {"success": True, "name": name, "version": updated["version"], "enabled": False}
        except Exception:
            try:
                if temporary.exists():
                    temporary.unlink()
                restore = target / ".manifest.json.restore"
                restore.write_text(previous, encoding="utf-8")
                restore.replace(manifest_path)
                self.refresh()
            except Exception as rollback_error:
                # The execution gate was already closed. Keep it closed and
                # surface rollback failure explicitly instead of masking it.
                try:
                    self.refresh()
                except Exception:
                    pass
                raise SkillRegistryError(
                    "Обновление не завершилось, автоматическое восстановление manifest также не удалось; расширение оставлено отключённым. Требуется ручная проверка каталога."
                ) from rollback_error
            raise

    def uninstall_skill(self, name: str) -> dict[str, Any]:
        extension = self._get_extension(name, "skill")
        if extension["builtin"]:
            raise SkillRegistryError("Встроенный skill нельзя удалить.")
        if self.user_skills_dir.is_symlink():
            raise SkillRegistryError("Каталог пользовательских skills не может быть символической ссылкой.")
        target = self.user_skills_dir / name
        if target.is_symlink() or target.resolve().parent != self.user_skills_dir.resolve():
            raise SkillRegistryError("Отказ: каталог skill находится вне пользовательского skills root.")
        manifest = target / "manifest.json"
        if not manifest.is_file() or manifest.is_symlink():
            raise SkillRegistryError("Manifest skill отсутствует или небезопасен.")
        entries = list(target.iterdir())
        if len(entries) != 1 or entries[0] != manifest:
            raise SkillRegistryError("Skill содержит дополнительные файлы; автоматическое удаление запрещено.")
        # Close the execution gate, then atomically move the directory outside
        # the discovery root before deleting it. A failed cleanup must never leave
        # a partially deleted extension discoverable or executable.
        self.settings_store.set_setting(f"extension_enabled:{name}", "0")
        quarantine = target.parent.parent / f".oleg-uninstall-{target.parent.name}-{name}-{uuid.uuid4().hex}"
        target.rename(quarantine)
        self.refresh()
        try:
            shutil.rmtree(quarantine)
        except OSError as exc:
            raise SkillRegistryError(
                "Skill отключён и изолирован вне каталога discovery, но очистка временного каталога не завершилась."
            ) from exc
        return {"success": True, "name": name, "removed": name not in self._extensions}

    def install_plugin(self, raw: Any) -> dict[str, Any]:
        if not self.plugins_dir.exists():
            self.plugins_dir.mkdir(parents=True, exist_ok=True)
        if self.plugins_dir.is_symlink():
            raise SkillRegistryError("Каталог plugins не может быть символической ссылкой.")
        if not isinstance(raw, dict):
            raise SkillRegistryError("Plugin manifest должен быть JSON-объектом.")
        name = raw.get("name")
        if not isinstance(name, str) or not _EXTENSION_NAME.fullmatch(name):
            raise SkillRegistryError("Некорректный slug plugin.")
        if name in self._extensions:
            raise SkillRegistryError(f"Расширение уже установлено: {name}")
        manifest = dict(raw)
        manifest["kind"] = "plugin"
        manifest["enabled"] = False
        validated = self._validate_manifest(manifest, name, "plugin")
        if self._available_tools is not None:
            unknown = [tool for tool in validated["tools"] if tool not in self._available_tools]
            if unknown:
                raise SkillRegistryError("Plugin ссылается на незарегистрированные инструменты: " + ", ".join(unknown))
        duplicates = [tool for tool in validated["tools"] if tool in self._tool_map]
        if duplicates:
            raise SkillRegistryError("Инструменты уже принадлежат другим расширениям: " + ", ".join(duplicates))
        target = self.plugins_dir / name
        if target.exists():
            raise SkillRegistryError("Целевой каталог plugin уже существует.")
        # Persist the disabled gate before the manifest can become discoverable.
        self.settings_store.set_setting(f"extension_enabled:{name}", "0")
        target.mkdir(parents=False, exist_ok=False)
        try:
            manifest_path = target / "manifest.json"
            temporary = target / ".manifest.json.tmp"
            temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(manifest_path)
            self.refresh()
            installed = self._extensions.get(name)
            if installed is None or installed["kind"] != "plugin":
                raise SkillRegistryError("Установленный plugin не прошёл повторную проверку каталога.")
            return {"success": True, "name": name, "enabled": self.is_enabled(name)}
        except Exception as install_error:
            # Keep partial installs out of discovery before recursive cleanup.
            if target.exists() and not target.is_symlink() and target.resolve().parent == self.plugins_dir.resolve():
                quarantine = target.parent.parent / f".oleg-install-failed-{target.parent.name}-{name}-{uuid.uuid4().hex}"
                try:
                    target.rename(quarantine)
                    self.refresh()
                    shutil.rmtree(quarantine)
                except Exception as cleanup_error:
                    try:
                        self.refresh()
                    except Exception:
                        pass
                    raise SkillRegistryError(
                        "Установка не завершилась; каталог расширения изолирован вне discovery root, но очистка не удалась. Расширение оставлено отключённым."
                    ) from cleanup_error
            else:
                self.refresh()
            raise install_error

    def update_plugin(self, name: str, raw: Any) -> dict[str, Any]:
        current = self._get_extension(name, "plugin")
        if current["builtin"]:
            raise SkillRegistryError("Встроенный plugin нельзя обновить через пользовательский каталог.")
        if not isinstance(raw, dict):
            raise SkillRegistryError("Plugin manifest должен быть JSON-объектом.")
        manifest = dict(raw)
        manifest["name"] = name
        manifest["kind"] = "plugin"
        manifest["enabled"] = False
        validated = self._validate_manifest(manifest, name, "plugin")
        if self._available_tools is not None:
            unknown = [tool for tool in validated["tools"] if tool not in self._available_tools]
            if unknown:
                raise SkillRegistryError("Plugin ссылается на незарегистрированные инструменты: " + ", ".join(unknown))
        duplicates = [
            tool for tool in validated["tools"]
            if tool in self._tool_map and self._tool_map[tool] != name
        ]
        if duplicates:
            raise SkillRegistryError("Инструменты уже принадлежат другим расширениям: " + ", ".join(duplicates))

        if self.plugins_dir.is_symlink():
            raise SkillRegistryError("Каталог plugins не может быть символической ссылкой.")
        target = self.plugins_dir / name
        if target.is_symlink() or target.resolve().parent != self.plugins_dir.resolve():
            raise SkillRegistryError("Отказ: каталог plugin находится вне пользовательского plugins root.")
        manifest_path = target / "manifest.json"
        if not manifest_path.is_file() or manifest_path.is_symlink():
            raise SkillRegistryError("Manifest plugin отсутствует или небезопасен.")
        entries = list(target.iterdir())
        if len(entries) != 1 or entries[0] != manifest_path:
            raise SkillRegistryError("Plugin содержит дополнительные файлы; автоматическое обновление запрещено.")

        # Close the execution gate before changing the manifest. If the update
        # later fails and the old manifest is restored, keep the extension disabled
        # until the user explicitly re-enables it.
        self.settings_store.set_setting(f"extension_enabled:{name}", "0")
        previous = manifest_path.read_text(encoding="utf-8")
        temporary = target / ".manifest.json.tmp"
        try:
            temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(manifest_path)
            self.refresh()
            updated = self._extensions.get(name)
            if updated is None or updated["kind"] != "plugin":
                raise SkillRegistryError("Обновлённый plugin не прошёл повторную проверку каталога.")
            return {"success": True, "name": name, "version": updated["version"], "enabled": False}
        except Exception:
            try:
                if temporary.exists():
                    temporary.unlink()
                restore = target / ".manifest.json.restore"
                restore.write_text(previous, encoding="utf-8")
                restore.replace(manifest_path)
                self.refresh()
            except Exception as rollback_error:
                # The execution gate was already closed. Keep it closed and
                # surface rollback failure explicitly instead of masking it.
                try:
                    self.refresh()
                except Exception:
                    pass
                raise SkillRegistryError(
                    "Обновление не завершилось, автоматическое восстановление manifest также не удалось; расширение оставлено отключённым. Требуется ручная проверка каталога."
                ) from rollback_error
            raise

    def uninstall_plugin(self, name: str) -> dict[str, Any]:
        extension = self._get_extension(name, "plugin")
        if extension["builtin"]:
            raise SkillRegistryError("Встроенный plugin нельзя удалить; его можно отключить.")
        if self.plugins_dir.is_symlink():
            raise SkillRegistryError("Каталог plugins не может быть символической ссылкой.")
        target = self.plugins_dir / name
        if target.is_symlink() or target.resolve().parent != self.plugins_dir.resolve():
            raise SkillRegistryError("Отказ: каталог plugin находится вне пользовательского plugins root.")
        manifest = target / "manifest.json"
        if not manifest.is_file() or manifest.is_symlink():
            raise SkillRegistryError("Manifest plugin отсутствует или небезопасен.")
        entries = list(target.iterdir())
        if len(entries) != 1 or entries[0] != manifest:
            raise SkillRegistryError("Plugin содержит дополнительные файлы; автоматическое удаление запрещено.")
        # Keep uninstall fail-closed even if filesystem cleanup is interrupted.
        self.settings_store.set_setting(f"extension_enabled:{name}", "0")
        quarantine = target.parent.parent / f".oleg-uninstall-{target.parent.name}-{name}-{uuid.uuid4().hex}"
        target.rename(quarantine)
        self.refresh()
        try:
            shutil.rmtree(quarantine)
        except OSError as exc:
            raise SkillRegistryError(
                "Plugin отключён и изолирован вне каталога discovery, но очистка временного каталога не завершилась."
            ) from exc
        return {"success": True, "name": name, "removed": name not in self._extensions}
