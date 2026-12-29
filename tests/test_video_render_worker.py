from pathlib import Path
import json

import pytest

from app.agents.video.render_jobs import RenderJobStore
from app.agents.video.render_worker import run_next_render_job
from app.agents.video.rendering import RenderResult, VideoProbe


def setup_job(tmp_path: Path):
    project = tmp_path / "project"
    project.mkdir()
    store = RenderJobStore(tmp_path / "queue")
    store.enqueue("render-001", project_dir=project, output_path=Path("result.mp4"),
                   duration_frames=300, fps=30, width=1920, height=1080)
    return store, project


def fake_render(path, output, **kwargs):
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(b"validated fake mp4 artifact")
    return RenderResult(output, (), kwargs["duration_frames"], kwargs["fps"],
                        kwargs["width"], kwargs["height"])


def test_worker_completes_only_after_probe_matches_expected_output(tmp_path):
    store, project = setup_job(tmp_path)
    (project / "artifact_manifest.json").write_text(
        '{"production_status":"source_prepared","render_status":"not_rendered","artifacts":{}}',
        encoding="utf-8",
    )

    def probe(path):
        return VideoProbe(10.0, 1920, 1080, "h264", 1, 0, 30.0, "mov,mp4,m4a,3gp,3g2,mj2")

    result = run_next_render_job(store, render=fake_render, probe=probe)
    assert result.succeeded
    assert result.job.status == "completed"
    assert result.probe.video_codec == "h264"
    assert result.job.verification["frame_rate"] == 30.0
    assert result.job.verification["artifact_size_bytes"] > 0
    assert len(result.job.verification["sha256"]) == 64
    assert store.get(result.job.job_id).verification == result.job.verification
    import json
    manifest = json.loads((project / "artifact_manifest.json").read_text(encoding="utf-8"))
    assert manifest["render_status"] == "completed"
    assert manifest["production_status"] == "rendered"
    assert manifest["artifacts"]["final_video"]["sha256"] == result.job.verification["sha256"]


def test_worker_marks_wrong_dimensions_as_failed(tmp_path):
    store, _ = setup_job(tmp_path)

    def probe(path):
        return VideoProbe(10.0, 1280, 720, "h264", 1, 0, 30.0, "mov,mp4,m4a,3gp,3g2,mj2")

    result = run_next_render_job(store, render=fake_render, probe=probe)
    assert not result.succeeded
    assert result.job.status == "failed"
    assert "dimensions mismatch" in result.job.error


def test_worker_rejects_output_without_audio_by_default(tmp_path):
    store, _ = setup_job(tmp_path)

    def probe(path):
        return VideoProbe(10.0, 1920, 1080, "h264", 0, 0, 30.0, "mov,mp4,m4a,3gp,3g2,mj2")

    result = run_next_render_job(store, render=fake_render, probe=probe)
    assert not result.succeeded
    assert result.job.status == "failed"
    assert "missing the required narration/audio stream" in result.job.error


def test_worker_allows_explicit_silent_render(tmp_path):
    store, _ = setup_job(tmp_path)

    def probe(path):
        return VideoProbe(10.0, 1920, 1080, "h264", 0, 0, 30.0, "mov,mp4,m4a,3gp,3g2,mj2")

    result = run_next_render_job(
        store, render=fake_render, probe=probe, require_audio_stream=False
    )
    assert result.succeeded
    assert result.job.status == "completed"


def test_worker_persists_render_exceptions_for_retry(tmp_path):
    store, _ = setup_job(tmp_path)

    def render(path, output, **kwargs):
        raise RuntimeError("Remotion is not installed")

    result = run_next_render_job(store, render=render)
    assert not result.succeeded
    assert result.job.status == "failed"
    assert "not installed" in result.job.error
    assert store.retry(result.job.job_id).status == "queued"


def test_worker_returns_none_for_empty_queue(tmp_path):
    store = RenderJobStore(tmp_path / "queue")
    assert run_next_render_job(store) is None


