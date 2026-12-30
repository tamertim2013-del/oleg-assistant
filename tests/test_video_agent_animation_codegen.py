from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.skills.video_agent.engine import VideoEngine, VideoEngineError
from app.skills.video_agent.scenarios import VideoScenarioManager
from app.skills.video_agent.animation_codegen import (
    VideoAnimationCodeError,
    VideoAnimationCodeGenerator,
)


def _package():
    def option(scenario_id: str, title: str, first_visual: str):
        scenes = [
            {
                "id": f"{scenario_id}-opening",
                "duration_seconds": 3,
                "narration": "Сначала появляется идея.",
                "visual": first_visual,
                "camera": "slow push in from left",
                "on_screen_text": "От идеи к действию",
                "sound": "soft original whoosh",
            },
            {
                "id": f"{scenario_id}-result",
                "duration_seconds": 4,
                "narration": "Затем мы видим результат.",
                "visual": "A clear result grows into a finished city skyline.",
                "camera": "zoom out and pan right",
                "on_screen_text": "Готовый результат",
                "sound": "short original impact",
            },
        ]
        return {
            "id": scenario_id,
            "title": title,
            "hook": "A clear opening hook",
            "summary": "A short visual explanation.",
            "audience": "General audience",
            "narration": "\n".join(scene["narration"] for scene in scenes),
            "visual_direction": "Bold original motion graphics",
            "scenes": scenes,
        }
    return {"version": "1.0", "options": [
        option("scenario-one", "First concept", "A growing data chart and people."),
        option("scenario-two", "Second concept", "A forest and river landscape."),
        option("scenario-three", "Third concept", "A product and a data visualization."),
    ]}


def _ready_generator(tmp_path: Path):
    root = Path(__file__).resolve().parents[1]
    engine = VideoEngine(tmp_path / "workspace", tmp_path / "data", root)
    created = engine.create_project("Animation code generation", narration="")
    scenarios = VideoScenarioManager(engine)
    scenarios.save(created["project_id"], _package())
    scenarios.select(created["project_id"], "scenario-one")
    generator = VideoAnimationCodeGenerator(engine, scenarios)
    return engine, scenarios, generator, created


def test_generator_creates_scenario_bound_canvas_animation(tmp_path):
    engine, scenarios, generator, created = _ready_generator(tmp_path)
    package = _package()
    package["options"][0]["music_mood"] = "calm"
    scenarios.save(created["project_id"], package)
    scenarios.select(created["project_id"], "scenario-one")
    validation = scenarios.validate(created["project_id"])
    assert validation["ready"] is True

    result = generator.generate(created["project_id"])
    project = Path(created["project_path"])
    film = (project / "film.mjs").read_text(encoding="utf-8")
    sound = (project / "sound.mjs").read_text(encoding="utf-8")

    assert result["success"] is True
    assert result["scenario_id"] == "scenario-one"
    assert result["scene_count"] == 2
    assert "// OLEG_VIDEO_SCENARIO_ID: scenario-one" in film.splitlines()[0]
    assert "// OLEG_VIDEO_SCENARIO_ID: scenario-one" in sound.splitlines()[0]
    assert "scenario-one-opening" in film
    assert "scenario-one-result" in film
    assert "От идеи к действию" in film
    assert "k.caption(tGlobal)" in film
    for mode in ("technology", "transport", "industry", "finance", "biology", "product"):
        assert f'mode==="{mode}"' in film
    assert "createRadialGradient" in film
    assert "fetch(" not in film
    assert "process." not in film
    assert result["sound_design"] == "procedural_synthesis"
    assert result["sound_cues"] == 2
    score = json.loads((project / "score.json").read_text(encoding="utf-8"))
    assert [cue["id"] for cue in score["cues"]] == ["oleg_scene_001", "oleg_scene_002", "oleg_music_bed"]
    assert all(cue["sound"] for cue in score["cues"])
    plan = json.loads((project / "animation_plan.json").read_text(encoding="utf-8"))
    assert [scene["sound_cue_id"] for scene in plan["scenes"]] == ["oleg_scene_001", "oleg_scene_002"]
    assert "s.put(generated.sound, \"cue:\" + event.cue_id, generated.level)" in sound
    assert '"cue:oleg_music_bed", MUSIC.level' in sound
    assert "s.body(" in sound and "s.noise(" in sound and "s.room(" in sound
    assert "const MUSIC =" in sound and "function musicSample(t)" in sound
    assert "duckAt(t)" in sound and "MUSIC.voice_windows" in sound
    assert "return 1 - 0.82 * voice;" in sound
    assert "(start - 0.28)" in sound and "(t - end) / 0.55" in sound
    assert "s.make(MUSIC.duration, musicSample)" in sound
    assert sound.count("export default s =>") == 1
    assert "{{" not in sound and "}}" not in sound
    assert "export default s => {};" not in sound


