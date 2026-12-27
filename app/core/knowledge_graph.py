from __future__ import annotations

from typing import Any

from app.core.database import Database


class KnowledgeGraphManager:
    """Projects structured app records into a visual graph without guessing links."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def sync_sources(self) -> dict[str, int]:
        counts = {"memories": 0, "reminders": 0, "agent_tasks": 0}

        for item in self.db.list_memories(include_archived=True):
            self.db.upsert_knowledge_node(
                node_type="memory",
                title=item.get("title") or "Memory",
                description=item.get("content") or "",
                source_type="memory",
                source_id=str(item["id"]),
                metadata={
                    "category": item.get("category", "general"),
                    "tags": item.get("tags", ""),
                    "pinned": bool(item.get("pinned")),
                    "archived": bool(item.get("archived")),
                    "updated_at": item.get("updated_at", ""),
                },
            )
            counts["memories"] += 1

        for item in self.db.list_tasks():
            self.db.upsert_knowledge_node(
                node_type="task",
                title=item.get("title") or "Reminder",
                description="",
                source_type="reminder",
                source_id=str(item["id"]),
                metadata={
                    "status": item.get("status", ""),
                    "due_at": item.get("due_at"),
                    "completed_at": item.get("completed_at"),
                },
            )
            counts["reminders"] += 1

        for item in self.db.list_agent_tasks():
            self.db.upsert_knowledge_node(
                node_type="agent_task",
                title=item.get("title") or "Agent task",
                description=item.get("description") or "",
                source_type="agent_task",
                source_id=str(item["id"]),
                metadata={
                    "status": item.get("status", ""),
                    "priority": item.get("priority", "normal"),
                    "created_at": item.get("created_at", ""),
                    "updated_at": item.get("updated_at", ""),
                },
            )
            counts["agent_tasks"] += 1

        return counts

    def snapshot(self) -> dict[str, Any]:
        return {
            "knowledge_nodes": self.db.list_knowledge_nodes(),
            "knowledge_edges": self.db.list_knowledge_edges(),
        }
