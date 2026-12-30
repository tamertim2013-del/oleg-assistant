from __future__ import annotations

import json

import pytest

from app.agents.video.ollama_planner import OllamaScenarioPlanner
from app.agents.video.ollama_storyboard_planner import OllamaStoryboardPlanner
from app.agents.video.planning import ScenarioOption


class FakeClient:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    def chat_with_tools(self, model, messages, *, options, think):
        self.calls.append((model, messages, options, think))
        return {"message": {"content": json.dumps(self.payload, ensure_ascii=False)}}


def scenario():
    return ScenarioOption(
        title="Город будущего",
        premise="История умного города",
        creative_direction="Кинематографическая история",
        audience="Широкая аудитория",
        script="Город объединяет транспорт и энергию. Жители получают больше времени.",
        narration="Город объединяет транспорт и энергию. Жители получают больше времени.",
        target_duration_seconds=20,
        hook="Город просыпается",
        key_points=("транспорт", "энергия", "люди"),
        ending="Технологии работают для людей.",
    )


def payload():
    return {
        "title": "Город будущего",
        "premise": "История умного города",
        "creative_direction": "Кинематографическая история",
        "audience": "Широкая аудитория",
        "scenes": [
            {
                "title": "Пробуждение",
                "visual_description": "Город просыпается на рассвете.",
                "narration": "Город объединяет транспорт и энергию.",
                "duration_seconds": 7,
                "camera": "Плавный наезд",
                "transition": "fade",
            },
            {
                "title": "Единая система",
                "visual_description": "Транспорт и энергия связаны в единую сеть.",
                "narration": "Жители получают больше времени.",
                "duration_seconds": 7,
                "camera": "Общий план",
            },
            {
                "title": "Для людей",
                "visual_description": "Люди спокойно идут по зелёной улице.",
                "narration": "Технологии работают для людей.",
                "duration_seconds": 6,
                "camera": "Средний план",
            },
        ],
    }


def test_storyboard_planner_builds_typed_scenes_and_preserves_selected_scenario():
    client = FakeClient(payload())
    result = OllamaStoryboardPlanner("qwen3.5:4b", client=client).generate_storyboard(scenario())
    assert result.has_storyboard
    assert len(result.scenes) == 3
    assert result.script == scenario().script
    assert result.target_duration_seconds == 20
    assert sum(scene.duration_seconds for scene in result.scenes) == 20
    assert client.calls[0][0] == "qwen3.5:4b"


def test_storyboard_planner_rejects_out_of_range_total_duration():
    data = payload()
    for scene in data["scenes"]:
        scene["duration_seconds"] = 40
    client = FakeClient(data)
    with pytest.raises(ValueError, match="duration"):
        OllamaStoryboardPlanner("qwen3.5:4b", client=client).generate_storyboard(scenario())


def test_storyboard_planner_rejects_empty_or_invalid_model_response():
    client = FakeClient({"title": "x", "scenes": []})
    with pytest.raises(ValueError):
        OllamaStoryboardPlanner("qwen3.5:4b", client=client).generate_storyboard(scenario())


def test_storyboard_planner_requires_scenario_without_existing_storyboard():
    existing = scenario()
    from dataclasses import replace
    from app.agents.video.models import SceneSpec
    existing = replace(existing, scenes=(SceneSpec("A", "B", "C"),))
    with pytest.raises(ValueError, match="already contains"):
        OllamaStoryboardPlanner("qwen3.5:4b", client=FakeClient(payload())).generate_storyboard(existing)



def test_workflow_attaches_storyboard_only_to_selected_scenario():
    from app.agents.video.planning import TopicAnalysis, TopicScenarioPlan
    from app.agents.video.models import SceneSpec
    from app.agents.video.workflow import generate_selected_storyboard

    first = scenario()
    second = ScenarioOption(
        title="Другой подход",
        premise="Альтернативная история",
        creative_direction="Документальный подход",
        audience="Широкая аудитория",
        script="Другой сценарий.",
        narration="Другой дикторский текст.",
        target_duration_seconds=20,
    )

    third = ScenarioOption(
        title="Третий подход",
        premise="Третья история",
        creative_direction="Инфографический подход",
        audience="Широкая аудитория",
        script="Третий сценарий.",
        narration="Третий дикторский текст.",
        target_duration_seconds=20,
    )

    class Planner:
        def generate_storyboard(self, selected):
            assert selected is first
            return __import__("dataclasses").replace(
                selected,
                scenes=(
                    SceneSpec("Пробуждение", "Город на рассвете", "Город объединяет транспорт и энергию.", 10),
                    SceneSpec("Финал", "Люди в городе", "Жители получают больше времени.", 10),
                ),
            )

    plan = TopicScenarioPlan(
        TopicAnalysis("Город", "Объяснить", "Все", "Технологии", "Спокойный", "Кино", 20),
        (first, second, third),
    )
    selected = __import__("dataclasses").replace(plan, selected_option_index=0)
    result = generate_selected_storyboard(selected, Planner())
    assert result.selected_option_index == 0
    assert result.options[0].has_storyboard
    assert not result.options[1].has_storyboard
    assert not plan.options[0].has_storyboard