def test_film_camera_directives_support_russian_cinematic_moves():
    plan = {
        "scenario_id": "camera-test",
        "title": "Camera test",
        "duration_seconds": 4.0,
        "aspect_ratio": "16:9",
        "fps": 24,
        "scenes": [
            {
                "scene_id": "camera-open",
                "start_seconds": 0.0,
                "end_seconds": 2.0,
                "duration_seconds": 2.0,
                "narration": "",
                "visual": "A product appears.",
                "camera": "Медленный наезд и облёт камеры с сопровождением",
                "on_screen_text": "Opening",
                "sound": "",
            },
            {
                "scene_id": "camera-close",
                "start_seconds": 2.0,
                "end_seconds": 4.0,
                "duration_seconds": 2.0,
                "narration": "",
                "visual": "The product moves away.",
                "camera": "Отъезд, панорама вправо, наклон вниз и съёмка с рук",
                "on_screen_text": "Closing",
                "sound": "",
            },
        ],
    }

    source = VideoAnimationCodeGenerator._film_source(plan)
    assert 'hasCamera("push in"' in source and '"наезд"' in source
    assert 'hasCamera("pull out"' in source and '"отъезд"' in source
    assert 'hasCamera("orbit"' in source and '"облёт"' in source
    assert 'hasCamera("tracking"' in source and '"сопровожд"' in source
    assert 'hasCamera("right"' in source and '"панорама вправо"' in source
    assert 'hasCamera("down"' in source and '"наклон вниз"' in source
    assert 'hasCamera("static"' in source and '"неподвиж"' in source
    assert 'hasCamera("handheld"' in source and '"с рук"' in source
    assert "g.rotate(orbit?" in source
    assert "const shakeX=handheld?" in source


def test_generator_creates_mood_based_music_bed_with_narration_ducking(tmp_path):
    engine, scenarios, generator, created = _ready_generator(tmp_path)
    package = _package()
    package["options"][0]["music_mood"] = "calm"
    scenarios.save(created["project_id"], package)
    scenarios.select(created["project_id"], "scenario-one")
    result = generator.generate(created["project_id"])
    project = Path(created["project_path"])
    sound = (project / "sound.mjs").read_text(encoding="utf-8")
    plan = json.loads((project / "animation_plan.json").read_text(encoding="utf-8"))

    assert plan["music_mood"] == "calm"
    assert result["music_mood"] == "calm"
    assert result["music_bed"] is True
    assert "const MUSIC =" in sound
    assert "s.make(MUSIC.duration, musicSample)" in sound
    assert "duckAt(t)" in sound
    assert "MUSIC.voice_windows" in sound
    assert 's.put(s.room(softened' in sound
    assert "No downloads, imports or" in sound


def test_generator_respects_explicit_music_off_choice(tmp_path):
    engine, scenarios, generator, created = _ready_generator(tmp_path)
    package = _package()
    package["options"][0]["music_mood"] = "off"
    scenarios.save(created["project_id"], package)
    scenarios.select(created["project_id"], "scenario-one")

    result = generator.generate(created["project_id"])
    sound = (Path(created["project_path"]) / "sound.mjs").read_text(encoding="utf-8")
    assert result["music_mood"] == "off"
    assert result["music_bed"] is False
    assert "const MUSIC =" not in sound
    assert "s.make(MUSIC.duration" not in sound
    assert result["sound_cues"] == 2


def test_generator_blocks_before_explicit_scenario_selection(tmp_path):
    root = Path(__file__).resolve().parents[1]
    engine = VideoEngine(tmp_path / "workspace", tmp_path / "data", root)
    created = engine.create_project("Not selected", narration="")
    scenarios = VideoScenarioManager(engine)
    scenarios.save(created["project_id"], _package())
    generator = VideoAnimationCodeGenerator(engine, scenarios)

    with pytest.raises(VideoAnimationCodeError, match="storyboard validation"):
        generator.generate(created["project_id"])


def test_generator_rejects_tampered_animation_plan(tmp_path):
    engine, scenarios, generator, created = _ready_generator(tmp_path)
    plan_path = Path(created["project_path"]) / "animation_plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    plan["scenes"][0]["end_seconds"] = 99
    plan_path.write_text(json.dumps(plan), encoding="utf-8")

    with pytest.raises(VideoAnimationCodeError, match="storyboard validation"):
        generator.generate(created["project_id"])


def test_generator_rejects_tampered_sound_cues(tmp_path):
    engine, scenarios, generator, created = _ready_generator(tmp_path)
    project = Path(created["project_path"])
    score_path = project / "score.json"
    score = json.loads(score_path.read_text(encoding="utf-8"))
    score["cues"][0]["sound"] = "different sound"
    score_path.write_text(json.dumps(score), encoding="utf-8")

    validation = scenarios.validate(created["project_id"])
    assert validation["ready"] is False
    assert validation["checks"]["sound_cues_match_plan"] is False
    with pytest.raises(VideoAnimationCodeError, match="storyboard validation"):
        generator.generate(created["project_id"])


def test_generator_does_not_replace_symlinked_animation_files(tmp_path):
    engine, scenarios, generator, created = _ready_generator(tmp_path)
    project = Path(created["project_path"])
    film = project / "film.mjs"
    target = tmp_path / "outside.mjs"
    target.write_text("do not overwrite", encoding="utf-8")
    try:
        film.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not supported on this platform.")

    with pytest.raises(VideoAnimationCodeError, match="unsafe project file"):
        generator.generate(created["project_id"])
    assert target.read_text(encoding="utf-8") == "do not overwrite"


