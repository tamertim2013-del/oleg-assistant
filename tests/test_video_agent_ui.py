import json

from app.ui.main_window import VideoAgentInspectWorker, VideoAgentWorker


class FakeVideoEngine:
    def __init__(self):
        self.calls = []

    def status(self):
        self.calls.append(("status",))
        return {"ready_for_silent_video": True, "checks": {"ffmpeg_runtime": True}}

    def create_project(self, title, *, narration, aspect_ratio, target_duration, style):
        self.calls.append(("create_project", title, narration, aspect_ratio, target_duration, style))
        return {"success": True, "project_id": "sample-project", "project_path": "/workspace/videos/sample-project"}

    def configure_output_settings(self, project_id, **settings):
        self.calls.append(("configure_output_settings", project_id, settings))
        return {"output_settings": {"fps": settings["fps"], "quality_preset": settings["quality_preset"]}}

    def render_project(self, project_id, *, quality, generate_voice):
        self.calls.append(("render_project", project_id, quality, generate_voice))
        return {"success": True, "project_id": project_id, "message": "rendered"}

    def create_project_from_scenario(self, title, scenario, **settings):
        self.calls.append(("create_project_from_scenario", title, scenario, settings))
        return {"success": True, "project_id": "scenario-project", "scene_count": len(scenario["scenes"])}

    def inspect_project(self, project_id):
        self.calls.append(("inspect_project", project_id))
        return {"success": True, "project_id": project_id, "narration_lines": 3}

    def list_projects(self):
        self.calls.append(("list_projects",))
        return {"success": True, "count": 1, "projects": [{"project_id": "scenario-project", "rendered": True}]}


def run_worker(worker):
    completed = []
    failed = []
    worker.completed.connect(completed.append)
    worker.failed.connect(failed.append)
    worker.run()
    assert not failed
    assert len(completed) == 1
    return json.loads(completed[0])


def test_video_agent_worker_runs_runtime_diagnostics_off_ui_worker():
    engine = FakeVideoEngine()
    result = run_worker(VideoAgentWorker(engine, "status"))
    assert result["ready_for_silent_video"] is True
    assert engine.calls == [("status",)]


def test_video_agent_worker_creates_project_and_applies_export_settings():
    engine = FakeVideoEngine()
    result = run_worker(VideoAgentWorker(engine, "create", {
        "title": "Sample",
        "narration": "Hello",
        "aspect_ratio": "4:5",
        "duration": 45,
        "resolution": "1080p",
        "fps": 50,
        "quality": "maximum",
        "style": "cinematic documentary",
    }))
    assert result["project_id"] == "sample-project"
    assert result["output_settings"] == {"fps": 50, "quality_preset": "maximum"}
    assert engine.calls[0] == ("create_project", "Sample", "Hello", "4:5", 45, "cinematic documentary")
    assert engine.calls[1][0:2] == ("configure_output_settings", "sample-project")


def test_video_agent_worker_uses_selected_render_quality():
    engine = FakeVideoEngine()
    result = run_worker(VideoAgentWorker(engine, "render", {
        "project_id": "sample-project",
        "quality": "final",
    }))
    assert result["success"] is True
    assert engine.calls == [("render_project", "sample-project", "final", True)]


def test_video_agent_worker_reports_engine_errors():
    class BrokenEngine:
        def status(self):
            raise RuntimeError("runtime unavailable")

    failed = []
    worker = VideoAgentWorker(BrokenEngine(), "status")
    worker.failed.connect(failed.append)
    worker.run()
    assert failed == ["runtime unavailable"]

def test_video_agent_worker_generates_three_scenarios_with_selected_local_model(monkeypatch):
    from app.agents.video.models import SceneSpec
    from app.agents.video.planning import ScenarioOption, TopicAnalysis

    class FakePlanner:
        def __init__(self, model, **kwargs):
            assert model == "qwen3.5:4b"

        def analyze_topic(self, theme):
            return TopicAnalysis(theme, "Explain", "General", "Main idea", "Clear", "Motion design", 30)

        def generate_scenarios(self, analysis):
            return tuple(
                ScenarioOption(
                    title=title,
                    premise=f"Premise {title}",
                    creative_direction=direction,
                    audience="General",
                    scenes=(
                        SceneSpec("Opening", "A city skyline", "The story begins.", 5),
                        SceneSpec("Middle", "Connected systems", "Systems work together.", 5),
                        SceneSpec("Ending", "People in the city", "Life becomes easier.", 5),
                    ),
                )
                for title, direction in (
                    ("Documentary", "documentary"),
                    ("Cinematic", "cinematic camera"),
                    ("Explainer", "motion graphics"),
                )
            )

    monkeypatch.setattr("app.agents.video.ollama_planner.OllamaScenarioPlanner", FakePlanner)
    result = run_worker(VideoAgentWorker(None, "plan", {"topic": "Smart city", "model": "qwen3.5:4b"}))
    assert result["analysis"]["theme"] == "Smart city"
    assert len(result["options"]) == 3
    assert result["options"][0]["scenes"][0]["title"] == "Opening"


def test_video_agent_worker_creates_project_from_selected_scenario():
    engine = FakeVideoEngine()
    scenario = {"title": "Cinematic", "scenes": [{"title": "A"}, {"title": "B"}, {"title": "C"}]}
    result = run_worker(VideoAgentWorker(engine, "create_scenario", {
        "title": "My video",
        "scenario": scenario,
        "aspect_ratio": "9:16",
        "resolution": "1080p",
        "fps": 30,
        "quality": "high",
    }))
    assert result["project_id"] == "scenario-project"
    assert engine.calls == [(
        "create_project_from_scenario", "My video", scenario,
        {"aspect_ratio": "9:16", "resolution": "1080p", "fps": 30, "quality_preset": "high"},
    )]

def test_video_agent_inspection_worker_reads_project_state():
    engine = FakeVideoEngine()
    completed = []
    failed = []
    worker = VideoAgentInspectWorker(engine, "scenario-project")
    worker.completed.connect(completed.append)
    worker.failed.connect(failed.append)
    worker.run()
    assert not failed
    result = json.loads(completed[0])
    assert result["project_id"] == "scenario-project"
    assert result["narration_lines"] == 3
    assert engine.calls == [("inspect_project", "scenario-project")]

def test_video_agent_worker_lists_saved_projects():
    engine = FakeVideoEngine()
    result = run_worker(VideoAgentWorker(engine, "list_projects"))
    assert result["count"] == 1
    assert result["projects"][0]["project_id"] == "scenario-project"
    assert engine.calls == [("list_projects",)]


def test_video_agent_worker_opens_existing_project_in_background():
    engine = FakeVideoEngine()
    result = run_worker(VideoAgentWorker(engine, "open_project", {"project_id": "scenario-project"}))
    assert result["project_id"] == "scenario-project"
    assert result["narration_lines"] == 3
    assert engine.calls == [("inspect_project", "scenario-project")]
