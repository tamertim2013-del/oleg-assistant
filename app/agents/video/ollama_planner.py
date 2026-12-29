from __future__ import annotations

import json
import re
from typing import Any

from app.core.ollama_client import OllamaClient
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
    """Local Ollama topic analysis and narrative-concept generation.

    This stage intentionally does not ask the model for shots, camera directions,
    scene durations or asset prompts. Those belong to the separate storyboard stage.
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
        if not isinstance(theme, str) or not theme.strip():
            raise ValueError("video topic cannot be empty")
        data = self._complete(
            "Ты редактор, исследователь и режиссёр. Верни только JSON-объект с полями: "
            "theme, objective, audience, key_message, tone, visual_style, suggested_duration_seconds. "
            "Разделяй подтверждённые факты, гипотезы и творческие допущения. Не выдумывай источники "
            "или факты; если тема требует актуального исследования, явно укажи это в objective.",
            f"Проанализируй тему видеоролика: {theme.strip()}",
        )
        try:
            return TopicAnalysis(
                theme=str(data.get("theme", theme.strip())),
                objective=str(data["objective"]),
                audience=str(data["audience"]),
                key_message=str(data["key_message"]),
                tone=str(data["tone"]),
                visual_style=str(data["visual_style"]),
                suggested_duration_seconds=int(data["suggested_duration_seconds"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Ollama topic analysis is incomplete or invalid: {exc}") from exc

    def generate_scenarios(self, analysis: TopicAnalysis) -> tuple[ScenarioOption, ...]:
        schema = {
            "options": [{
                "title": "string",
                "premise": "string",
                "creative_direction": "string",
                "audience": "string",
                "hook": "string",
                "script": "complete narrative script, not a shot list",
                "narration": "complete voice-over text",
                "key_points": ["string"],
                "ending": "string",
                "target_duration_seconds": analysis.suggested_duration_seconds,
                "music_direction": "string",
                "music_mood": "off|calm|bright|pulse|cinematic",
                "sound_design": "high-level sound direction",
            }]
        }
        data = self._complete(
            "Ты опытный сценарист и креативный директор. Создай ровно три существенно разных "
            "концепции ролика. Это ЭТАП СЦЕНАРИЯ, НЕ РАСКАДРОВКА: не создавай сцены, кадры, "
            "таймкоды, планы камеры, монтажные переходы или asset prompts. Для каждого варианта "
            "напиши законченную связную историю/сценарий и полный дикторский текст, подходящие "
            "для указанной длительности. Варианты должны отличаться драматургическим подходом, "
            "а не только названием. Верни только JSON по схеме.",
            "Бриф темы:\n" + json.dumps({
                "theme": analysis.theme,
                "objective": analysis.objective,
                "audience": analysis.audience,
                "key_message": analysis.key_message,
                "tone": analysis.tone,
                "visual_style": analysis.visual_style,
                "suggested_duration_seconds": analysis.suggested_duration_seconds,
                "required_json_shape": schema,
            }, ensure_ascii=False),
        )
        raw_options = data.get("options")
        if not isinstance(raw_options, list):
            raise ValueError("Ollama scenarios response must contain an options array")
        options: list[ScenarioOption] = []
        for raw in raw_options:
            if not isinstance(raw, dict):
                raise ValueError("Each scenario must be a JSON object")
            try:
                options.append(ScenarioOption(
                    title=str(raw["title"]),
                    premise=str(raw["premise"]),
                    creative_direction=str(raw["creative_direction"]),
                    audience=str(raw.get("audience", analysis.audience)),
                    script=str(raw["script"]),
                    narration=str(raw["narration"]),
                    target_duration_seconds=int(raw.get("target_duration_seconds", analysis.suggested_duration_seconds)),
                    hook=str(raw.get("hook", "")),
                    key_points=tuple(raw.get("key_points", ())),
                    ending=str(raw.get("ending", "")),
                    music_direction=str(raw.get("music_direction", "")),
                    sound_design=str(raw.get("sound_design", "")),
                    music_mood=str(raw.get("music_mood", "off")).casefold(),
                ))
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"Ollama returned an incomplete or invalid scenario concept: {exc}") from exc
        return tuple(options)