def test_animation_codegen_is_allowlisted_end_to_end(tmp_path):
    from app.skills.video_agent.process_worker import VIDEO_CAPABILITIES
    from app.skills.video_agent.worker_server import CAPABILITIES
    from app.skills.video_agent.runtime import VideoAgentEngine

    assert "video.project.read" in VIDEO_CAPABILITIES
    assert "video.project.read" in CAPABILITIES
    assert "video.animation.generate" in VIDEO_CAPABILITIES
    assert "video.animation.generate" in CAPABILITIES
    engine = VideoAgentEngine(Path.cwd(), workspace_dir=tmp_path / "workspace", data_dir=tmp_path / "data")
    assert "video.project.read" in engine.manifest.capabilities
    assert "video.animation.generate" in engine.manifest.capabilities
    assert engine.manifest.version == "0.8.1"
    with pytest.raises(ValueError, match="Invalid video.project.read arguments"):
        engine.invoke(
            "video.project.read",
            {"project_id": "project", "file_name": "film.mjs", "extra": True},
            request_id="test-read",
            correlation_id="test-read",
        )
    with pytest.raises(ValueError, match="Invalid video.animation.generate arguments"):
        engine.invoke(
            "video.animation.generate",
            {"project_id": "project", "unexpected": True},
            request_id="test",
            correlation_id="test",
        )


def test_project_file_reader_is_allowlisted_and_confined(tmp_path):
    root = Path(__file__).resolve().parents[1]
    engine = VideoEngine(tmp_path / "workspace", tmp_path / "data", root)
    created = engine.create_project("Read allowlist", narration="")
    project = Path(created["project_path"])
    engine.write_project_file(created["project_id"], "idea.md", "A private creative brief")
    result = engine.read_project_file(created["project_id"], "idea.md")
    assert result["content"] == "A private creative brief"
    assert result["bytes_read"] > 0

    with pytest.raises(VideoEngineError):
        engine.read_project_file(created["project_id"], "../../outside.txt")
    with pytest.raises(VideoEngineError):
        engine.read_project_file(created["project_id"], "unknown.txt")

    outside = tmp_path / "outside.md"
    outside.write_text("outside", encoding="utf-8")
    link = project / "sources.md"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not supported on this platform.")
    with pytest.raises(VideoEngineError, match="символическим ссылкам"):
        engine.read_project_file(created["project_id"], "sources.md")


def test_silent_storyboard_can_generate_animation_without_voice(tmp_path):
    root = Path(__file__).resolve().parents[1]
    engine = VideoEngine(tmp_path / "workspace", tmp_path / "data", root)
    created = engine.create_project("Silent storyboard", narration="", target_duration=2)
    scenarios = VideoScenarioManager(engine)

    def option(scenario_id: str):
        scenes = [
            {"id": f"{scenario_id}-one", "duration_seconds": 1, "narration": "",
             "visual": "A data chart grows.", "camera": "slow push in",
             "on_screen_text": "Growth", "sound": "silent"},
            {"id": f"{scenario_id}-two", "duration_seconds": 1, "narration": "",
             "visual": "A city appears.", "camera": "zoom out",
             "on_screen_text": "Result", "sound": "silent"},
        ]
        return {"id": scenario_id, "title": scenario_id, "hook": "A silent visual hook",
                "summary": "A visual-only story.", "audience": "General",
                "narration": "", "visual_direction": "Motion graphics", "scenes": scenes}

    scenarios.save(created["project_id"], {"version": "1.0", "options": [option("silent-a"), option("silent-b"), option("silent-c")]})
    scenarios.select(created["project_id"], "silent-a")
    assert scenarios.validate(created["project_id"])["ready"] is True
    result = VideoAnimationCodeGenerator(engine, scenarios).generate(created["project_id"])
    assert result["success"] is True
    score = json.loads((Path(created["project_path"]) / "score.json").read_text(encoding="utf-8"))
    assert score["lines"] == []
    assert score["captions"] is False
    assert score["cues"] == []
    assert result["sound_design"] == "silent_by_request"
    assert result["sound_cues"] == 0
    sound = (Path(created["project_path"]) / "sound.mjs").read_text(encoding="utf-8")
    assert "const EVENTS = [];" in sound
    assert "s.put(" in sound


def test_scenario_validation_accepts_custom_even_pixel_dimensions(tmp_path):
    engine, scenarios, _generator, created = _ready_generator(tmp_path)
    score_path = Path(created["project_path"]) / "score.json"
    score = json.loads(score_path.read_text(encoding="utf-8"))
    score["size"] = [1280, 720]
    score["fps"] = 24
    score_path.write_text(json.dumps(score, ensure_ascii=False), encoding="utf-8")

    validation = scenarios.validate(created["project_id"])

    assert validation["checks"]["project_settings"] is True
    generated = _generator.generate(created["project_id"])
    assert generated["success"] is True
