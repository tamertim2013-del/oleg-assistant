from pathlib import Path
import os
import json
import wave
import pytest

from app.core.security import SecurityManager
from app.skills.video_agent.engine import (
    VideoEngine, VideoEngineError, _clear_stale_subtitle_artifact, _validate_narration_artifacts, _validate_subtitle_artifact, _validate_final_audio_stream, _score_captions_enabled, _score_dimensions, _score_has_sound_cues,
)
from app.skills.video_agent.voice_pipeline import _norm


def make_engine(tmp_path: Path) -> VideoEngine:
    project_root = Path(__file__).resolve().parents[1]
    return VideoEngine(tmp_path / "workspace", tmp_path / "data", project_root)


def test_video_project_scaffold_is_local_and_complete(tmp_path):
    engine = make_engine(tmp_path)
    result = engine.create_project(
        "Объясняющий ролик", narration="Первая строка.\nВторая строка.",
        aspect_ratio="9:16", target_duration=25,
    )
    project = Path(result["project_path"])
    score = json.loads((project / "score.json").read_text(encoding="utf-8"))
    assert result["success"] is True
    assert project.parent == engine.projects_dir
    assert [line["text"] for line in score["lines"]] == ["Первая строка.", "Вторая строка."]
    assert score["size"] == "9:16"
    assert score["duration"] == 25.0
    assert (project / "film.mjs").is_file()
    assert (project / "sound.mjs").is_file()
    assert (project / "PROJECT.md").is_file()


def test_video_project_without_narration_has_fixed_duration(tmp_path):
    engine = make_engine(tmp_path)
    result = engine.create_project("Без диктора", narration="", target_duration=12)
    score = json.loads((Path(result["project_path"]) / "score.json").read_text(encoding="utf-8"))
    assert score["lines"] == []
    assert score["duration"] == 12.0
    assert score["captions"] is False


def test_video_project_rejects_invalid_format_and_duration(tmp_path):
    engine = make_engine(tmp_path)
    with pytest.raises(VideoEngineError):
        engine.create_project("Bad format", aspect_ratio="5:4")
    with pytest.raises(VideoEngineError):
        engine.create_project("Bad duration", target_duration=0)


def test_video_project_path_cannot_escape_workspace(tmp_path):
    engine = make_engine(tmp_path)
    with pytest.raises(VideoEngineError):
        engine.inspect_project("..\\outside")
    with pytest.raises(VideoEngineError):
        engine.inspect_project(str(tmp_path / "outside"))


def test_russian_word_normalization_for_voice_alignment():
    assert _norm("Привет!") == "привет"
    assert _norm("видео") == "видео"


def test_video_subprocess_uses_utf8_for_russian_diagnostics(tmp_path):
    engine = make_engine(tmp_path)
    env = engine._env()
    assert env["PYTHONUTF8"] == "1"
    assert env["PYTHONIOENCODING"] == "utf-8"


def test_new_tool_security_policies_are_explicit():
    assert SecurityManager.TOOL_POLICIES["desktop_observe"]["risk"] == "sensitive"
    assert SecurityManager.TOOL_POLICIES["desktop_act"]["risk"] == "dangerous"
    assert SecurityManager.TOOL_POLICIES["create_explainer_video_project"]["risk"] == "sensitive"
    assert SecurityManager.TOOL_POLICIES["write_explainer_video_project_file"]["risk"] == "sensitive"
    assert SecurityManager.TOOL_POLICIES["render_explainer_video"]["risk"] == "dangerous"
    assert SecurityManager.TOOL_POLICIES["plan_first_render_video"]["risk"] == "sensitive"
    assert SecurityManager.TOOL_POLICIES["select_first_render_video_scenario"]["risk"] == "sensitive"
    assert SecurityManager.TOOL_POLICIES["run_first_render_video_job"]["risk"] == "dangerous"
    assert SecurityManager.TOOL_POLICIES["list_explainer_video_styles"]["risk"] == "safe"
    assert SecurityManager.TOOL_POLICIES["install_explainer_video_style_pack"]["risk"] == "dangerous"
    assert SecurityManager.TOOL_POLICIES["remove_explainer_video_style_pack"]["risk"] == "dangerous"
    assert SecurityManager.TOOL_POLICIES["configure_explainer_video_output"]["risk"] == "sensitive"


