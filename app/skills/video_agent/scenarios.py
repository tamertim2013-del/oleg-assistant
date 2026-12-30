from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


class VideoScenarioError(ValueError):
    """A scenario package or selection violates the Video Agent contract."""


class VideoScenarioManager:
    """Persist alternative story concepts and an explicit user-selected scenario."""

    PACKAGE_VERSION = "1.0"
    MIN_OPTIONS = 2
    MAX_OPTIONS = 5
    MAX_SCENES = 12
    MAX_PACKAGE_BYTES = 512 * 1024

    def __init__(self, renderer: Any) -> None:
        self.renderer = renderer

    def _project(self, project_id: str) -> Path:
        project = self.renderer._project_path(project_id)
        if not project.is_dir() or project.is_symlink():
            raise VideoScenarioError("Video project does not exist or is not a safe directory.")
        return project

    @staticmethod
    def _text(value: Any, field: str, maximum: int, *, required: bool = True) -> str:
        if not isinstance(value, str):
            raise VideoScenarioError(f"{field} must be a string.")
        value = value.strip()
        if required and not value:
            raise VideoScenarioError(f"{field} must not be empty.")
        if len(value) > maximum:
            raise VideoScenarioError(f"{field} exceeds {maximum} characters.")
        return value

    def _validate_package(self, package: Any) -> dict[str, Any]:
        if not isinstance(package, dict):
            raise VideoScenarioError("Scenario package must be a JSON object.")
        if set(package) - {"version", "options"}:
            raise VideoScenarioError("Scenario package contains unsupported fields.")
        version = package.get("version", self.PACKAGE_VERSION)
        if version != self.PACKAGE_VERSION:
            raise VideoScenarioError(f"Unsupported scenario package version: {version}.")
        options = package.get("options")
        if not isinstance(options, list) or not self.MIN_OPTIONS <= len(options) <= self.MAX_OPTIONS:
            raise VideoScenarioError(f"Provide between {self.MIN_OPTIONS} and {self.MAX_OPTIONS} scenario options.")

        normalized: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for index, raw in enumerate(options, start=1):
            if not isinstance(raw, dict):
                raise VideoScenarioError(f"Scenario option {index} must be an object.")
            allowed = {"id", "title", "hook", "summary", "audience", "narration", "visual_direction", "music_mood", "duration_seconds", "scenes"}
            unsupported_fields = sorted(set(raw) - allowed)
            if unsupported_fields:
                raise VideoScenarioError(
                    f"Scenario option {index} contains unsupported fields: {unsupported_fields}."
                )
            scenario_id = self._text(raw.get("id"), f"options[{index}].id", 48)
            if not scenario_id.replace("-", "").replace("_", "").isalnum() or scenario_id in seen_ids:
                raise VideoScenarioError(f"Scenario option {index} has an invalid or duplicate id.")
            seen_ids.add(scenario_id)
            music_mood = self._text(raw.get("music_mood", "off"), f"options[{index}].music_mood", 24)
            if music_mood not in {"off", "calm", "bright", "pulse", "cinematic"}:
                raise VideoScenarioError(
                    f"Scenario {scenario_id} music_mood must be off, calm, bright, pulse or cinematic."
                )
            scenes = raw.get("scenes")
            if not isinstance(scenes, list) or not 2 <= len(scenes) <= self.MAX_SCENES:
                raise VideoScenarioError(f"Scenario {scenario_id} must contain 2..{self.MAX_SCENES} storyboard scenes.")
            normalized_scenes: list[dict[str, Any]] = []
            scene_ids: set[str] = set()
            total_duration = 0
            for scene_index, scene in enumerate(scenes, start=1):
                if not isinstance(scene, dict):
                    raise VideoScenarioError(f"Scene {scene_index} in {scenario_id} must be an object.")
                required = {"id", "duration_seconds", "narration", "visual", "camera", "on_screen_text", "sound"}
                if set(scene) != required:
                    raise VideoScenarioError(f"Scene {scene_index} in {scenario_id} must use the complete storyboard schema.")
                duration = scene.get("duration_seconds")
                if isinstance(duration, bool) or not isinstance(duration, int) or not 1 <= duration <= 90:
                    raise VideoScenarioError(f"Scene {scene_index} duration must be an integer from 1 to 90 seconds.")
                total_duration += duration
                scene_id = self._text(scene["id"], "scene.id", 48)
                if scene_id in scene_ids:
                    raise VideoScenarioError(f"Scenario {scenario_id} contains duplicate scene IDs.")
                scene_ids.add(scene_id)
                normalized_scenes.append({
                    "id": scene_id,
                    "duration_seconds": duration,
                    "narration": self._text(scene["narration"], "scene.narration", 1200, required=False),
                    "visual": self._text(scene["visual"], "scene.visual", 1600),
                    "camera": self._text(scene["camera"], "scene.camera", 500),
                    "on_screen_text": self._text(scene["on_screen_text"], "scene.on_screen_text", 300, required=False),
                    "sound": self._text(scene["sound"], "scene.sound", 500, required=False),
                })
            if total_duration > 180:
                raise VideoScenarioError(f"Scenario {scenario_id} exceeds the 180-second renderer limit.")
            declared_duration = raw.get("duration_seconds")
            if declared_duration is not None and (
                isinstance(declared_duration, bool)
                or not isinstance(declared_duration, int)
                or declared_duration != total_duration
            ):
                raise VideoScenarioError(
                    f"Scenario {scenario_id} duration_seconds must match the sum of its scene durations."
                )
            narration = self._text(raw.get("narration", ""), "scenario.narration", 8000, required=False)
            narration_lines = [line.strip() for line in narration.splitlines() if line.strip()]
            scene_narration_lines = [
                line.strip()
                for scene in normalized_scenes
                for line in scene["narration"].splitlines()
                if line.strip()
            ]
            if scene_narration_lines != narration_lines:
                raise VideoScenarioError(
                    f"Scenario {scenario_id} narration must exactly match the ordered narration assigned to its scenes."
                )
            normalized.append({
                "id": scenario_id,
                "title": self._text(raw.get("title"), "scenario.title", 160),
                "hook": self._text(raw.get("hook"), "scenario.hook", 400),
                "summary": self._text(raw.get("summary"), "scenario.summary", 1200),
                "audience": self._text(raw.get("audience", ""), "scenario.audience", 300, required=False),
                "narration": narration,
                "visual_direction": self._text(raw.get("visual_direction", ""), "scenario.visual_direction", 800, required=False),
                "music_mood": music_mood,
                "duration_seconds": total_duration,
                "scenes": normalized_scenes,
            })

        result = {"version": self.PACKAGE_VERSION, "status": "awaiting_selection", "options": normalized}
        encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
        if len(encoded) > self.MAX_PACKAGE_BYTES:
            raise VideoScenarioError("Scenario package exceeds the 512 KiB limit.")
        return result

    @staticmethod
    def _atomic_json(path: Path, value: dict[str, Any]) -> None:
        if path.is_symlink():
            raise VideoScenarioError("Writing through symbolic links is not allowed.")
        temp = path.with_name(path.name + ".tmp")
        if temp.is_symlink():
            raise VideoScenarioError("Temporary output path is not safe.")
        temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        os.replace(temp, path)

    def save(self, project_id: str, package: Any) -> dict[str, Any]:
        project = self._project(project_id)
        validated = self._validate_package(package)
        package_path = project / "scenarios.json"
        if package_path.is_symlink() or (package_path.exists() and not package_path.is_file()):
            raise VideoScenarioError("scenarios.json must be a regular file, not a symlink or directory.")
        for name in ("selected_scenario.json", "storyboard.json", "storyboard.md", "animation_plan.json", "film.mjs", "sound.mjs"):
            if (project / name).is_symlink():
                raise VideoScenarioError(f"{name} cannot be a symbolic link.")
        for name in ("selected_scenario.json", "storyboard.json", "storyboard.md", "animation_plan.json", "film.mjs", "sound.mjs"):
            existing = project / name
            if existing.exists():
                existing.unlink()
        self._atomic_json(package_path, validated)
        return {
            "success": True,
            "project_id": project.name,
            "status": validated["status"],
            "option_count": len(validated["options"]),
            "options": [{"id": item["id"], "title": item["title"], "hook": item["hook"],
                         "summary": item["summary"], "duration_seconds": item["duration_seconds"], "music_mood": item["music_mood"]}
                        for item in validated["options"]],
            "next": "Present all scenario options to the user and wait for an explicit choice. Do not generate film.mjs or render yet.",
        }

    def inspect(self, project_id: str) -> dict[str, Any]:
        project = self._project(project_id)
        path = project / "scenarios.json"
        if not path.is_file() or path.is_symlink():
            return {"success": True, "project_id": project.name, "status": "not_created", "options": []}
        package = json.loads(path.read_text(encoding="utf-8"))
        selected_path = project / "selected_scenario.json"
        selected = None
        if selected_path.is_file() and not selected_path.is_symlink():
            try:
                candidate = json.loads(selected_path.read_text(encoding="utf-8"))
                candidate_id = candidate.get("scenario_id") if isinstance(candidate, dict) else None
                if any(isinstance(option, dict) and option.get("id") == candidate_id for option in package.get("options", [])):
                    selected = candidate
            except (OSError, json.JSONDecodeError):
                selected = None
        return {"success": True, "project_id": project.name, "status": "selected" if selected else "awaiting_selection",
                "options": package["options"], "selected": selected}

    @staticmethod
    def _storyboard_markdown(scenario: dict[str, Any]) -> str:
        lines = [
            f"# {scenario['title']}", "",
            f"**Hook:** {scenario['hook']}", "",
            scenario["summary"], "",
            f"**Visual direction:** {scenario['visual_direction']}", "",
            f"**Music mood:** {scenario.get('music_mood', 'off')}", "",
        ]
        for index, scene in enumerate(scenario["scenes"], start=1):
            lines.extend([
                f"## Scene {index}: {scene['id']} ({scene['duration_seconds']}s)",
                f"- Narration: {scene['narration']}",
                f"- Visual: {scene['visual']}",
                f"- Camera: {scene['camera']}",
                f"- On-screen text: {scene['on_screen_text']}",
                f"- Sound: {scene['sound']}", "",
            ])
        return "\n".join(lines).rstrip() + "\n"

    @staticmethod
    def _animation_plan(scenario: dict[str, Any], score: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(score, dict):
            raise ValueError("score.json root must be an object.")
        cursor = 0
        timeline: list[dict[str, Any]] = []
        for index, scene in enumerate(scenario["scenes"], start=1):
            duration = scene["duration_seconds"]
            start = cursor
            cursor += duration
            timeline.append({
                "index": index,
                "scene_id": scene["id"],
                "start_seconds": start,
                "end_seconds": cursor,
                "duration_seconds": duration,
                "narration": scene["narration"],
                "visual": scene["visual"],
                "camera": scene["camera"],
                "on_screen_text": scene["on_screen_text"],
                "sound": scene["sound"],
                "sound_cue_id": f"oleg_scene_{index:03d}" if VideoScenarioManager._sound_requested(scene.get("sound")) else None,
            })
        return {
            "version": "1.0",
            "scenario_id": scenario["id"],
            "title": scenario["title"],
            "music_mood": scenario.get("music_mood", "off"),
            "aspect_ratio": score.get("size", "9:16"),
            "fps": score.get("fps", 30),
            "duration_seconds": cursor,
            "scenes": timeline,
        }

    def validate(self, project_id: str) -> dict[str, Any]:
        """Validate the selected storyboard and its narration hand-off before code generation."""
        project = self._project(project_id)
        errors: list[str] = []
        checks: dict[str, bool] = {}

        package_path = project / "scenarios.json"
        selected_path = project / "selected_scenario.json"
        storyboard_path = project / "storyboard.json"
        markdown_path = project / "storyboard.md"
        score_path = project / "score.json"
        animation_plan_path = project / "animation_plan.json"
        for path in (package_path, selected_path, storyboard_path, markdown_path, score_path, animation_plan_path):
            if path.is_symlink():
                errors.append(f"{path.name} must not be a symbolic link.")

        package: dict[str, Any] | None = None
        scenario: dict[str, Any] | None = None
        selected_id: str | None = None
        if not errors and package_path.is_file():
            try:
                raw_package = json.loads(package_path.read_text(encoding="utf-8"))
                package = self._validate_package({
                    "version": raw_package.get("version"),
                    "options": raw_package.get("options"),
                })
                checks["scenario_package"] = True
            except (OSError, json.JSONDecodeError, AttributeError, VideoScenarioError) as exc:
                errors.append(f"Scenario package is invalid: {exc}")
                checks["scenario_package"] = False
        else:
            checks["scenario_package"] = False
            errors.append("Scenario alternatives have not been saved.")

        if package is not None and selected_path.is_file():
            try:
                selected = json.loads(selected_path.read_text(encoding="utf-8"))
                selected_id = selected.get("scenario_id") if isinstance(selected, dict) else None
                scenario = next((item for item in package["options"] if item["id"] == selected_id), None)
                checks["explicit_selection"] = scenario is not None
                if scenario is None:
                    errors.append("No valid explicit scenario selection is recorded.")
            except (OSError, json.JSONDecodeError):
                checks["explicit_selection"] = False
                errors.append("The saved scenario selection cannot be read.")
        else:
            checks["explicit_selection"] = False
            errors.append("The user has not selected a scenario.")

        if scenario is not None and storyboard_path.is_file():
            try:
                storyboard = json.loads(storyboard_path.read_text(encoding="utf-8"))
                checks["storyboard_matches_selection"] = storyboard == scenario
                if storyboard != scenario:
                    errors.append("storyboard.json does not match the selected scenario.")
            except (OSError, json.JSONDecodeError):
                checks["storyboard_matches_selection"] = False
                errors.append("storyboard.json is invalid or unreadable.")
        else:
            checks["storyboard_matches_selection"] = False
            errors.append("storyboard.json is missing.")

        if scenario is not None and markdown_path.is_file():
            try:
                markdown = markdown_path.read_text(encoding="utf-8")
                checks["storyboard_markdown"] = markdown == self._storyboard_markdown(scenario)
                if not checks["storyboard_markdown"]:
                    errors.append("storyboard.md does not exactly match the selected storyboard.")
            except OSError:
                checks["storyboard_markdown"] = False
                errors.append("storyboard.md is unreadable.")
        else:
            checks["storyboard_markdown"] = False
            errors.append("storyboard.md is missing.")

        if scenario is not None and score_path.is_file():
            try:
                score = json.loads(score_path.read_text(encoding="utf-8"))
                expected_lines = [line.strip() for line in scenario["narration"].splitlines() if line.strip()]
                actual_lines = score.get("lines") if isinstance(score, dict) else None
                actual_text = [line.get("text") for line in actual_lines] if isinstance(actual_lines, list) and all(isinstance(line, dict) for line in actual_lines) else None
                duration = score.get("duration") if isinstance(score, dict) else None
                aspect_ratio = score.get("size") if isinstance(score, dict) else None
                fps = score.get("fps") if isinstance(score, dict) else None
                valid_aspect_ratio = (
                    aspect_ratio in {"9:16", "4:5", "1:1", "16:9"}
                    if isinstance(aspect_ratio, str)
                    else isinstance(aspect_ratio, list)
                    and len(aspect_ratio) == 2
                    and all(
                        isinstance(value, int) and not isinstance(value, bool)
                        and value > 0 and value % 2 == 0
                        for value in aspect_ratio
                    )
                )
                checks["project_settings"] = (
                    valid_aspect_ratio
                    and isinstance(fps, int) and not isinstance(fps, bool) and 1 <= fps <= 120
                )
                if not checks["project_settings"]:
                    errors.append("score.json contains unsupported aspect ratio or FPS settings.")
                checks["narration_handoff"] = actual_text == expected_lines
                checks["duration_matches"] = isinstance(duration, (int, float)) and not isinstance(duration, bool) and abs(float(duration) - float(scenario["duration_seconds"])) < 0.001
                if not checks["narration_handoff"]:
                    errors.append("score.json narration does not match the selected scenario.")
                if not checks["duration_matches"]:
                    errors.append("score.json duration does not match the selected storyboard.")
                checks["music_mood_matches"] = score.get("music_mood", "off") == scenario.get("music_mood", "off")
                if not checks["music_mood_matches"]:
                    errors.append("score.json music mood does not match the selected storyboard.")
                raw_cues = score.get("cues", []) if isinstance(score, dict) else []
                cues_well_formed = isinstance(raw_cues, list) and all(isinstance(cue, dict) for cue in raw_cues)
                actual_sound_cues = [
                    cue for cue in raw_cues
                    if str(cue.get("id", "")).startswith("oleg_scene_")
                ] if cues_well_formed else None
                expected_sound_cues = []
                cursor = 0.0
                for index, scene in enumerate(scenario["scenes"], start=1):
                    scene_duration = float(scene["duration_seconds"])
                    if self._sound_requested(scene.get("sound")):
                        expected_sound_cues.append({
                            "id": f"oleg_scene_{index:03d}",
                            "at": round(cursor + min(0.12, scene_duration * 0.08), 3),
                            "see": scene["visual"][:500],
                            "sound": scene["sound"],
                        })
                    cursor += scene_duration
                checks["sound_cues_match_plan"] = actual_sound_cues == expected_sound_cues
                if not checks["sound_cues_match_plan"]:
                    errors.append("score.json sound cues do not match the selected storyboard.")
                actual_music_cues = [
                    cue for cue in raw_cues
                    if cue.get("id") == "oleg_music_bed"
                ] if cues_well_formed else None
                expected_music_cues = (
                    [{
                        "id": "oleg_music_bed",
                        "at": 0,
                        "see": "Continuous original music bed for the selected storyboard.",
                        "sound": f"Original {scenario.get('music_mood', 'off')} music bed.",
                    }]
                    if scenario.get("music_mood", "off") != "off" else []
                )
                checks["music_cue_matches"] = actual_music_cues == expected_music_cues
                if not checks["music_cue_matches"]:
                    errors.append("score.json music cue does not match the selected storyboard mood.")
            except (OSError, json.JSONDecodeError):
                checks["narration_handoff"] = False
                checks["duration_matches"] = False
                errors.append("score.json is invalid or unreadable.")
        else:
            checks["narration_handoff"] = False
            checks["duration_matches"] = False
            errors.append("score.json is missing.")

        if scenario is not None and score_path.is_file() and animation_plan_path.is_file() and not animation_plan_path.is_symlink():
            try:
                score_for_plan = json.loads(score_path.read_text(encoding="utf-8"))
                animation_plan = json.loads(animation_plan_path.read_text(encoding="utf-8"))
                expected_plan = self._animation_plan(scenario, score_for_plan)
                checks["animation_plan_matches"] = animation_plan == expected_plan
                if not checks["animation_plan_matches"]:
                    errors.append("animation_plan.json does not match the selected storyboard and project settings.")
            except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError, AttributeError):
                checks["animation_plan_matches"] = False
                errors.append("animation_plan.json is invalid or unreadable.")
        else:
            checks["animation_plan_matches"] = False
            errors.append("animation_plan.json is missing.")

        return {
            "success": True,
            "project_id": project.name,
            "ready": not errors,
            "status": "ready_for_animation_code" if not errors else "blocked",
            "selected_scenario_id": selected_id,
            "scene_count": len(scenario["scenes"]) if scenario else 0,
            "duration_seconds": scenario["duration_seconds"] if scenario else None,
            "checks": checks,
            "errors": errors,
            "next": "Generate original film.mjs and procedural sound.mjs from the validated storyboard." if not errors else "Fix every validation error before generating animation code.",
        }

    @staticmethod
    def _sound_requested(value: Any) -> bool:
        if not isinstance(value, str):
            return False
        normalized = value.strip().casefold()
        return bool(normalized) and normalized not in {
            "silent", "silence", "none", "no sound", "без звука", "тишина", "без звуков",
        }

    def select(self, project_id: str, scenario_id: str) -> dict[str, Any]:
        project = self._project(project_id)
        scenario_id = self._text(scenario_id, "scenario_id", 48)
        package_path = project / "scenarios.json"
        if not package_path.is_file() or package_path.is_symlink():
            raise VideoScenarioError("Save scenario alternatives before selecting one.")
        package = json.loads(package_path.read_text(encoding="utf-8"))
        scenario = next((item for item in package.get("options", []) if item.get("id") == scenario_id), None)
        if scenario is None:
            raise VideoScenarioError("Selected scenario_id is not present in the saved alternatives.")
        selection = {"version": self.PACKAGE_VERSION, "scenario_id": scenario_id, "title": scenario["title"]}
        self._atomic_json(project / "storyboard.json", scenario)
        score_path = project / "score.json"
        if score_path.is_symlink():
            raise VideoScenarioError("score.json cannot be a symbolic link.")
        score = json.loads(score_path.read_text(encoding="utf-8")) if score_path.is_file() else {}
        if not isinstance(score, dict):
            raise VideoScenarioError("score.json must contain a JSON object.")
        existing_cues = score.get("cues", [])
        if existing_cues is None:
            existing_cues = []
        if not isinstance(existing_cues, list) or any(not isinstance(item, dict) for item in existing_cues):
            raise VideoScenarioError("score.json cues must be a list of objects.")
        cues = [item for item in existing_cues if not str(item.get("id", "")).startswith("oleg_scene_")]
        cursor = 0.0
        generated_count = 0
        for index, scene in enumerate(scenario["scenes"], start=1):
            duration = float(scene["duration_seconds"])
            if self._sound_requested(scene.get("sound")):
                cues.append({
                    "id": f"oleg_scene_{index:03d}",
                    "at": round(cursor + min(0.12, duration * 0.08), 3),
                    "see": scene["visual"][:500],
                    "sound": scene["sound"],
                })
                generated_count += 1
            cursor += duration
        score["lines"] = [{"text": line.strip(), "gap": 0.25} for line in scenario["narration"].splitlines() if line.strip()]
        score["duration"] = float(scenario["duration_seconds"])
        score["music_mood"] = scenario.get("music_mood", "off")
        score["captions"] = {"chars": 24, "most": 5} if score["lines"] else False
        if scenario.get("music_mood", "off") != "off":
            cues.append({
                "id": "oleg_music_bed",
                "at": 0,
                "see": "Continuous original music bed for the selected storyboard.",
                "sound": f"Original {scenario['music_mood']} music bed.",
            })
        score["cues"] = cues
        self._atomic_json(score_path, score)
        self._atomic_json(project / "animation_plan.json", self._animation_plan(scenario, score))
        storyboard_path = project / "storyboard.md"
        if storyboard_path.is_symlink():
            raise VideoScenarioError("storyboard.md cannot be a symbolic link.")
        storyboard_path.write_text(self._storyboard_markdown(scenario), encoding="utf-8")
        # Commit the selection marker last: render stays blocked if any artifact write fails.
        self._atomic_json(project / "selected_scenario.json", selection)
        return {"success": True, "project_id": project.name, "status": "selected",
                "selected_scenario": selection, "storyboard_path": str(storyboard_path),
                "animation_plan_path": str(project / "animation_plan.json"),
                "sound_cue_count": generated_count,
                "scene_count": len(scenario["scenes"]), "duration_seconds": scenario["duration_seconds"],
                "next": "Validate the storyboard and animation_plan.json. Only when ready=true, generate scenario-bound film.mjs and original procedural sound.mjs, then request separate approval before rendering."}

