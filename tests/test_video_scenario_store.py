import json

import pytest

from app.agents.video.models import SceneSpec
from app.agents.video.planning import (
    ScenarioOption,
    TopicAnalysis,
    TopicScenarioPlan,
    select_scenario_option,
)
from app.agents.video.scenario_store import ScenarioPlanStore


def make_plan(*, selected: int | None = None) -> TopicScenarioPlan:
    analysis = TopicAnalysis(
        "Город будущего", "Объяснить концепцию", "Широкая аудитория",
        "Технологии меняют города", "Доступный", "Кинематографичный", 60,
    )
    options = tuple(
        ScenarioOption(
            title=title,
            premise=f"Идея {title}",
            creative_direction=direction,
            audience="Широкая аудитория",
            script=f"Полный сценарий {title}",
            narration=f"Текст диктора {title}",
            target_duration_seconds=60,
            hook="Сильное начало",
            key_points=("Первый тезис", "Второй тезис"),
            ending="Финальная мысль",
            scenes=(
                SceneSpec(
                    "Начало", "Панорама города", "Город просыпается",
                    duration_seconds=5,
                    color_palette=("#112233", "#FFFFFF"),
                    sound_effects=("Городской шум",),
                ),
            ),
        )
        for title, direction in (
            ("Документальный", "documentary"),
            ("Кинематографичный", "cinematic"),
            ("Объясняющий", "motion graphics"),
        )
    )
    plan = TopicScenarioPlan(analysis, options)
    return select_scenario_option(plan, selected) if selected is not None else plan


def test_scenario_plan_round_trip_preserves_selection_and_nested_storyboard(tmp_path):
    store = ScenarioPlanStore(tmp_path)
    original = make_plan(selected=1)

    revision = store.save("project-001", original)

    restored = store.load("project-001")
    assert revision == 1
    assert restored == original
    assert restored.selected_option.title == "Кинематографичный"
    assert restored.options[0].scenes[0].color_palette == ("#112233", "#FFFFFF")


def test_scenario_store_keeps_immutable_revision_history(tmp_path):
    store = ScenarioPlanStore(tmp_path)
    first = make_plan()
    second = make_plan(selected=2)

    assert store.save("project-001", first) == 1
    assert store.save("project-001", second, expected_revision=1) == 2

    assert store.list_revisions("project-001") == (1, 2)
    assert store.load("project-001", revision=1) == first
    assert store.load("project-001") == second


def test_scenario_store_rejects_stale_revision_write(tmp_path):
    store = ScenarioPlanStore(tmp_path)
    store.save("project-001", make_plan())

    with pytest.raises(RuntimeError, match="revision conflict"):
        store.save("project-001", make_plan(selected=0), expected_revision=0)

    assert store.list_revisions("project-001") == (1,)


def test_scenario_store_rejects_invalid_project_id_and_missing_revision(tmp_path):
    store = ScenarioPlanStore(tmp_path)

    with pytest.raises(ValueError, match="project_id"):
        store.save("../outside", make_plan())
    with pytest.raises(ValueError, match="head revision"):
        store.load("project-001")


def test_scenario_store_fails_closed_on_corrupt_revision(tmp_path):
    store = ScenarioPlanStore(tmp_path)
    store.save("project-001", make_plan())
    revision_path = tmp_path / "project-001" / "revisions" / "000001.json"
    revision_path.write_text("{not-json", encoding="utf-8")

    with pytest.raises(ValueError, match="could not read"):
        store.load("project-001")


def test_scenario_store_rejects_unsupported_schema(tmp_path):
    store = ScenarioPlanStore(tmp_path)
    store.save("project-001", make_plan())
    head_path = tmp_path / "project-001" / "head.json"
    head = json.loads(head_path.read_text(encoding="utf-8"))
    head["schema_version"] = 999
    head_path.write_text(json.dumps(head), encoding="utf-8")

    with pytest.raises(ValueError, match="readable head revision"):
        store.load("project-001")



class FakePlanner:
    def __init__(self):
        self.plan = make_plan()

    def analyze_topic(self, theme):
        return TopicAnalysis(
            theme, "Объяснить концепцию", "Широкая аудитория",
            "Технологии меняют города", "Доступный", "Кинематографичный", 60,
        )

    def generate_scenarios(self, analysis):
        return self.plan.options