def test_worker_rejects_missing_embedded_subtitle_when_srt_exists(tmp_path):
    store, project = setup_job(tmp_path)
    (project / "subtitles.srt").write_text(
        "1\\n00:00:00,000 --> 00:00:10,000\\nCaption\\n", encoding="utf-8"
    )

    def probe(path):
        return VideoProbe(10.0, 1920, 1080, "h264", 1, 0, 30.0, "mov,mp4,m4a,3gp,3g2,mj2")

    result = run_next_render_job(store, render=fake_render, probe=probe)
    assert not result.succeeded
    assert result.job.status == "failed"
    assert "missing the expected MP4 subtitle stream" in result.job.error


def test_worker_completes_when_expected_subtitle_stream_is_present(tmp_path):
    store, project = setup_job(tmp_path)
    (project / "subtitles.srt").write_text(
        "1\\n00:00:00,000 --> 00:00:10,000\\nCaption\\n", encoding="utf-8"
    )

    def probe(path):
        return VideoProbe(10.0, 1920, 1080, "h264", 1, 1, 30.0, "mov,mp4,m4a,3gp,3g2,mj2")

    result = run_next_render_job(store, render=fake_render, probe=probe)
    assert result.succeeded
    assert result.probe.subtitle_streams == 1


def test_worker_rejects_wrong_frame_rate(tmp_path):
    store, _ = setup_job(tmp_path)

    def probe(path):
        return VideoProbe(10.0, 1920, 1080, "h264", 1, 0, 24.0, "mov,mp4,m4a,3gp,3g2,mj2")

    result = run_next_render_job(store, render=fake_render, probe=probe)
    assert not result.succeeded
    assert result.job.status == "failed"
    assert "frame-rate mismatch" in result.job.error


def test_worker_rejects_non_mp4_container(tmp_path):
    store, _ = setup_job(tmp_path)

    def probe(path):
        return VideoProbe(10.0, 1920, 1080, "h264", 1, 0, 30.0, "matroska,webm")

    result = run_next_render_job(store, render=fake_render, probe=probe)
    assert not result.succeeded
    assert result.job.status == "failed"
    assert "container mismatch" in result.job.error


def test_worker_rejects_non_h264_video_codec(tmp_path):
    store, _ = setup_job(tmp_path)

    def probe(path):
        return VideoProbe(10.0, 1920, 1080, "hevc", 1, 0, 30.0, "mov,mp4,m4a,3gp,3g2,mj2")

    result = run_next_render_job(store, render=fake_render, probe=probe)
    assert not result.succeeded
    assert result.job.status == "failed"
    assert "video codec mismatch" in result.job.error



def test_worker_rejects_empty_output_before_probe(tmp_path):
    store, _ = setup_job(tmp_path)

    def empty_render(project, output, **kwargs):
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"")
        return RenderResult(output, (), kwargs["duration_frames"], kwargs["fps"],
                            kwargs["width"], kwargs["height"])

    def unexpected_probe(path):
        raise AssertionError("ffprobe must not run for an empty artifact")

    result = run_next_render_job(store, render=empty_render, probe=unexpected_probe)
    assert not result.succeeded
    assert "empty output file" in result.job.error


def test_worker_rejects_symlinked_output(tmp_path):
    store, project = setup_job(tmp_path)
    external = tmp_path / "outside.mp4"
    external.write_bytes(b"outside")
    output = project / "result.mp4"

    def symlink_render(project_dir, output_path, **kwargs):
        try:
            output_path.symlink_to(external)
        except OSError:
            pytest.skip("Symlink creation is unavailable on this platform")
        return RenderResult(output_path, (), kwargs["duration_frames"], kwargs["fps"],
                            kwargs["width"], kwargs["height"])

    result = run_next_render_job(store, render=symlink_render, probe=lambda path: None)
    assert not result.succeeded
    assert "symbolic link" in result.job.error
    assert external.read_bytes() == b"outside"


