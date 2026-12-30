from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.skills.video_agent.engine import VideoEngine, VideoEngineError


def test_segment_orchestration_resumes_cached_chunks_and_repairs_tampering(tmp_path, monkeypatch):
    engine = VideoEngine.__new__(VideoEngine)
    project = tmp_path / "project"
    project.mkdir()
    (project / "score.json").write_text(json.dumps({"size": [640, 360], "fps": 30, "duration": 305}), encoding="utf-8")
    engine.node = tmp_path / "node.exe"
    engine.ffmpeg_bin = tmp_path / "ffmpeg"
    engine.third_party = tmp_path / "third_party" / "explainer-video" / "skills" / "make"
    engine.film_dir = engine.third_party / "scripts" / "film"
    engine.film_dir.mkdir(parents=True)
    (engine.film_dir / "film.mjs").write_text("renderer source", encoding="utf-8")
    fonts = engine.third_party / "fonts" / "fixture"
    fonts.mkdir(parents=True)
    (fonts / "font.woff2").write_bytes(b"font")
    engine.canvas_cache = tmp_path / "canvas"
    native = engine.canvas_cache / "node_modules" / "@napi-rs" / "canvas"
    native.mkdir(parents=True)
    (native / "index.js").write_text("native package fixture", encoding="utf-8")
    monkeypatch.setenv("OLEG_FFMPEG_VIDEO_ENCODER", "h264_mf")

    rendered_ids = []

    def fake_run(args, timeout=900, env_overrides=None, cancel_event=None):
        command = [str(value) for value in args]
        if command[0] == str(engine.node) and command[1:] == ["--version"]:
            return {"returncode": 0, "output": "v26.0.0"}
        if command[0].endswith("ffmpeg.exe") and "-version" in command:
            return {"returncode": 0, "output": "ffmpeg version fixture"}
        if command[0].endswith("ffprobe.exe"):
            target = Path(command[-1])
            name = target.name
            duration = 305 if name == "picture.mp4" else (300 if "0001" in name else 5)
            return {"returncode": 0, "output": json.dumps({
                "format": {"duration": str(duration)},
                "streams": [{"codec_type": "video", "codec_name": "h264", "width": 640, "height": 360, "avg_frame_rate": "30/1"}],
            })}
        if command[0] == str(engine.node) and len(command) > 2 and command[2] == "video":
            segment_arg = next(value for value in command if value.startswith("--segment="))
            segment_id = segment_arg.split("=", 1)[1]
            target = project / "render_segments" / f"{segment_id}.mp4"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((segment_id.encode("ascii") + b"x" * 2048))
            rendered_ids.append(segment_id)
            return {"returncode": 0, "output": "rendered"}
        if command[0].endswith("ffmpeg.exe") and "-f" in command and "concat" in command:
            target = Path(command[-1])
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"assembled" + b"x" * 2048)
            return {"returncode": 0, "output": "assembled"}
        raise AssertionError(f"Unexpected command: {command}")

    engine._run = fake_run
    score = {"size": [640, 360], "fps": 30, "duration": 305}
    first = engine._render_segment_set(project, score, quality="draft", render_env={})
    assert first["rendered_segments"] == 2
    assert first["reused_segments"] == 0
    assert rendered_ids == ["draft-0001", "draft-0002"]

    second = engine._render_segment_set(project, score, quality="draft", render_env={})
    assert second["rendered_segments"] == 0
    assert second["reused_segments"] == 2
    assert rendered_ids == ["draft-0001", "draft-0002"]

    tampered = project / "render_segments" / "draft-0001.mp4"
    tampered.write_bytes(b"tampered but still probeable" + b"x" * 2048)
    third = engine._render_segment_set(project, score, quality="draft", render_env={})
    assert third["rendered_segments"] == 1
    assert third["reused_segments"] == 1
    assert rendered_ids == ["draft-0001", "draft-0002", "draft-0001"]

    (fonts / "font.woff2").write_bytes(b"changed renderer font")
    fourth = engine._render_segment_set(project, score, quality="draft", render_env={})
    assert fourth["rendered_segments"] == 2
    assert fourth["reused_segments"] == 0
    assert rendered_ids[-2:] == ["draft-0001", "draft-0002"]

    # A truncated metadata sidecar must invalidate only its own cached segment.
    corrupted_metadata = project / "render_segments" / "draft-0002.json"
    corrupted_metadata.write_text("{", encoding="utf-8")
    fifth = engine._render_segment_set(project, score, quality="draft", render_env={})
    assert fifth["rendered_segments"] == 1
    assert fifth["reused_segments"] == 1
    assert rendered_ids[-1] == "draft-0002"


