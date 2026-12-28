"""Conservative metadata and consent gates for the studio."""
from .models import AdultCreativeProject, CharacterSource

class ContentPolicyError(ValueError):
    """Raised when a project is outside the studio's supported content scope."""

def validate_project(project: AdultCreativeProject) -> None:
    """Validate declared adult status, consent and non-explicit scene scope.

    This metadata gate is not a semantic classifier. Providers and future
    visual-review components must apply their own policies as well.
    """
    if not project.characters or not project.scenes:
        raise ContentPolicyError("A project requires adult characters and at least one scene.")
    for character in project.characters:
        if character.age_years < 18 or not character.age_verified:
            raise ContentPolicyError(f"Character {character.character_id!r} is not verified as an adult.")
        if character.source is CharacterSource.CONSENTED_REFERENCE and not character.reference_consent_confirmed:
            raise ContentPolicyError(f"Character {character.character_id!r} has no confirmed reference consent.")
    for scene in project.scenes:
        if not scene.non_explicit:
            raise ContentPolicyError(f"Scene {scene.scene_id!r} is outside the supported non-explicit scope.")
