from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence

from app.agents.video.duration_policy import validate_video_duration
from app.agents.video.models import SceneSpec, StoryboardVariant


@dataclass(frozen=True, slots=True)
class TopicAnalysis:
    theme: str
    objective: str
    audience: str
    key_message: str
    tone: str
    visual_style: str
    suggested_duration_seconds: int

    def __post_init__(self) -> None:
        required = ("theme", "objective", "audience", "key_message", "tone", "visual_style")
        if any(not getattr(self, field).strip() for field in required):
            raise ValueError("topic analysis is missing a required field")
        validate_video_duration(self.suggested_duration_seconds)


@dataclass(frozen=True, slots=True)
class ScenarioOption:
    title: str
    premise: str
    creative_direction: str
    audience: str
    scenes: tuple[SceneSpec, ...]
    music_direction: str = ""
    sound_design: str = ""
    music_mood: str = "off"

    def __post_init__(self) -> None:
        if not all(value.strip() for value in (self.title, self.premise, self.creative_direction, self.audience)):
            raise ValueError("scenario metadata must not be empty")
        if not self.scenes:
            raise ValueError("scenario must include a complete scene-by-scene storyboard")
        if self.music_mood not in {"off", "calm", "bright", "pulse", "cinematic"}:
            raise ValueError("scenario music_mood must be off, calm, bright, pulse or cinematic")
        validate_video_duration(self.duration_seconds)

    @property
    def duration_seconds(self) -> float:
        return sum(scene.duration_seconds for scene in self.scenes)

    def to_storyboard_variant(self) -> StoryboardVariant:
        return StoryboardVariant(
            title=self.title,
            creative_direction=self.creative_direction,
            audience=self.audience,
            target_duration_seconds=round(self.duration_seconds),
            scenes=self.scenes,
            music_mood=self.music_mood,
        )


@dataclass(frozen=True, slots=True)
class TopicScenarioPlan:
    analysis: TopicAnalysis
    options: tuple[ScenarioOption, ...]

    def __post_init__(self) -> None:
        validate_scenario_options(self.options)


class ScenarioPlanner(Protocol):
    """LLM-backed planner contract; providers must return structured options."""

    def analyze_topic(self, theme: str) -> TopicAnalysis: ...

    def generate_scenarios(self, analysis: TopicAnalysis) -> Sequence[ScenarioOption]: ...


def validate_scenario_options(options: Sequence[ScenarioOption], minimum: int = 3) -> None:
    if len(options) < minimum:
        raise ValueError(f"at least {minimum} scenario options are required")
    directions = [option.creative_direction.strip().casefold() for option in options]
    if len(set(directions)) != len(directions):
        raise ValueError("scenario creative directions must be meaningfully distinct")
    titles = [option.title.strip().casefold() for option in options]
    if len(set(titles)) != len(titles):
        raise ValueError("scenario titles must be unique")


def create_topic_scenario_plan(theme: str, planner: ScenarioPlanner) -> TopicScenarioPlan:
    """Accept a topic only; planning and alternatives are delegated to the agent."""
    if not theme.strip():
        raise ValueError("video topic must not be empty")
    analysis = planner.analyze_topic(theme.strip())
    if analysis.theme.strip().casefold() != theme.strip().casefold():
        raise ValueError("planner analysis theme does not match the user's topic")
    options = tuple(planner.generate_scenarios(analysis))
    validate_scenario_options(options)
    return TopicScenarioPlan(analysis=analysis, options=options[:3])
