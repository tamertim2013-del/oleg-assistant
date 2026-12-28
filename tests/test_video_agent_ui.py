import json

from app.ui.main_window import VideoAgentWorker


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
