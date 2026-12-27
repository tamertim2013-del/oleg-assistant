from __future__ import annotations

import os
import sys
from pathlib import Path


def get_data_dir() -> Path:
    """Return Oleg's per-user local data directory."""
    base = os.getenv("LOCALAPPDATA")
    if base:
        path = Path(base) / "OlegAssistant"
    else:
        path = Path.home() / ".oleg_assistant"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_install_dir() -> Path:
    """Return the directory containing Oleg.exe, or the source checkout root."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]
