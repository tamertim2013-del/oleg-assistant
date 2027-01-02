from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ACCEPTANCE_SCRIPT = ROOT / "tests" / "windows" / "Test-TransactionalInstall.ps1"


@pytest.mark.skipif(os.name != "nt", reason="transactional installer acceptance requires Windows PowerShell")
def test_transactional_installer_rollback_and_interruption_acceptance():
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ACCEPTANCE_SCRIPT),
            "-RepositoryRoot",
            str(ROOT),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=240,
        check=False,
    )
    output = "\\n".join(part for part in (result.stdout, result.stderr) if part)
    assert result.returncode == 0, (
        "Transactional installer acceptance failed with exit code "
        f"{result.returncode}.\\n{output}"
    )
    assert "PASS: invalid transaction paths are rejected before filesystem mutation and logged." in output
    assert "PASS: failed health-check restores previous binaries, preserves user data and never emits a success marker." in output
    assert "PASS: successful transaction activates new payload and retains rollback backup." in output
    assert "PASS: interrupted activation is recovered from journal before next update." in output