@pytest.mark.parametrize("symlink_kind", ["artifact", "directory"])
def test_segment_orchestration_fails_closed_on_symlink_cache_path(tmp_path, monkeypatch, symlink_kind):
    engine = VideoEngine.__new__(VideoEngine)
    project = tmp_path / "project"
    project.mkdir()
    (project / "score.json").write_text(json.dumps({"size": [640, 360], "fps": 30, "duration": 5}), encoding="utf-8")
    engine.node = tmp_path / "node.exe"
    engine.ffmpeg_bin = tmp_path / "ffmpeg"
    engine.third_party = tmp_path / "third_party" / "explainer-video" / "skills" / "make"
    engine.film_dir = engine.third_party / "scripts" / "film"
    engine.film_dir.mkdir(parents=True)
    (engine.film_dir / "film.mjs").write_text("renderer source", encoding="utf-8")
    fonts = engine.third_party / "fonts"
    fonts.mkdir(parents=True)
    (fonts / "font.woff2").write_bytes(b"font")
    engine.canvas_cache = tmp_path / "canvas"
    native = engine.canvas_cache / "node_modules" / "@napi-rs" / "canvas"
    native.mkdir(parents=True)
    (native / "index.js").write_text("native package fixture", encoding="utf-8")
    monkeypatch.setenv("OLEG_FFMPEG_VIDEO_ENCODER", "h264_mf")

    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"preserve this target")
    protected_target = outside
    output_dir = project / "render_segments"
    if symlink_kind == "artifact":
        output_dir.mkdir()
        try:
            (output_dir / "draft-0001.mp4").symlink_to(outside)
        except (OSError, NotImplementedError):
            pytest.skip("file symlinks are unavailable without Windows symlink privilege")
    else:
        outside_dir = tmp_path / "outside-cache"
        outside_dir.mkdir()
        protected_target = outside_dir / "draft-0001.mp4"
        protected_target.write_bytes(b"preserve this target")
        try:
            output_dir.symlink_to(outside_dir, target_is_directory=True)
        except (OSError, NotImplementedError):
            pytest.skip("directory symlinks are unavailable without Windows symlink privilege")

    def fake_run(args, timeout=900, env_overrides=None, cancel_event=None):
        command = [str(value) for value in args]
        if command[0] == str(engine.node) and command[1:] == ["--version"]:
            return {"returncode": 0, "output": "v26.0.0"}
        if command[0].endswith("ffmpeg.exe") and "-version" in command:
            return {"returncode": 0, "output": "ffmpeg version fixture"}
        raise AssertionError(f"Renderer must not run for a symlinked cache path: {command}")

    engine._run = fake_run
    with pytest.raises(VideoEngineError, match="символической ссылкой"):
        engine._render_segment_set(project, {"size": [640, 360], "fps": 30, "duration": 5}, quality="draft", render_env={})
    assert protected_target.read_bytes() == b"preserve this target"


@pytest.mark.parametrize("duration", [float("inf"), float("nan")])
def test_segment_orchestration_rejects_non_finite_timeline_duration(tmp_path, duration):
    engine = VideoEngine.__new__(VideoEngine)
    project = tmp_path / "project"
    project.mkdir()

    with pytest.raises(VideoEngineError, match="конечной и положительной"):
        engine._render_segment_set(
            project,
            {"size": [640, 360], "fps": 30, "duration": duration},
            quality="draft",
            render_env={},
        )



