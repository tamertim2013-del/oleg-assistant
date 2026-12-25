from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import json

@dataclass(frozen=True)
class Skill:
    id: str
    name: str
    description: str
    status: str
    requires: tuple[str, ...]
    risk: str

class SkillCatalog:
    """Explicit built-in catalog; no downloaded code is executed automatically."""
    def __init__(self, root: Path | None = None):
        self.root = root or Path(__file__).parent
        self._skills = {
            "yt-dlp": Skill("yt-dlp", "Загрузка медиа", "Загрузка доступных пользователю видео и аудио по URL.", "wrapper_ready_install_required", ("yt-dlp",), "medium"),
            "autoclip": Skill("autoclip", "AutoClip", "Локальный поиск моментов и создание коротких клипов.", "external_setup_required", ("AutoClip service/MCP",), "medium"),
            "postiz": Skill("postiz", "Postiz", "Планирование и публикация контента через подключённый Postiz.", "external_setup_required", ("Postiz server + OAuth",), "high"),
        }
    def list(self) -> list[dict]:
        return [s.__dict__ for s in self._skills.values()]
    def get(self, skill_id: str) -> Skill:
        if skill_id not in self._skills: raise KeyError(skill_id)
        return self._skills[skill_id]
