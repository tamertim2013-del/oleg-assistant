from __future__ import annotations

import re
from typing import Any

from app.core.database import Database


_SAVE_PREFIX = re.compile(
    r"^\s*(?:запомни(?:,\s*что)?|сохрани\s+в\s+память|добавь\s+в\s+память|не\s+забывай(?:,\s*что)?)\s*[:—-]?\s*(.+?)\s*$",
    re.IGNORECASE | re.DOTALL,
)
_STOP_WORDS = {
    "это", "что", "как", "для", "или", "при", "про", "мне", "меня", "мой", "моя",
    "мои", "мое", "твой", "твоя", "твои", "этот", "эта", "эти", "есть", "был",
    "будет", "чтобы", "пожалуйста", "запомни", "сохрани", "память", "надо", "нужно",
}


class MemoryManager:
    """Явно сохраняемая долговременная память с простым локальным поиском."""

    def __init__(self, db: Database) -> None:
        self.db = db

    @staticmethod
    def _tokens(text: str) -> set[str]:
        return {
            token.lower() for token in re.findall(r"[a-zа-яё0-9]{3,}", text.lower())
            if token.lower() not in _STOP_WORDS
        }

    @staticmethod
    def _category_for(text: str) -> str:
        value = text.lower()
        if any(word in value for word in ("проект", "оле", "разработ", "приложен", "работаю над")):
            return "projects"
        if any(word in value for word in ("предпочитаю", "люблю", "нравится", "предпочтение", "любимый")):
            return "preferences"
        if any(word in value for word in ("работаю", "должность", "компан", "заказчик", "клиент")):
            return "work"
        return "general"

    def try_save_explicit(self, text: str) -> dict[str, str] | None:
        """Сохраняет только команды с явной просьбой пользователя запомнить."""
        match = _SAVE_PREFIX.match(text)
        if not match:
            return None
        content = match.group(1).strip().strip(" .!\n\t")
        if len(content) < 3:
            return None
        title = content[:72].strip().rstrip(".,:;—-")
        if len(content) > 72:
            title += "…"
        category = self._category_for(content)
        memory_id = self.db.create_memory(
            title=title or "Важная информация",
            content=content,
            category=category,
            tags=category,
            source="explicit_user_instruction",
        )
        return {"id": memory_id, "title": title, "content": content, "category": category}

    def search(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        memories = self.db.list_memories()
        if not memories:
            return []
        query_tokens = self._tokens(query)
        query_lower = query.lower().strip()
        scored: list[tuple[float, dict[str, Any]]] = []
        for memory in memories:
            searchable = " ".join((memory["title"], memory["content"], memory["category"], memory["tags"]))
            searchable_lower = searchable.lower()
            memory_tokens = self._tokens(searchable)
            overlap = len(query_tokens & memory_tokens)
            score = float(overlap)
            if query_lower and len(query_lower) > 4 and query_lower in searchable_lower:
                score += 4.0
            if memory["pinned"]:
                score += 1.5
            if overlap == 0 and not memory["pinned"]:
                continue
            scored.append((score, memory))
        scored.sort(key=lambda pair: (pair[0], pair[1]["updated_at"]), reverse=True)
        return [item for _, item in scored[:limit]]

    def context_for(self, query: str, limit: int = 8) -> str:
        memories = self.search(query, limit=limit)
        if not memories:
            return ""
        lines = ["Проверенные записи долговременной памяти пользователя (используй только их; не додумывай факты):"]
        for item in memories:
            lines.append(f"- [{item['category']}] {item['content']}")
        return "\n".join(lines)

    def all_memories_summary(self, limit: int = 20) -> str:
        memories = self.db.list_memories()[:limit]
        if not memories:
            return "Долговременная память пока пуста."
        return "\n".join(f"- {item['content']}" for item in memories)
