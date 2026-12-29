from pathlib import Path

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
