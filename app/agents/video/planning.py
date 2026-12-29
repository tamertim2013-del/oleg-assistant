from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Protocol, Sequence

from app.agents.video.duration_policy import validate_video_duration
from app.agents.video.models import SceneSpec, StoryboardVariant


@dataclass(frozen=True, slots=True)
class TopicAnalysis:
    """Editorial brief derived from the user's topic, before scenario writing."""
    theme: str
    objective: str
    audience: str
    key_message: str
    tone: str
    visual_style: str
    suggested_duration_seconds: int

    def __post_init__(self) -> None:
        required = ("theme", "objective", "audience", "key_message", "tone", "visual_style")
        if any(not isinstance(getattr(self, field), str) or not getattr(self, field).strip() for field in required):
            raise ValueError("topic analysis is missing a required text field")
        validate_video_duration(self.suggested_duration_seconds)


@dataclass(frozen=True, slots=True)
class ScenarioOption:
    """A complete narrative concept. Shot-by-shot storyboard is deliberately separate."""
    title: str
    premise: str
    creative_direction: str
    audience: str
    script: str
    narration: str
    target_duration_seconds: int
    hook: str = ""
    key_points: tuple[str, ...] = ()
    ending: str = ""
    music_direction: str = ""
    sound_design: str = ""
    music_mood: str = "off"
    # Optional compatibility slot for a storyboard produced by the next stage.
    scenes: tuple[SceneSpec, ...] = ()

    def __post_init__(self) -> None:
        required = (self.title, self.premise, self.creative_direction, self.audience, self.script, self.narration)
        if any(not isinstance(value, str) or not value.strip() for value in required):
            raise ValueError("scenario concept fields and complete script/narration must not be empty")
        if not isinstance(self.key_points, tuple) or any(not isinstance(item, str) or not item.strip() for item in self.key_points):
            raise ValueError("scenario key_points must be a tuple of non-empty strings")
        if len(self.key_points) > 20:
            raise ValueError("scenario key_points cannot exceed 20 items")
        validate_video_duration(self.target_duration_seconds)
        if self.music_mood not in {"off", "calm", "bright", "pulse", "cinematic"}:
            raise ValueError("scenario music_mood must be off, calm, bright, pulse or cinematic")
        if self.scenes and not all(isinstance(scene, SceneSpec) for scene in self.scenes):
            raise ValueError("scenario scenes must contain SceneSpec values")

    @property
    def duration_seconds(self) -> float:
        return float(self.target_duration_seconds)

    @property
    def has_storyboard(self) -> bool:
        return bool(self.scenes)

    def to_storyboard_variant(self) -> StoryboardVariant:
        """Convert only after the dedicated storyboard stage has supplied scenes."""
        if not self.scenes:
            raise ValueError("storyboard has not been generated for this scenario")
        return StoryboardVariant(
            title=self.title,
            creative_direction=self.creative_direction,
            audience=self.audience,
            target_duration_seconds=round(sum(scene.duration_seconds for scene in self.scenes)),
            scenes=self.scenes,
            music_mood=self.music_mood,
        )


@dataclass(frozen=True, slots=True)
class TopicScenarioPlan:
    analysis: TopicAnalysis
    options: tuple[ScenarioOption, ...]
    selected_option_index: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.options, tuple):
            raise ValueError("scenario options must be an immutable tuple")
        validate_scenario_options(self.options)
        if self.selected_option_index is not None and (
            not isinstance(self.selected_option_index, int)
            or isinstance(self.selected_option_index, bool)
            or not 0 <= self.selected_option_index < len(self.options)
        ):
            raise ValueError("selected scenario index is outside the available options")

    @property
    def selected_option(self) -> ScenarioOption | None:
        if self.selected_option_index is None:
            return None
        return self.options[self.selected_option_index]


def select_scenario_option(plan: TopicScenarioPlan, option_index: int) -> TopicScenarioPlan:
    """Return a new plan with the user's chosen concept recorded."""
    if not isinstance(plan, TopicScenarioPlan):
        raise TypeError("plan must be a TopicScenarioPlan")
    if not isinstance(option_index, int) or isinstance(option_index, bool):
        raise TypeError("option_index must be an integer")
    if not 0 <= option_index < len(plan.options):
        raise IndexError("selected scenario does not exist")
    return replace(plan, selected_option_index=option_index)


def revise_scenario_option(
    plan: TopicScenarioPlan,
    option_index: int,
    revised_option: ScenarioOption,
) -> TopicScenarioPlan:
    """Replace one concept immutably while preserving selection when possible."""
    if not isinstance(plan, TopicScenarioPlan):
        raise TypeError("plan must be a TopicScenarioPlan")
    if not isinstance(option_index, int) or isinstance(option_index, bool):
        raise TypeError("option_index must be an integer")
    if not 0 <= option_index < len(plan.options):
        raise IndexError("scenario to revise does not exist")
    if not isinstance(revised_option, ScenarioOption):
        raise TypeError("revised_option must be a ScenarioOption")
    options = list(plan.options)
    options[option_index] = revised_option
    return replace(plan, options=tuple(options))


class ScenarioPlanner(Protocol):
    """Provider contract for topic analysis and narrative concepts, not storyboards."""

    def analyze_topic(self, theme: str) -> TopicAnalysis: ...

    def generate_scenarios(self, analysis: TopicAnalysis) -> Sequence[ScenarioOption]: ...


def validate_scenario_options(options: Sequence[ScenarioOption], minimum: int = 3) -> None:
    if not isinstance(options, Sequence) or isinstance(options, (str, bytes)):
        raise ValueError("scenario options must be a sequence")
    if len(options) < minimum:
        raise ValueError(f"at least {minimum} scenario options are required")
    if not all(isinstance(option, ScenarioOption) for option in options):
        raise ValueError("every scenario option must be a ScenarioOption")
    directions = [option.creative_direction.strip().casefold() for option in options]
    if len(set(directions)) != len(directions):
        raise ValueError("scenario creative directions must be meaningfully distinct")
    titles = [option.title.strip().casefold() for option in options]
    if len(set(titles)) != len(titles):
        raise ValueError("scenario titles must be unique")


def create_topic_scenario_plan(theme: str, planner: ScenarioPlanner) -> TopicScenarioPlan:
    """Accept only a topic; return analysis and three narrative concepts, without storyboards."""
    if not isinstance(theme, str) or not theme.strip():
        raise ValueError("video topic must not be empty")
    if not callable(getattr(planner, "analyze_topic", None)) or not callable(getattr(planner, "generate_scenarios", None)):
        raise TypeError("planner must implement analyze_topic and generate_scenarios")
    normalized_theme = theme.strip()
    analysis = planner.analyze_topic(normalized_theme)
    if not isinstance(analysis, TopicAnalysis):
        raise ValueError("planner returned an invalid topic analysis")
    if analysis.theme.strip().casefold() != normalized_theme.casefold():
        raise ValueError("planner analysis theme does not match the user's topic")
    options = tuple(planner.generate_scenarios(analysis))
    validate_scenario_options(options)
    return TopicScenarioPlan(analysis=analysis, options=options[:3])