def test_worker_rejects_symlinked_manifest_without_modifying_target(tmp_path):
    store, project = setup_job(tmp_path)
    external = tmp_path / "external-manifest.json"
    external.write_text('{"render_status":"untouched"}', encoding="utf-8")
    manifest = project / "artifact_manifest.json"
    try:
        manifest.symlink_to(external)
    except OSError:
        pytest.skip("Symlink creation is unavailable on this platform")

    result = run_next_render_job(
        store,
        render=fake_render,
        probe=lambda path: VideoProbe(10.0, 1920, 1080, "h264", 1, 0, 30.0,
                                      "mov,mp4,m4a,3gp,3g2,mj2"),
    )
    assert not result.succeeded
    assert "manifest path is unsafe" in result.job.error
    assert json.loads(external.read_text(encoding="utf-8"))["render_status"] == "untouched"


def test_worker_rejects_symlinked_manifest_temp_file(tmp_path):
    store, project = setup_job(tmp_path)
    manifest = project / "artifact_manifest.json"
    manifest.write_text('{"artifacts":{}}', encoding="utf-8")
    external = tmp_path / "outside-temp.json"
    external.write_text("unchanged", encoding="utf-8")
    temp_path = manifest.with_suffix(".json.tmp")
    try:
        temp_path.symlink_to(external)
    except OSError:
        pytest.skip("Symlink creation is unavailable on this platform")

    result = run_next_render_job(
        store,
        render=fake_render,
        probe=lambda path: VideoProbe(10.0, 1920, 1080, "h264", 1, 0, 30.0,
                                      "mov,mp4,m4a,3gp,3g2,mj2"),
    )
    assert not result.succeeded
    assert "temporary path is unsafe" in result.job.error
    assert external.read_text(encoding="utf-8") == "unchanged"



def test_worker_never_truncates_hardlinked_manifest_temp_target(tmp_path):
    store, project = setup_job(tmp_path)
    manifest = project / "artifact_manifest.json"
    manifest.write_text('{"artifacts":{}}', encoding="utf-8")
    external = tmp_path / "external-temp.json"
    external.write_text('{"keep":"intact"}', encoding="utf-8")
    try:
        manifest.with_suffix(".json.tmp").hardlink_to(external)
    except OSError:
        pytest.skip("Hard-link creation is unavailable on this platform")

    result = run_next_render_job(
        store,
        render=fake_render,
        probe=lambda path: VideoProbe(10.0, 1920, 1080, "h264", 1, 0, 30.0,
                                      "mov,mp4,m4a,3gp,3g2,mj2"),
    )
    assert not result.succeeded
    assert "FileExistsError" in result.job.error
    assert external.read_text(encoding="utf-8") == '{"keep":"intact"}'


def test_worker_recovers_orphaned_manifest_temp_file_after_interrupted_write(tmp_path):
    store, project = setup_job(tmp_path)
    manifest = project / "artifact_manifest.json"
    manifest.write_text('{"artifacts":{}}', encoding="utf-8")
    stale_temp = manifest.with_suffix(".json.tmp")
    stale_temp.write_text('{"partial":', encoding="utf-8")

    result = run_next_render_job(
        store,
        render=fake_render,
        probe=lambda path: VideoProbe(10.0, 1920, 1080, "h264", 1, 0, 30.0,
                                      "mov,mp4,m4a,3gp,3g2,mj2"),
    )

    assert result.succeeded
    assert result.job.status == "completed"
    assert not stale_temp.exists()
    persisted = json.loads(manifest.read_text(encoding="utf-8"))
    assert persisted["render_status"] == "completed"


def test_worker_refuses_to_remove_hardlinked_stale_manifest_temp_file(tmp_path):
    store, project = setup_job(tmp_path)
    manifest = project / "artifact_manifest.json"
    manifest.write_text('{"artifacts":{}}', encoding="utf-8")
    external = tmp_path / "external-manifest-temp.json"
    external.write_text('{"keep":"intact"}', encoding="utf-8")
    stale_temp = manifest.with_suffix(".json.tmp")
    try:
        stale_temp.hardlink_to(external)
    except OSError:
        pytest.skip("Hard-link creation is unavailable on this platform")

    result = run_next_render_job(
        store,
        render=fake_render,
        probe=lambda path: VideoProbe(10.0, 1920, 1080, "h264", 1, 0, 30.0,
                                      "mov,mp4,m4a,3gp,3g2,mj2"),
    )

    assert not result.succeeded
    assert "not safe to remove" in result.job.error
    assert external.read_text(encoding="utf-8") == '{"keep":"intact"}'


