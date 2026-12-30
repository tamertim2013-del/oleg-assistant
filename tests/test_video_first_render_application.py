from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.agents.video.application import FirstRenderApplication
from app.agents.video.models import SceneSpec
from app.agents.video.planning import ScenarioOption, TopicAnalysis
from app.agents.video.models import StoryboardVariant, VideoProject
from app.agents.video.workflow import build_artifact_manifest
from app.skills.video_agent.runtime import VideoAgentEngine


class FakeScenarioPlanner:
    def analyze_topic(self, theme):
        return TopicAnalysis(theme, "Explain the subject", "General audience", "Key idea", "Clear", "Cinematic", 8)

    def generate_scenarios(self, analysis):
        return tuple(
            ScenarioOption(
                title=title,
                premise=f"Premise {title}",
                creative_direction=direction,
                audience="General audience",
                script=f"Complete script for {title}.",
                narration=f"Complete narration for {title}.",
                target_duration_seconds=8,
            )
            for title, direction in (
                ("Documentary", "documentary"),
                ("Character story", "character journey"),
                ("Explainer", "motion graphics"),
            )
        )


class FakeStoryboardPlanner:
    def generate_storyboard(self, scenario):
        return replace(
            scenario,
            scenes=(
                SceneSpec(
                    "Opening", "A cinematic establishing shot", scenario.narration,
                    duration_seconds=8,
                ),
            ),
        )


def test_first_render_application_persists_plan_and_enqueues_selected_storyboard(tmp_path, monkeypatch):
    app = FirstRenderApplication(tmp_path / "data", tmp_path / "workspace")
    created = app.create_plan("How cities evolve", "fake-model", planner=FakeScenarioPlanner())

    assert created["success"] is True
    assert len(created["options"]) == 3
    assert app.plan_store.current_revision(created["plan_id"]) == 1

    captured = {}

    def fake_prepare(plan, project_dir, store, **kwargs):
        captured.update({"plan": plan, "project_dir": project_dir, "store": store, **kwargs})
        return (
            SimpleNamespace(project_id="compiled-project"),
            {"source": project_dir / "source.tsx"},
            SimpleNamespace(
                job_id=kwargs["job_id"], status="queued", attempts=0,
                output_path=str(project_dir / "output" / "final.mp4"),
            ),
        )

    monkeypatch.setattr(
        "app.agents.video.application.prepare_and_enqueue_selected_video",
        fake_prepare,
    )
    queued = app.select_and_enqueue(
        created["plan_id"], 1, "fake-model",
        storyboard_planner=FakeStoryboardPlanner(),
    )

    assert queued["success"] is True
    assert queued["job"]["status"] == "queued"
    assert queued["scenario_revision"] == 2
    assert captured["voiceover_data_dir"] == app.data_dir
    assert captured["plan"].selected_option_index == 1
    assert captured["plan"].options[1].has_storyboard is True
    assert captured["project_dir"].is_dir()
    assert captured["output_path"] == Path("output") / "final.mp4"


def test_video_agent_engine_exposes_first_render_application(tmp_path, monkeypatch):
    engine = VideoAgentEngine(
        install_root=tmp_path / "install",
        workspace_dir=tmp_path / "workspace",
        data_dir=tmp_path / "data",
    )
    created = engine.create_first_render_plan(
        "A short technology explainer", "fake-model", planner=FakeScenarioPlanner()
    )
    assert created["success"] is True
    assert engine.first_render.plan_store.current_revision(created["plan_id"]) == 1

    queued = engine.first_render_job_status
    assert callable(queued)
    engine.set_workspace_dir(tmp_path / "new-workspace")
    assert engine.first_render.workspace_dir == (tmp_path / "new-workspace").resolve()


