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

    with pytest.raises(ValueError, match="head record is corrupt"):
        store.load("project-001")