def test_application_reconciles_manifest_when_worker_crashes_before_queue_completion(tmp_path):
    import hashlib
    from app.agents.video.application import FirstRenderApplication

    data_dir = tmp_path / "data"
    workspace = tmp_path / "workspace"
    project = workspace / "videos" / "first-render" / "plan-123"
    project.mkdir(parents=True)
    output = project / "result.mp4"
    output.write_bytes(b"verified artifact left before queue completion")
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    verification = {
        "container": "mov,mp4,m4a,3gp,3g2,mj2",
        "video_codec": "h264",
        "duration_seconds": 10.0,
        "width": 1920,
        "height": 1080,
        "frame_rate": 30.0,
        "audio_streams": 1,
        "subtitle_streams": 1,
        "artifact_size_bytes": output.stat().st_size,
        "sha256": digest,
    }
    store = RenderJobStore(data_dir / "video-agent-render-queue")
    store.enqueue(
        "fr-plan-123-1",
        project_dir=project,
        output_path=Path("result.mp4"),
        duration_frames=300,
        fps=30,
        width=1920,
        height=1080,
    )
    store.claim_next()
    (project / "artifact_manifest.json").write_text(
        json.dumps({
            "production_status": "rendered",
            "render_status": "completed",
            "artifacts": {
                "final_video": {
                    "path": "result.mp4",
                    "sha256": digest,
                    "size_bytes": output.stat().st_size,
                }
            },
            "render_acceptance": verification,
        }),
        encoding="utf-8",
    )

    app = FirstRenderApplication(data_dir, workspace)

    assert len(app.reconciled_jobs) == 1
    assert app.reconciled_jobs[0].status == "completed"
    assert app.recovered_jobs == ()
    assert app.render_store.get("fr-plan-123-1").verification == verification


def test_application_does_not_reconcile_manifest_when_artifact_hash_changed(tmp_path):
    import hashlib
    from app.agents.video.application import FirstRenderApplication

    data_dir = tmp_path / "data"
    workspace = tmp_path / "workspace"
    project = workspace / "videos" / "first-render" / "plan-456"
    project.mkdir(parents=True)
    output = project / "result.mp4"
    output.write_bytes(b"original artifact")
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    verification = {"sha256": digest, "artifact_size_bytes": output.stat().st_size}
    store = RenderJobStore(data_dir / "video-agent-render-queue")
    store.enqueue(
        "fr-plan-456-1",
        project_dir=project,
        output_path=Path("result.mp4"),
        duration_frames=300,
        fps=30,
        width=1920,
        height=1080,
    )
    store.claim_next()
    (project / "artifact_manifest.json").write_text(
        json.dumps({
            "render_status": "completed",
            "artifacts": {"final_video": {
                "path": "result.mp4",
                "sha256": digest,
                "size_bytes": output.stat().st_size,
            }},
            "render_acceptance": verification,
        }),
        encoding="utf-8",
    )
    output.write_bytes(b"tampered artifact")

    app = FirstRenderApplication(data_dir, workspace)

    assert app.reconciled_jobs == ()
    assert len(app.recovered_jobs) == 1
    assert app.render_store.get("fr-plan-456-1").status == "queued"


