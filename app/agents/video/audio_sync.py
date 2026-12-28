from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Protocol


class AudioDurationProbe(Protocol):
    """Reads the playable duration of an audio file in seconds."""

    def duration_seconds(self, audio_path: Path) -> float: ...


class PyAVAudioDurationProbe:
    """Optional PyAV-backed duration reader; imports PyAV only when used."""

    def duration_seconds(self, audio_path: Path) -> float:
        try:
            import av
        except ImportError as exc:
            raise RuntimeError("Audio duration probing requires the optional 'voice' dependencies (PyAV)") from exc

        with av.open(str(audio_path)) as container:
            if container.duration is not None:
                seconds = float(container.duration) / float(av.time_base)
                if math.isfinite(seconds) and seconds > 0:
                    return seconds
            durations: list[float] = []
            for stream in container.streams.audio:
                if stream.duration is not None and stream.time_base is not None:
                    durations.append(float(stream.duration * stream.time_base))
            if durations:
                return max(durations)
        raise ValueError(f"audio duration is unavailable: {audio_path}")


def measure_voiceover_synchronization(
    manifest_path: Path,
    probe: AudioDurationProbe,
    *,
    tolerance_seconds: float = 0.75,
) -> dict[str, object]:
    """Measure scene narration durations and annotate the manifest.

    This is a quality-control report only: it never stretches, trims, or shifts
    audio. A scene outside tolerance is flagged for review rather than silently
    altering the user's narration.
    """
    if not math.isfinite(tolerance_seconds) or tolerance_seconds < 0:
        raise ValueError("tolerance_seconds must be a finite non-negative number")
    path = Path(manifest_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    scenes = data.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("voiceover manifest must contain a non-empty scenes list")

    results: list[dict[str, object]] = []
    needs_review = False
    for scene in scenes:
        relative = Path(str(scene.get("audio_path", "")))
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("voiceover manifest contains an unsafe audio path")
        audio_path = (path.parent / relative).resolve()
        try:
            audio_path.relative_to(path.parent)
        except ValueError as exc:
            raise ValueError("voiceover audio path escapes the project directory") from exc
        if not audio_path.is_file() or audio_path.stat().st_size <= 0:
            raise FileNotFoundError(f"voiceover asset is missing or empty: {audio_path}")

        measured = float(probe.duration_seconds(audio_path))
        expected = float(scene["storyboard_duration_seconds"])
        if not math.isfinite(measured) or measured <= 0:
            raise ValueError(f"invalid measured audio duration for {audio_path}")
        delta = round(measured - expected, 3)
        status = "within_tolerance" if abs(delta) <= tolerance_seconds else "review_required"
        needs_review = needs_review or status == "review_required"
        scene["measured_audio_duration_seconds"] = round(measured, 3)
        scene["duration_delta_seconds"] = delta
        scene["synchronization_status"] = status
        results.append({
            "scene_index": scene.get("scene_index"),
            "measured_audio_duration_seconds": round(measured, 3),
            "storyboard_duration_seconds": expected,
            "duration_delta_seconds": delta,
            "status": status,
        })

    overall = "review_required" if needs_review else "within_tolerance"
    data["synchronization_status"] = overall
    data["synchronization_tolerance_seconds"] = tolerance_seconds
    data["synchronization_measurement"] = "duration_only_no_audio_editing"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "status": overall,
        "tolerance_seconds": tolerance_seconds,
        "measurement": "duration_only_no_audio_editing",
        "scenes": results,
    }
