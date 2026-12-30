import json

from app.ui.main_window import VideoAgentInspectWorker, VideoAgentWorker, _merge_first_render_job_history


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

def test_video_agent_worker_persists_three_scenarios_through_first_render_engine():
    class FakeFirstRenderEngine:
        def create_first_render_plan(self, topic, model, **kwargs):
            assert topic == "Smart city"
            assert model == "qwen3.5:4b"
            assert kwargs == {"context_tokens": 8192, "output_tokens": 4096}
            return {
                "success": True,
                "plan_id": "persisted-plan-id",
                "revision": 1,
                "analysis": {"theme": topic},
                "options": [{"title": "Documentary"}, {"title": "Cinematic"}, {"title": "Explainer"}],
            }

    result = run_worker(VideoAgentWorker(
        FakeFirstRenderEngine(), "plan",
        {"topic": "Smart city", "model": "qwen3.5:4b"},
    ))
    assert result["plan_id"] == "persisted-plan-id"
    assert result["revision"] == 1
    assert len(result["options"]) == 3


def test_video_agent_worker_selects_storyboard_and_enqueues_first_render():
    class FakeFirstRenderEngine:
        def select_first_render_scenario(self, plan_id, option_index, model, **kwargs):
            assert (plan_id, option_index, model) == ("persisted-plan-id", 2, "qwen3.5:4b")
            return {"success": True, "plan_id": plan_id, "job": {"job_id": "vr-job", "status": "queued"}}

    result = run_worker(VideoAgentWorker(
        FakeFirstRenderEngine(), "select_first_render",
        {"plan_id": "persisted-plan-id", "option_index": 2, "model": "qwen3.5:4b"},
    ))
    assert result["job"]["job_id"] == "vr-job"
    assert result["job"]["status"] == "queued"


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


def test_video_agent_status_worker_restores_durable_first_render_history():
    class HistoryEngine:
        def status(self):
            return {"ready_for_silent_video": True, "message": "ready", "checks": {}}

        def list_first_render_jobs(self, *, status=None, limit=50):
            assert status is None
            assert limit == 20
            return {"jobs": [
                {"job_id": "failed-new", "status": "failed", "attempts": 2},
                {"job_id": "completed-old", "status": "completed", "attempts": 1},
            ]}

    result = run_worker(VideoAgentWorker(HistoryEngine(), "status"))
    assert result["ready_for_silent_video"] is True
    assert result["first_render_jobs"][0]["job_id"] == "failed-new"
    assert result["first_render_jobs"][1]["status"] == "completed"


def test_video_agent_status_worker_keeps_compatibility_without_history_api():
    class LegacyEngine:
        def status(self):
            return {"ready_for_silent_video": True, "checks": {}}

    result = run_worker(VideoAgentWorker(LegacyEngine(), "status"))
    assert result["ready_for_silent_video"] is True
    assert result["first_render_jobs"] == []

def test_video_agent_status_worker_keeps_runtime_available_when_history_fails():
    class HistoryFailureEngine:
        def status(self):
            return {"ready_for_silent_video": True, "message": "runtime ready", "checks": {"ffmpeg_runtime": True}}

        def list_first_render_jobs(self, *, status=None, limit=50):
            raise RuntimeError("queue database is temporarily locked")

    result = run_worker(VideoAgentWorker(HistoryFailureEngine(), "status"))
    assert result["ready_for_silent_video"] is True
    assert result["message"] == "runtime ready"
    assert result["first_render_jobs"] == []
    assert result["first_render_history_error"] == "queue database is temporarily locked"

def test_first_render_history_upsert_moves_updated_job_to_front_without_duplicates():
    history = [
        {"job_id": "older", "status": "queued"},
        {"job_id": "target", "status": "running"},
        {"job_id": "oldest", "status": "completed"},
    ]
    updated = {"job_id": "target", "status": "completed", "attempts": 1}
    result = _merge_first_render_job_history(history, updated)
    assert result == [
        updated,
        {"job_id": "older", "status": "queued"},
        {"job_id": "oldest", "status": "completed"},
    ]
    assert sum(job["job_id"] == "target" for job in result) == 1


def test_first_render_history_upsert_bounds_result_and_ignores_missing_id():
    history = [{"job_id": f"job-{index}"} for index in range(25)]
    result = _merge_first_render_job_history(history, {"job_id": "new-job"}, limit=20)
    assert len(result) == 20
    assert result[0]["job_id"] == "new-job"
    unchanged = _merge_first_render_job_history(history, {"status": "completed"}, limit=20)
    assert unchanged == history[:20]