def test_application_does_not_reconcile_manifest_for_wrong_render_profile(tmp_path):
    import hashlib
    from app.agents.video.application import FirstRenderApplication

    data_dir = tmp_path / "data"
    workspace = tmp_path / "workspace"
    project = workspace / "videos" / "first-render" / "plan-789"
    project.mkdir(parents=True)
    output = project / "result.mp4"
    output.write_bytes(b"artifact with a valid hash but wrong media profile")
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    verification = {
        "container": "mov,mp4,m4a,3gp,3g2,mj2",
        "video_codec": "h264",
        "duration_seconds": 10.0,
        "width": 1280,
        "height": 720,
        "frame_rate": 30.0,
        "audio_streams": 1,
        "subtitle_streams": 0,
        "artifact_size_bytes": output.stat().st_size,
        "sha256": digest,
    }
    store = RenderJobStore(data_dir / "video-agent-render-queue")
    store.enqueue(
        "fr-plan-789-1",
        project_dir=project,
        output_path=Path("result.mp4"),
        duration_frames=300,
        fps=30,
        width=1920,
        height=1080,
    )
    store.claim_next()
    (project / "artifact_manifest.json").write_text(
        json.dumps({
            "render_status": "completed",
            "artifacts": {"final_video": {
                "path": "result.mp4",
                "sha256": digest,
                "size_bytes": output.stat().st_size,
            }},
            "render_acceptance": verification,
        }),
        encoding="utf-8",
    )

    app = FirstRenderApplication(data_dir, workspace)

    assert app.reconciled_jobs == ()
    assert len(app.recovered_jobs) == 1
    assert app.render_store.get("fr-plan-789-1").status == "queued"


def test_render_queue_bounds_automatic_attempts_and_keeps_failure_history(tmp_path):
    store, _ = setup_job(tmp_path)
    store = RenderJobStore(tmp_path / "queue", max_attempts=2)
    project = tmp_path / "project"
    store.enqueue("bounded-001", project_dir=project, output_path=Path("bounded.mp4"),
                  duration_frames=300, fps=30, width=1920, height=1080)

    first = store.claim_next()
    assert first.attempts == 1
    failed = store.fail(first.job_id, "first renderer failure")
    assert failed.status == "failed"
    assert failed.history[-1]["event"] == "attempt_failed"

    store.retry(failed.job_id)
    second = store.claim_next()
    assert second.attempts == 1
    failed_again = store.fail(second.job_id, "second renderer failure")
    store.retry(failed_again.job_id)
    third = store.claim_next()

    assert third is None
    terminal = store.get("bounded-001")
    assert terminal.status == "failed"
    assert terminal.attempts == 2
    assert terminal.history[-1]["event"] == "retry_exhausted"
    assert len(terminal.history) <= 100


def test_render_queue_manual_retry_resets_attempt_budget_but_preserves_history(tmp_path):
    store, _ = setup_job(tmp_path)
    claimed = store.claim_next()
    failed = store.fail(claimed.job_id, "temporary failure")
    retried = store.retry(failed.job_id)

    assert retried.status == "queued"
    assert retried.attempts == 0
    assert retried.history[-1]["event"] == "manual_retry"
    assert store.claim_next().attempts == 1


def test_render_queue_reads_legacy_record_without_history(tmp_path):
    store, project = setup_job(tmp_path)
    job = store.get("render-001")
    payload = {
        "job_id": job.job_id, "project_dir": job.project_dir,
        "output_path": job.output_path, "duration_frames": job.duration_frames,
        "fps": job.fps, "width": job.width, "height": job.height,
        "status": job.status, "attempts": job.attempts,
        "created_at": job.created_at, "updated_at": job.updated_at,
        "error": None, "verification": None,
    }
    (tmp_path / "queue" / "render-001.json").write_text(json.dumps(payload), encoding="utf-8")

    loaded = store.get("render-001")
    assert loaded.history == ()
    assert store.claim_next().history[-1]["event"] == "attempt_started"


def test_render_queue_recovery_stops_when_attempt_budget_is_exhausted(tmp_path):
    store, _ = setup_job(tmp_path)
    store = RenderJobStore(tmp_path / "queue", max_attempts=1)
    project = tmp_path / "project"
    store.enqueue("stuck-001", project_dir=project, output_path=Path("stuck.mp4"),
                  duration_frames=300, fps=30, width=1920, height=1080)
    claimed = store.claim_next()
    recovered = store.recover_interrupted()

    assert len(recovered) == 1
    assert recovered[0].status == "failed"
    assert recovered[0].history[-1]["event"] == "interrupted_exhausted"
    assert store.claim_next() is None


def test_render_queue_rejects_invalid_retry_limit(tmp_path):
    with pytest.raises(ValueError, match="max_attempts"):
        RenderJobStore(tmp_path / "queue", max_attempts=0)
