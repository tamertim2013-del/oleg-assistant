from __future__ import annotations

import ast
from pathlib import Path

import pytest

from app.skills.video_agent.engine import VideoEngineError, _validate_video_output_metadata


ENGINE_PATH = Path(__file__).resolve().parents[1] / "app" / "skills" / "video_agent" / "engine.py"


def test_video_engine_has_no_shadowed_duplicate_methods() -> None:
    tree = ast.parse(ENGINE_PATH.read_text(encoding="utf-8"))
    engine = next(
        node for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "VideoEngine"
    )
    names = [node.name for node in engine.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    duplicates = sorted({name for name in names if names.count(name) > 1})

    assert duplicates == []


def test_selected_scenario_validator_remains_a_static_method() -> None:
    tree = ast.parse(ENGINE_PATH.read_text(encoding="utf-8"))
    engine = next(
        node for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "VideoEngine"
    )
    method = next(
        node for node in engine.body
        if isinstance(node, ast.FunctionDef) and node.name == "_require_selected_scenario"
    )

    assert any(isinstance(item, ast.Name) and item.id == "staticmethod" for item in method.decorator_list)


def _probe(path: Path, *, width: int = 1280, height: int = 720, fps: str = "24/1", duration: str = "5.0"):
    path.write_bytes(b"x" * 4096)
    return {
        "format": {"duration": duration, "size": str(path.stat().st_size)},
        "streams": [{
            "codec_type": "video",
            "codec_name": "h264",
            "width": width,
            "height": height,
            "avg_frame_rate": fps,
        }],
    }


def test_final_mp4_metadata_matches_requested_profile(tmp_path: Path) -> None:
    video = tmp_path / "final.mp4"
    metadata = _probe(video)

    result = _validate_video_output_metadata(
        metadata,
        {"size": [1280, 720], "fps": 24, "duration": 5.0},
        video,
    )

    assert result["resolution"] == "1280x720"
    assert result["fps"] == 24
    assert result["video_codec"] == "h264"
    assert result["duration_seconds"] == 5.0
    assert result["file_size_bytes"] == 4096


@pytest.mark.parametrize(
    "probe_kwargs",
    [
        {"width": 1920, "height": 1080},
        {"fps": "30/1"},
        {"duration": "8.0"},
    ],
)
def test_final_mp4_metadata_uses_resolved_voice_duration_when_score_duration_is_missing(tmp_path: Path) -> None:
    video = tmp_path / "voice-duration.mp4"
    metadata = _probe(video)

    result = _validate_video_output_metadata(
        metadata,
        {"size": [1280, 720], "fps": 24, "duration": 0},
        video,
        expected_duration=5.0,
    )

    assert result["duration_seconds"] == 5.0


def test_final_mp4_metadata_rejects_profile_mismatch(tmp_path: Path, probe_kwargs: dict) -> None:
    video = tmp_path / "wrong.mp4"
    metadata = _probe(video, **probe_kwargs)

    with pytest.raises(VideoEngineError, match="не совпадают"):
        _validate_video_output_metadata(
            metadata,
            {"size": [1280, 720], "fps": 24, "duration": 5.0},
            video,
        )


def test_final_mp4_metadata_rejects_file_size_tampering(tmp_path: Path) -> None:
    video = tmp_path / "tampered.mp4"
    metadata = _probe(video)
    metadata["format"]["size"] = "4095"

    with pytest.raises(VideoEngineError, match="не совпадают"):
        _validate_video_output_metadata(
            metadata,
            {"size": [1280, 720], "fps": 24, "duration": 5.0},
            video,
        )