def test_scenario_session_creates_selects_and_restores_project(tmp_path):
    from app.agents.video.scenario_store import ScenarioPlanSession

    session = ScenarioPlanSession(ScenarioPlanStore(tmp_path))
    created, rev1 = session.create("project-002", "Город будущего", FakePlanner())
    selected, rev2 = session.select("project-002", 1)
    restored, current_revision = session.load("project-002")

    assert rev1 == 1
    assert rev2 == 2
    assert current_revision == 2
    assert created.selected_option is None
    assert selected.selected_option.title == "Кинематографичный"
    assert restored == selected


def test_scenario_session_revise_persists_new_revision(tmp_path):
    from app.agents.video.scenario_store import ScenarioPlanSession

    session = ScenarioPlanSession(ScenarioPlanStore(tmp_path))
    original, _ = session.create("project-003", "Город будущего", FakePlanner())
    revised_option = ScenarioOption(
        title="Научная фантастика",
        premise="Город как живая система",
        creative_direction="speculative future",
        audience="Широкая аудитория",
        script="Обновлённый сценарий",
        narration="Обновлённый текст диктора",
        target_duration_seconds=60,
        hook="Что если город думает?",
        key_points=("Архитектура", "Энергия"),
        ending="Будущее начинается сегодня",
    )

    updated, revision = session.revise("project-003", 2, revised_option)
    restored, loaded_revision = session.load("project-003")

    assert revision == loaded_revision == 2
    assert updated.options[2] == revised_option
    assert restored == updated
    assert original.options[2] != revised_option


def test_scenario_session_rejects_duplicate_project_creation(tmp_path):
    from app.agents.video.scenario_store import ScenarioPlanSession

    session = ScenarioPlanSession(ScenarioPlanStore(tmp_path))
    session.create("project-004", "Город будущего", FakePlanner())

    with pytest.raises(RuntimeError, match="revision conflict"):
        session.create("project-004", "Другой проект", FakePlanner())


def test_scenario_session_uses_committed_head_not_orphan_revision_files(tmp_path):
    from app.agents.video.scenario_store import ScenarioPlanSession

    store = ScenarioPlanStore(tmp_path)
    session = ScenarioPlanSession(store)
    original, revision = session.create("project-005", "Город будущего", FakePlanner())
    orphan = tmp_path / "project-005" / "revisions" / "000002.json"
    orphan.parent.mkdir(parents=True, exist_ok=True)
    orphan.write_text(
        json.dumps({
            "schema_version": 1,
            "project_id": "project-005",
            "revision": 2,
            "plan": store._plan_to_dict(make_plan(selected=1)),
        }),
        encoding="utf-8",
    )

    restored, current = session.load("project-005")

    assert revision == current == 1
    assert restored == original


def test_scenario_loop_ollama_contract_to_persisted_user_selection(tmp_path):
    from app.agents.video.ollama_planner import OllamaScenarioPlanner
    from app.agents.video.scenario_store import ScenarioPlanSession

    analysis = {
        "theme": "Город будущего",
        "objective": "Показать развитие города",
        "audience": "Широкая аудитория",
        "key_message": "Город развивается вместе с людьми",
        "tone": "Вдохновляющий",
        "visual_style": "Кинематографичный",
        "suggested_duration_seconds": 60,
    }
    def option(title, direction):
        return {
            "title": title,
            "premise": f"Идея: {title}",
            "creative_direction": direction,
            "audience": "Широкая аудитория",
            "hook": "Представьте город будущего",
            "script": f"Полный сценарий: {title}. Развитие истории и финал.",
            "narration": f"Полный дикторский текст: {title}.",
            "key_points": ["Архитектура", "Люди"],
            "ending": "Будущее создаётся сегодня",
            "target_duration_seconds": 60,
            "music_mood": "cinematic",
        }
    class OllamaContractClient:
        def __init__(self):
            self.responses = [
                analysis,
                {"options": [
                    option("Документальный", "documentary"),
                    option("История героя", "character journey"),
                    option("Инфографика", "motion graphics"),
                ]},
            ]
        def chat_with_tools(self, model, messages, **kwargs):
            return {"message": {"content": json.dumps(self.responses.pop(0), ensure_ascii=False)}}

    session = ScenarioPlanSession(ScenarioPlanStore(tmp_path))
    planner = OllamaScenarioPlanner("qwen3.5:4b", client=OllamaContractClient())
    created, revision = session.create("project-006", "Город будущего", planner)
    selected, selected_revision = session.select("project-006", 2)
    restored, restored_revision = session.load("project-006")

    assert revision == 1
    assert selected_revision == restored_revision == 2
    assert len(created.options) == 3
    assert all(not scenario.has_storyboard for scenario in created.options)
    assert restored.selected_option.title == "Инфографика"
    assert restored == selected
