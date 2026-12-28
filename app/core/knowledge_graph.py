from __future__ import annotations

from typing import Any

from app.core.database import Database


class KnowledgeGraphManager:
    """Projects structured app records into a visual graph without guessing links."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def sync_sources(self) -> dict[str, int]:
        counts = {
            "memories": 0, "reminders": 0, "agent_tasks": 0, "documents": 0,
            "notes": 0, "conversations": 0, "dependencies": 0,
        }
        active_source_ids: dict[str, set[str]] = {
            "memory": set(), "reminder": set(), "note": set(),
            "conversation": set(), "rag_document": set(), "agent_task": set(),
        }

        for item in self.db.list_memories(include_archived=True):
            active_source_ids["memory"].add(str(item["id"]))
            self.db.upsert_knowledge_node(
                node_type="project" if str(item.get("category") or "").lower() == "projects" else "memory",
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
            active_source_ids["reminder"].add(str(item["id"]))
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

        for item in self.db.list_notes():
            active_source_ids["note"].add(str(item["id"]))
            self.db.upsert_knowledge_node(
                node_type="note",
                title=item.get("title") or "Note",
                description=item.get("content") or "",
                source_type="note",
                source_id=str(item["id"]),
                metadata={
                    "created_at": item.get("created_at", ""),
                    "updated_at": item.get("updated_at", ""),
                },
            )
            counts["notes"] += 1

        # Conversation titles and timestamps are projected, but message bodies
        # are deliberately excluded from graph descriptions and metadata.
        for item in self.db.list_conversations(limit=100):
            active_source_ids["conversation"].add(str(item["id"]))
            self.db.upsert_knowledge_node(
                node_type="conversation",
                title=item.get("title") or "Conversation",
                description="",
                source_type="conversation",
                source_id=str(item["id"]),
                metadata={
                    "created_at": item.get("created_at", ""),
                    "updated_at": item.get("updated_at", ""),
                },
            )
            counts["conversations"] += 1

        for item in self.db.list_rag_documents():
            active_source_ids["rag_document"].add(str(item["doc_id"]))
            self.db.upsert_knowledge_node(
                node_type="document", title=item.get("title") or item.get("path") or "Indexed document",
                description=item.get("path") or "", source_type="rag_document", source_id=str(item["doc_id"]),
                metadata={"path": item.get("path", ""), "sha256": item.get("sha256", ""),
                          "chunk_count": item.get("chunk_count", 0), "indexed_at": item.get("indexed_at", "")},
            )
            counts["documents"] += 1

        for item in self.db.list_agent_tasks():
            active_source_ids["agent_task"].add(str(item["id"]))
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

        # Task dependency edges are deterministic relations already recorded
        # by the task engine, not AI-inferred links.
        agent_nodes = {
            str(node["source_id"]): node
            for node in self.db.list_knowledge_nodes()
            if node["source_type"] == "agent_task"
        }
        for task_id in agent_nodes:
            for dependency_id in self.db.get_task_dependencies(task_id):
                dependency = agent_nodes.get(str(dependency_id))
                if dependency is None:
                    continue
                self.db.create_knowledge_edge(
                    source_id=str(agent_nodes[task_id]["id"]),
                    target_id=str(dependency["id"]),
                    relation_type="depends_on",
                    description="Source: task_dependencies table (managed projection).",
                )
                counts["dependencies"] += 1

        # The conversation sidebar is capped at 100, but reconciliation uses all IDs
        # so older conversations are not incorrectly marked stale.
        active_source_ids["conversation"] = self.db.list_all_conversation_ids()
        for source_type, source_ids in active_source_ids.items():
            self.db.mark_stale_knowledge_nodes(source_type, source_ids)

        return counts

    def propose_document_mentions(self) -> int:
        """Create reviewable suggestions only when a document chunk names a graph node verbatim."""
        import re
        nodes = self.db.list_knowledge_nodes()
        excluded_types = {"finance", "finance_transaction", "transaction", "financial_record"}
        documents = {
            str(node["source_id"]): node for node in nodes
            if node["source_type"] == "rag_document"
            and (node.get("metadata") or {}).get("projection_status") != "stale"
        }
        candidates = [
            node for node in nodes
            if node["source_type"] != "rag_document"
            and str(node.get("source_type") or "").lower() not in excluded_types
            and str(node.get("node_type") or "").lower() not in excluded_types
            and (node.get("metadata") or {}).get("projection_status") != "stale"
            and not (
                str(node.get("source_type") or "").lower() == "memory"
                and bool((node.get("metadata") or {}).get("archived"))
            )
            and len(str(node.get("title") or "").strip()) >= 4
        ]
        created = 0
        for doc_id, document in documents.items():
            for chunk in self.db.list_rag_chunks(doc_id):
                text = str(chunk.get("text") or "")
                if not text: continue
                for node in candidates:
                    title = str(node["title"]).strip()
                    match = re.search(r"(?<!\w)" + re.escape(title) + r"(?!\w)", text, re.IGNORECASE)
                    if not match: continue
                    start, end = max(0, match.start()-70), min(len(text), match.end()+90)
                    evidence = " ".join(text[start:end].split())
                    self.db.add_knowledge_edge_suggestion(
                        source_id=document["id"], target_id=node["id"], relation_type="mentions",
                        evidence_text=evidence, evidence_source_type="rag_chunk",
                        evidence_source_id=str(chunk["chunk_id"]), confidence=0.92,
                    )
                    created += 1
        return created

    def snapshot(self) -> dict[str, Any]:
        return {
            "knowledge_nodes": self.db.list_knowledge_nodes(),
            "knowledge_edges": self.db.list_knowledge_edges(),
            "knowledge_suggestions": self.db.list_knowledge_edge_suggestions(),
        }