def test_video_render_without_narration_allows_video_only_output(tmp_path, monkeypatch):
    engine = make_engine(tmp_path)
    created = engine.create_project("Silent render", narration="", target_duration=5)
    engine.configure_output_settings(
        created["project_id"], aspect_ratio="16:9", resolution="1080p", fps=30,
        quality_preset="maximum",
    )
    project = Path(created["project_path"])
    (project / "look").mkdir()
    (project / "look" / "picture.mp4").write_bytes(b"picture" * 1024)
    monkeypatch.setattr(engine, "status", lambda: {"checks": {key: True for key in ("source_repo", "node26", "ffmpeg", "ffprobe", "canvas", "ffmpeg_encoder_patch", "caption_disable_patch")}})
    calls = []
    render_envs = []

    def fake_run(args, timeout=900, env_overrides=None, cancel_event=None):
        if env_overrides is not None:
            render_envs.append(dict(env_overrides))
        command = [str(part) for part in args]
        calls.append(command)
        if any(part.endswith("mix.mjs") for part in command):
            return {"returncode": 1, "output": "-70 LUFS, true peak -Infinity dB, 0 sounds"}
        if "-an" in command:
            Path(command[-1]).write_bytes(b"video-only" * 512)
        elif "-frames:v" in command:
            Path(command[-1]).write_bytes(b"poster" * 64)
        if any(part.endswith("ffprobe.exe") for part in command):
            return {"returncode": 0, "output": json.dumps({
                "format": {"duration": "5.0", "size": "5120"},
                "streams": [{"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080, "avg_frame_rate": "30/1"}],
            })}
        return {"returncode": 0, "output": ""}

    monkeypatch.setattr(engine, "_run", fake_run)

    def fake_segment_set(project_root, score, *, quality, render_env, progress_callback=None, cancel_event=None):
        render_envs.append(dict(render_env))
        return {
            "path": str(project / "look" / "picture.mp4"),
            "segments": [{"index": 1, "path": str(project / "look" / "picture.mp4"), "reused": False}],
            "rendered_segments": 1,
            "reused_segments": 0,
            "output": f"mocked {quality} segment assembly",
        }

    monkeypatch.setattr(engine, "_render_segment_set", fake_segment_set)
    result = engine.render_project(created["project_id"], quality="final", generate_voice=False)

    assert result["success"] is True
    assert result["quality"] == "final"
    assert result["quality_check_passed"] is True
    assert result["audio"] is False
    assert result["quality_preset"] == "maximum"
    assert Path(result["video_path"]).is_file()
    assert any("-an" in command for command in calls)
    assert render_envs and all(item["OLEG_VIDEO_QUALITY_PRESET"] == "maximum" for item in render_envs)
    final_probe = next(
        command for command in calls
        if any(part.endswith("ffprobe.exe") for part in command)
        and command[-1] == result["video_path"]
    )
    probe_fields = final_probe[final_probe.index("-show_entries") + 1]
    assert "duration,sample_rate,channels" in probe_fields


def test_inspect_project_exposes_segment_plan_and_stage_journal(tmp_path):
    from app.skills.video_agent.render_checkpoint import RenderCheckpointStore

    engine = make_engine(tmp_path)
    created = engine.create_project("Progress inspection", narration="", target_duration=305)
    project = Path(created["project_path"])
    plan = json.loads((project / "render_plan.json").read_text(encoding="utf-8"))
    plan["executions"] = {
        "draft": {
            "status": "running",
            "segments": {"1": {"status": "completed"}, "2": {"status": "running"}},
        },
    }
    (project / "render_plan.json").write_text(json.dumps(plan), encoding="utf-8")
    checkpoint = RenderCheckpointStore(project)
    checkpoint.start("draft")
    checkpoint.mark("draft", "running", segment_count=2)

    inspected = engine.inspect_project(created["project_id"])
    assert inspected["render_plan"]["executions"]["draft"]["segments"]["2"]["status"] == "running"
    assert inspected["render_state"]["status"] == "running"
    assert inspected["render_state"]["stages"]["draft"]["segment_count"] == 2
    assert inspected["render_progress_error"] is None


def test_video_project_file_writer_is_allowlisted_and_confined(tmp_path):
    engine = make_engine(tmp_path)
    created = engine.create_project("Safe project", narration="")
    project_id = created["project_id"]
    result = engine.write_project_file(project_id, "idea.md", "Original visual concept")
    assert result["success"] is True
    assert (Path(created["project_path"]) / "idea.md").read_text(encoding="utf-8") == "Original visual concept"
    with pytest.raises(VideoEngineError):
        engine.write_project_file(project_id, "../../outside.txt", "no")
    with pytest.raises(VideoEngineError):
        engine.write_project_file(project_id, "score.json", "not json")



def test_video_encoder_prefers_lgpl_media_foundation_when_both_are_available(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from app.skills.video_agent import engine as video_engine_module

    engine = make_engine(tmp_path)
    captured = {}

    def fake_run(*args, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace(
            returncode=0,
            stdout=chr(10).join([
                " V....D libx264 H.264 encoder ",
                " V....D h264_mf H264 via MediaFoundation ",
            ]),
            stderr="",
        )

    monkeypatch.setattr(video_engine_module.subprocess, "run", fake_run)
    assert engine._video_encoder() == "h264_mf"
    assert str(engine.ffmpeg_bin) in captured["env"]["PATH"].split(os.pathsep)[0]

def test_video_encoder_uses_media_foundation_for_lgpl_build(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from app.skills.video_agent import engine as video_engine_module

    engine = make_engine(tmp_path)
    monkeypatch.setattr(
        video_engine_module.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=" V....D h264_mf H264 via MediaFoundation ", stderr=""),
    )
    assert engine._video_encoder() == "h264_mf"


def test_video_encoder_can_be_overridden_without_probe(tmp_path, monkeypatch):
    from app.skills.video_agent import engine as video_engine_module

    engine = make_engine(tmp_path)
    monkeypatch.setenv("OLEG_FFMPEG_VIDEO_ENCODER", "h264_mf")
    monkeypatch.setattr(video_engine_module.subprocess, "run", lambda *args, **kwargs: pytest.fail("probe should not run"))
    assert engine._env()["FFMPEG_VIDEO_ENCODER"] == "h264_mf"



def test_primary_engine_applies_social_dimensions_and_fps(tmp_path):
    engine = make_engine(tmp_path)
    created = engine.create_project("Output profile", narration="", target_duration=5)
    result = engine.configure_output_settings(
        created["project_id"],
        aspect_ratio="4:5",
        resolution="1080p",
        fps=50,
        quality_preset="maximum",
    )
    score = json.loads((Path(created["project_path"]) / "score.json").read_text(encoding="utf-8"))
    assert score["size"] == [1080, 1350]
    assert score["fps"] == 50
    assert result["applied_to_renderer"] == ["dimensions", "fps", "mp4_container"]
    assert result["scheduled_for_render"] == ["quality_preset"]
    assert result["output_settings"]["quality_preset"] == "maximum"
    assert result["pending_renderer_controls"] == []
    assert score["oleg_output"]["quality_preset_configured"] is True
    assert score["oleg_output"]["quality_preset_applied"] is False


def test_primary_engine_applies_custom_dimensions(tmp_path):
    engine = make_engine(tmp_path)
    created = engine.create_project("Custom output", narration="", target_duration=5)
    result = engine.configure_output_settings(
        created["project_id"],
        aspect_ratio="custom",
        resolution="custom",
        fps=24,
        custom_width=1600,
        custom_height=900,
    )
    score = json.loads((Path(created["project_path"]) / "score.json").read_text(encoding="utf-8"))
    assert score["size"] == [1600, 900]
    assert score["fps"] == 24
    assert result["output_settings"]["width"] == 1600


def test_primary_engine_rejects_unimplemented_containers_without_mutating_project(tmp_path):
    engine = make_engine(tmp_path)
    created = engine.create_project("MP4 only", narration="", target_duration=5)
    score_path = Path(created["project_path"]) / "score.json"
    original = score_path.read_text(encoding="utf-8")
    with pytest.raises(VideoEngineError, match="только MP4"):
        engine.configure_output_settings(created["project_id"], output_container="webm")
    assert score_path.read_text(encoding="utf-8") == original


@pytest.mark.parametrize(
    "kwargs",
    [
        {"aspect_ratio": "custom"},
        {"resolution": "custom"},
        {"fps": 29},
        {"aspect_ratio": "4:5", "custom_width": 1600, "custom_height": 900},
        {"aspect_ratio": "custom", "resolution": "custom", "custom_width": 1599, "custom_height": 900},
    ],
)
def test_primary_engine_rejects_invalid_output_profiles(tmp_path, kwargs):
    engine = make_engine(tmp_path)
    created = engine.create_project("Invalid output", narration="", target_duration=5)
    with pytest.raises(VideoEngineError, match="Некорректные параметры"):
        engine.configure_output_settings(created["project_id"], **kwargs)



def test_primary_project_scaffold_encodes_extended_aspect_ratios_as_pixel_dimensions(tmp_path):
    engine = make_engine(tmp_path)
    created = engine.create_project("Wide social", narration="", aspect_ratio="3:2", target_duration=5)
    score = json.loads((Path(created["project_path"]) / "score.json").read_text(encoding="utf-8"))
    assert score["size"] == [1620, 1080]



def test_video_project_supports_five_seconds_through_sixty_minutes(tmp_path):
    engine = make_engine(tmp_path)
    short = engine.create_project("Five seconds", narration="", target_duration=5)
    short_plan = json.loads((Path(short["project_path"]) / "render_plan.json").read_text(encoding="utf-8"))
    assert short_plan["duration_seconds"] == 5
    assert len(short_plan["segments"]) == 1
    assert short_plan["execution_status"] == "tracked_per_quality"
    assert short_plan["executions"] == {}

    long = engine.create_project("One hour", narration="", target_duration=3600)
    long_plan = json.loads((Path(long["project_path"]) / "render_plan.json").read_text(encoding="utf-8"))
    assert long_plan["duration_seconds"] == 3600
    assert len(long_plan["segments"]) == 12
    assert long_plan["segments"][-1]["end_seconds"] == 3600
    assert all(segment["status"] == "pending" for segment in long_plan["segments"])


@pytest.mark.parametrize("duration", [3601, 0, -1, True, 5.5])
def test_video_project_rejects_duration_outside_supported_integer_range(tmp_path, duration):
    engine = make_engine(tmp_path)
    with pytest.raises(VideoEngineError):
        engine.create_project("Invalid duration", narration="", target_duration=duration)


def test_video_project_path_rejects_direct_symlink(tmp_path):
    engine = make_engine(tmp_path)
    root = engine.projects_dir
    root.mkdir(parents=True, exist_ok=True)
    target = root / "real-project"
    target.mkdir()
    link = root / "linked-project"
    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("directory symlinks are unavailable on this platform")
    with pytest.raises(VideoEngineError, match="символическими ссылками"):
        engine.inspect_project("linked-project")


def test_video_project_path_rejects_symlink_parent_component(tmp_path):
    engine = make_engine(tmp_path)
    root = engine.projects_dir
    root.mkdir(parents=True, exist_ok=True)
    outside = tmp_path / "outside"
    (outside / "nested-project").mkdir(parents=True)
    link = root / "linked-parent"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("directory symlinks are unavailable on this platform")
    with pytest.raises(VideoEngineError, match="символическими ссылками"):
        engine.inspect_project("linked-parent/nested-project")



@pytest.mark.parametrize(
    ("score", "expected"),
    [
        ({"size": "16:9"}, (1920, 1080)),
        ({"size": "9:16"}, (1080, 1920)),
        ({"size": [1600, 900]}, (1600, 900)),
        ({"size": [1620, 1080]}, (1620, 1080)),
    ],
)
def test_score_dimensions_resolve_supported_ratio_and_custom_profiles(score, expected):
    assert _score_dimensions(score) == expected


@pytest.mark.parametrize(
    "size",
    [
        [0, 1080], [-2, 1080], [1920, 1079], [True, 1080],
        [1920.0, 1080], [1920], None,
    ],
)
def test_score_dimensions_reject_invalid_or_ambiguous_profiles(size):
    with pytest.raises(ValueError):
        _score_dimensions({"size": size})


def test_sound_request_detection_ignores_non_sound_cues():
    assert _score_has_sound_cues({"cues": [{"id": "title", "at": 1}]}) is False
    assert _score_has_sound_cues({"cues": [{"id": "impact", "at": 1, "sound": "impact"}]}) is True
    assert _score_has_sound_cues({"cues": "malformed"}) is False


def test_captions_are_enabled_by_default_and_explicitly_optional():
    assert _score_captions_enabled({}) is True
    assert _score_captions_enabled({"captions": {"chars": 24, "most": 5}}) is True
    assert _score_captions_enabled({"captions": False}) is False



def _write_test_narration_artifacts(tmp_path: Path, *, words=None, duration: float = 1.0):
    voice = tmp_path / "voice.wav"
    with wave.open(str(voice), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(22050)
        writer.writeframes(bytes(44100))
    metadata = {
        "duration": duration,
        "words": words if words is not None else [{"w": "Привет", "line": 0, "start": 0.1, "end": 0.5}],
    }
    words_path = tmp_path / "words.json"
    words_path.write_text(json.dumps(metadata, ensure_ascii=False), encoding="utf-8")
    return voice, words_path


def test_narration_artifact_validation_checks_wav_and_word_timeline(tmp_path):
    voice, words = _write_test_narration_artifacts(tmp_path)
    metadata = _validate_narration_artifacts(voice, words)
    assert metadata["words"][0]["end"] == 0.5


def test_narration_artifact_validation_rejects_non_wav_file(tmp_path):
    voice, words = _write_test_narration_artifacts(tmp_path)
    voice.write_bytes(b"not a wav")
    with pytest.raises(VideoEngineError, match="не является корректным WAV"):
        _validate_narration_artifacts(voice, words)


def test_narration_artifact_validation_rejects_truncated_wav_payload(tmp_path):
    voice, words = _write_test_narration_artifacts(tmp_path)
    voice.write_bytes(voice.read_bytes()[:-128])
    with pytest.raises(VideoEngineError, match="должен быть полным mono PCM"):
        _validate_narration_artifacts(voice, words)


def test_narration_artifact_validation_rejects_word_timestamp_outside_wav(tmp_path):
    voice, words = _write_test_narration_artifacts(
        tmp_path, words=[{"w": "Поздно", "line": 0, "start": 0.8, "end": 1.2}],
    )
    with pytest.raises(VideoEngineError, match="выходят за границы WAV"):
        _validate_narration_artifacts(voice, words)


def test_narration_artifact_validation_rejects_duration_mismatch(tmp_path):
    voice, words = _write_test_narration_artifacts(tmp_path, duration=2.0)
    with pytest.raises(VideoEngineError, match="Длительность WAV не совпадает"):
        _validate_narration_artifacts(voice, words)


def test_stale_subtitle_is_removed_when_captions_are_disabled(tmp_path):
    project = tmp_path / "silent-project"
    project.mkdir()
    subtitle = project / "silent-project.srt"
    subtitle.write_text("1\\n00:00:00,000 --> 00:00:01,000\\nStale caption\\n", encoding="utf-8")
    _clear_stale_subtitle_artifact(project)
    assert not subtitle.exists()


def test_stale_subtitle_symlink_fails_closed(tmp_path):
    project = tmp_path / "silent-project"
    project.mkdir()
    outside = tmp_path / "outside.srt"
    outside.write_text("keep", encoding="utf-8")
    subtitle = project / "silent-project.srt"
    try:
        subtitle.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("file symlinks are unavailable on this platform")
    with pytest.raises(VideoEngineError, match="не может быть символической ссылкой"):
        _clear_stale_subtitle_artifact(project)
    assert outside.read_text(encoding="utf-8") == "keep"


def test_subtitle_validation_accepts_ordered_words_within_timeline(tmp_path):
    srt = tmp_path / "captions.srt"
    srt.write_text(
        "1\n00:00:00,100 --> 00:00:01,000\nПривет, мир!\n",
        encoding="utf-8",
    )
    metadata = {"words": [{"w": "Привет,"}, {"w": "мир!"}]}
    _validate_subtitle_artifact(srt, metadata, 2.0)


def test_subtitle_validation_rejects_stale_or_mismatched_caption_text(tmp_path):
    srt = tmp_path / "captions.srt"
    srt.write_text(
        "1\n00:00:00,100 --> 00:00:01,000\nСтарая речь\n",
        encoding="utf-8",
    )
    metadata = {"words": [{"w": "Новая"}, {"w": "речь"}]}
    with pytest.raises(VideoEngineError, match="не совпадает"):
        _validate_subtitle_artifact(srt, metadata, 2.0)


def test_subtitle_validation_rejects_timestamp_outside_project_duration(tmp_path):
    srt = tmp_path / "captions.srt"
    srt.write_text(
        "1\n00:00:00,100 --> 00:00:03,000\nПривет\n",
        encoding="utf-8",
    )
    metadata = {"words": [{"w": "Привет"}]}
    with pytest.raises(VideoEngineError, match="выходит за границы"):
        _validate_subtitle_artifact(srt, metadata, 2.0)


def test_final_audio_stream_requires_valid_codec_parameters_and_timeline_coverage():
    stream = {"codec_name": "aac", "duration": "5.0", "sample_rate": "48000", "channels": 2}
    assert _validate_final_audio_stream(stream, 5.0, minimum_duration=4.8) == 5.0


@pytest.mark.parametrize(
    "stream",
    [
        {"codec_name": "aac", "duration": "0", "sample_rate": "48000", "channels": 2},
        {"codec_name": "aac", "duration": "6.0", "sample_rate": "48000", "channels": 2},
        {"codec_name": "aac", "duration": "4.0", "sample_rate": "48000", "channels": 2},
        {"codec_name": "", "duration": "5.0", "sample_rate": "48000", "channels": 2},
        {"codec_name": "aac", "duration": "5.0", "sample_rate": "0", "channels": 2},
    ],
)
def test_final_audio_stream_rejects_invalid_or_truncated_audio(stream):
    with pytest.raises(VideoEngineError, match="Аудиодорожка MP4"):
        _validate_final_audio_stream(stream, 5.0, minimum_duration=4.8)
