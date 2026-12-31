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
        "title": f"Вариант {index}", "premise": f"Идея {index}",
        "creative_direction": direction, "audience": "Широкая аудитория",
        "music_mood": "cinematic",
        "scenes": [
            {
                "title": f"Сцена {index}.{n}", "visual_description": "Городской пейзаж",
                "narration": "Это первая реплика.", "duration_seconds": 5,
                "on_screen_text": "Главная мысль", "composition": "Общий план",
                "action": "Камера движется вперёд", "camera": "Медленный наезд",
                "shot_type": "Общий план", "lighting": "Мягкий свет",
                "color_palette": ["#112233", "#FFFFFF"], "sound_effects": ["Шум города"],
                "music_cue": "Спокойная музыка", "asset_prompt": "Кинематографичный город",
                "transition": "fade",
            } for n in range(1, 4)
        ],
    }


def test_ollama_planner_analyzes_topic_and_generates_three_complete_options():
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
    assert len(plan.options[0].scenes) == 3
    assert plan.options[0].scenes[0].on_screen_text == "Главная мысль"
    assert plan.options[0].scenes[0].camera == "Медленный наезд"
    assert plan.options[0].music_mood == "cinematic"
    assert plan.options[0].to_storyboard_variant().music_mood == "cinematic"
    assert client.calls[0][0] == "qwen3.5:4b"
    assert client.calls[0][2]["think"] is False


def test_ollama_planner_rejects_empty_model_response():
    class EmptyClient:
        def chat_with_tools(self, *args, **kwargs):
            return {"message": {"content": ""}}
    planner = OllamaScenarioPlanner("model", client=EmptyClient())
    with pytest.raises(ValueError, match="empty planning response"):
        planner.analyze_topic("Тема")


def test_ollama_planner_rejects_invalid_storyboard_transition():
    analysis = TopicAnalysis("Тема", "Цель", "Аудитория", "Смысл", "Тон", "Стиль", 30)
    bad = scenario(1, "Документальный")
    bad["scenes"][0]["transition"] = "teleport"
    client = FakeClient([{"options": [bad, scenario(2, "История"), scenario(3, "Графика")]}])
    with pytest.raises(ValueError, match="transition"):
        OllamaScenarioPlanner("model", client=client).generate_scenarios(analysis)
