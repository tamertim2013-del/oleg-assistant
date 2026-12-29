import json

import pytest

from app.agents.video.ollama_planner import OllamaScenarioPlanner
from app.agents.video.planning import TopicAnalysis, create_topic_scenario_plan


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def chat_with_tools(self, model, messages, **kwargs):
        self.calls.append((model, messages, kwargs))
        return {"message": {"content": json.dumps(self.responses.pop(0), ensure_ascii=False)}}


def scenario(index, direction):
    return {
        "title": f"Вариант {index}",
        "premise": f"Идея {index}",
        "creative_direction": direction,
        "audience": "Широкая аудитория",
        "hook": "Сильное начало",
        "script": f"Полный сценарий варианта {index}: развитие, аргументы и финал.",
        "narration": f"Полный дикторский текст варианта {index}.",
        "key_points": ["Тезис один", "Тезис два"],
        "ending": "Итоговая мысль",
        "target_duration_seconds": 30,
        "music_mood": "cinematic",
    }


def test_ollama_planner_analyzes_topic_and_generates_three_scenario_concepts_without_storyboards():
    analysis = {
        "theme": "Город будущего", "objective": "Объяснить концепцию",
        "audience": "Широкая аудитория", "key_message": "Технологии меняют города",
        "tone": "Вдохновляющий", "visual_style": "Кинематографичный",
        "suggested_duration_seconds": 30,
    }
    client = FakeClient([
        analysis,
        {"options": [scenario(1, "Документальный"), scenario(2, "История героя"), scenario(3, "Инфографика")]},
    ])
    planner = OllamaScenarioPlanner("qwen3.5:4b", client=client)
    plan = create_topic_scenario_plan("Город будущего", planner)
    assert len(plan.options) == 3
    assert plan.options[0].script.startswith("Полный сценарий")
    assert plan.options[0].narration.startswith("Полный дикторский")
    assert not plan.options[0].has_storyboard
    assert "НЕ РАСКАДРОВКА" in client.calls[1][1][0]["content"]
    assert client.calls[0][0] == "qwen3.5:4b"
    assert client.calls[0][2]["think"] is False


def test_ollama_planner_rejects_empty_model_response():
    class EmptyClient:
        def chat_with_tools(self, *args, **kwargs):
            return {"message": {"content": ""}}
    planner = OllamaScenarioPlanner("model", client=EmptyClient())
    with pytest.raises(ValueError, match="empty planning response"):
        planner.analyze_topic("Тема")


def test_ollama_planner_rejects_missing_script_in_scenario():
    analysis = TopicAnalysis("Тема", "Цель", "Аудитория", "Смысл", "Тон", "Стиль", 30)
    bad = scenario(1, "Документальный")
    del bad["script"]
    client = FakeClient([{"options": [bad, scenario(2, "История"), scenario(3, "Графика")]}])
    with pytest.raises(ValueError, match="incomplete or invalid scenario"):
        OllamaScenarioPlanner("model", client=client).generate_scenarios(analysis)


def test_ollama_planner_rejects_invalid_music_mood():
    analysis = TopicAnalysis("Тема", "Цель", "Аудитория", "Смысл", "Тон", "Стиль", 30)
    bad = scenario(1, "Документальный")
    bad["music_mood"] = "teleport"
    client = FakeClient([{"options": [bad, scenario(2, "История"), scenario(3, "Графика")]}])
    with pytest.raises(ValueError, match="music_mood"):
        OllamaScenarioPlanner("model", client=client).generate_scenarios(analysis)