def test_first_render_uses_bundled_ffprobe_for_voiceover_duration(tmp_path, monkeypatch):
    ffmpeg_bin = tmp_path / "tools" / "ffmpeg" / "bin"
    ffmpeg_bin.mkdir(parents=True)
    ffprobe = ffmpeg_bin / "ffprobe.exe"
    ffprobe.write_bytes(b"binary")
    app = FirstRenderApplication(
        tmp_path / "data", tmp_path / "workspace",
        renderer=SimpleNamespace(ffmpeg_bin=ffmpeg_bin),
    )
    created = app.create_plan("Bundled ffprobe path", "fake-model", planner=FakeScenarioPlanner())
    captured = {}

    def fake_prepare(plan, project_dir, store, **kwargs):
        captured.update(kwargs)
        return (
            SimpleNamespace(project_id="compiled-project"),
            {"source": project_dir / "source.tsx"},
            SimpleNamespace(
                job_id=kwargs["job_id"], status="queued", attempts=0,
                output_path=str(project_dir / "output" / "final.mp4"),
            ),
        )

    monkeypatch.setattr(
        "app.agents.video.application.prepare_and_enqueue_selected_video",
        fake_prepare,
    )
    calls = []
    monkeypatch.setattr(
        "app.agents.video.application.probe_audio_duration",
        lambda path, *, ffprobe_command: calls.append((path, ffprobe_command)) or 2.5,
    )
    app.select_and_enqueue(
        created["plan_id"], 0, "fake-model",
        storyboard_planner=FakeStoryboardPlanner(),
    )

    assert captured["voiceover_duration_probe"] is not None
    assert captured["voiceover_duration_probe"](tmp_path / "sample.wav") == 2.5
    assert calls[0][1] == str(ffprobe)


def test_first_render_application_retries_only_failed_jobs(tmp_path):
    app = FirstRenderApplication(tmp_path / "data", tmp_path / "workspace")
    project_dir = tmp_path / "workspace" / "project"
    project_dir.mkdir(parents=True)
    app.render_store.enqueue(
        "retry-job", project_dir=project_dir, output_path=Path("output/final.mp4"),
        duration_frames=240, fps=30, width=1920, height=1080,
    )
    app.render_store.claim_next()
    app.render_store.fail("retry-job", "Synthetic render failure")

    retried = app.retry_job("retry-job")

    assert retried["status"] == "queued"
    assert retried["attempts"] == 0
    assert any(event["event"] == "manual_retry" for event in app.render_store.get("retry-job").history)
    assert app.job_status("retry-job")["status"] == "queued"


def test_first_render_enqueue_is_idempotent_for_saved_storyboard_revision(tmp_path, monkeypatch):
    app = FirstRenderApplication(tmp_path / "data", tmp_path / "workspace")
    created = app.create_plan("Idempotent first render", "fake-model", planner=FakeScenarioPlanner())
    calls = []

    def fake_prepare(plan, project_dir, store, **kwargs):
        calls.append(kwargs["job_id"])
        project_dir.mkdir(parents=True, exist_ok=True)
        job = store.enqueue(
            kwargs["job_id"], project_dir=project_dir,
            output_path=kwargs["output_path"], duration_frames=240,
            fps=30, width=1920, height=1080,
        )
        return (
            SimpleNamespace(project_id="compiled-project"),
            {},
            job,
        )

    monkeypatch.setattr(
        "app.agents.video.application.prepare_and_enqueue_selected_video",
        fake_prepare,
    )
    first = app.select_and_enqueue(
        created["plan_id"], 0, "fake-model",
        storyboard_planner=FakeStoryboardPlanner(),
    )
    second = app.enqueue_saved_storyboard(created["plan_id"])

    assert first["job"]["job_id"] == second["job"]["job_id"]
    assert second["already_enqueued"] is True
    assert calls == [first["job"]["job_id"]]


def test_first_render_recovers_interrupted_job_before_claiming_next(tmp_path, monkeypatch):
    app = FirstRenderApplication(tmp_path / "data", tmp_path / "workspace")
    project_dir = tmp_path / "workspace" / "project"
    project_dir.mkdir(parents=True)
    app.render_store.enqueue(
        "interrupted-job", project_dir=project_dir,
        output_path=Path("output/final.mp4"),
        duration_frames=240, fps=30, width=1920, height=1080,
    )
    app.render_store.claim_next()
    monkeypatch.setattr(
        "app.agents.video.application.run_next_render_job",
        lambda store: store.get("interrupted-job").status,
    )

    # Simulate a fresh process: interrupted jobs are recovered once at startup.
    app = FirstRenderApplication(tmp_path / "data", tmp_path / "workspace")
    status = app.run_next_job()

    assert status == "queued"


