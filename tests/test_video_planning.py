import pytest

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
        script=f"Complete script for {title}.",
        narration=f"Complete narration for {title}.",
        target_duration_seconds=60,
        hook="Opening hook",
        key_points=("Point one", "Point two"),
        ending="Closing thought",
    )


def test_topic_only_planning_returns_three_complete_distinct_scenario_concepts():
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
    assert all(option.script and option.narration for option in plan.options)
    assert all(not option.has_storyboard for option in plan.options)
    assert plan.options[0].duration_seconds == 60


def test_planner_rejects_duplicate_creative_directions():
    with pytest.raises(ValueError, match="distinct"):
        validate_scenario_options((
            make_option("One", "documentary"),
            make_option("Two", "documentary"),
            make_option("Three", "explainer"),
        ))


def test_topic_only_planning_rejects_blank_theme_and_invalid_planner():
    with pytest.raises(ValueError, match="topic"):
        create_topic_scenario_plan("  ", object())
    with pytest.raises(TypeError, match="planner"):
        create_topic_scenario_plan("A valid topic", object())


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


def test_scenario_requires_complete_script_and_valid_duration():
    with pytest.raises(ValueError, match="script"):
        ScenarioOption("Title", "Premise", "documentary", "General", "", "Voice", 60)
    with pytest.raises(ValueError):
        make_option("Bad duration", "documentary").__class__(
            "Bad duration", "Premise", "documentary", "General",
            "Script", "Narration", 4
        )


def test_storyboard_conversion_is_blocked_until_storyboard_stage():
    option = make_option("Documentary", "documentary")
    assert not option.has_storyboard
    with pytest.raises(ValueError, match="storyboard has not been generated"):
        option.to_storyboard_variant()


def test_scenario_music_mood_defaults_to_off_and_rejects_unknown_values():
    assert make_option("Default", "documentary").music_mood == "off"
    with pytest.raises(ValueError, match="music_mood"):
        ScenarioOption(
            "Invalid mood", "A concept", "documentary", "General",
            "Complete script", "Complete narration", 60, music_mood="heavy-metal"
        )
