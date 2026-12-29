from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.skills.video_agent.runtime import VideoAgentEngine
from app.skills.video_agent.engine import VideoEngineError
from app.skills.video_agent.scenarios import VideoScenarioError
from app.skills.video_agent.process_worker import VIDEO_CAPABILITIES
from app.skills.video_agent.worker_server import CAPABILITIES as SERVER_CAPABILITIES


def _package() -> dict:
    return {
        "version": "1.0",
        "options": [
            {
                "id": "story-a",
                "title": "The hidden mechanism",
                "hook": "A surprising question",
                "summary": "Explain the mechanism through a visual metaphor.",
                "audience": "General audience",
                "narration": "First line.\nSecond line.",
                "visual_direction": "Warm cinematic macro animation.",
                "scenes": [
                    {"id": "hook", "duration_seconds": 4, "narration": "First line.",
                     "visual": "A locked mechanism fills the frame.", "camera": "Slow push-in.",
                     "on_screen_text": "What is hidden?", "sound": "A soft mechanical click."},
                    {"id": "reveal", "duration_seconds": 6, "narration": "Second line.",
                     "visual": "The mechanism opens into a clear diagram.", "camera": "Orbit and pull back.",
                     "on_screen_text": "Now it makes sense.", "sound": "A short rising tone."},
                ],
            },
            {
                "id": "story-b",
                "title": "The everyday analogy",
                "hook": "You already know this",
                "summary": "Explain the same subject through a familiar everyday analogy.",
                "audience": "Beginners",
                "narration": "Another opening.\nAnother explanation.",
                "visual_direction": "Bright minimal 2D motion design.",
                "scenes": [
                    {"id": "hook", "duration_seconds": 5, "narration": "Another opening.",
                     "visual": "A familiar object appears on a clean desk.", "camera": "Top-down reveal.",
                     "on_screen_text": "Think of it this way.", "sound": "Light paper movement."},
                    {"id": "explain", "duration_seconds": 5, "narration": "Another explanation.",
                     "visual": "The object transforms into the system diagram.", "camera": "Smooth lateral move.",
                     "on_screen_text": "Simple connection.", "sound": "A gentle transition."},
                ],
            },
        ],
    }


