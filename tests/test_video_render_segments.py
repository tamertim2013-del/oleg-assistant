from __future__ import annotations

import app.skills.video_agent.render_segments as render_segments_module

import json

import pytest

from app.skills.video_agent.render_segments import (
    SegmentArtifactError,
    build_segment_fingerprint,
    file_sha256,
    project_source_digest,
    renderer_source_digest,
    read_segment_metadata,
    validate_segment_probe,
    write_concat_manifest,
    write_segment_metadata,
)


def test_project_digest_is_stable_and_ignores_generated_render_outputs(tmp_path):
    (tmp_path / "score.json").write_text('{"fps":30}', encoding="utf-8")
    first = project_source_digest(tmp_path)
    (tmp_path / "look").mkdir()
    (tmp_path / "look" / "picture.mp4").write_bytes(b"render output")
    (tmp_path / "render_state.json").write_text("{}", encoding="utf-8")
    assert project_source_digest(tmp_path) == first
    (tmp_path / "render_plan.json").write_text('{"status":"complete"}', encoding="utf-8")
    (tmp_path / "audio").mkdir()
    (tmp_path / "audio" / "fx.wav").write_bytes(b"generated effects")
    (tmp_path / "audio" / "mix.m4a").write_bytes(b"generated mix")
    (tmp_path / f"{tmp_path.name}.mp4").write_bytes(b"final output")
    (tmp_path / f"{tmp_path.name}.srt").write_text("captions", encoding="utf-8")
    assert project_source_digest(tmp_path) == first
    (tmp_path / "film.mjs").write_text("export default () => {};", encoding="utf-8")
    assert project_source_digest(tmp_path) != first


def test_project_digest_rejects_symlinked_inputs(tmp_path):
    source = tmp_path / "source.txt"
    source.write_text("input", encoding="utf-8")
    link = tmp_path / "linked.txt"
    try:
        link.symlink_to(source)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are unavailable")
    with pytest.raises(SegmentArtifactError, match="symbolic link"):
        project_source_digest(tmp_path)


def test_segment_fingerprint_changes_with_timeline_or_render_settings():
    common = dict(
        project_digest="a" * 64, renderer_revision="pinned-commit",
        segment_index=1, start_seconds=0, end_seconds=300,
        width=1920, height=1080, fps=30, quality="final", encoder="h264_mf",
    )
    original = build_segment_fingerprint(**common)
    assert build_segment_fingerprint(**common) == original
    assert build_segment_fingerprint(**{**common, "start_seconds": 300, "end_seconds": 600}) != original
    assert build_segment_fingerprint(**{**common, "fps": 60}) != original
    assert build_segment_fingerprint(**{**common, "renderer_revision": "new-commit"}) != original
    with pytest.raises(SegmentArtifactError, match="finite"):
        build_segment_fingerprint(**{**common, "end_seconds": float("inf")})


def test_segment_probe_requires_matching_duration_dimensions_fps_codec_and_audio():
    probe = {
        "format": {"duration": "300.0"},
        "streams": [{
            "codec_type": "video", "codec_name": "h264",
            "width": 1920, "height": 1080, "avg_frame_rate": "30/1",
        }],
    }
    checked = validate_segment_probe(
        probe, duration_seconds=300, width=1920, height=1080,
        fps=30, video_codec="h264", audio_expected=False,
    )
    assert checked["duration_seconds"] == 300
    with pytest.raises(SegmentArtifactError, match="duration"):
        validate_segment_probe(
            probe, duration_seconds=299, width=1920, height=1080,
            fps=30, video_codec="h264",
        )
    with pytest.raises(SegmentArtifactError, match="frame rate"):
        validate_segment_probe(
            {**probe, "streams": [{**probe["streams"][0], "avg_frame_rate": "25/1"}]},
            duration_seconds=300, width=1920, height=1080,
            fps=30, video_codec="h264",
        )


def test_segment_metadata_is_atomic_and_bound_to_fingerprint(tmp_path):
    path = tmp_path / "render_segments" / "segment-0001.json"
    write_segment_metadata(path, {"fingerprint": "b" * 64, "status": "completed"})
    loaded = read_segment_metadata(path, expected_fingerprint="b" * 64)
    assert loaded["status"] == "completed"
    with pytest.raises(SegmentArtifactError, match="stale"):
        read_segment_metadata(path, expected_fingerprint="c" * 64)
    assert json.loads(path.read_text(encoding="utf-8"))["schema_version"] == 1


def test_concat_manifest_is_atomic_and_escapes_special_path_characters(tmp_path):
    segment = tmp_path / "folder with spaces" / "scene'one.mp4"
    segment.parent.mkdir()
    segment.write_bytes(b"mp4")
    manifest = tmp_path / "render_segments" / "concat.txt"

    write_concat_manifest(manifest, [segment])

    contents = manifest.read_text(encoding="utf-8")
    expected_path = segment.resolve().as_posix().replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))
    assert contents == f"file '{expected_path}'\n"
    assert not list(manifest.parent.glob("*.tmp"))


