from __future__ import annotations

import os
from pathlib import Path


def get_data_dir() -> Path:
    """Возвращает локальную папку данных приложения в профиле Windows."""
    base = os.getenv("LOCALAPPDATA")
    if base:
        path = Path(base) / "OlegAssistant"
    else:
        path = Path.home() / ".oleg_assistant"
    path.mkdir(parents=True, exist_ok=True)
    return path
