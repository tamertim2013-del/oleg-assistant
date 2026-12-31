from __future__ import annotations

import json
import re
from typing import Any

from app.core.ollama_client import OllamaClient

from app.agents.video.models import SceneSpec
from app.agents.video.planning import ScenarioOption, TopicAnalysis


def _json_object(text: str) -> dict[str, Any]:
    value = text.strip()
    value = re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", value, flags=re.IGNORECASE)
    start, end = value.find("{"), value.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("Ollama planner did not return a JSON object")
    parsed = json.loads(value[start:end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("Ollama planner response must be a JSON object")
    return parsed


class OllamaScenarioPlanner:
    """Synchronous topic-to-storyboard planner using Oleg's existing local Ollama client.

    The model is instructed to return JSON; all output is still validated by the
    typed planning models before it can enter the production workflow.
    """

    def __init__(
        self,
        model: str,
        *,
        client: OllamaClient | None = None,
        temperature: float = 0.25,
        context_tokens: int = 8192,
        output_tokens: int = 4096,
    ) -> None:
        if not model.strip():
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

    def _complete(self, system: str, user: str) -> dict[str, Any]:
        response = self.client.chat_with_tools(
            self.model,
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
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
            raise ValueError("Ollama returned an empty planning response")
        return _json_object(content)

    def analyze_topic(self, theme: str) -> TopicAnalysis:
        if not theme.strip():
            raise ValueError("video topic cannot be empty")
        data = self._complete(
            "Ты режиссёр и сценарист. Верни только JSON-объект с полями: "
            "theme, objective, audience, key_message, tone, visual_style, suggested_duration_seconds. "
            "Не выдумывай проверяемые факты; при неопределённости обозначай её.",
            f"Проанализируй тему видеоролика: {theme.strip()}",
        )
        return TopicAnalysis(
            theme=str(data.get("theme", theme.strip())),
            objective=str(data["objective"]),
            audience=str(data["audience"]),
            key_message=str(data["key_message"]),
            tone=str(data["tone"]),
            visual_style=str(data["visual_style"]),
            suggested_duration_seconds=int(data["suggested_duration_seconds"]),
        )

    def generate_scenarios(self, analysis: TopicAnalysis) -> tuple[ScenarioOption, ...]:
        schema = {
            "options": [{
                "title": "string",
                "premise": "string",
                "creative_direction": "string",
                "audience": "string",
                "music_direction": "string",
                "music_mood": "off|calm|bright|pulse|cinematic",
                "sound_design": "string",
                "scenes": [{
                    "title": "string", "visual_description": "string",
                    "narration": "string", "duration_seconds": 5,
                    "on_screen_text": "string", "composition": "string",
                    "action": "string", "camera": "string", "shot_type": "string",
                    "lighting": "string", "color_palette": ["#112233"],
                    "sound_effects": ["string"], "music_cue": "string",
                    "asset_prompt": "string", "transition": "cut",
                }],
            }]
        }
        data = self._complete(
            "Ты опытный режиссёр. Создай ровно три существенно разных сценария. "
            "Каждый должен иметь полноценную последовательную раскадровку минимум из трёх сцен. "
            "Суммарная длительность каждого сценария должна быть близка к заданной. "
            "Каждая реплика озвучки должна быть произносимой и соответствовать длительности сцены. "
            "Верни только JSON, соответствующий схеме.",
            "Анализ темы:\n" + json.dumps({
                "theme": analysis.theme, "objective": analysis.objective,
                "audience": analysis.audience, "key_message": analysis.key_message,
                "tone": analysis.tone, "visual_style": analysis.visual_style,
                "suggested_duration_seconds": analysis.suggested_duration_seconds,
                "required_json_shape": schema,
            }, ensure_ascii=False),
        )
        raw_options = data.get("options")
        if not isinstance(raw_options, list):
            raise ValueError("Ollama scenarios response must contain an options array")
        options: list[ScenarioOption] = []
        for raw in raw_options:
            if not isinstance(raw, dict) or not isinstance(raw.get("scenes"), list):
                raise ValueError("Each scenario must contain a scenes array")
            scenes = []
            for item in raw["scenes"]:
                if not isinstance(item, dict):
                    raise ValueError("Scene must be a JSON object")
                scenes.append(SceneSpec(
                    title=str(item["title"]),
                    visual_description=str(item["visual_description"]),
                    narration=str(item["narration"]),
                    duration_seconds=float(item["duration_seconds"]),
                    on_screen_text=str(item.get("on_screen_text", "")),
                    motion=str(item.get("motion", "slow zoom")),
                    composition=str(item.get("composition", "")),
                    action=str(item.get("action", "")),
                    camera=str(item.get("camera", "")),
                    shot_type=str(item.get("shot_type", "")),
                    lighting=str(item.get("lighting", "")),
                    color_palette=tuple(item.get("color_palette", ())),
                    sound_effects=tuple(item.get("sound_effects", ())),
                    music_cue=str(item.get("music_cue", "")),
                    asset_prompt=str(item.get("asset_prompt", "")),
                    transition=str(item.get("transition", "cut")),
                ))
            options.append(ScenarioOption(
                title=str(raw["title"]),
                premise=str(raw["premise"]),
                creative_direction=str(raw["creative_direction"]),
                audience=str(raw.get("audience", analysis.audience)),
                scenes=tuple(scenes),
                music_direction=str(raw.get("music_direction", "")),
                sound_design=str(raw.get("sound_design", "")),
                music_mood=str(raw.get("music_mood", "off")).casefold(),
            ))
        return tuple(options)
