import pytest

from app.agents.video.models import SceneSpec
from app.agents.video.planning import (
    ScenarioOption,
    TopicAnalysis,
    create_topic_scenario_plan,
    validate_scenario_options,
)


def make_option(title, direction):
    return ScenarioOption(
        title=title,
        premise=f"Concept {title}",
        creative_direction=direction,
        audience="General",
        scenes=(SceneSpec("Opening", "A city skyline", "The story begins.", 5),),
    )


def test_topic_only_planning_returns_three_distinct_storyboards():
    class FakePlanner:
        def analyze_topic(self, theme):
            return TopicAnalysis(theme, "Explain", "General", "Main idea", "Clear", "Motion design", 60)

        def generate_scenarios(self, analysis):
            return (
                make_option("Documentary", "documentary"),
                make_option("Cinematic", "cinematic"),
                make_option("Explainer", "motion graphics"),
            )

    plan = create_topic_scenario_plan("AI in construction", FakePlanner())
    assert len(plan.options) == 3
    assert all(option.scenes for option in plan.options)
    assert plan.options[0].to_storyboard_variant().music_mood == "off"


def test_planner_rejects_duplicate_creative_directions():
    with pytest.raises(ValueError, match="distinct"):
        validate_scenario_options((
            make_option("One", "documentary"),
            make_option("Two", "documentary"),
            make_option("Three", "explainer"),
        ))


def test_topic_only_planning_rejects_blank_theme():
    with pytest.raises(ValueError, match="topic"):
        create_topic_scenario_plan("  ", object())


def test_topic_planner_returns_exactly_three_choices_when_provider_returns_more():
    class FakePlanner:
        def analyze_topic(self, theme):
            return TopicAnalysis(theme, "Explain", "General", "Main idea", "Clear", "Motion design", 60)

        def generate_scenarios(self, analysis):
            return (
                make_option("Documentary", "documentary"),
                make_option("Cinematic", "cinematic"),
                make_option("Explainer", "motion graphics"),
                make_option("Experimental", "experimental collage"),
            )

    plan = create_topic_scenario_plan("A new topic", FakePlanner())
    assert len(plan.options) == 3


def test_scenario_music_mood_defaults_to_off_and_rejects_unknown_values():
    assert make_option("Default", "documentary").music_mood == "off"
    with pytest.raises(ValueError, match="music_mood"):
        ScenarioOption(
            title="Invalid mood",
            premise="A concept",
            creative_direction="documentary",
            audience="General",
            scenes=(SceneSpec("Opening", "A city skyline", "The story begins.", 5),),
            music_mood="heavy-metal",
        )
