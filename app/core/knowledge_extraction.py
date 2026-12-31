from __future__ import annotations

"""Conservative, evidence-backed relation candidate extraction for Oleg Knowledge Core."""

import re
from typing import Any


class KnowledgeExtractionError(ValueError):
    pass


# Only explicit, directional constructions are recognized. No model-generated claims
# and no automatic activation of graph edges are performed here.
_RELATION_CUES: tuple[tuple[str, str], ...] = (
    ("depends_on", r"(?:depends\s+on|depends\s+upon|зависит\s+от)"),
    ("part_of", r"(?:is\s+part\s+of|part\s+of|является\s+частью|входит\s+в)"),
    ("supports", r"(?:supports|поддерживает)"),
    ("contradicts", r"(?:contradicts|противоречит)"),
)


class KnowledgeRelationExtractor:
    """Find explicit relations between entities already present in the knowledge graph."""

    def __init__(self, knowledge_core: Any, *, max_gap_chars: int = 160) -> None:
        self.core = knowledge_core
        self.max_gap_chars = max(20, min(int(max_gap_chars), 500))

    @staticmethod
    def _occurrences(text: str, name: str) -> list[tuple[int, int]]:
        pattern = re.compile(r"(?<!\w)" + re.escape(name) + r"(?!\w)", re.IGNORECASE)
        return [(m.start(), m.end()) for m in pattern.finditer(text)]

    @staticmethod
    def _cue_between(text: str) -> tuple[str, str] | None:
        # Do not infer an edge across sentence or clause boundaries.
        if re.search(r"[.!?;\\n]", text):
            return None
        for relation, pattern in _RELATION_CUES:
            match = re.search(r"(?<!\w)(?:" + pattern + r")(?!\w)", text, re.IGNORECASE)
            if match:
                return relation, match.group(0)
        return None

    def extract_document(self, document_id: str, *, confidence: float = 0.72) -> dict[str, Any]:
        confidence = float(confidence)
        if not 0.0 <= confidence <= 1.0:
            raise KnowledgeExtractionError("confidence must be between 0 and 1")
        document = self.core.get_document(document_id)
        if document is None:
            raise KnowledgeExtractionError("knowledge document not found")
        content = str(document.get("content") or "")
        snapshot = self.core.graph_snapshot(limit=2000)
        entities = snapshot["entities"]
        mentions: list[tuple[int, int, dict[str, Any]]] = []
        for entity in entities:
            name = str(entity.get("canonical_name") or "").strip()
            if len(name) < 2:
                continue
            for start, end in self._occurrences(content, name):
                mentions.append((start, end, entity))
        mentions.sort(key=lambda item: (item[0], -(item[1] - item[0])))
        # Resolve overlapping aliases conservatively: keep the longest mention at a position.
        filtered: list[tuple[int, int, dict[str, Any]]] = []
        for item in mentions:
            if filtered and item[0] < filtered[-1][1]:
                continue
            filtered.append(item)

        suggestions: list[str] = []
        examined: set[tuple[str, str, str]] = set()
        for left, right in zip(filtered, filtered[1:]):
            start, end, source_entity = left
            next_start, next_end, target_entity = right
            if next_start - end > self.max_gap_chars:
                continue
            if source_entity["id"] == target_entity["id"]:
                continue
            between = content[end:next_start]
            cue = self._cue_between(between)
            if cue is None:
                continue
            relation, matched = cue
            key = (source_entity["id"], target_entity["id"], relation)
            if key in examined:
                continue
            examined.add(key)
            evidence_start = max(0, start - 100)
            evidence_end = min(len(content), next_end + 100)
            evidence = content[evidence_start:evidence_end].strip()
            suggestion_id = self.core.suggest_relation(
                source_entity["id"], target_entity["id"], relation,
                confidence=confidence, evidence_text=evidence,
                evidence_document_id=document_id,
            )
            suggestions.append(suggestion_id)
        return {
            "document_id": str(document_id),
            "entities_considered": len(entities),
            "mentions_found": len(filtered),
            "suggestions_created": len(suggestions),
            "suggestion_ids": suggestions,
            "policy": "explicit_patterns_only_review_required",
        }
