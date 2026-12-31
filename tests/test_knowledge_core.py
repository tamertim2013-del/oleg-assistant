from pathlib import Path
import pytest
from app.core.database import Database
from app.core.knowledge_core import KnowledgeCoreError, OlegKnowledgeCore

def make(tmp_path): return OlegKnowledgeCore(Database(tmp_path/'oleg.sqlite3'))

def test_document_uses_oleg_id_and_keeps_source_provenance(tmp_path):
    k=make(tmp_path); item=k.upsert_document('Research','Source text',source_type='notion',source_ref='page-1',source_uri='https://notion.so/page-1')
    stored=k.get_document(item['id']); assert item['id'].startswith('okd_'); assert stored['content']=='Source text'; assert stored['sources'][0]['source_ref']=='page-1'

def test_document_update_keeps_first_party_identity(tmp_path):
    k=make(tmp_path); a=k.upsert_document('Title','v1',document_id='stable'); b=k.upsert_document('Title','v2',document_id='stable')
    assert a['id']==b['id']=='stable'; assert k.get_document('stable')['content']=='v2'

def test_fact_dedup_and_confidence_validation(tmp_path):
    k=make(tmp_path); a=k.add_fact('Oleg','owns','Knowledge Core'); b=k.add_fact('Oleg','owns','Knowledge Core',confidence=.8)
    assert a==b
    with pytest.raises(KnowledgeCoreError): k.add_fact('Oleg','owns','Core',confidence=1.2)

def test_entities_dedup_and_grouped_graph(tmp_path):
    k=make(tmp_path); a=k.upsert_entity('Knowledge Core',entity_type='project',group_key='Oleg'); b=k.upsert_entity(' knowledge   core ',entity_type='project',group_key='Oleg')
    assert a==b; snap=k.graph_snapshot(group='Oleg'); assert len(snap['entities'])==1; assert snap['groups']==['Oleg']

def test_relations_require_valid_existing_entities(tmp_path):
    k=make(tmp_path); a=k.upsert_entity('Memory'); b=k.upsert_entity('RAG'); rid=k.add_relation(a,b,'related_to')
    assert rid==k.graph_snapshot()['relations'][0]['id']
    with pytest.raises(KnowledgeCoreError): k.add_relation(a,a,'related_to')
    with pytest.raises(KnowledgeCoreError): k.add_relation(a,b,'made_up')

def test_document_group_filter_and_validation(tmp_path):
    k=make(tmp_path); k.upsert_document('A','body',metadata={'group':'alpha'}); k.upsert_document('B','body',metadata={'group':'beta'})
    assert [x['title'] for x in k.list_documents(group='alpha')]==['A']
    with pytest.raises(KnowledgeCoreError): k.upsert_document('','body')