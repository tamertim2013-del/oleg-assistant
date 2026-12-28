"""Typed models for adult-oriented, non-explicit creative projects."""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

class CharacterSource(str, Enum):
    FICTIONAL = "fictional"
    CONSENTED_REFERENCE = "consented_reference"

class VisualFormat(str, Enum):
    LANDSCAPE = "16:9"
    PORTRAIT = "9:16"
    SQUARE = "1:1"

@dataclass(frozen=True)
class CharacterProfile:
    character_id: str
    display_name: str
    age_years: int
    age_verified: bool
    source: CharacterSource = CharacterSource.FICTIONAL
    reference_consent_confirmed: bool = False
    appearance_notes: str = ""

    def __post_init__(self) -> None:
        if not self.character_id.strip() or not self.display_name.strip():
            raise ValueError("character_id and display_name must not be empty")
        if self.age_years < 18:
            raise ValueError("characters must be adults aged 18 or older")
        if not self.age_verified:
            raise ValueError("adult age must be explicitly verified")
        if self.source is CharacterSource.CONSENTED_REFERENCE and not self.reference_consent_confirmed:
            raise ValueError("reference use requires confirmed consent")

@dataclass(frozen=True)
class SceneBrief:
    scene_id: str
    title: str
    setting: str
    mood: str = "editorial"
    wardrobe_notes: str = ""
    lighting_notes: str = "soft studio lighting"
    camera_notes: str = "portrait camera"
    non_explicit: bool = True

    def __post_init__(self) -> None:
        if not self.scene_id.strip() or not self.title.strip() or not self.setting.strip():
            raise ValueError("scene_id, title and setting must not be empty")
        if not self.non_explicit:
            raise ValueError("this studio foundation only supports non-explicit scenes")

@dataclass(frozen=True)
class AdultCreativeProject:
    project_id: str
    title: str
    characters: tuple[CharacterProfile, ...]
    scenes: tuple[SceneBrief, ...]
    output_dir: Path
    visual_format: VisualFormat = VisualFormat.PORTRAIT
    width: int = 1080
    height: int = 1920
    fps: int = 30
    tags: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not self.project_id.strip() or not self.title.strip():
            raise ValueError("project_id and title must not be empty")
        if not self.characters or not self.scenes:
            raise ValueError("at least one adult character and one scene are required")
        if not 1 <= self.width <= 3840 or not 1 <= self.height <= 3840:
            raise ValueError("output dimensions must be between 1 and 3840")
        if self.fps not in {24, 25, 30, 50, 60}:
            raise ValueError("fps must be one of 24, 25, 30, 50 or 60")
