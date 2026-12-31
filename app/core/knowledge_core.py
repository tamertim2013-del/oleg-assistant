from __future__ import annotations
"""Oleg-owned, provider-neutral knowledge storage and graph primitives."""
import hashlib, json, re
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

class KnowledgeCoreError(ValueError): pass
def _now(): return datetime.now(timezone.utc).isoformat()
def _dump(value): return json.dumps(value or {}, ensure_ascii=False, sort_keys=True)
def _clean(value, limit, field, required=False):
    result = str(value or '').strip()
    if (required and not result) or len(result) > limit or '\x00' in result: raise KnowledgeCoreError(f'Invalid {field}.')
    return result

class OlegKnowledgeCore:
    SCHEMA_VERSION = 1
    NODE_TYPES = {'concept','project','person','decision','fact','document','topic','event','place','other'}
    RELATIONS = {'related_to','part_of','depends_on','contradicts','supports','mentions','derived_from','owned_by','supersedes'}
    def __init__(self, database: Any):
        self.db = database
        with self.db.connection() as c:
            c.executescript('''
            CREATE TABLE IF NOT EXISTS oleg_knowledge_documents(id TEXT PRIMARY KEY,title TEXT NOT NULL,content TEXT NOT NULL,content_hash TEXT NOT NULL,document_type TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'active',metadata_json TEXT NOT NULL DEFAULT '{}',created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS oleg_knowledge_sources(id TEXT PRIMARY KEY,document_id TEXT NOT NULL,source_type TEXT NOT NULL,source_ref TEXT NOT NULL DEFAULT '',source_uri TEXT NOT NULL DEFAULT '',source_revision TEXT NOT NULL DEFAULT '',observed_at TEXT NOT NULL,metadata_json TEXT NOT NULL DEFAULT '{}',FOREIGN KEY(document_id) REFERENCES oleg_knowledge_documents(id) ON DELETE CASCADE,UNIQUE(document_id,source_type,source_ref));
            CREATE TABLE IF NOT EXISTS oleg_knowledge_facts(id TEXT PRIMARY KEY,subject TEXT NOT NULL,predicate TEXT NOT NULL,object_value TEXT NOT NULL,confidence REAL NOT NULL,status TEXT NOT NULL DEFAULT 'active',document_id TEXT,metadata_json TEXT NOT NULL DEFAULT '{}',created_at TEXT NOT NULL,updated_at TEXT NOT NULL,FOREIGN KEY(document_id) REFERENCES oleg_knowledge_documents(id) ON DELETE SET NULL);
            CREATE TABLE IF NOT EXISTS oleg_knowledge_entities(id TEXT PRIMARY KEY,entity_type TEXT NOT NULL,canonical_name TEXT NOT NULL,normalized_name TEXT NOT NULL,description TEXT NOT NULL DEFAULT '',group_key TEXT NOT NULL DEFAULT '',metadata_json TEXT NOT NULL DEFAULT '{}',created_at TEXT NOT NULL,updated_at TEXT NOT NULL,UNIQUE(entity_type,normalized_name));
            CREATE TABLE IF NOT EXISTS oleg_knowledge_relations(id TEXT PRIMARY KEY,source_entity_id TEXT NOT NULL,target_entity_id TEXT NOT NULL,relation_type TEXT NOT NULL,confidence REAL NOT NULL,evidence_document_id TEXT,status TEXT NOT NULL DEFAULT 'active',metadata_json TEXT NOT NULL DEFAULT '{}',created_at TEXT NOT NULL,UNIQUE(source_entity_id,target_entity_id,relation_type),FOREIGN KEY(source_entity_id) REFERENCES oleg_knowledge_entities(id) ON DELETE CASCADE,FOREIGN KEY(target_entity_id) REFERENCES oleg_knowledge_entities(id) ON DELETE CASCADE,FOREIGN KEY(evidence_document_id) REFERENCES oleg_knowledge_documents(id) ON DELETE SET NULL,CHECK(source_entity_id != target_entity_id));
            CREATE TABLE IF NOT EXISTS oleg_knowledge_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
            ''')
            c.execute("INSERT INTO oleg_knowledge_meta VALUES('schema_version',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(self.SCHEMA_VERSION),))

    def upsert_document(self,title,content,*,document_type='note',metadata=None,document_id=None,source_type='oleg',source_ref='',source_uri='',source_revision=''):
        title=_clean(title,500,'title',True); content=_clean(content,2000000,'content'); kind=_clean(document_type,80,'document_type',True).lower()
        source_type=_clean(source_type,80,'source_type',True).lower(); source_ref=_clean(source_ref,1000,'source_ref'); source_uri=_clean(source_uri,2000,'source_uri'); source_revision=_clean(source_revision,300,'source_revision')
        doc_id=_clean(document_id,100,'document_id') or 'okd_'+uuid4().hex; digest=hashlib.sha256(content.encode()).hexdigest(); now=_now()
        with self.db.connection() as c:
            c.execute('''INSERT INTO oleg_knowledge_documents VALUES(?,?,?,?,?,'active',?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,content=excluded.content,content_hash=excluded.content_hash,document_type=excluded.document_type,status='active',metadata_json=excluded.metadata_json,updated_at=excluded.updated_at''',(doc_id,title,content,digest,kind,_dump(metadata),now,now))
            source_id='oks_'+hashlib.sha256(f'{doc_id}|{source_type}|{source_ref}'.encode()).hexdigest()
            c.execute('''INSERT INTO oleg_knowledge_sources VALUES(?,?,?,?,?,?,?, '{}') ON CONFLICT(document_id,source_type,source_ref) DO UPDATE SET source_uri=excluded.source_uri,source_revision=excluded.source_revision,observed_at=excluded.observed_at''',(source_id,doc_id,source_type,source_ref,source_uri,source_revision,now))
        return {'id':doc_id,'title':title,'content_hash':digest}

    def get_document(self,document_id):
        with self.db.connection() as c:
            row=c.execute('SELECT * FROM oleg_knowledge_documents WHERE id=?',(str(document_id),)).fetchone()
            if not row: return None
            item=dict(row); item['metadata']=json.loads(item.pop('metadata_json') or '{}')
            item['sources']=[dict(x) for x in c.execute('SELECT * FROM oleg_knowledge_sources WHERE document_id=?',(str(document_id),)).fetchall()]
            return item

    def list_documents(self,*,group=None,limit=100):
        with self.db.connection() as c: rows=c.execute("SELECT * FROM oleg_knowledge_documents WHERE status='active' ORDER BY updated_at DESC LIMIT ?",(max(1,min(int(limit),500)),)).fetchall()
        out=[]
        for row in rows:
            item=dict(row); item['metadata']=json.loads(item.pop('metadata_json') or '{}')
            if group is None or item['metadata'].get('group')==group: out.append(item)
        return out

    def add_fact(self,subject,predicate,object_value,*,confidence=1.0,document_id=None,metadata=None):
        subject=_clean(subject,500,'subject',True); predicate=_clean(predicate,200,'predicate',True); obj=_clean(object_value,2000,'object_value',True); confidence=float(confidence)
        if not 0<=confidence<=1: raise KnowledgeCoreError('confidence must be between 0 and 1')
        fid='okf_'+hashlib.sha256(f'{subject.casefold()}|{predicate.casefold()}|{obj.casefold()}'.encode()).hexdigest(); now=_now()
        with self.db.connection() as c: c.execute('''INSERT INTO oleg_knowledge_facts VALUES(?,?,?,?,?,'active',?,?,?,?) ON CONFLICT(id) DO UPDATE SET confidence=excluded.confidence,document_id=excluded.document_id,metadata_json=excluded.metadata_json,updated_at=excluded.updated_at''',(fid,subject,predicate,obj,confidence,document_id,_dump(metadata),now,now))
        return fid

    def upsert_entity(self,canonical_name,*,entity_type='concept',description='',group_key='',metadata=None):
        name=_clean(canonical_name,300,'canonical_name',True); kind=_clean(entity_type,80,'entity_type',True).lower()
        if kind not in self.NODE_TYPES: raise KnowledgeCoreError('unsupported entity type')
        normalized=re.sub(r'\\s+',' ',name.casefold()).strip(); eid='oke_'+hashlib.sha256(f'{kind}|{normalized}'.encode()).hexdigest(); now=_now()
        with self.db.connection() as c:
            c.execute('''INSERT INTO oleg_knowledge_entities VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(entity_type,normalized_name) DO UPDATE SET canonical_name=excluded.canonical_name,description=excluded.description,group_key=excluded.group_key,metadata_json=excluded.metadata_json,updated_at=excluded.updated_at''',(eid,kind,name,normalized,_clean(description,4000,'description'),_clean(group_key,200,'group_key'),_dump(metadata),now,now))
            return str(c.execute('SELECT id FROM oleg_knowledge_entities WHERE entity_type=? AND normalized_name=?',(kind,normalized)).fetchone()['id'])

    def add_relation(self,source_entity_id,target_entity_id,relation_type,*,confidence=1.0,evidence_document_id=None,metadata=None):
        source=_clean(source_entity_id,100,'source',True); target=_clean(target_entity_id,100,'target',True); rel=_clean(relation_type,80,'relation',True).lower(); confidence=float(confidence)
        if source==target or rel not in self.RELATIONS or not 0<=confidence<=1: raise KnowledgeCoreError('invalid relation')
        rid='okr_'+hashlib.sha256(f'{source}|{target}|{rel}'.encode()).hexdigest(); now=_now()
        with self.db.connection() as c:
            if c.execute('SELECT COUNT(*) n FROM oleg_knowledge_entities WHERE id IN (?,?)',(source,target)).fetchone()['n']!=2: raise KnowledgeCoreError('relation entities must exist')
            c.execute('''INSERT INTO oleg_knowledge_relations VALUES(?,?,?,?,?,?,'active',?,?) ON CONFLICT(source_entity_id,target_entity_id,relation_type) DO UPDATE SET confidence=excluded.confidence,evidence_document_id=excluded.evidence_document_id,metadata_json=excluded.metadata_json,status='active' ''',(rid,source,target,rel,confidence,evidence_document_id,_dump(metadata),now))
            return str(c.execute('SELECT id FROM oleg_knowledge_relations WHERE source_entity_id=? AND target_entity_id=? AND relation_type=?',(source,target,rel)).fetchone()['id'])

    def graph_snapshot(self,*,group=None,limit=500):
        with self.db.connection() as c:
            rows=c.execute('SELECT * FROM oleg_knowledge_entities ORDER BY updated_at DESC LIMIT ?',(max(1,min(int(limit),2000)),)).fetchall(); edges=c.execute("SELECT * FROM oleg_knowledge_relations WHERE status='active'").fetchall()
        entities=[]
        for row in rows:
            item=dict(row); item['metadata']=json.loads(item.pop('metadata_json') or '{}')
            if group is None or item['group_key']==group: entities.append(item)
        ids={x['id'] for x in entities}; relations=[dict(x) for x in edges if x['source_entity_id'] in ids and x['target_entity_id'] in ids]
        return {'entities':entities,'relations':relations,'groups':sorted({x['group_key'] for x in entities if x['group_key']})}