def test_remotion_node_permission_flags_scope_filesystem_and_process_access(tmp_path):
    from app.agents.video.application import build_node_permission_flags

    project = tmp_path / "project"
    node = tmp_path / "runtime" / "node26"
    ffmpeg = tmp_path / "runtime" / "ffmpeg"
    npm_cache = tmp_path / "npm-cache"
    temp = tmp_path / "temp"
    flags = build_node_permission_flags(project, node, ffmpeg, npm_cache, temp)

    assert "--permission" in flags
    read_flags = [value for value in flags if value.startswith("--allow-fs-read=")]
    write_flags = [value for value in flags if value.startswith("--allow-fs-write=")]
    read_paths = [value.split("=", 1)[1] for value in read_flags]
    write_paths = [value.split("=", 1)[1] for value in write_flags]
    assert len(read_flags) == 5
    assert len(write_flags) == 3
    assert all("," not in value for value in read_paths + write_paths)
    assert str(project.resolve()) in read_paths
    assert str(node.resolve()) in read_paths
    assert str(ffmpeg.resolve()) in read_paths
    assert str(project.resolve()) in write_paths
    assert str(temp.resolve()) in write_paths
    assert "--allow-child-process" in flags
    assert "--allow-worker" in flags
    assert "--allow-net" not in flags

    render_flags = build_node_permission_flags(
        project, node, ffmpeg, npm_cache, temp, allow_net=True,
    )
    assert "--allow-net" in render_flags


def test_first_render_rejects_project_paths_outside_workspace(tmp_path):
    app = FirstRenderApplication(tmp_path / "data", tmp_path / "workspace")
    outside = tmp_path / "outside"
    outside.mkdir()
    try:
        app._safe_project_dir(outside)
    except RuntimeError as exc:
        assert "escapes" in str(exc)
    else:
        raise AssertionError("outside project path must be rejected")


def test_first_render_rejects_symlinked_workspace_subdirectory(tmp_path):
    app = FirstRenderApplication(tmp_path / "data", tmp_path / "workspace")
    outside = tmp_path / "outside"
    outside.mkdir()
    app.workspace_dir.mkdir(parents=True, exist_ok=True)
    videos = app.workspace_dir / "videos"
    try:
        videos.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlink creation is unavailable on this test host")

    try:
        app._safe_project_dir(videos / "first-render" / "plan-id")
    except RuntimeError as exc:
        assert "symbolic link" in str(exc)
    else:
        raise AssertionError("symlinked workspace path must be rejected")


def test_first_render_runtime_readiness_executes_all_runtime_probes(tmp_path):
    node_dir = tmp_path / "runtime" / "node26"
    npm_bin = node_dir / "node_modules" / "npm" / "bin"
    npm_bin.mkdir(parents=True)
    node = node_dir / "node.exe"
    (npm_bin / "npm-cli.js").write_text("", encoding="utf-8")
    (npm_bin / "npx-cli.js").write_text("", encoding="utf-8")
    node.write_bytes(b"node")
    ffmpeg_bin = tmp_path / "runtime" / "ffmpeg" / "bin"
    ffmpeg_bin.mkdir(parents=True)
    (ffmpeg_bin / "ffmpeg.exe").write_bytes(b"ffmpeg")
    (ffmpeg_bin / "ffprobe.exe").write_bytes(b"ffprobe")
    data_dir = tmp_path / "data"
    model = data_dir / "models" / "piper" / "ru_RU-dmitri-medium.onnx"
    model.parent.mkdir(parents=True)
    model.write_bytes(b"model")
    model.with_suffix(".onnx.json").write_text('{"audio":{"sample_rate":22050}}', encoding="utf-8")
    video_python = tmp_path / "runtime" / "video-python" / "Scripts" / "python.exe"
    video_python.parent.mkdir(parents=True, exist_ok=True)
    video_python.write_bytes(b"python")
    commands = []

    def successful_runner(command, **kwargs):
        commands.append(command)
        return SimpleNamespace(returncode=0, stdout="v-test\n", stderr="")

    app = FirstRenderApplication(
        data_dir, tmp_path / "workspace",
        renderer=SimpleNamespace(node=node, ffmpeg_bin=ffmpeg_bin, video_python=video_python),
        runtime_runner=successful_runner,
    )
    status = app.runtime_status()

    assert status["ready_for_narrated_video"] is True
    assert status["execution_verified"] is False
    assert status["verification_scope"] == "runtime_execution_checks_only"
    assert all(status["checks"].values())
    assert len(commands) == 6
    assert all(command for command in commands)
    assert "PiperVoice" in commands[-1][-1]
    assert "PiperVoice.load" in commands[-1][-1]


