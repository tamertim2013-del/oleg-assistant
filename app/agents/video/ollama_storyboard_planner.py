from __future__ import annotations

import json
from typing import Any

from app.core.ollama_client import OllamaClient
from app.agents.video.planning import ScenarioOption
from app.agents.video.storyboard_animatic import validate_scenario_payload
from app.agents.video.ollama_planner import _json_object


class OllamaStoryboardPlanner:
    """Generate a validated shot-by-shot storyboard only after concept selection."""

    def __init__(
        self,
        model: str,
        *,
        client: OllamaClient | None = None,
        temperature: float = 0.2,
        context_tokens: int = 8192,
        output_tokens: int = 4096,
    ) -> None:
        if not isinstance(model, str) or not model.strip():
            raise ValueError("Ollama model name cannot be empty")
        if not 0 <= temperature <= 2:
            raise ValueError("temperature must be between 0 and 2")
        if context_tokens < 1024 or output_tokens < 256:
            raise ValueError("planner token budgets are too small")
        self.model = model
        self.client = client or OllamaClient()
        self.temperature = temperature
        self.context_tokens = context_tokens
        self.output_tokens = output_tokens

    def generate_storyboard(self, scenario: ScenarioOption) -> ScenarioOption:
        if not isinstance(scenario, ScenarioOption):
            raise TypeError("scenario must be a ScenarioOption")
        if scenario.has_storyboard:
            raise ValueError("scenario already contains a storyboard; revise it explicitly")
        response = self.client.chat_with_tools(
            self.model,
            [
                {
                    "role": "system",
                    "content": (
                        "Ты режиссёр-постановщик и storyboard artist. Преобразуй выбранный "
                        "сценарий в 4–12 последовательных сцен. Верни только JSON object с "
                        "полями title, premise, creative_direction, audience, target_duration_seconds, "
                        "music_direction, sound_design, music_mood, scenes. Каждая сцена содержит "
                        "title, visual_description, narration, duration_seconds, on_screen_text, "
                        "motion, transition, composition, action, camera, shot_type, lighting, "
                        "color_palette, sound_effects, music_cue, asset_prompt. Сохраняй сюжетную "
                        "последовательность и весь смысл дикторского текста. Распредели narration "
                        "по сценам без пропусков и повторов. Суммарная длительность сцен должна "
                        "быть близка к target_duration_seconds (допуск ±10%). Не добавляй факты, "
                        "которых нет в сценарии. Не возвращай исполняемый код."
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "title": scenario.title,
                            "premise": scenario.premise,
                            "creative_direction": scenario.creative_direction,
                            "audience": scenario.audience,
                            "script": scenario.script,
                            "narration": scenario.narration,
                            "target_duration_seconds": scenario.target_duration_seconds,
                            "hook": scenario.hook,
                            "key_points": scenario.key_points,
                            "ending": scenario.ending,
                            "music_direction": scenario.music_direction,
                            "sound_design": scenario.sound_design,
                            "music_mood": scenario.music_mood,
                        },
                        ensure_ascii=False,
                    ),
                },
            ],
            options={
                "temperature": self.temperature,
                "num_ctx": self.context_tokens,
                "num_predict": self.output_tokens,
                "repeat_penalty": 1.08,
            },
            think=False,
        )
        content = response.get("message", {}).get("content", "")
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Ollama returned an empty storyboard response")
        data: dict[str, Any] = _json_object(content)
        if "scenes" not in data or not isinstance(data["scenes"], list):
            raise ValueError("Ollama storyboard response must contain a scenes array")
        data.setdefault("script", scenario.script)
        data.setdefault("narration", scenario.narration)
        data.setdefault("target_duration_seconds", scenario.target_duration_seconds)
        data.setdefault("hook", scenario.hook)
        data.setdefault("key_points", list(scenario.key_points))
        data.setdefault("ending", scenario.ending)
        data.setdefault("music_direction", scenario.music_direction)
        data.setdefault("sound_design", scenario.sound_design)
        data.setdefault("music_mood", scenario.music_mood)
        storyboard = validate_scenario_payload(data)
        total = sum(scene.duration_seconds for scene in storyboard.scenes)
        target = scenario.target_duration_seconds
        if abs(total - target) > max(2.0, target * 0.10):
            raise ValueError(
                f"storyboard duration {total:.1f}s differs from target {target}s by more than 10%"
            )
        scene_narration = " ".join(scene.narration.strip() for scene in storyboard.scenes)
        if len(scene_narration) < max(20, int(len(scenario.narration) * 0.50)):
            raise ValueError("storyboard scenes omit too much of the selected narration")
        return storyboard


__all__ = ["OllamaStoryboardPlanner"]
