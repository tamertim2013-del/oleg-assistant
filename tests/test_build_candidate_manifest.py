from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from tools.build_candidate_manifest import ManifestError, validate_manifest


def make_manifest(root: Path) -> dict:
    artifact = root / "Oleg-4.3.0-windows-x64.zip"
    artifact.write_bytes(b"test build artifact")
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    passed = {"status": "passed", "evidence": "CI run #123"}
    return {
        "schema_version": 1,
        "candidate_version": "4.3.0-rc.1",
        "created_at": "2026-12-29T00:00:00Z",
        "core": {
            "repository": "owner/oleg",
            "ref": "dev/4.3.0",
            "commit": "a" * 40,
        },
        "services": [{
            "name": "video-agent",
            "version": "0.4.0",
            "repository": "owner/oleg",
            "ref": "feat/video-agent",
            "commit": "b" * 40,
            "contract_version": "1.0.0",
        }],
        "contracts": [{
            "name": "worker-call",
            "version": "1.0.0",
            "commit": "c" * 40,
        }],
        "checks": {
            "unit_tests": dict(passed),
            "contract_tests": dict(passed),
            "integration_tests": dict(passed),
            "security_checks": dict(passed),
            "lifecycle_recovery": dict(passed),
            "packaged_smoke": dict(passed),
            "end_to_end": dict(passed),
        },
        "artifacts": [{
            "name": "windows-x64",
            "path": artifact.name,
            "sha256": digest,
        }],
        "rollback": {
            "previous_candidate": "4.2.9",
            "backup_ref": "backup/pre-release",
        },
        "acceptance": {
            "status": "accepted",
            "approved_by": "release-owner",
            "approved_at": "2026-12-29T01:00:00Z",
        },
    }


def test_valid_accepted_candidate_verifies_artifact_and_all_gates(tmp_path: Path) -> None:
    result = validate_manifest(make_manifest(tmp_path), tmp_path)
    assert result["valid"] is True
    assert result["acceptance_status"] == "accepted"
    assert result["all_required_checks_passed"] is True
    assert result["verified_artifacts"][0]["name"] == "windows-x64"


def test_candidate_cannot_be_accepted_with_unrun_end_to_end_gate(tmp_path: Path) -> None:
    manifest = make_manifest(tmp_path)
    manifest["checks"]["end_to_end"] = {"status": "not_run"}
    with pytest.raises(ManifestError, match="every required check"):
        validate_manifest(manifest, tmp_path)


def test_artifact_checksum_mismatch_is_rejected(tmp_path: Path) -> None:
    manifest = make_manifest(tmp_path)
    manifest["artifacts"][0]["sha256"] = "0" * 64
    with pytest.raises(ManifestError, match="SHA-256 mismatch"):
        validate_manifest(manifest, tmp_path)


def test_artifact_path_traversal_is_rejected(tmp_path: Path) -> None:
    manifest = make_manifest(tmp_path)
    manifest["artifacts"][0]["path"] = "../outside.zip"
    with pytest.raises(ManifestError, match="stay inside"):
        validate_manifest(manifest, tmp_path)


def test_candidate_requires_full_commit_sha(tmp_path: Path) -> None:
    manifest = make_manifest(tmp_path)
    manifest["core"]["commit"] = "abc123"
    with pytest.raises(ManifestError, match="full 40-character"):
        validate_manifest(manifest, tmp_path)


def test_duplicate_service_names_are_rejected(tmp_path: Path) -> None:
    manifest = make_manifest(tmp_path)
    manifest["services"].append(dict(manifest["services"][0]))
    with pytest.raises(ManifestError, match="duplicate service"):
        validate_manifest(manifest, tmp_path)


def test_candidate_status_may_be_valid_before_acceptance(tmp_path: Path) -> None:
    manifest = make_manifest(tmp_path)
    manifest["acceptance"] = {"status": "candidate"}
    manifest["checks"]["end_to_end"] = {"status": "not_run"}
    result = validate_manifest(manifest, tmp_path)
    assert result["valid"] is True
    assert result["acceptance_status"] == "candidate"
    assert result["all_required_checks_passed"] is False
