from __future__ import annotations

from typing import Any

from app.core.database import Database


class KnowledgeGraphManager:
    """Projects structured app records into a visual graph without guessing links."""

    def __init__(self, db: Database, knowledge_core: Any | None = None) -> None:
        self.db = db
        self.knowledge_core = knowledge_core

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

        if self.knowledge_core is not None:
            self.sync_first_party_core()
        return counts

    def sync_first_party_core(self) -> dict[str, int]:
        """Project Oleg-owned knowledge into the existing interactive graph store."""
        if self.knowledge_core is None:
            return {"documents": 0, "entities": 0, "relations": 0}
        documents = self.knowledge_core.list_documents(limit=500)
        graph = self.knowledge_core.graph_snapshot(limit=2000)
        active_documents: set[str] = set()
        active_entities: set[str] = set()
        projected: dict[str, str] = {}
        counts = {"documents": 0, "entities": 0, "relations": 0}

        for document in documents:
            source_id = str(document["id"])
            active_documents.add(source_id)
            projected[source_id] = self.db.upsert_knowledge_node(
                node_type="document",
                title=str(document.get("title") or "Knowledge document"),
                description=str(document.get("content") or "")[:4000],
                source_type="oleg_knowledge_document",
                source_id=source_id,
                metadata={
                    "first_party": True,
                    "document_type": document.get("document_type", "note"),
                    "content_hash": document.get("content_hash", ""),
                    "updated_at": document.get("updated_at", ""),
                    "source_count": len(document.get("sources") or []),
                },
            )
            counts["documents"] += 1

        for entity in graph["entities"]:
            source_id = str(entity["id"])
            active_entities.add(source_id)
            projected[source_id] = self.db.upsert_knowledge_node(
                node_type=str(entity.get("entity_type") or "concept"),
                title=str(entity.get("canonical_name") or "Knowledge entity"),
                description=str(entity.get("description") or "")[:4000],
                source_type="oleg_knowledge_entity",
                source_id=source_id,
                metadata={
                    "first_party": True,
                    "group_key": entity.get("group_key", ""),
                    "knowledge_entity_type": entity.get("entity_type", "concept"),
                    "updated_at": entity.get("updated_at", ""),
                },
            )
            counts["entities"] += 1

        for relation in graph["relations"]:
            source = projected.get(str(relation["source_entity_id"]))
            target = projected.get(str(relation["target_entity_id"]))
            if not source or not target:
                continue
            self.db.create_knowledge_edge(
                source_id=source,
                target_id=target,
                relation_type=str(relation["relation_type"]),
                description=(
                    "Oleg Knowledge Core confirmed relation; "
                    f"relation_id={relation['id']}; confidence={relation['confidence']}; "
                    f"evidence_document_id={relation.get('evidence_document_id') or ''}"
                ),
            )
            counts["relations"] += 1

        self.db.mark_stale_knowledge_nodes("oleg_knowledge_document", active_documents)
        self.db.mark_stale_knowledge_nodes("oleg_knowledge_entity", active_entities)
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

    def review_first_party_suggestion(self, suggestion_id: str, accept: bool) -> bool:
        """Review a pending relation in Oleg's canonical Knowledge Core."""
        if self.knowledge_core is None:
            return False
        pending = self.knowledge_core.graph_snapshot(limit=2000).get("suggestions", [])
        if not any(str(item.get("id")) == str(suggestion_id) for item in pending):
            return False
        self.knowledge_core.review_relation_suggestion(suggestion_id, accept=bool(accept))
        self.sync_first_party_core()
        return True

    def snapshot(self) -> dict[str, Any]:
        suggestions = self.db.list_knowledge_edge_suggestions()
        nodes = self.db.list_knowledge_nodes()
        if self.knowledge_core is not None:
            core_suggestions = self.knowledge_core.graph_snapshot(limit=2000).get("suggestions", [])
            projected = {
                (str(node.get("source_type")), str(node.get("source_id"))): str(node["id"])
                for node in nodes
                if node.get("source_type") in {"oleg_knowledge_entity", "oleg_knowledge_document"}
            }
            for item in core_suggestions:
                source = projected.get(("oleg_knowledge_entity", str(item["source_entity_id"])))
                target = projected.get(("oleg_knowledge_entity", str(item["target_entity_id"])))
                if not source or not target:
                    continue
                suggestions.append({
                    "id": str(item["id"]),
                    "source_id": source,
                    "target_id": target,
                    "relation_type": str(item["relation_type"]),
                    "evidence_text": str(item.get("evidence_text") or ""),
                    "evidence_source_type": "oleg_knowledge_document",
                    "evidence_source_id": str(item.get("evidence_document_id") or ""),
                    "confidence": float(item.get("confidence") or 0.0),
                    "status": "pending",
                    "first_party_core": True,
                })
        return {
            "knowledge_nodes": nodes,
            "knowledge_edges": self.db.list_knowledge_edges(),
            "knowledge_suggestions": suggestions,
        }


    def propose_first_party_semantic_relations(self, model: str, *, client: Any | None = None,
                                               max_chunks: int = 24) -> dict[str, int]:
        """Run bounded local semantic extraction into the canonical review ledger."""
        if self.knowledge_core is None:
            raise ValueError("First-party Knowledge Core is not configured")
        from app.core.semantic_knowledge_extractor import SemanticKnowledgeExtractor
        return SemanticKnowledgeExtractor(
            self.db, client=client, knowledge_core=self.knowledge_core
        ).propose_first_party_relations(model, max_chunks=max_chunks)