def test_first_render_runtime_readiness_fails_closed_on_unexecutable_binary(tmp_path):
    node_dir = tmp_path / "runtime" / "node26"
    npm_bin = node_dir / "node_modules" / "npm" / "bin"
    npm_bin.mkdir(parents=True)
    node = node_dir / "node.exe"
    (npm_bin / "npm-cli.js").write_text("", encoding="utf-8")
    (npm_bin / "npx-cli.js").write_text("", encoding="utf-8")
    node.write_bytes(b"node")
    ffmpeg_bin = tmp_path / "runtime" / "ffmpeg" / "bin"
    ffmpeg_bin.mkdir(parents=True)
    (ffmpeg_bin / "ffmpeg.exe").write_bytes(b"ffmpeg")
    (ffmpeg_bin / "ffprobe.exe").write_bytes(b"ffprobe")
    data_dir = tmp_path / "data"
    model = data_dir / "models" / "piper" / "ru_RU-dmitri-medium.onnx"
    model.parent.mkdir(parents=True)
    model.write_bytes(b"model")
    model.with_suffix(".onnx.json").write_text('{"audio":{"sample_rate":22050}}', encoding="utf-8")

    def broken_runner(command, **kwargs):
        return SimpleNamespace(returncode=1, stdout="", stderr="synthetic execution failure")

    app = FirstRenderApplication(
        data_dir, tmp_path / "workspace",
        renderer=SimpleNamespace(node=node, ffmpeg_bin=ffmpeg_bin),
        runtime_runner=broken_runner,
    )
    status = app.runtime_status()

    assert status["ready_for_narrated_video"] is False
    assert status["execution_verified"] is False
    assert status["checks"]["node"] is False
    assert "synthetic execution failure" in status["diagnostics"]["node"]

def test_first_render_lists_durable_jobs_newest_first_and_filters_status(tmp_path):
    app = FirstRenderApplication(tmp_path / "data", tmp_path / "workspace")
    project_dir = tmp_path / "workspace" / "project"
    project_dir.mkdir(parents=True)
    for job_id in ("first-job", "second-job"):
        app.render_store.enqueue(
            job_id, project_dir=project_dir, output_path=Path("output") / f"{job_id}.mp4",
            duration_frames=240, fps=30, width=1920, height=1080,
        )
    app.render_store.claim_next()
    app.render_store.fail("first-job", "Synthetic failure")

    all_jobs = app.list_jobs(limit=10)
    failed_jobs = app.list_jobs(status="failed")

    assert all_jobs["success"] is True
    assert all_jobs["total"] == 2
    assert [job["job_id"] for job in all_jobs["jobs"]] == ["second-job", "first-job"]
    assert failed_jobs["count"] == 1
    assert failed_jobs["jobs"][0]["error"] == "Synthetic failure"
    assert failed_jobs["jobs"][0]["attempts"] == 1


def test_first_render_job_history_rejects_unbounded_limits(tmp_path):
    app = FirstRenderApplication(tmp_path / "data", tmp_path / "workspace")
    with pytest.raises(ValueError, match="between 1 and 200"):
        app.list_jobs(limit=201)


def test_first_render_history_survives_application_restart(tmp_path):
    data_dir = tmp_path / "data"
    workspace = tmp_path / "workspace"
    project_dir = workspace / "project"
    project_dir.mkdir(parents=True)
    original = FirstRenderApplication(data_dir, workspace)
    original.render_store.enqueue(
        "restart-job", project_dir=project_dir, output_path=Path("output/final.mp4"),
        duration_frames=240, fps=30, width=1920, height=1080,
    )

    reopened = FirstRenderApplication(data_dir, workspace)
    restored = reopened.list_jobs()

    assert restored["count"] == 1
    assert restored["jobs"][0]["job_id"] == "restart-job"
    assert restored["jobs"][0]["status"] == "queued"
    restored_path = Path(restored["jobs"][0]["output_path"])
    assert restored_path.is_absolute()
    assert restored_path.parts[-2:] == ("output", "final.mp4")