def test_concat_manifest_rejects_missing_or_unsafe_segments(tmp_path):
    manifest = tmp_path / "concat.txt"
    with pytest.raises(SegmentArtifactError, match="At least one"):
        write_concat_manifest(manifest, [])
    with pytest.raises(SegmentArtifactError, match="missing or unsafe"):
        write_concat_manifest(manifest, [tmp_path / "missing.mp4"])


def test_renderer_digest_tracks_exact_source_bundle_and_rejects_missing_files(tmp_path):
    renderer = tmp_path / "renderer"
    renderer.mkdir()
    (renderer / "film.mjs").write_text("frame A", encoding="utf-8")
    (renderer / "host.mjs").write_text("worker A", encoding="utf-8")
    first = renderer_source_digest(renderer, ("film.mjs", "host.mjs"))
    assert renderer_source_digest(renderer, ("film.mjs", "host.mjs")) == first

    (renderer / "host.mjs").write_text("worker B", encoding="utf-8")
    assert renderer_source_digest(renderer, ("film.mjs", "host.mjs")) != first

    with pytest.raises(SegmentArtifactError, match="missing or unsafe"):
        renderer_source_digest(renderer, ("film.mjs", "score.mjs"))


def test_project_digest_rejects_symlinked_project_root(tmp_path):
    actual = tmp_path / "actual"
    actual.mkdir()
    (actual / "score.json").write_text("{}", encoding="utf-8")
    alias = tmp_path / "alias"
    try:
        alias.symlink_to(actual, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("directory symlinks are unavailable")
    with pytest.raises(SegmentArtifactError, match="Project directory"):
        project_source_digest(alias)


def test_renderer_digest_recursively_tracks_assets_and_rejects_symlinks(tmp_path):
    renderer = tmp_path / "renderer"
    scripts = renderer / "scripts" / "film"
    fonts = renderer / "fonts"
    scripts.mkdir(parents=True)
    fonts.mkdir()
    (scripts / "film.mjs").write_text("scene A", encoding="utf-8")
    (fonts / "font.woff2").write_bytes(b"font A")
    first = renderer_source_digest(renderer, ("scripts/film", "fonts"))

    (fonts / "font.woff2").write_bytes(b"font B")
    assert renderer_source_digest(renderer, ("scripts/film", "fonts")) != first

    outside = tmp_path / "outside.woff2"
    outside.write_bytes(b"outside")
    link = fonts / "linked.woff2"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are unavailable")
    with pytest.raises(SegmentArtifactError, match="missing or unsafe"):
        renderer_source_digest(renderer, ("fonts",))

def test_segment_file_hash_detects_artifact_changes_and_rejects_symlinks(tmp_path):
    media = tmp_path / "segment.mp4"
    media.write_bytes(b"valid media bytes")
    first = file_sha256(media)
    assert file_sha256(media) == first
    media.write_bytes(b"changed media bytes")
    assert file_sha256(media) != first

    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"outside")
    link = tmp_path / "linked.mp4"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are unavailable")
    with pytest.raises(SegmentArtifactError, match="missing or unsafe"):
        file_sha256(link)

def test_segment_probe_rejects_non_finite_expected_duration():
    with pytest.raises(SegmentArtifactError, match="finite and positive"):
        validate_segment_probe({}, duration_seconds=float("inf"), width=1920, height=1080, fps=30, video_codec="h264")

def test_render_plan_records_draft_and_final_segment_execution_atomically(tmp_path):
    from app.skills.video_agent.render_segments import update_render_plan

    plan_path = tmp_path / "render_plan.json"
    plan_path.write_text(json.dumps({
        "schema_version": 1,
        "execution_status": "tracked_per_quality",
        "executions": {},
        "segments": [
            {"index": 1, "start_seconds": 0, "end_seconds": 300},
            {"index": 2, "start_seconds": 300, "end_seconds": 305},
        ],
    }), encoding="utf-8")

    update_render_plan(plan_path, "draft", "running", segment_count=2)
    update_render_plan(
        plan_path, "draft", "running", segment_index=1,
        segment_status="completed", file_name="draft-0001.mp4", sha256="a" * 64,
    )
    update_render_plan(
        plan_path, "draft", "running", segment_index=2,
        segment_status="reused", file_name="draft-0002.mp4", sha256="b" * 64,
    )
    update_render_plan(
        plan_path, "draft", "completed", rendered_segments=1,
        reused_segments=1, assembled_path="look/picture.mp4", duration_seconds=305,
    )
    update_render_plan(plan_path, "final", "running", segment_count=2)

    saved = json.loads(plan_path.read_text(encoding="utf-8"))
    assert saved["executions"]["draft"]["status"] == "completed"
    assert saved["executions"]["draft"]["segments"]["1"]["status"] == "completed"
    assert saved["executions"]["draft"]["segments"]["2"]["status"] == "reused"
    assert saved["executions"]["final"]["status"] == "running"
    assert saved["executions"]["draft"]["assembled_path"] == "look/picture.mp4"

    update_render_plan(plan_path, "draft", "running", segment_count=1)
    restarted = json.loads(plan_path.read_text(encoding="utf-8"))
    assert restarted["executions"]["draft"]["segments"] == {}
    assert "assembled_path" not in restarted["executions"]["draft"]

    # A new attempt must propagate failure into the newly reset state, not a
    # detached dictionary left over from the previous attempt.
    update_render_plan(
        plan_path, "draft", "running", segment_index=1,
        segment_status="running", start_seconds=0, end_seconds=300,
    )
    update_render_plan(plan_path, "draft", "failed", error="renderer failed after restart")
    failed = json.loads(plan_path.read_text(encoding="utf-8"))
    assert failed["executions"]["draft"]["segments"]["1"]["status"] == "failed"
    assert failed["executions"]["draft"]["segments"]["1"]["error"] == "renderer failed after restart"
    assert not list(tmp_path.glob("*.tmp"))