def test_scenario_package_is_saved_and_requires_explicit_selection(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    engine = VideoAgentEngine(tmp_path, workspace_dir=workspace, data_dir=tmp_path / "data")
    project = engine.create_project("Scenario workflow")
    project_id = project["project_id"]

    saved = engine.invoke(
        "video.scenario.save", {"project_id": project_id, "package": _package()},
        request_id="scenario-save", correlation_id="video-run",
    )
    assert saved["status"] == "awaiting_selection"
    assert saved["option_count"] == 2

    with pytest.raises(VideoScenarioError, match="not present"):
        engine.select_scenario(project_id, "not-an-option")

    with pytest.raises(VideoEngineError, match="явно выбрать один из сохранённых сценариев"):
        engine.renderer.write_project_file(project_id, "film.mjs", "export default () => () => {};")

    selected = engine.invoke(
        "video.scenario.select", {"project_id": project_id, "scenario_id": "story-b"},
        request_id="scenario-select", correlation_id="video-run",
    )
    assert selected["status"] == "selected"
    project_dir = workspace / "videos" / project_id
    project_guide = (project_dir / "PROJECT.md").read_text(encoding="utf-8")
    assert "2–5 distinct scenario alternatives" in project_guide
    assert "OLEG_VIDEO_SCENARIO_ID" in project_guide
    assert "animation_plan.json" in project_guide
    assert json.loads((project_dir / "selected_scenario.json").read_text(encoding="utf-8"))["scenario_id"] == "story-b"
    assert json.loads((project_dir / "storyboard.json").read_text(encoding="utf-8"))["id"] == "story-b"
    animation_plan = json.loads((project_dir / "animation_plan.json").read_text(encoding="utf-8"))
    assert animation_plan["scenario_id"] == "story-b"
    assert animation_plan["duration_seconds"] == 10
    assert animation_plan["scenes"][0]["start_seconds"] == 0
    assert animation_plan["scenes"][0]["end_seconds"] == 5
    assert animation_plan["scenes"][1]["start_seconds"] == 5
    assert animation_plan["scenes"][1]["end_seconds"] == 10
    score = json.loads((project_dir / "score.json").read_text(encoding="utf-8"))
    assert [line["text"] for line in score["lines"]] == ["Another opening.", "Another explanation."]
    assert "The everyday analogy" in (project_dir / "storyboard.md").read_text(encoding="utf-8")
    validation = engine.invoke(
        "video.scenario.validate", {"project_id": project_id},
        request_id="scenario-validate", correlation_id="video-run",
    )
    assert validation["ready"] is True
    assert validation["scene_count"] == 2
    inspected = engine.inspect_project(project_id)
    assert inspected["scenario_validation"]["ready"] is True


def test_scenario_music_mood_is_validated_and_preserved_in_timeline(tmp_path: Path) -> None:
    engine = VideoEngine(tmp_path / "workspace", tmp_path / "data", Path(__file__).resolve().parents[1])
    project_id = engine.create_project("Music mood selection", narration="")["project_id"]
    package = _package()
    package["options"][0]["music_mood"] = "cinematic"
    scenarios = VideoScenarioManager(engine)
    saved = scenarios.save(project_id, package)
    assert saved["options"][0]["id"] == "scenario-one"
    selected = scenarios.select(project_id, "scenario-one")
    project_dir = Path(engine.workspace_dir) / "videos" / project_id
    storyboard = json.loads((project_dir / "storyboard.json").read_text(encoding="utf-8"))
    assert storyboard["music_mood"] == "cinematic"
    plan = json.loads((project_dir / "animation_plan.json").read_text(encoding="utf-8"))
    assert plan["music_mood"] == "cinematic"
    assert [cue["id"] for cue in json.loads((project_dir / "score.json").read_text(encoding="utf-8"))["cues"]][-1] == "oleg_music_bed"
    assert "**Music mood:** cinematic" in (Path(engine.workspace_dir) / "videos" / project_id / "storyboard.md").read_text(encoding="utf-8")

    invalid = _package()
    invalid["options"][0]["music_mood"] = "heavy-metal"
    with pytest.raises(VideoScenarioError, match="music_mood must be"):
        scenarios.save(project_id, invalid)


def test_tampered_music_bed_cue_blocks_animation_validation(tmp_path: Path) -> None:
    engine = VideoEngine(tmp_path / "workspace", tmp_path / "data", Path(__file__).resolve().parents[1])
    project_id = engine.create_project("Music cue integrity", narration="")["project_id"]
    package = _package()
    package["options"][0]["music_mood"] = "pulse"
    scenarios = VideoScenarioManager(engine)
    scenarios.save(project_id, package)
    scenarios.select(project_id, "scenario-one")
    project_dir = Path(engine.workspace_dir) / "videos" / project_id
    score_path = project_dir / "score.json"
    score = json.loads(score_path.read_text(encoding="utf-8"))
    score["cues"][-1]["sound"] = "tampered soundtrack cue"
    score_path.write_text(json.dumps(score), encoding="utf-8")

    result = scenarios.validate(project_id)
    assert result["ready"] is False
    assert result["checks"]["music_cue_matches"] is False


def test_storyboard_music_mood_defaults_to_off(tmp_path: Path) -> None:
    engine = VideoEngine(tmp_path / "workspace", tmp_path / "data", Path(__file__).resolve().parents[1])
    project_id = engine.create_project("Default silent music", narration="")["project_id"]
    scenarios = VideoScenarioManager(engine)
    scenarios.save(project_id, _package())
    scenarios.select(project_id, "scenario-one")
    project_dir = Path(engine.workspace_dir) / "videos" / project_id
    score = json.loads((project_dir / "score.json").read_text(encoding="utf-8"))
    plan = json.loads((project_dir / "animation_plan.json").read_text(encoding="utf-8"))
    assert score["music_mood"] == "off"
    assert plan["music_mood"] == "off"
    assert scenarios.validate(project_id)["ready"] is True


def test_tampered_score_music_mood_blocks_animation_validation(tmp_path: Path) -> None:
    engine = VideoEngine(tmp_path / "workspace", tmp_path / "data", Path(__file__).resolve().parents[1])
    project_id = engine.create_project("Music mood integrity", narration="")["project_id"]
    package = _package()
    package["options"][0]["music_mood"] = "bright"
    scenarios = VideoScenarioManager(engine)
    scenarios.save(project_id, package)
    scenarios.select(project_id, "scenario-one")
    project_dir = Path(engine.workspace_dir) / "videos" / project_id
    score_path = project_dir / "score.json"
    score = json.loads(score_path.read_text(encoding="utf-8"))
    score["music_mood"] = "pulse"
    score_path.write_text(json.dumps(score), encoding="utf-8")

    result = scenarios.validate(project_id)
    assert result["ready"] is False
    assert result["checks"]["music_mood_matches"] is False
    assert any("music mood" in error for error in result["errors"])


def test_scenario_package_requires_multiple_complete_options(tmp_path: Path) -> None:
    engine = VideoAgentEngine(tmp_path, workspace_dir=tmp_path / "workspace", data_dir=tmp_path / "data")
    project_id = engine.create_project("Invalid scenario package")["project_id"]

    with pytest.raises(VideoScenarioError, match="between 2 and 5"):
        engine.save_scenarios(project_id, {"options": [_package()["options"][0]]})

    incomplete = _package()
    del incomplete["options"][0]["scenes"][0]["camera"]
    with pytest.raises(VideoScenarioError, match="complete storyboard schema"):
        engine.save_scenarios(project_id, incomplete)

    narration_mismatch = _package()
    narration_mismatch["options"][0]["narration"] += "\nAn unassigned narration line."
    with pytest.raises(VideoScenarioError, match="must exactly match"):
        engine.save_scenarios(project_id, narration_mismatch)


def test_render_is_blocked_until_scenario_choice(tmp_path: Path) -> None:
    engine = VideoAgentEngine(tmp_path, workspace_dir=tmp_path / "workspace", data_dir=tmp_path / "data")
    project_id = engine.create_project("Render gate")["project_id"]
    engine.save_scenarios(project_id, _package())

    with pytest.raises(VideoEngineError, match="явно выбрать один из сохранённых сценариев"):
        engine.renderer.render_project(project_id)


def test_video_runtime_and_process_worker_share_the_same_capability_contract(tmp_path: Path) -> None:
    engine = VideoAgentEngine(tmp_path, workspace_dir=tmp_path / "workspace", data_dir=tmp_path / "data")
    assert set(engine.manifest.capabilities) == set(VIDEO_CAPABILITIES)
    assert set(VIDEO_CAPABILITIES) == SERVER_CAPABILITIES
    assert {"video.scenario.save", "video.scenario.inspect", "video.scenario.select"}.issubset(SERVER_CAPABILITIES)


def test_storyboard_validation_blocks_tampered_narration_and_animation_code(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    engine = VideoAgentEngine(tmp_path, workspace_dir=workspace, data_dir=tmp_path / "data")
    project_id = engine.create_project("Storyboard integrity")["project_id"]
    engine.save_scenarios(project_id, _package())
    engine.select_scenario(project_id, "story-a")
    project_dir = workspace / "videos" / project_id

    score = json.loads((project_dir / "score.json").read_text(encoding="utf-8"))
    score["lines"][0]["text"] = "Tampered narration."
    (project_dir / "score.json").write_text(json.dumps(score), encoding="utf-8")

    result = engine.validate_scenario(project_id)
    assert result["ready"] is False
    assert result["checks"]["narration_handoff"] is False
    assert any("narration" in error for error in result["errors"])
    with pytest.raises(VideoEngineError, match="озвучку, отличающуюся"):
        engine.renderer.write_project_file(project_id, "film.mjs", "export default k => (g, t) => {};")


def test_storyboard_validation_requires_selection_and_all_capability_layers_match(tmp_path: Path) -> None:
    engine = VideoAgentEngine(tmp_path, workspace_dir=tmp_path / "workspace", data_dir=tmp_path / "data")
    project_id = engine.create_project("Storyboard not selected")["project_id"]
    engine.save_scenarios(project_id, _package())
    result = engine.invoke(
        "video.scenario.validate", {"project_id": project_id},
        request_id="scenario-validate-blocked", correlation_id="video-run",
    )
    assert result["ready"] is False
    assert result["checks"]["explicit_selection"] is False
    assert set(engine.manifest.capabilities) == set(VIDEO_CAPABILITIES)
    assert set(VIDEO_CAPABILITIES) == SERVER_CAPABILITIES
    assert "video.scenario.validate" in SERVER_CAPABILITIES


def test_replacing_scenario_options_invalidates_previous_selection_and_storyboard(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    engine = VideoAgentEngine(tmp_path, workspace_dir=workspace, data_dir=tmp_path / "data")
    project_id = engine.create_project("Scenario replacement")["project_id"]
    engine.save_scenarios(project_id, _package())
    engine.select_scenario(project_id, "story-a")
    project_dir = workspace / "videos" / project_id
    assert (project_dir / "selected_scenario.json").is_file()
    engine.renderer.write_project_file(
        project_id, "film.mjs",
        "// OLEG_VIDEO_SCENARIO_ID: story-a\nexport default k => (g, t) => {};",
    )
    engine.renderer.write_project_file(project_id, "sound.mjs", "// OLEG_VIDEO_SCENARIO_ID: story-a\nexport default s => {};")

    replacement = _package()
    replacement["options"][0]["id"] = "new-story"
    engine.save_scenarios(project_id, replacement)

    assert not (project_dir / "selected_scenario.json").exists()
    assert not (project_dir / "storyboard.json").exists()
    assert not (project_dir / "animation_plan.json").exists()
    assert not (project_dir / "film.mjs").exists()
    assert not (project_dir / "sound.mjs").exists()
    assert engine.validate_scenario(project_id)["ready"] is False


def test_non_file_scenario_package_cannot_fall_back_to_legacy_mode(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    engine = VideoAgentEngine(tmp_path, workspace_dir=workspace, data_dir=tmp_path / "data")
    project_id = engine.create_project("Invalid scenario package path")["project_id"]
    project_dir = workspace / "videos" / project_id
    (project_dir / "scenarios.json").mkdir()

    with pytest.raises(VideoEngineError, match="обычным файлом сценарного пакета"):
        engine.renderer.write_project_file(project_id, "film.mjs", "export default k => (g, t) => {};")


def test_animation_source_must_identify_the_selected_scenario(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    engine = VideoAgentEngine(tmp_path, workspace_dir=workspace, data_dir=tmp_path / "data")
    project_id = engine.create_project("Animation source binding")["project_id"]
    engine.save_scenarios(project_id, _package())
    engine.select_scenario(project_id, "story-b")

    with pytest.raises(VideoEngineError, match="маркер выбранного сценария"):
        engine.renderer.write_project_file(project_id, "film.mjs", "export default k => (g, t) => {};")

    result = engine.renderer.write_project_file(
        project_id, "film.mjs",
        "// OLEG_VIDEO_SCENARIO_ID: story-b\nexport default k => (g, t) => {};",
    )
    assert result["success"] is True


def test_sound_design_source_must_identify_the_selected_scenario(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    engine = VideoAgentEngine(tmp_path, workspace_dir=workspace, data_dir=tmp_path / "data")
    project_id = engine.create_project("Sound source binding")["project_id"]
    engine.save_scenarios(project_id, _package())
    engine.select_scenario(project_id, "story-b")

    with pytest.raises(VideoEngineError, match="sound.mjs должен содержать маркер"):
        engine.renderer.write_project_file(project_id, "sound.mjs", "export default s => {};")

    result = engine.renderer.write_project_file(
        project_id, "sound.mjs",
        "// OLEG_VIDEO_SCENARIO_ID: story-b\nexport default s => {};",
    )
    assert result["success"] is True


def test_storyboard_markdown_tampering_blocks_animation_generation(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    engine = VideoAgentEngine(tmp_path, workspace_dir=workspace, data_dir=tmp_path / "data")
    project_id = engine.create_project("Markdown integrity")["project_id"]
    engine.save_scenarios(project_id, _package())
    engine.select_scenario(project_id, "story-a")
    project_dir = workspace / "videos" / project_id
    path = project_dir / "storyboard.md"
    path.write_text(path.read_text(encoding="utf-8") + "\nTampered scene text.\n", encoding="utf-8")

    result = engine.validate_scenario(project_id)
    assert result["ready"] is False
    assert result["checks"]["storyboard_markdown"] is False
    with pytest.raises(VideoEngineError, match="storyboard.md отсутствует или не соответствует"):
        engine.renderer.write_project_file(
            project_id, "film.mjs",
            "// OLEG_VIDEO_SCENARIO_ID: story-a\nexport default k => (g, t) => {};",
        )


def test_non_finite_score_duration_blocks_animation_generation(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    engine = VideoAgentEngine(tmp_path, workspace_dir=workspace, data_dir=tmp_path / "data")
    project_id = engine.create_project("Non finite duration")["project_id"]
    engine.save_scenarios(project_id, _package())
    engine.select_scenario(project_id, "story-a")
    project_dir = workspace / "videos" / project_id
    score_path = project_dir / "score.json"
    score = json.loads(score_path.read_text(encoding="utf-8"))
    score["duration"] = float("nan")
    score_path.write_text(json.dumps(score), encoding="utf-8")

    result = engine.validate_scenario(project_id)
    assert result["ready"] is False
    assert result["checks"]["duration_matches"] is False
    with pytest.raises(VideoEngineError, match="Длительность score.json"):
        engine.renderer.write_project_file(
            project_id, "film.mjs",
            "// OLEG_VIDEO_SCENARIO_ID: story-a\nexport default k => (g, t) => {};",
        )


def test_animation_plan_tampering_blocks_animation_generation(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    engine = VideoAgentEngine(tmp_path, workspace_dir=workspace, data_dir=tmp_path / "data")
    project_id = engine.create_project("Animation plan integrity")["project_id"]
    engine.save_scenarios(project_id, _package())
    engine.select_scenario(project_id, "story-a")
    project_dir = workspace / "videos" / project_id
    plan_path = project_dir / "animation_plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    plan["scenes"][1]["start_seconds"] = 999
    plan_path.write_text(json.dumps(plan), encoding="utf-8")

    result = engine.validate_scenario(project_id)
    assert result["ready"] is False
    assert result["checks"]["animation_plan_matches"] is False
    with pytest.raises(VideoEngineError, match="animation_plan.json не соответствует"):
        engine.renderer.write_project_file(
            project_id, "film.mjs",
            "// OLEG_VIDEO_SCENARIO_ID: story-a\nexport default k => (g, t) => {};",
        )


def test_unsupported_fps_blocks_animation_generation(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    engine = VideoAgentEngine(tmp_path, workspace_dir=workspace, data_dir=tmp_path / "data")
    project_id = engine.create_project("Unsupported FPS")["project_id"]
    engine.save_scenarios(project_id, _package())
    engine.select_scenario(project_id, "story-a")
    project_dir = workspace / "videos" / project_id
    score_path = project_dir / "score.json"
    score = json.loads(score_path.read_text(encoding="utf-8"))
    score["fps"] = 0
    score_path.write_text(json.dumps(score), encoding="utf-8")

    result = engine.validate_scenario(project_id)
    assert result["ready"] is False
    assert result["checks"]["project_settings"] is False
    with pytest.raises(VideoEngineError, match="неподдерживаемый формат кадра или FPS"):
        engine.renderer.write_project_file(
            project_id, "film.mjs",
            "// OLEG_VIDEO_SCENARIO_ID: story-a\nexport default k => (g, t) => {};",
        )


def test_non_object_score_file_blocks_animation_generation(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    engine = VideoAgentEngine(tmp_path, workspace_dir=workspace, data_dir=tmp_path / "data")
    project_id = engine.create_project("Invalid score root")["project_id"]
    engine.save_scenarios(project_id, _package())
    engine.select_scenario(project_id, "story-a")
    project_dir = workspace / "videos" / project_id
    (project_dir / "score.json").write_text("[]", encoding="utf-8")

    result = engine.validate_scenario(project_id)
    assert result["ready"] is False
    assert result["checks"]["animation_plan_matches"] is False
    with pytest.raises(VideoEngineError, match="score.json должен содержать JSON-объект"):
        engine.renderer.write_project_file(
            project_id, "film.mjs",
            "// OLEG_VIDEO_SCENARIO_ID: story-a\nexport default k => (g, t) => {};",
        )
