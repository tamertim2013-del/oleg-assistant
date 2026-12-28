from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Protocol

from app.agents.video.models import VideoProject


SUPPORTED_AUDIO_SUFFIXES = {".wav", ".mp3", ".m4a", ".aac", ".ogg"}


class VoiceoverProvider(Protocol):
    """TTS adapter contract; implementations own model/runtime credentials."""

    def synthesize(
        self,
        text: str,
        output_path: Path,
        *,
        voice_name: str,
        language: str,
    ) -> Path: ...


def generate_voiceover_assets(
    project: VideoProject,
    provider: VoiceoverProvider,
    output_dir: Path,
) -> dict[str, Path]:
    """Generate one narration asset per scene and a verifiable manifest.

    The provider must write audio locally. This function validates the returned
    files and prevents paths escaping the selected project directory. It does
    not claim audio/video synchronization or final MP4 rendering.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    audio_dir = output_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    root = output_dir.resolve()
    assets: dict[str, Path] = {}
    manifest_scenes: list[dict[str, object]] = []
    cursor = 0.0

    for index, scene in enumerate(project.selected_variant.scenes, start=1):
        expected = audio_dir / f"scene_{index:03d}.wav"
        result = provider.synthesize(
            scene.narration.strip(),
            expected,
            voice_name=project.voice_name,
            language=project.language,
        )
        audio_path = Path(result).resolve()
        try:
            relative = audio_path.relative_to(root)
        except ValueError as exc:
            raise ValueError(f"voiceover provider returned a path outside project: {result}") from exc
        if not audio_path.is_file() or audio_path.stat().st_size <= 0:
            raise FileNotFoundError(f"voiceover provider did not create a non-empty file: {result}")
        if audio_path.suffix.lower() not in SUPPORTED_AUDIO_SUFFIXES:
            raise ValueError(f"unsupported voiceover format: {audio_path.suffix}")
        digest = hashlib.sha256(audio_path.read_bytes()).hexdigest()
        assets[f"scene_{index:03d}"] = audio_path
        manifest_scenes.append({
            "scene_index": index,
            "scene_title": scene.title,
            "text": scene.narration.strip(),
            "start_seconds": round(cursor, 3),
            "storyboard_duration_seconds": scene.duration_seconds,
            "audio_path": relative.as_posix(),
            "sha256": digest,
            "audio_status": "generated",
        })
        cursor += scene.duration_seconds

    manifest_path = output_dir / "voiceover_manifest.json"
    manifest_path.write_text(json.dumps({
        "schema_version": 1,
        "project_id": project.project_id,
        "provider": type(provider).__name__,
        "voice_name": project.voice_name,
        "language": project.language,
        "synchronization_status": "not_measured",
        "scenes": manifest_scenes,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    assets["manifest"] = manifest_path
    return assets