def test_render_plan_marks_interrupted_segment_failed_on_render_error(tmp_path):
    from app.skills.video_agent.render_segments import update_render_plan

    plan_path = tmp_path / "render_plan.json"
    plan_path.write_text(json.dumps({
        "schema_version": 1,
        "segments": [{"index": 1, "start_seconds": 0, "end_seconds": 300}],
        "executions": {"draft": {
            "status": "running",
            "segments": {"1": {"status": "running"}},
        }},
    }), encoding="utf-8")

    update_render_plan(plan_path, "draft", "failed", error="encoder failed")
    saved = json.loads(plan_path.read_text(encoding="utf-8"))
    assert saved["executions"]["draft"]["status"] == "failed"
    assert saved["executions"]["draft"]["segments"]["1"]["status"] == "failed"
    assert saved["executions"]["draft"]["segments"]["1"]["error"] == "encoder failed"


def test_render_plan_reconciles_segments_to_actual_narration_duration(tmp_path):
    from app.skills.video_agent.render_segments import update_render_plan

    plan_path = tmp_path / "render_plan.json"
    plan_path.write_text(json.dumps({
        "schema_version": 1,
        "segments": [{"index": 1, "start_seconds": 0, "end_seconds": 30}],
    }), encoding="utf-8")

    update_render_plan(
        plan_path, "draft", "running", segment_count=2,
        planned_segments=[
            {"index": 1, "start_seconds": 0, "end_seconds": 300, "duration_seconds": 300, "status": "pending"},
            {"index": 2, "start_seconds": 300, "end_seconds": 305, "duration_seconds": 5, "status": "pending"},
        ],
    )
    update_render_plan(
        plan_path, "draft", "running", segment_index=2,
        segment_status="running", start_seconds=300, end_seconds=305,
    )
    saved = json.loads(plan_path.read_text(encoding="utf-8"))
    assert len(saved["segments"]) == 2
    assert saved["segments"][1]["end_seconds"] == 305
    assert saved["executions"]["draft"]["segments"]["2"]["status"] == "running"


def test_render_plan_rejects_unknown_segment_and_preserves_invalid_file(tmp_path):
    from app.skills.video_agent.render_segments import SegmentArtifactError, update_render_plan

    plan_path = tmp_path / "render_plan.json"
    original = json.dumps({"schema_version": 1, "segments": [{"index": 1}]})
    plan_path.write_text(original, encoding="utf-8")
    with pytest.raises(SegmentArtifactError, match="does not contain"):
        update_render_plan(
            plan_path, "draft", "running", segment_index=2, segment_status="running",
        )
    assert plan_path.read_text(encoding="utf-8") == original


def test_segment_metadata_writer_cleans_temp_after_unexpected_error(tmp_path, monkeypatch):
    target = tmp_path / "render_segments" / "segment.json"
    target.parent.mkdir()

    def fail_dump(*args, **kwargs):
        raise RuntimeError("simulated metadata serialization failure")

    monkeypatch.setattr(render_segments_module.json, "dump", fail_dump)
    with pytest.raises(RuntimeError, match="simulated metadata serialization failure"):
        write_segment_metadata(target, {"fingerprint": "a" * 64, "status": "completed"})
    assert not target.exists()
    assert not list(target.parent.glob("*.tmp"))


def test_concat_manifest_writer_cleans_temp_after_unexpected_error(tmp_path, monkeypatch):
    segment = tmp_path / "segment.mp4"
    segment.write_bytes(b"fixture")
    manifest = tmp_path / "render_segments" / "concat.txt"
    manifest.parent.mkdir()

    def fail_replace(*args, **kwargs):
        raise RuntimeError("simulated manifest replace failure")

    monkeypatch.setattr(render_segments_module.os, "replace", fail_replace)
    with pytest.raises(RuntimeError, match="simulated manifest replace failure"):
        write_concat_manifest(manifest, [segment])
    assert not manifest.exists()
    assert not list(manifest.parent.glob("*.tmp"))