def _manifest_test_project() -> VideoProject:
    return VideoProject(
        theme="Manifest integrity",
        selected_variant=StoryboardVariant(
            title="Manifest test",
            creative_direction="documentary",
            audience="General audience",
            target_duration_seconds=2,
            scenes=(SceneSpec("Scene", "Visual", "Narration", 2),),
        ),
    )


def test_artifact_manifest_hashes_large_files_with_stable_relative_paths(tmp_path):
    import hashlib

    artifact = tmp_path / "voiceover.wav"
    payload = (b"oleg-video-artifact" * 150000)
    artifact.write_bytes(payload)
    manifest = build_artifact_manifest(
        _manifest_test_project(), {"audio_001": artifact}, tmp_path
    )
    entry = manifest["artifacts"]["audio_001"]
    assert entry["path"] == "voiceover.wav"
    assert entry["sha256"] == hashlib.sha256(payload).hexdigest()


def test_artifact_manifest_rejects_symlinked_artifact(tmp_path):
    artifact = tmp_path / "real.wav"
    artifact.write_bytes(b"voice")
    link = tmp_path / "linked.wav"
    try:
        link.symlink_to(artifact)
    except OSError:
        pytest.skip("Symlink creation is unavailable on this platform")
    with pytest.raises(ValueError, match="symbolic link"):
        build_artifact_manifest(
            _manifest_test_project(), {"audio_001": link}, tmp_path
        )


def test_artifact_manifest_rejects_artifact_outside_project(tmp_path):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    outside = tmp_path / "outside.wav"
    outside.write_bytes(b"voice")
    with pytest.raises(ValueError, match="escapes project directory"):
        build_artifact_manifest(
            _manifest_test_project(), {"audio_001": outside}, project_dir
        )


def test_first_render_uses_existing_isolated_voice_python(tmp_path, monkeypatch):
    from app.agents.video.voiceover import PiperVoiceoverProvider

    ffmpeg_bin = tmp_path / "tools" / "ffmpeg" / "bin"
    ffmpeg_bin.mkdir(parents=True)
    (ffmpeg_bin / "ffprobe.exe").write_bytes(b"binary")
    voice_python = tmp_path / "tools" / "video-python" / "Scripts" / "python.exe"
    voice_python.parent.mkdir(parents=True)
    voice_python.write_bytes(b"python")
    app = FirstRenderApplication(
        tmp_path / "data",
        tmp_path / "workspace",
        renderer=SimpleNamespace(ffmpeg_bin=ffmpeg_bin, video_python=voice_python),
    )
    created = app.create_plan("Isolated Piper integration", "fake-model", planner=FakeScenarioPlanner())
    captured = {}

    def fake_prepare(plan, project_dir, store, **kwargs):
        captured.update(kwargs)
        return (
            SimpleNamespace(project_id="compiled-project"),
            {"source": project_dir / "source.tsx"},
            SimpleNamespace(
                job_id=kwargs["job_id"], status="queued", attempts=0,
                output_path=str(project_dir / "output" / "final.mp4"),
            ),
        )

    monkeypatch.setattr(
        "app.agents.video.application.prepare_and_enqueue_selected_video",
        fake_prepare,
    )
    app.select_and_enqueue(
        created["plan_id"], 0, "fake-model",
        storyboard_planner=FakeStoryboardPlanner(),
    )

    provider = captured["voiceover_provider"]
    assert isinstance(provider, PiperVoiceoverProvider)
    assert provider.python_executable == voice_python.resolve()
    assert "voiceover_data_dir" not in captured