def test_segment_orchestration_resumes_after_partial_render_failure(tmp_path, monkeypatch):
    engine = VideoEngine.__new__(VideoEngine)
    project = tmp_path / "project"
    project.mkdir()
    (project / "score.json").write_text(json.dumps({"size": [640, 360], "fps": 30, "duration": 305}), encoding="utf-8")
    engine.node = tmp_path / "node.exe"
    engine.ffmpeg_bin = tmp_path / "ffmpeg"
    engine.third_party = tmp_path / "third_party" / "explainer-video" / "skills" / "make"
    engine.film_dir = engine.third_party / "scripts" / "film"
    engine.film_dir.mkdir(parents=True)
    (engine.film_dir / "film.mjs").write_text("renderer source", encoding="utf-8")
    fonts = engine.third_party / "fonts"
    fonts.mkdir(parents=True)
    (fonts / "font.woff2").write_bytes(b"font")
    engine.canvas_cache = tmp_path / "canvas"
    native = engine.canvas_cache / "node_modules" / "@napi-rs" / "canvas"
    native.mkdir(parents=True)
    (native / "index.js").write_text("native package fixture", encoding="utf-8")
    monkeypatch.setenv("OLEG_FFMPEG_VIDEO_ENCODER", "h264_mf")

    render_attempts = []
    fail_second_once = True

    def fake_run(args, timeout=900, env_overrides=None, cancel_event=None):
        nonlocal fail_second_once
        command = [str(value) for value in args]
        if command[0] == str(engine.node) and command[1:] == ["--version"]:
            return {"returncode": 0, "output": "v26.0.0"}
        if command[0].endswith("ffmpeg.exe") and "-version" in command:
            return {"returncode": 0, "output": "ffmpeg version fixture"}
        if command[0].endswith("ffprobe.exe"):
            target = Path(command[-1])
            name = target.name
            duration = 305 if name == "picture.mp4" else (300 if "0001" in name else 5)
            return {"returncode": 0, "output": json.dumps({
                "format": {"duration": str(duration)},
                "streams": [{"codec_type": "video", "codec_name": "h264", "width": 640, "height": 360, "avg_frame_rate": "30/1"}],
            })}
        if command[0] == str(engine.node) and len(command) > 2 and command[2] == "video":
            segment_arg = next(value for value in command if value.startswith("--segment="))
            segment_id = segment_arg.split("=", 1)[1]
            render_attempts.append(segment_id)
            if segment_id == "draft-0002" and fail_second_once:
                fail_second_once = False
                return {"returncode": 1, "output": "simulated encoder interruption"}
            target = project / "render_segments" / f"{segment_id}.mp4"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((segment_id.encode("ascii") + b"x" * 2048))
            return {"returncode": 0, "output": "rendered"}
        if command[0].endswith("ffmpeg.exe") and "-f" in command and "concat" in command:
            target = Path(command[-1])
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"assembled" + b"x" * 2048)
            return {"returncode": 0, "output": "assembled"}
        raise AssertionError(f"Unexpected command: {command}")

    engine._run = fake_run
    score = {"size": [640, 360], "fps": 30, "duration": 305}
    with pytest.raises(VideoEngineError, match="Рендер сегмента 2"):
        engine._render_segment_set(project, score, quality="draft", render_env={})

    first_segment = project / "render_segments" / "draft-0001.mp4"
    first_metadata = project / "render_segments" / "draft-0001.json"
    assert first_segment.is_file()
    assert first_metadata.is_file()
    assert render_attempts == ["draft-0001", "draft-0002"]

    resumed = engine._render_segment_set(project, score, quality="draft", render_env={})
    assert resumed["rendered_segments"] == 1
    assert resumed["reused_segments"] == 1
    assert render_attempts == ["draft-0001", "draft-0002", "draft-0002"]
