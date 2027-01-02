from __future__ import annotations
"""Oleg-owned, provider-neutral knowledge storage and graph primitives."""
import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4


class KnowledgeCoreError(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _dump(value: Any) -> str:
    return json.dumps(value or {}, ensure_ascii=False, sort_keys=True)


def _clean(value: Any, limit: int, field: str, required: bool = False) -> str:
    result = str(value or "").strip()
    if (required and not result) or len(result) > limit or "\x00" in result:
        raise KnowledgeCoreError(f"Invalid {field}.")
    return result


class OlegKnowledgeCore:
    SCHEMA_VERSION = 2
    NODE_TYPES = {"concept", "project", "person", "decision", "fact", "document", "topic", "event", "place", "other"}
    RELATIONS = {"related_to", "part_of", "depends_on", "contradicts", "supports", "mentions", "derived_from", "owned_by", "supersedes"}

    def __init__(self, database: Any):
        self.db = database
        with self.db.connection() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS oleg_knowledge_documents(
                id TEXT PRIMARY KEY,title TEXT NOT NULL,content TEXT NOT NULL,content_hash TEXT NOT NULL,
                document_type TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'active',
                metadata_json TEXT NOT NULL DEFAULT '{}',created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS oleg_knowledge_sources(
                id TEXT PRIMARY KEY,document_id TEXT NOT NULL,source_type TEXT NOT NULL,
                source_ref TEXT NOT NULL DEFAULT '',source_uri TEXT NOT NULL DEFAULT '',
                source_revision TEXT NOT NULL DEFAULT '',observed_at TEXT NOT NULL,
                metadata_json TEXT NOT NULL DEFAULT '{}',
                FOREIGN KEY(document_id) REFERENCES oleg_knowledge_documents(id) ON DELETE CASCADE,
                UNIQUE(document_id,source_type,source_ref));
            CREATE TABLE IF NOT EXISTS oleg_knowledge_source_map(
                source_type TEXT NOT NULL,source_ref TEXT NOT NULL,document_id TEXT NOT NULL,
                last_revision TEXT NOT NULL DEFAULT '',updated_at TEXT NOT NULL,
                PRIMARY KEY(source_type,source_ref),
                FOREIGN KEY(document_id) REFERENCES oleg_knowledge_documents(id) ON DELETE CASCADE);
            CREATE TABLE IF NOT EXISTS oleg_knowledge_revisions(
                id TEXT PRIMARY KEY,document_id TEXT NOT NULL,revision_no INTEGER NOT NULL,
                title TEXT NOT NULL,content TEXT NOT NULL,content_hash TEXT NOT NULL,
                source_revision TEXT NOT NULL DEFAULT '',recorded_at TEXT NOT NULL,
                UNIQUE(document_id,revision_no),
                FOREIGN KEY(document_id) REFERENCES oleg_knowledge_documents(id) ON DELETE CASCADE);
            CREATE TABLE IF NOT EXISTS oleg_knowledge_facts(
                id TEXT PRIMARY KEY,subject TEXT NOT NULL,predicate TEXT NOT NULL,object_value TEXT NOT NULL,
                confidence REAL NOT NULL,status TEXT NOT NULL DEFAULT 'active',document_id TEXT,
                metadata_json TEXT NOT NULL DEFAULT '{}',created_at TEXT NOT NULL,updated_at TEXT NOT NULL,
                FOREIGN KEY(document_id) REFERENCES oleg_knowledge_documents(id) ON DELETE SET NULL);
            CREATE INDEX IF NOT EXISTS idx_okf_lookup ON oleg_knowledge_facts(subject,predicate,status);
            CREATE TABLE IF NOT EXISTS oleg_knowledge_fact_conflicts(
                id TEXT PRIMARY KEY,subject TEXT NOT NULL,predicate TEXT NOT NULL,
                existing_fact_id TEXT NOT NULL,proposed_fact_id TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'open',created_at TEXT NOT NULL,resolved_at TEXT,
                UNIQUE(existing_fact_id,proposed_fact_id),
                FOREIGN KEY(existing_fact_id) REFERENCES oleg_knowledge_facts(id) ON DELETE CASCADE,
                FOREIGN KEY(proposed_fact_id) REFERENCES oleg_knowledge_facts(id) ON DELETE CASCADE);
            CREATE TABLE IF NOT EXISTS oleg_knowledge_entities(
                id TEXT PRIMARY KEY,entity_type TEXT NOT NULL,canonical_name TEXT NOT NULL,
                normalized_name TEXT NOT NULL,description TEXT NOT NULL DEFAULT '',
                group_key TEXT NOT NULL DEFAULT '',metadata_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,updated_at TEXT NOT NULL,UNIQUE(entity_type,normalized_name));
            CREATE TABLE IF NOT EXISTS oleg_knowledge_relations(
                id TEXT PRIMARY KEY,source_entity_id TEXT NOT NULL,target_entity_id TEXT NOT NULL,
                relation_type TEXT NOT NULL,confidence REAL NOT NULL,evidence_document_id TEXT,
                status TEXT NOT NULL DEFAULT 'active',metadata_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,UNIQUE(source_entity_id,target_entity_id,relation_type),
                FOREIGN KEY(source_entity_id) REFERENCES oleg_knowledge_entities(id) ON DELETE CASCADE,
                FOREIGN KEY(target_entity_id) REFERENCES oleg_knowledge_entities(id) ON DELETE CASCADE,
                FOREIGN KEY(evidence_document_id) REFERENCES oleg_knowledge_documents(id) ON DELETE SET NULL,
                CHECK(source_entity_id != target_entity_id));
            CREATE TABLE IF NOT EXISTS oleg_knowledge_relation_suggestions(
                id TEXT PRIMARY KEY,source_entity_id TEXT NOT NULL,target_entity_id TEXT NOT NULL,
                relation_type TEXT NOT NULL,confidence REAL NOT NULL,evidence_document_id TEXT,
                evidence_text TEXT NOT NULL DEFAULT '',status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL,reviewed_at TEXT,
                UNIQUE(source_entity_id,target_entity_id,relation_type,evidence_document_id),
                FOREIGN KEY(source_entity_id) REFERENCES oleg_knowledge_entities(id) ON DELETE CASCADE,
                FOREIGN KEY(target_entity_id) REFERENCES oleg_knowledge_entities(id) ON DELETE CASCADE,
                FOREIGN KEY(evidence_document_id) REFERENCES oleg_knowledge_documents(id) ON DELETE SET NULL,
                CHECK(source_entity_id != target_entity_id),
                CHECK(confidence >= 0 AND confidence <= 1));
            CREATE TABLE IF NOT EXISTS oleg_knowledge_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
            CREATE VIRTUAL TABLE IF NOT EXISTS oleg_knowledge_documents_fts USING fts5(
                title, content, content='oleg_knowledge_documents', content_rowid='rowid',
                tokenize='unicode61'
            );
            CREATE TRIGGER IF NOT EXISTS oleg_knowledge_documents_ai AFTER INSERT ON oleg_knowledge_documents BEGIN
                INSERT INTO oleg_knowledge_documents_fts(rowid,title,content)
                VALUES(new.rowid,new.title,new.content);
            END;
            CREATE TRIGGER IF NOT EXISTS oleg_knowledge_documents_ad AFTER DELETE ON oleg_knowledge_documents BEGIN
                INSERT INTO oleg_knowledge_documents_fts(oleg_knowledge_documents_fts,rowid,title,content)
                VALUES('delete',old.rowid,old.title,old.content);
            END;
            CREATE TRIGGER IF NOT EXISTS oleg_knowledge_documents_au AFTER UPDATE OF title,content ON oleg_knowledge_documents BEGIN
                INSERT INTO oleg_knowledge_documents_fts(oleg_knowledge_documents_fts,rowid,title,content)
                VALUES('delete',old.rowid,old.title,old.content);
                INSERT INTO oleg_knowledge_documents_fts(rowid,title,content)
                VALUES(new.rowid,new.title,new.content);
            END;
            """)
            fts_version = c.execute(
                "SELECT value FROM oleg_knowledge_meta WHERE key='fts_index_version'"
            ).fetchone()
            if fts_version is None or fts_version["value"] != "1":
                c.execute("INSERT INTO oleg_knowledge_documents_fts(oleg_knowledge_documents_fts) VALUES('rebuild')")
                c.execute(
                    "INSERT INTO oleg_knowledge_meta(key,value) VALUES('fts_index_version','1') "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value"
                )
            c.execute("INSERT INTO oleg_knowledge_meta VALUES('schema_version',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(self.SCHEMA_VERSION),))

    def upsert_document(self, title: str, content: str, *, document_type: str = "note",
                        metadata: dict[str, Any] | None = None, document_id: str | None = None,
                        source_type: str = "oleg", source_ref: str = "", source_uri: str = "",
                        source_revision: str = "") -> dict[str, Any]:
        title = _clean(title, 500, "title", True)
        content = _clean(content, 2_000_000, "content")
        kind = _clean(document_type, 80, "document_type", True).lower()
        source_type = _clean(source_type, 80, "source_type", True).lower()
        source_ref = _clean(source_ref, 1000, "source_ref")
        source_uri = _clean(source_uri, 2000, "source_uri")
        source_revision = _clean(source_revision, 300, "source_revision")
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        now = _now()
        with self.db.connection() as c:
            mapped = None
            if source_ref:
                mapped = c.execute("SELECT document_id FROM oleg_knowledge_source_map WHERE source_type=? AND source_ref=?", (source_type, source_ref)).fetchone()
            doc_id = _clean(document_id, 100, "document_id") or (str(mapped["document_id"]) if mapped else "okd_" + uuid4().hex)
            old = c.execute("SELECT * FROM oleg_knowledge_documents WHERE id=?", (doc_id,)).fetchone()
            created = str(old["created_at"]) if old else now
            changed = old is None or old["content_hash"] != digest or old["title"] != title
            if old is not None and changed:
                revision = int(c.execute("SELECT COALESCE(MAX(revision_no),0)+1 n FROM oleg_knowledge_revisions WHERE document_id=?", (doc_id,)).fetchone()["n"])
                c.execute("INSERT INTO oleg_knowledge_revisions VALUES(?,?,?,?,?,?,?,?)",
                          ("okv_" + uuid4().hex, doc_id, revision, old["title"], old["content"], old["content_hash"], source_revision, now))
            c.execute("""INSERT INTO oleg_knowledge_documents VALUES(?,?,?,?,?,'active',?,?,?)
                ON CONFLICT(id) DO UPDATE SET title=excluded.title,content=excluded.content,
                content_hash=excluded.content_hash,document_type=excluded.document_type,
                status='active',metadata_json=excluded.metadata_json,updated_at=excluded.updated_at""",
                (doc_id, title, content, digest, kind, _dump(metadata), created, now))
            source_id = "oks_" + hashlib.sha256(f"{doc_id}|{source_type}|{source_ref}".encode()).hexdigest()
            c.execute("""INSERT INTO oleg_knowledge_sources VALUES(?,?,?,?,?,?,?, '{}')
                ON CONFLICT(document_id,source_type,source_ref) DO UPDATE SET
                source_uri=excluded.source_uri,source_revision=excluded.source_revision,observed_at=excluded.observed_at""",
                (source_id, doc_id, source_type, source_ref, source_uri, source_revision, now))
            if source_ref:
                c.execute("""INSERT INTO oleg_knowledge_source_map VALUES(?,?,?,?,?)
                    ON CONFLICT(source_type,source_ref) DO UPDATE SET
                    document_id=excluded.document_id,last_revision=excluded.last_revision,updated_at=excluded.updated_at""",
                    (source_type, source_ref, doc_id, source_revision, now))
        return {"id": doc_id, "title": title, "content_hash": digest, "changed": changed}

    def get_document(self, document_id: str) -> dict[str, Any] | None:
        with self.db.connection() as c:
            row = c.execute("SELECT * FROM oleg_knowledge_documents WHERE id=?", (str(document_id),)).fetchone()
            if not row:
                return None
            item = dict(row)
            item["metadata"] = json.loads(item.pop("metadata_json") or "{}")
            item["sources"] = [dict(x) for x in c.execute("SELECT * FROM oleg_knowledge_sources WHERE document_id=? ORDER BY observed_at DESC", (str(document_id),)).fetchall()]
            item["revisions"] = [dict(x) for x in c.execute("SELECT * FROM oleg_knowledge_revisions WHERE document_id=? ORDER BY revision_no", (str(document_id),)).fetchall()]
            return item

    def list_documents(self, *, group: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        with self.db.connection() as c:
            rows = c.execute("SELECT * FROM oleg_knowledge_documents WHERE status='active' ORDER BY updated_at DESC LIMIT ?", (max(1, min(int(limit), 500)),)).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["metadata"] = json.loads(item.pop("metadata_json") or "{}")
            if group is None or item["metadata"].get("group") == group:
                result.append(item)
        return result

    def search_documents(self, query: str, *, limit: int = 20) -> list[dict[str, Any]]:
        """Search all active first-party documents through the local SQLite FTS5 index.

        The external-content index is maintained by SQLite triggers and rebuilt
        once when first introduced. Results retain IDs, metadata and provenance.
        """
        query = _clean(query, 300, "query", required=True)
        terms = [term for term in query.split() if len(term) > 1]
        if not terms:
            return []
        # Quote every token so user input is data, never an FTS5 operator.
        match_query = " AND ".join('"{}"'.format(term.replace('"', '""')) for term in terms)
        limit = max(1, min(int(limit), 100))
        with self.db.connection() as c:
            rows = c.execute(
                """SELECT document.*
                   FROM oleg_knowledge_documents_fts AS search
                   JOIN oleg_knowledge_documents AS document
                     ON document.rowid=search.rowid
                   WHERE oleg_knowledge_documents_fts MATCH ?
                     AND document.status='active'
                   ORDER BY bm25(oleg_knowledge_documents_fts), document.updated_at DESC
                   LIMIT ?""",
                (match_query, limit),
            ).fetchall()
            results = []
            for row in rows:
                item = dict(row)
                item["metadata"] = json.loads(item.pop("metadata_json") or "{}")
                item["sources"] = [
                    dict(source) for source in c.execute(
                        "SELECT source_type,source_ref,source_uri,source_revision,observed_at FROM oleg_knowledge_sources WHERE document_id=? ORDER BY observed_at DESC",
                        (item["id"],),
                    ).fetchall()
                ]
                results.append(item)
        return results

    def add_fact(self, subject: str, predicate: str, object_value: str, *, confidence: float = 1.0,
                 document_id: str | None = None, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
        subject = _clean(subject, 500, "subject", True)
        predicate = _clean(predicate, 200, "predicate", True)
        obj = _clean(object_value, 2000, "object_value", True)
        confidence = float(confidence)
        if not 0 <= confidence <= 1:
            raise KnowledgeCoreError("confidence must be between 0 and 1")
        fid = "okf_" + hashlib.sha256(f"{subject.casefold()}|{predicate.casefold()}|{obj.casefold()}".encode()).hexdigest()
        now = _now()
        with self.db.connection() as c:
            conflicts = c.execute("""SELECT id FROM oleg_knowledge_facts WHERE lower(subject)=lower(?)
                AND lower(predicate)=lower(?) AND lower(object_value)!=lower(?) AND status='active'""",
                (subject, predicate, obj)).fetchall()
            c.execute("""INSERT INTO oleg_knowledge_facts VALUES(?,?,?,?,?,'active',?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET confidence=excluded.confidence,document_id=excluded.document_id,
                metadata_json=excluded.metadata_json,updated_at=excluded.updated_at""",
                (fid, subject, predicate, obj, confidence, document_id, _dump(metadata), now, now))
            for existing in conflicts:
                conflict_id = "okc_" + hashlib.sha256(f"{existing['id']}|{fid}".encode()).hexdigest()
                c.execute("""INSERT OR IGNORE INTO oleg_knowledge_fact_conflicts
                    VALUES(?,?,?,?,?,'open',?,NULL)""",
                    (conflict_id, subject, predicate, existing["id"], fid, now))
        return {"id": fid, "conflicts": [str(x["id"]) for x in conflicts]}

    def list_fact_conflicts(self, status: str = "open", limit: int = 100) -> list[dict[str, Any]]:
        if status not in {"open", "resolved", "all"}:
            raise KnowledgeCoreError("invalid conflict status")
        sql = """
            SELECT conflict.*,
                   existing.subject AS existing_subject,
                   existing.predicate AS existing_predicate,
                   existing.object_value AS existing_object_value,
                   existing.confidence AS existing_confidence,
                   existing.document_id AS existing_document_id,
                   proposed.subject AS proposed_subject,
                   proposed.predicate AS proposed_predicate,
                   proposed.object_value AS proposed_object_value,
                   proposed.confidence AS proposed_confidence,
                   proposed.document_id AS proposed_document_id
            FROM oleg_knowledge_fact_conflicts AS conflict
            LEFT JOIN oleg_knowledge_facts AS existing ON existing.id=conflict.existing_fact_id
            LEFT JOIN oleg_knowledge_facts AS proposed ON proposed.id=conflict.proposed_fact_id
        """
        params: tuple[Any, ...] = ()
        if status != "all":
            sql += " WHERE conflict.status=?"
            params = (status,)
        sql += " ORDER BY conflict.created_at DESC LIMIT ?"
        params += (max(1, min(int(limit), 500)),)
        with self.db.connection() as c:
            return [dict(x) for x in c.execute(sql, params).fetchall()]

    def resolve_fact_conflict(self, conflict_id: str, *, resolution: str) -> None:
        if resolution not in {"keep_existing", "keep_proposed"}:
            raise KnowledgeCoreError("resolution must be keep_existing or keep_proposed")
        now = _now()
        with self.db.connection() as c:
            row = c.execute("SELECT * FROM oleg_knowledge_fact_conflicts WHERE id=? AND status='open'", (conflict_id,)).fetchone()
            if not row:
                raise KnowledgeCoreError("open conflict not found")
            rejected = row["proposed_fact_id"] if resolution == "keep_existing" else row["existing_fact_id"]
            c.execute("UPDATE oleg_knowledge_facts SET status='superseded',updated_at=? WHERE id=?", (now, rejected))
            c.execute("UPDATE oleg_knowledge_fact_conflicts SET status='resolved',resolved_at=? WHERE id=?", (now, conflict_id))

    def upsert_entity(self, canonical_name: str, *, entity_type: str = "concept",
                      description: str = "", group_key: str = "", metadata: dict[str, Any] | None = None) -> str:
        name = _clean(canonical_name, 300, "canonical_name", True)
        kind = _clean(entity_type, 80, "entity_type", True).lower()
        if kind not in self.NODE_TYPES:
            raise KnowledgeCoreError("unsupported entity type")
        normalized = re.sub(r"\s+", " ", name.casefold()).strip()
        eid = "oke_" + hashlib.sha256(f"{kind}|{normalized}".encode()).hexdigest()
        now = _now()
        with self.db.connection() as c:
            c.execute("""INSERT INTO oleg_knowledge_entities VALUES(?,?,?,?,?,?,?,?,?)
                ON CONFLICT(entity_type,normalized_name) DO UPDATE SET canonical_name=excluded.canonical_name,
                description=excluded.description,group_key=excluded.group_key,
                metadata_json=excluded.metadata_json,updated_at=excluded.updated_at""",
                (eid, kind, name, normalized, _clean(description, 4000, "description"),
                 _clean(group_key, 200, "group_key"), _dump(metadata), now, now))
            return str(c.execute("SELECT id FROM oleg_knowledge_entities WHERE entity_type=? AND normalized_name=?", (kind, normalized)).fetchone()["id"])

    def suggest_relation(self, source_entity_id: str, target_entity_id: str, relation_type: str, *,
                         confidence: float, evidence_text: str, evidence_document_id: str | None = None) -> str:
        source = _clean(source_entity_id, 100, "source", True)
        target = _clean(target_entity_id, 100, "target", True)
        relation = _clean(relation_type, 80, "relation", True).lower()
        evidence = _clean(evidence_text, 4000, "evidence_text", True)
        confidence = float(confidence)
        if source == target or relation not in self.RELATIONS or not 0 <= confidence <= 1:
            raise KnowledgeCoreError("invalid relation suggestion")
        sid = "oksug_" + hashlib.sha256(f"{source}|{target}|{relation}|{evidence_document_id or ''}".encode()).hexdigest()
        now = _now()
        with self.db.connection() as c:
            if c.execute("SELECT COUNT(*) n FROM oleg_knowledge_entities WHERE id IN (?,?)", (source, target)).fetchone()["n"] != 2:
                raise KnowledgeCoreError("relation entities must exist")
            c.execute("""INSERT INTO oleg_knowledge_relation_suggestions
                VALUES(?,?,?,?,?,?,?,'pending',?,NULL)
                ON CONFLICT(id)
                DO UPDATE SET confidence=excluded.confidence,evidence_text=excluded.evidence_text
                WHERE oleg_knowledge_relation_suggestions.status='pending'""",
                (sid, source, target, relation, confidence, evidence_document_id, evidence, now))
            return str(c.execute("""SELECT id FROM oleg_knowledge_relation_suggestions
                WHERE source_entity_id=? AND target_entity_id=? AND relation_type=? AND evidence_document_id IS ?""",
                (source, target, relation, evidence_document_id)).fetchone()["id"])

    def review_relation_suggestion(self, suggestion_id: str, *, accept: bool) -> str:
        now = _now()
        with self.db.connection() as c:
            row = c.execute("SELECT * FROM oleg_knowledge_relation_suggestions WHERE id=? AND status='pending'", (suggestion_id,)).fetchone()
            if not row:
                raise KnowledgeCoreError("pending relation suggestion not found")
            if accept:
                rid = "okr_" + hashlib.sha256(f"{row['source_entity_id']}|{row['target_entity_id']}|{row['relation_type']}".encode()).hexdigest()
                c.execute("""INSERT INTO oleg_knowledge_relations VALUES(?,?,?,?,?,?,'active','{}',?)
                    ON CONFLICT(source_entity_id,target_entity_id,relation_type) DO UPDATE SET
                    confidence=excluded.confidence,evidence_document_id=excluded.evidence_document_id,status='active'""",
                    (rid, row["source_entity_id"], row["target_entity_id"], row["relation_type"],
                     row["confidence"], row["evidence_document_id"], now))
                status = "accepted"
            else:
                status = "rejected"
            c.execute("UPDATE oleg_knowledge_relation_suggestions SET status=?,reviewed_at=? WHERE id=?", (status, now, suggestion_id))
            return status

    def graph_snapshot(self, *, group: str | None = None, limit: int = 500) -> dict[str, Any]:
        with self.db.connection() as c:
            rows = c.execute("SELECT * FROM oleg_knowledge_entities ORDER BY updated_at DESC LIMIT ?", (max(1, min(int(limit), 2000)),)).fetchall()
            edges = c.execute("SELECT * FROM oleg_knowledge_relations WHERE status='active'").fetchall()
            suggestions = c.execute("SELECT * FROM oleg_knowledge_relation_suggestions WHERE status='pending' ORDER BY confidence DESC").fetchall()
        entities = []
        for row in rows:
            item = dict(row)
            item["metadata"] = json.loads(item.pop("metadata_json") or "{}")
            if group is None or item["group_key"] == group:
                entities.append(item)
        ids = {x["id"] for x in entities}
        relations = [dict(x) for x in edges if x["source_entity_id"] in ids and x["target_entity_id"] in ids]
        pending = [dict(x) for x in suggestions if x["source_entity_id"] in ids and x["target_entity_id"] in ids]
        return {"entities": entities, "relations": relations, "suggestions": pending,
                "groups": sorted({x["group_key"] for x in entities if x["group_key"]})}


    def set_document_status(self, document_id: str, *, status: str) -> bool:
        """Explicitly change a document lifecycle state without deleting its content or history."""
        if status not in {"active", "stale", "archived"}:
            raise KnowledgeCoreError("status must be active, stale, or archived")
        with self.db.connection() as c:
            cursor = c.execute(
                "UPDATE oleg_knowledge_documents SET status=?,updated_at=? WHERE id=?",
                (status, _now(), _clean(document_id, 100, "document_id", True)),
            )
            return cursor.rowcount == 1

    def list_documents_by_status(self, status: str = "all", *, limit: int = 100) -> list[dict[str, Any]]:
        """List lifecycle states explicitly; archived material is never silently discarded."""
        if status not in {"active", "stale", "archived", "all"}:
            raise KnowledgeCoreError("invalid document status")
        sql = "SELECT * FROM oleg_knowledge_documents"
        params: tuple[Any, ...] = ()
        if status != "all":
            sql += " WHERE status=?"
            params = (status,)
        sql += " ORDER BY updated_at DESC LIMIT ?"
        params += (max(1, min(int(limit), 500)),)
        with self.db.connection() as c:
            rows = c.execute(sql, params).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["metadata"] = json.loads(item.pop("metadata_json") or "{}")
            result.append(item)
        return result

    def search_facts(self, query: str, *, limit: int = 20, include_superseded: bool = False) -> list[dict[str, Any]]:
        """Bounded lexical lookup over canonical facts, excluding superseded claims by default."""
        stop_words = {
            "how", "does", "what", "which", "who", "where", "when", "why",
            "the", "a", "an", "is", "are", "was", "were", "do", "did",
            "and", "or", "of", "to", "in", "on", "for", "with", "about",
            "my", "your", "me", "tell", "please",
            "это", "как", "что", "для", "или", "при", "про", "мне", "мой",
            "моя", "мои", "есть", "был", "будет", "чтобы", "пожалуйста",
        }
        terms = [
            term.casefold() for term in re.findall(r"[\w-]{2,}", str(query or ""))
            if term.casefold() not in stop_words
        ]
        if not terms:
            return []
        clauses = " AND ".join(
            "(lower(subject) LIKE ? OR lower(predicate) LIKE ? OR lower(object_value) LIKE ?)"
            for _ in terms
        )
        params: list[Any] = []
        for term in terms:
            pattern = f"%{term}%"
            params.extend((pattern, pattern, pattern))
        sql = "SELECT * FROM oleg_knowledge_facts WHERE " + clauses
        if not include_superseded:
            sql += " AND status='active'"
        sql += " ORDER BY updated_at DESC LIMIT ?"
        params.append(max(1, min(int(limit), 200)))
        with self.db.connection() as c:
            return [dict(row) for row in c.execute(sql, tuple(params)).fetchall()]