def test_first_render_runtime_status_probes_configured_isolated_piper_python(tmp_path):
    from subprocess import CompletedProcess

    voice_python = tmp_path / "video-python.exe"
    voice_python.write_bytes(b"python")
    data_dir = tmp_path / "data"
    model = data_dir / "models" / "piper" / "ru_RU-dmitri-medium.onnx"
    model.parent.mkdir(parents=True)
    model.write_bytes(b"model")
    model.with_suffix(".onnx.json").write_text("{}", encoding="utf-8")
    calls = []

    def runner(command, **kwargs):
        calls.append(command)
        return CompletedProcess(command, 0, "piper-runtime-ok", "")

    app = FirstRenderApplication(
        data_dir,
        tmp_path / "workspace",
        renderer=SimpleNamespace(video_python=voice_python),
        runtime_runner=runner,
    )
    status = app.runtime_status()

    assert calls == [[str(voice_python.resolve()), "-c", calls[0][2]]]
    assert "from piper_tts import PiperVoice" in calls[0][2]
    assert status["checks"]["piper_runtime"] is True


def test_first_render_uses_distinct_npm_user_and_global_config_files(tmp_path, monkeypatch):
    import subprocess
    import app.agents.video.application as application_module

    node_dir = tmp_path / "runtime" / "node26"
    npm_bin = node_dir / "node_modules" / "npm" / "bin"
    npm_bin.mkdir(parents=True)
    node = node_dir / "node.exe"
    node.write_bytes(b"node")
    (npm_bin / "npm-cli.js").write_text("", encoding="utf-8")
    (npm_bin / "npx-cli.js").write_text("", encoding="utf-8")
    ffmpeg_bin = tmp_path / "runtime" / "ffmpeg" / "bin"
    ffmpeg_bin.mkdir(parents=True)
    (ffmpeg_bin / "ffmpeg.exe").write_bytes(b"ffmpeg")
    (ffmpeg_bin / "ffprobe.exe").write_bytes(b"ffprobe")

    workspace = tmp_path / "workspace"
    project_dir = workspace / "videos" / "first-render" / "npm-config-test"
    project_dir.mkdir(parents=True)
    app = FirstRenderApplication(
        tmp_path / "data",
        workspace,
        renderer=SimpleNamespace(node=node, ffmpeg_bin=ffmpeg_bin),
    )
    output_path = project_dir / "output" / "final.mp4"
    app.render_store.enqueue(
        "npm-config-job",
        project_dir=project_dir,
        output_path=output_path,
        duration_frames=240,
        fps=30,
        width=1920,
        height=1080,
    )

    install_calls = []

    def fake_subprocess_run(command, **kwargs):
        captured = dict(kwargs)
        if "env" in captured:
            captured["env"] = dict(captured["env"])
        install_calls.append((command, captured))
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(application_module.subprocess, "run", fake_subprocess_run)
    render_calls = []

    def fake_render(*args, **kwargs):
        render_calls.append(kwargs)
        kwargs["runner"](
            ["node", "--version"],
            cwd=str(project_dir),
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        return SimpleNamespace(output_path=output_path)

    monkeypatch.setattr(application_module, "render_remotion_project", fake_render)

    def fake_worker(store, *, render, probe):
        render(
            project_dir,
            output_path,
            duration_frames=240,
            fps=30,
            width=1920,
            height=1080,
        )
        return SimpleNamespace(job=SimpleNamespace(status="render-invoked"))

    monkeypatch.setattr(application_module, "run_next_render_job", fake_worker)
    result = app.run_next_job()

    assert result.job.status == "render-invoked"
    assert len(install_calls) == 3  # npm install, browser provisioning, then offline render probe
    env = install_calls[0][1]["env"]
    user_config = Path(env["npm_config_userconfig"])
    global_config = Path(env["npm_config_globalconfig"])
    assert user_config != global_config
    assert user_config.is_file() and global_config.is_file()
    assert user_config.parent == project_dir
    assert global_config.parent == project_dir

    browser_command, browser_kwargs = install_calls[1]
    assert browser_command[-3:] == ["remotion", "browser", "ensure"]
    assert "--allow-net" in browser_command
    assert "--allow-net" in browser_kwargs["env"]["NODE_OPTIONS"]
    render_command = render_calls[0]["remotion_command"]
    assert render_calls[0]["video_encoder"] == "h264_mf"
    assert "--allow-net" in render_command
    render_env = install_calls[2][1]["env"]
    assert "--allow-net" in render_env["NODE_OPTIONS"]
    assert render_calls[0]["chromium_flags"]["disable-background-networking"] is True
    assert render_calls[0]["chromium_flags"]["host-resolver-rules"] == "MAP * ~NOTFOUND, EXCLUDE localhost"
