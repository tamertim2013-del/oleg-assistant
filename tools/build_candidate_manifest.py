#!/usr/bin/env python3
"""Validate an Oleg Integrated Build Candidate manifest using only the stdlib.

The validator deliberately distinguishes a structurally valid candidate from an
accepted release. Acceptance requires every declared gate to be passed and all
artifact files to exist with matching SHA-256 checksums.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

REQUIRED_GATES = (
    "unit_tests",
    "contract_tests",
    "integration_tests",
    "security_checks",
    "lifecycle_recovery",
    "packaged_smoke",
    "end_to_end",
)
GATE_STATES = {"passed", "failed", "not_run"}
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
CHECKSUM_RE = re.compile(r"^[0-9a-f]{64}$")


class ManifestError(ValueError):
    """Raised when a build candidate manifest is invalid."""


def _require_object(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ManifestError(f"{label} must be a JSON object")
    return value


def _require_text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f"{label} must be a non-empty string")
    return value.strip()


def _validate_commit(value: Any, label: str) -> str:
    commit = _require_text(value, label).lower()
    if not SHA_RE.fullmatch(commit):
        raise ManifestError(f"{label} must be a full 40-character Git commit SHA")
    return commit


def _safe_artifact_path(root: Path, value: Any) -> Path:
    raw = _require_text(value, "artifact.path")
    relative = Path(raw)
    if relative.is_absolute() or ".." in relative.parts:
        raise ManifestError(f"artifact path must stay inside the candidate root: {raw}")
    resolved_root = root.resolve()
    current = resolved_root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ManifestError(f"artifact path must not traverse symbolic links: {raw}")
    target = current.resolve()
    if target != resolved_root and resolved_root not in target.parents:
        raise ManifestError(f"artifact path escapes candidate root: {raw}")
    if not target.is_file():
        raise ManifestError(f"artifact file does not exist or is not a regular file: {raw}")
    return target


def validate_manifest(manifest: Any, root: Path) -> dict[str, Any]:
    data = _require_object(manifest, "manifest")
    if data.get("schema_version") != 1:
        raise ManifestError("schema_version must be 1")

    _require_text(data.get("candidate_version"), "candidate_version")
    _require_text(data.get("created_at"), "created_at")

    core = _require_object(data.get("core"), "core")
    _require_text(core.get("repository"), "core.repository")
    _require_text(core.get("ref"), "core.ref")
    _validate_commit(core.get("commit"), "core.commit")

    services = data.get("services")
    if not isinstance(services, list) or not services:
        raise ManifestError("services must be a non-empty array")
    service_names: set[str] = set()
    for index, item in enumerate(services):
        service = _require_object(item, f"services[{index}]")
        name = _require_text(service.get("name"), f"services[{index}].name")
        if name in service_names:
            raise ManifestError(f"duplicate service name: {name}")
        service_names.add(name)
        _require_text(service.get("version"), f"services[{index}].version")
        _require_text(service.get("repository"), f"services[{index}].repository")
        _require_text(service.get("ref"), f"services[{index}].ref")
        _validate_commit(service.get("commit"), f"services[{index}].commit")
        _require_text(service.get("contract_version"), f"services[{index}].contract_version")

    contracts = data.get("contracts")
    if not isinstance(contracts, list) or not contracts:
        raise ManifestError("contracts must be a non-empty array")
    for index, item in enumerate(contracts):
        contract = _require_object(item, f"contracts[{index}]")
        _require_text(contract.get("name"), f"contracts[{index}].name")
        _require_text(contract.get("version"), f"contracts[{index}].version")
        _validate_commit(contract.get("commit"), f"contracts[{index}].commit")

    gates = _require_object(data.get("checks"), "checks")
    missing_gates = [gate for gate in REQUIRED_GATES if gate not in gates]
    if missing_gates:
        raise ManifestError("missing required checks: " + ", ".join(missing_gates))
    gate_results: dict[str, str] = {}
    for gate in REQUIRED_GATES:
        entry = _require_object(gates[gate], f"checks.{gate}")
        state = _require_text(entry.get("status"), f"checks.{gate}.status")
        if state not in GATE_STATES:
            raise ManifestError(f"checks.{gate}.status must be one of {sorted(GATE_STATES)}")
        gate_results[gate] = state
        if state == "passed":
            _require_text(entry.get("evidence"), f"checks.{gate}.evidence")

    artifacts = data.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts:
        raise ManifestError("artifacts must be a non-empty array")
    verified_artifacts = []
    artifact_names: set[str] = set()
    for index, item in enumerate(artifacts):
        artifact = _require_object(item, f"artifacts[{index}]")
        name = _require_text(artifact.get("name"), f"artifacts[{index}].name")
        if name in artifact_names:
            raise ManifestError(f"duplicate artifact name: {name}")
        artifact_names.add(name)
        target = _safe_artifact_path(root, artifact.get("path"))
        expected = _require_text(artifact.get("sha256"), f"artifacts[{index}].sha256").lower()
        if not CHECKSUM_RE.fullmatch(expected):
            raise ManifestError(f"artifacts[{index}].sha256 must be a 64-character SHA-256 hex digest")
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        if digest != expected:
            raise ManifestError(f"SHA-256 mismatch for artifact: {name}")
        verified_artifacts.append({"name": name, "path": str(artifact["path"]), "sha256": digest})

    rollback = _require_object(data.get("rollback"), "rollback")
    _require_text(rollback.get("previous_candidate"), "rollback.previous_candidate")
    _require_text(rollback.get("backup_ref"), "rollback.backup_ref")

    acceptance = _require_object(data.get("acceptance"), "acceptance")
    status = _require_text(acceptance.get("status"), "acceptance.status")
    if status not in {"candidate", "accepted", "rejected"}:
        raise ManifestError("acceptance.status must be candidate, accepted or rejected")
    all_gates_passed = all(value == "passed" for value in gate_results.values())
    if status == "accepted" and not all_gates_passed:
        raise ManifestError("candidate cannot be accepted until every required check is passed")
    if status == "accepted":
        _require_text(acceptance.get("approved_by"), "acceptance.approved_by")
        _require_text(acceptance.get("approved_at"), "acceptance.approved_at")

    return {
        "valid": True,
        "candidate_version": data["candidate_version"],
        "acceptance_status": status,
        "all_required_checks_passed": all_gates_passed,
        "checks": gate_results,
        "verified_artifacts": verified_artifacts,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="Path to candidate-manifest.json")
    parser.add_argument("--require-accepted", action="store_true",
                        help="Return a failure unless the manifest is explicitly accepted")
    args = parser.parse_args(argv)
    try:
        path = args.manifest.resolve()
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        result = validate_manifest(payload, path.parent)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if args.require_accepted and result["acceptance_status"] != "accepted":
            return 2
        return 0
    except (OSError, json.JSONDecodeError, ManifestError) as exc:
        print(json.dumps({"valid": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
