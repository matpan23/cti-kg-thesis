#!/usr/bin/env python3
"""Week 4b: full evidence-assisted LLM predicate canonicalization proposals.

READ-ONLY on Neo4j; Azure calls only with --run-llm. No automatic semantic merge.
No project-root changes. Outputs go to outputs/week4/week4b/ only.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import csv
import hashlib
import json
import re
import os
from pathlib import Path
import sys
import unicodedata
from urllib.parse import urlparse

VERSION = 'week4b-full-canonicalization-v1'
# Only one extra paid call for format/partition errors; then conservative fallback.
MAX_VALIDATION_ATTEMPTS = 2
PROMPT_VERSION = 'week4b-full-evidence-subgroups-v1'
KIND = {'entity_relations': 'ENTITY_RELATION', 'event_arguments': 'EVENT_ARGUMENT'}
STAGING = 'outputs/week4/week4b/week4b-step10-staging-v1/raw_to_candidate_qa_staging.csv'
BRIDGE = 'outputs/week4/week4b/week4b-week3-label-bridge-v1/raw_label_bridge_complete.csv'
GATE2 = 'outputs/week3/evidence_graph_v1/gate2_audit.json'
DECISIONS = 'outputs/week4/week4b/week4b-step10-11-policy-metrics-v1/step10_human_decisions_v1.csv'
OUTREL = 'outputs/week4/week4b/week4b-full-canonicalization-v1'
QUEUE_NAME = 'cluster_queue.jsonl'
EVIDENCE_NAME = 'member_evidence.jsonl'

SYSTEM_PROMPT = '''Sei un analista CTI che propone canonicalizzazioni di predicati estratti da report.
Valuta ESCLUSIVAMENTE i predicati dentro lo stesso cluster e nello stesso universo.
Per ogni membro hai label, numerosita' e FINO A DUE frasi di evidenza reali con soggetto/oggetto.
Partiziona TUTTI i member_id in gruppi semanticamente coesi, senza omissioni o duplicati.
MERGE_CANDIDATE soltanto se DUE O PIU' membri sono scambiabili nei contesti osservati
senza modificare direzione, agentivita', temporalita', modalita', polarita', relazione,
ruoli degli endpoint o informazione causale. Altrimenti singleton KEEP_SEPARATE;
se mancano prove o la label e' vaga, UNRESOLVED. NON unire per mera somiglianza lessicale.
Non reinterpretare l'evento come relazione binaria ne' il contrario.
Se un grande cluster contiene significati differenti, dividilo in sottogruppi.
Se i contesti sono rumorosi, non dichiarare equivalenza con alta confidenza.
Devi creare un nome canonico proposto e una definizione specifica per ogni sottogruppo.
A livello di cluster, se omogeneo usa COHESIVE con nome e definizione.
Se disomogeneo usa SPLIT_REQUIRED e cluster_name_proposal=NO_UNIFIED_CANONICAL_PREDICATE,
poi fornisci nomi/definizioni accurati per ogni sottogruppo.
Se non classificabile usa UNRESOLVED e non proporre fusione.
Le tue sono PROPOSTE NON APPROVATE; non inventare report, tipi, entita' o evidenze.
Rispondi SOLO al JSON schema. Usa member_id forniti senza modificarli.'''

SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'properties': {
        'cluster_name_proposal':{'type':'string'},
        'cluster_definition_proposal':{'type':'string'},
        'cluster_flag':{'type':'string','enum':['COHESIVE','SPLIT_REQUIRED','UNRESOLVED']},
        'cluster_rationale':{'type':'string'},
        'groups': {'type': 'array', 'items': {
        'type': 'object', 'additionalProperties': False,
        'properties': {
            'member_ids': {'type': 'array', 'items': {'type': 'string'}},
            'canonical_name': {'type': 'string'},
            'definition': {'type': 'string'},
            'decision': {'type': 'string', 'enum': ['MERGE_CANDIDATE', 'KEEP_SEPARATE', 'UNRESOLVED']},
            'confidence': {'type': 'string', 'enum': ['HIGH', 'MEDIUM', 'LOW']},
            'rationale': {'type': 'string'},
        },
        'required': ['member_ids','canonical_name','definition','decision','confidence','rationale']
    }}},
    'required': ['cluster_name_proposal','cluster_definition_proposal','cluster_flag','cluster_rationale','groups']
}

class AuditError(ValueError):
    pass


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                                  separators=(',', ':')).encode('utf-8')).hexdigest()


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024), b''):
            h.update(b)
    return h.hexdigest()


def csvread(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames: raise AuditError('CSV privo di intestazioni: '+str(p))
        rows=list(reader)
    if any(None in r for r in rows): raise AuditError('CSV malformato: '+str(p))
    return rows


def atomic_text(p, value):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_name(p.name+'.tmp')
    with tmp.open('w',encoding='utf-8',newline='') as f:
        f.write(value);f.flush();os.fsync(f.fileno())
    os.replace(tmp,p)


def atomic_json(p, obj):
    atomic_text(p,json.dumps(obj,indent=2,ensure_ascii=False,sort_keys=True)+'\n')


def atomic_jsonl(p, rows):
    atomic_text(p,''.join(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n' for r in rows))


def jsonlread(p):
    with Path(p).open(encoding='utf-8') as f:
        return [json.loads(line) for line in f if line.strip()]


def atomic_csv(p,rows,fields):
    import io
    f=io.StringIO(newline='')
    w=csv.DictWriter(f,fieldnames=fields,extrasaction='raise')
    w.writeheader();w.writerows(rows)
    atomic_text(p,'\ufeff'+f.getvalue())


def source_files(root):
    return {k:root / v for k,v in {'staging':STAGING, 'bridge':BRIDGE,
                                  'gate2':GATE2, 'human_decisions':DECISIONS}.items()}


def validate_sources(root):
    src=source_files(root)
    for label,p in src.items():
        if not p.is_file():
            raise AuditError(f'INPUT MANCANTE ({label}): {p}. Non creare nuove root: usa gli output gia prodotti.')
    raw=csvread(src['staging']); bridge=csvread(src['bridge']);decisions=csvread(src['human_decisions'])
    gate=json.loads(src['gate2'].read_text(encoding='utf-8-sig'))
    if gate.get('status')!='PASS' or gate.get('checks',{}).get('assertions_with_complete_provenance_path')!=87850:
        raise AuditError('Gate 2 non PASS/87.850: STOP')
    if len(raw)!=33046 or len(bridge)!=33046:
        raise AuditError('Attesi 33.046 raw e 33.046 bridge')
    bmap={}
    for b in bridge:
        key=b.get('predicate_id')
        if key in bmap: raise AuditError('ID bridge duplicato: '+str(key))
        bmap[key]=b
    groups=defaultdict(dict)
    all_members={}
    rawmap={}
    total=0
    for r in raw:
        pid=r['predicate_id'];u=r['universe'];req=r['embedding_request_id'];g=r['candidate_group_id']
        if pid in rawmap or u not in KIND:raise AuditError('ID duplicato o universe invalido: '+pid)
        rawmap[pid]=r
        b=bmap.get(pid)
        if not b or b['match_status']!='EXACT_LABEL_MATCH' or b['universe']!=u or b['predicate_raw']!=r['predicate_raw'] or b['embedding_request_id']!=req or b['assertion_kind']!=KIND[u]:
            raise AuditError('Join raw-bridge non certificato su '+pid)
        n=int(b['occurrences_in_neo4j']);total+=n
        key=(u,req)
        member=all_members.setdefault(key,{'member_id':req,'universe':u, 'label':r['embedding_text'],
                                           'raw_ids':[], 'raw_labels':[], 'occurrences':0,
                                           'candidate_group_id':g})
        if member['label']!=r['embedding_text'] or member['candidate_group_id']!=g:
            raise AuditError('Richiesta embedding incoerente: '+req)
        member['raw_ids'].append(pid);member['raw_labels'].append(r['predicate_raw'])
        member['occurrences']+=n
        if g: groups[(u,g)][req]=member
    if total!=87850 or len(rawmap)!=33046 or len(all_members)!=33044 or len(groups)!=1843:
        raise AuditError(f'Conteggi inattesi: raw {len(rawmap)}, embeddings {len(all_members)}, groups {len(groups)}, asserzioni {total}')
    assigned=sum(len(v) for v in groups.values())
    if assigned!=9622:raise AuditError('Attesi 9.622 member embeddings assegnati, ottenuti '+str(assigned))
    if len(decisions)!=7:raise AuditError('Attese sette decisioni firmabili della Week 4b')
    # Human signed decisions act as strong safety locks, never as automatic semantic merges.
    human_lock=set(); signed_case_by_member={}
    signed=Counter()
    for d in decisions:
        status=d['human_decision'].strip()
        if status not in ('PENDING','REJECT_AS_PROPOSED','HOLD_TYPED_REVIEW','ORTHOGRAPHIC_CASE_ONLY','APPROVE_SEMANTIC_MERGE'):
            raise AuditError('Stato revisione ignoto: '+status)
        ids=[s.strip() for s in d['member_ids'].split('|') if s.strip()]
        if len(ids)<2: raise AuditError('Gruppo human decision troppo piccolo')
        if status!='PENDING':
            if d['human_signoff']!='YES' or not d['reviewer'].strip() or not d['decision_rationale'].strip() or not d['review_date'].strip():
                raise AuditError('Decisione non firmata/giustificata: '+d['proposed_name'])
            signed[status]+=1
        if status in ('REJECT_AS_PROPOSED','HOLD_TYPED_REVIEW','ORTHOGRAPHIC_CASE_ONLY'):
            for pid in ids:
                if pid not in rawmap:raise AuditError('Human decision contiene ID sconosciuto')
                human_lock.add((rawmap[pid]['universe'], rawmap[pid]['embedding_request_id']))
            if status=='ORTHOGRAPHIC_CASE_ONLY':
                labels={unicodedata.normalize('NFKC',rawmap[pid]['predicate_raw']).casefold() for pid in ids}
                universes={rawmap[pid]['universe'] for pid in ids}
                if len(labels)!=1 or len(universes)!=1:
                    raise AuditError('CASE_ONLY non e equivalenza ortografica entro lo stesso universo')
                normalized=next(iter(labels))
                for pid in ids:
                    k=(rawmap[pid]['universe'],rawmap[pid]['embedding_request_id'])
                    if k in signed_case_by_member:raise AuditError('CASE_ONLY in nuclei multipli')
                    signed_case_by_member[k]=normalized
        elif status=='APPROVE_SEMANTIC_MERGE':
            # This pipeline deliberately cannot promote older human approvals automatically.
            raise AuditError('APPROVE_SEMANTIC_MERGE richiede import firmato separato, non previsto da questo protocollo')
    queue=[]
    for (u,g),mem in groups.items():
        members=sorted(mem.values(),key=lambda x:(-x['occurrences'],x['member_id']))
        queue.append({'universe':u,'candidate_group_id':g,
                      'member_count':len(members),
                      'total_occurrences':sum(m['occurrences'] for m in members),
                      'members':members})
    queue.sort(key=lambda x:(-x['total_occurrences'],-x['member_count'],x['universe'],x['candidate_group_id']))
    return {'raw':raw,'bridge':bridge,'all_members':all_members,'rawmap':rawmap,
            'queue':queue,'human_lock':human_lock,'signed_case_by_member':signed_case_by_member,
            'signed_counts':dict(signed),
            'source_sha256':{k:sha(p) for k,p in src.items()}}


def root_manifest(bundle):
    return {'version':VERSION,'input_sha256':bundle['source_sha256'],
            'raw_predicates':33046,'embedding_requests':33044,
            'cluster_groups':1843,'cluster_members':9622,'outliers':23422,
            'gate2_coverage':87850,'signed_human_decisions':bundle['signed_counts'],
            'prompt_version':PROMPT_VERSION,'system_prompt_sha256':digest(SYSTEM_PROMPT),
            'purpose':'LLM proposals, no automatically approved semantic merges'}


def verify_prepared(root,bundle):
    out=root / OUTREL
    p=out/'input_manifest.json'; q=out/QUEUE_NAME
    if not p.is_file() or not q.is_file():raise AuditError('Esegui --prepare prima')
    if json.loads(p.read_text(encoding='utf-8'))!=root_manifest(bundle):
        raise AuditError('Gli input, le decisioni umane o il prompt sono cambiati dopo --prepare; STOP')
    queue=jsonlread(q)
    if queue!=bundle['queue']:raise AuditError('Queue modificata/incoerente: STOP')
    return out,queue


def prepare(root,bundle):
    out=root/OUTREL;out.mkdir(parents=True,exist_ok=True)
    manifest=root_manifest(bundle)
    existing=out/'input_manifest.json'
    if existing.exists():
        verify_prepared(root,bundle)
        print('PREPARE GIA PRESENTE E COERENTE: nessun output sovrascritto')
        return
    if (out/QUEUE_NAME).exists():raise AuditError('Queue esistente senza manifest; STOP')
    atomic_jsonl(out/QUEUE_NAME,bundle['queue'])
    atomic_json(existing,manifest)
    print(f'PREPARE PASS: {len(bundle["queue"])} gruppi / 9622 membri; firme={bundle["signed_counts"]}')
    print('OUTPUT:',out)


def read_env(root):
    env={}
    p=root/'.env'
    if p.exists():
        for line in p.read_text(encoding='utf-8-sig').splitlines():
            if '=' not in line or line.strip().startswith('#'):continue
            k,v=line.split('=',1);env[k.strip()]=v.strip().strip('"\'')
    env.update({k:v for k,v in os.environ.items() if v})
    return env


# One read-only streaming scan (rather than 9622 separate Neo4j queries).
EVIDENCE_QUERY = '''
MATCH (r:Report)-[:HAS_CHUNK]->(c:Chunk)-[:HAS_ASSERTION]->(a:RelationAssertion)-[:EVIDENCED_BY]->(e:EvidenceSpan)
MATCH (c)-[:HAS_EVIDENCE_SPAN]->(e)
RETURN a.assertion_kind AS kind, a.predicate AS label,
       a.assertion_id AS assertion_id, a.report_id AS report_id, a.chunk_id AS chunk_id,
       r.title AS report_title, a.subject_surface AS subject_surface,
       a.object_surface AS object_surface, e.span_id AS span_id, e.text AS evidence_text,
       e.start_char AS start_char, e.end_char_exclusive AS end_char_exclusive,
       a.evidence_absolute_start_char = e.start_char
          AND a.evidence_absolute_end_char_exclusive = e.end_char_exclusive
          AND a.report_id = r.report_id AND a.chunk_id = c.chunk_id
          AND e.report_id = r.report_id AS path_offsets_valid
ORDER BY a.assertion_kind, a.predicate, a.report_id, a.assertion_id
'''


def sample_from_rows(rows, bundle, per_member=2, expected_total=87850):
    if per_member<1 or per_member>3:raise AuditError('Campioni per membro: 1..3')
    typed={}
    for k,m in bundle['all_members'].items():
        if m['candidate_group_id']:
            for lab in m['raw_labels']:
                if (KIND[k[0]],lab) in typed:raise AuditError('Etichetta duplicata nell universo')
                typed[(KIND[k[0]],lab)]=k
    chosen=defaultdict(dict);scanned=0; matched=0
    for r in rows:
        scanned+=1
        if not r.get('path_offsets_valid'):
            raise AuditError('Provenance anomala in query su '+str(r.get('assertion_id')))
        k=typed.get((r['kind'],r['label']))
        if k is None:continue
        matched+=1
        if not r.get('evidence_text') or not r.get('assertion_id'):
            raise AuditError('Assertion senza evidence '+str(r.get('assertion_id')))
        rid=r['report_id']
        if rid in chosen[k]:continue
        # Deterministic, order-independent selection from distinct reports.
        rank=hashlib.sha256((k[0]+'|'+k[1]+'|'+rid).encode('utf-8')).hexdigest()
        sample={key:r.get(key) for key in ('assertion_id','report_id','chunk_id',
                   'report_title','subject_surface','object_surface','span_id',
                   'evidence_text','start_char','end_char_exclusive')}
        if len(chosen[k])<per_member:
            chosen[k][rid]=(rank,sample)
        else:
            worst=max(chosen[k],key=lambda r2:chosen[k][r2][0])
            if rank<chosen[k][worst][0]:
                del chosen[k][worst]
                chosen[k][rid]=(rank,sample)
    if scanned!=expected_total:
        raise AuditError(f'Numero asserzioni interrogate non coincide con Gate2: {scanned} != {expected_total}')
    missing=[k for k,m in bundle['all_members'].items() if m['candidate_group_id'] and not chosen[k]]
    if missing:raise AuditError(f'Non ci sono evidenze per {len(missing)} membri candidati, esempi: {missing[:4]}')
    output=[]
    for (u,req),samples in sorted(chosen.items()):
        ordered=[item[1] for item in sorted(samples.values(),key=lambda it:it[0])]
        output.append({'universe':u,'member_id':req,'samples':ordered})
    return output,{'assertions_scanned':scanned,'candidate_assertions_found':matched,
                   'members_with_evidence':len(chosen),'sample_count':sum(len(v) for v in chosen.values()),
                   'sample_limit_distinct_reports_per_member':per_member,
                   'selection_method':'deterministic_hash_ranking_distinct_reports'}


def fetch_evidence(root,bundle,per_member):
    from neo4j import GraphDatabase, READ_ACCESS
    out,_=verify_prepared(root,bundle)
    if (out/EVIDENCE_NAME).exists():
        raise AuditError('Evidenze gia esportate: nessuna sovrascrittura. Usa --run-llm')
    env=read_env(root)
    password=env.get('NEO4J_PASSWORD')
    if not password:raise AuditError('NEO4J_PASSWORD assente da .env')
    uri=env.get('NEO4J_URI','bolt://localhost:7687')
    user=env.get('NEO4J_USER') or env.get('NEO4J_USERNAME','neo4j')
    db=env.get('NEO4J_DATABASE','neo4j')
    def records():
        with GraphDatabase.driver(uri,auth=(user,password)) as driver:
            driver.verify_connectivity()
            with driver.session(database=db,default_access_mode=READ_ACCESS,fetch_size=1500) as session:
                for record in session.run(EVIDENCE_QUERY):
                    yield dict(record)
    samples,stats=sample_from_rows(records(),bundle,per_member)
    atomic_jsonl(out/EVIDENCE_NAME,samples)
    atomic_json(out/'evidence_summary.json', {'version':VERSION,'evidence_sha256':sha(out/EVIDENCE_NAME),
                                             'queue_sha256':sha(out/QUEUE_NAME),**stats,
                                             'provenance_scope':'Verified paths in frozen Week3, sampled contexts only'})
    print(f'EVIDENCE PASS: {stats["members_with_evidence"]}/9622 membri, {stats["sample_count"]} frasi, '
          f'{stats["assertions_scanned"]} asserzioni lette; sola lettura')


def evidence_map(out,bundle):
    path=out/EVIDENCE_NAME;report=out/'evidence_summary.json'
    if not path.is_file() or not report.is_file():raise AuditError('Esegui prima --fetch-evidence')
    stats=json.loads(report.read_text(encoding='utf-8'))
    if stats.get('evidence_sha256')!=sha(path) or stats.get('queue_sha256')!=sha(out/QUEUE_NAME):
        raise AuditError('Evidenze o queue modificate: SHA STOP')
    arr=jsonlread(path);m={}
    for x in arr:
        key=(x['universe'],x['member_id'])
        if key in m or key not in bundle['all_members'] or not bundle['all_members'][key]['candidate_group_id']:
            raise AuditError('Evidenze con ID inatteso o duplicato')
        if not x['samples']:raise AuditError('Evidenze vuote')
        m[key]=x['samples']
    if len(m)!=9622:raise AuditError('Evidenze mancanti: '+str(len(m)))
    return m,stats


def payload(group,evmap):
    return {'universe':group['universe'],'candidate_group_id':group['candidate_group_id'],
            'members':[{'member_id':m['member_id'],'label':m['label'],
                        'occurrences':m['occurrences'],
                        'evidence_samples':[{**s,'evidence_text':s['evidence_text'][:900]}
                           for s in evmap[(m['universe'],m['member_id'])]]}
                       for m in group['members']]}


def validate_answer(answer,member_ids,evmap=None,universe=None):
    if not isinstance(answer,dict) or set(answer)!=set(SCHEMA['required']) or not isinstance(answer['groups'],list):
        raise AuditError('JSON modello non conforme allo schema groups')
    for field in ('cluster_name_proposal','cluster_definition_proposal','cluster_rationale'):
        if not isinstance(answer[field],str) or not answer[field].strip():
            raise AuditError('Campo cluster vuoto: '+field)
    if answer['cluster_flag'] not in ('COHESIVE','SPLIT_REQUIRED','UNRESOLVED'):
        raise AuditError('Flag cluster non valido')
    found=[];output=[]
    for g in answer['groups']:
        if not isinstance(g,dict) or set(g)!=set(SCHEMA['properties']['groups']['items']['required']):
            raise AuditError('Sottogruppo non conforme allo schema')
        ids=g['member_ids']
        if not isinstance(ids,list) or not ids or any(not isinstance(x,str) or not x for x in ids):
            raise AuditError('Sottogruppo senza membri validi')
        found.extend(ids)
        for field in ('canonical_name','definition','rationale'):
            if not isinstance(g[field],str) or not g[field].strip():raise AuditError('Campo LLM vuoto: '+field)
        if g['confidence'] not in ('HIGH','MEDIUM','LOW') or g['decision'] not in ('MERGE_CANDIDATE','KEEP_SEPARATE','UNRESOLVED'):
            raise AuditError('Decisione/confidence LLM non valida')
        if g['decision']=='MERGE_CANDIDATE' and len(ids)<2:raise AuditError('MERGE con un solo membro')
        if g['decision']=='KEEP_SEPARATE' and len(ids)!=1:raise AuditError('KEEP_SEPARATE con piu membri')
        if evmap is not None and g['decision']=='MERGE_CANDIDATE':
            if any(not evmap.get((universe,x)) for x in ids):raise AuditError('MERGE senza evidence per ogni membro')
        output.append(g)
    if Counter(found)!=Counter(member_ids):
        raise AuditError('LLM ha omesso, duplicato o inventato member_id')
    flag=answer['cluster_flag']
    if flag=='COHESIVE' and (len(output)!=1 or output[0]['decision']!='MERGE_CANDIDATE'):
        raise AuditError('Cluster COHESIVE richiede una unica proposta di merge di tutti i membri')
    if flag=='SPLIT_REQUIRED' and (len(output)<2 or answer['cluster_name_proposal']!='NO_UNIFIED_CANONICAL_PREDICATE'):
        raise AuditError('SPLIT_REQUIRED richiede almeno due gruppi e nessun nome unificato')
    if flag=='UNRESOLVED' and (len(output)!=1 or output[0]['decision']!='UNRESOLVED'):
        raise AuditError('UNRESOLVED richiede un unico gruppo senza merge')
    return output



def validate_or_repair_metadata(answer, member_ids, evmap, universe):
    """Repair ONLY a non-semantic split title, never member partition or merge decisions."""
    try:
        validate_answer(answer,member_ids,evmap,universe)
        return answer, 'LLM_VALIDATED'
    except AuditError:
        if (isinstance(answer,dict) and answer.get('cluster_flag')=='SPLIT_REQUIRED'
                and isinstance(answer.get('groups'),list) and len(answer['groups'])>=2
                and answer.get('cluster_name_proposal')!='NO_UNIFIED_CANONICAL_PREDICATE'):
            corrected=dict(answer)
            corrected['cluster_name_proposal']='NO_UNIFIED_CANONICAL_PREDICATE'
            # FULL validation again; this must never conceal invalid IDs or grouping.
            validate_answer(corrected,member_ids,evmap,universe)
            return corrected, 'METADATA_SPLIT_TITLE_ONLY'
        raise



# Deterministic risk flags on LLM MERGE_CANDIDATE proposals.
# This is NOT a semantic equivalence classifier: it only prevents selected
# high-risk suggestions from contributing to proposed compression until review.
# Deliberately outside SYSTEM_PROMPT and checkpoint validation, so completed
# paid Azure calls, the frozen prompt hash and prepared input SHA are preserved.
ROLE_INDEX_PATTERN = re.compile(
    r"\b(?:subject|object|source|target|actor|role|agent|argument)\s*(?:\#|no\.?\s*)?\d+\b",
    re.IGNORECASE,
)
MODALITY_POLARITY_MARKERS = frozenset({
    'can', 'cannot', 'may', 'might', 'possible', 'possibly', 'potential',
    'potentially', 'likely', 'unlikely', 'not', 'never', 'non', 'without',
    'suspected', 'allegedly', 'directly', 'indirectly', 'exclusively',
})


def qa_merge_risks(labels, universe):
    """Return conservative QA hold flags for a candidate merge, never approvals.

    Text-only heuristics: these flags are sufficient to *hold*, never to *accept*.
    Each flag applies to the entire proposed subgroup until further human review.
    """
    if not labels or len(labels) < 2:
        return []
    norms = [unicodedata.normalize('NFKC', str(x)).casefold().strip() for x in labels]
    risks=[]
    if any(ROLE_INDEX_PATTERN.search(x) for x in norms):
        risks.append('INDEXED_ARGUMENT_ROLE')
    tokens=[set(re.findall(r"\w+",x.replace('-', ' '))) for x in norms]
    signatures=[frozenset(t & MODALITY_POLARITY_MARKERS) for t in tokens]
    if len(set(signatures)) > 1:
        risks.append('MODALITY_OR_POLARITY_MISMATCH')
    if (universe=='event_arguments' and 'location' in norms
            and any(x!='location' and 'location' in t
                    for x,t in zip(norms,tokens))):
        risks.append('GENERAL_VS_QUALIFIED_LOCATION')
    return risks


def safe_unresolved_answer(member_ids,reason):
    """No semantic merges, preserving every original member ID after repeated invalid LLM outputs."""
    return {
        'cluster_name_proposal':'UNRESOLVED_NO_SEMANTIC_MERGE',
        'cluster_definition_proposal': 'Nessuna equivalenza validabile dalle risposte LLM ricevute.',
        'cluster_flag':'UNRESOLVED',
        'cluster_rationale':'Fallback conservativo: '+str(reason)[:250],
        'groups':[{
            'member_ids':list(member_ids),
            'canonical_name':'UNRESOLVED_NO_SEMANTIC_MERGE',
            'definition':'Membri mantenuti individualmente: nessun predicato canonico semantico comune.',
            'decision':'UNRESOLVED',
            'confidence':'LOW',
            'rationale':'Due risposte LLM non conformi; non approvare alcuna fusione.',
        }]
    }


def request_validated_proposal(client, deployment, group, evmap):
    """At most two API calls. Return conservative UNRESOLVED if both invalid.

    Network/auth/incomplete-response errors still stop, so we never conceal Azure outages.
    The SYSTEM_PROMPT is not changed; existing prepare manifest/checkpoints remain valid.
    """
    pl=payload(group,evmap)
    member_ids=[m['member_id'] for m in group['members']]
    messages=[{'role':'system','content':SYSTEM_PROMPT},
              {'role':'user','content':json.dumps(pl,ensure_ascii=False)}]
    attempts=[]
    for num in range(1,MAX_VALIDATION_ATTEMPTS+1):
        response=client.chat.completions.create(
            model=deployment,messages=messages,temperature=0,
            max_completion_tokens=9000,
            response_format={'type':'json_schema','json_schema':{'name':'cti_canonical_subgroups',
                                          'strict':True,'schema':SCHEMA}})
        if not response.choices or response.choices[0].finish_reason!='stop' or not response.choices[0].message.content:
            raise AuditError('Risposta Azure incompleta su '+group['candidate_group_id']+
                             '; nessun checkpoint salvato')
        content=response.choices[0].message.content
        usage=response.usage.model_dump() if response.usage else {'unavailable':True}
        entry={'attempt':num,'usage':usage}
        try:
            answer=json.loads(content)
            result,mode=validate_or_repair_metadata(answer,member_ids,evmap,group['universe'])
            if mode!='LLM_VALIDATED':
                entry['original_response']=content
                entry['validation_status']='NON_SEMANTIC_METADATA_REPAIR'
            else:
                entry['validation_status']='VALID'
            attempts.append(entry)
            return result,mode,attempts,pl
        except (ValueError, TypeError, KeyError) as exc:
            # Invalid semantics, group/member partition or malformed JSON: do not merge.
            why=str(exc)
            entry.update({'validation_status':'INVALID','validation_error':why,
                          'original_response':content})
            attempts.append(entry)
            if num<MAX_VALIDATION_ATTEMPTS:
                messages.append({'role':'assistant','content':content})
                messages.append({'role':'user','content':
                    'La tua risposta precedente non rispetta le regole: '+why+'. '
                    'Rigenera il JSON completo, senza cambiare gli ID. '
                    'Per SPLIT_REQUIRED devi creare almeno DUE sottogruppi non vuoti '
                    'e usare ESATTAMENTE cluster_name_proposal=NO_UNIFIED_CANONICAL_PREDICATE. '
                    'I member_id devono formare una partizione esatta. '
                    'Se non sai come suddividere correttamente, usa cluster_flag=UNRESOLVED '
                    'con UN solo gruppo decision=UNRESOLVED e TUTTI i member_id; '
                    'nessun MERGE_CANDIDATE in tal caso.'})
    answer=safe_unresolved_answer(member_ids,attempts[-1]['validation_error'])
    validate_answer(answer,member_ids,evmap,group['universe'])
    return answer,'FALLBACK_UNRESOLVED_AFTER_2_INVALID',attempts,pl


def azure_client(root):
    from openai import OpenAI
    env=read_env(root)
    endpoint=(env.get('AZURE_OPENAI_LLM_BASE_URL') or env.get('AZURE_OPENAI_BASE_URL')
              or env.get('AZURE_OPENAI_ENDPOINT') or '').strip().rstrip('/')
    dep=env.get('AZURE_OPENAI_DEPLOYMENT','').strip()
    key=env.get('AZURE_OPENAI_LLM_API_KEY') or env.get('AZURE_OPENAI_API_KEY')
    if not endpoint or not dep or not key:raise AuditError('Azure .env: endpoint, AZURE_OPENAI_DEPLOYMENT e API key necessari')
    if not endpoint.startswith('https://') or '/openai/deployments/' in endpoint:
        raise AuditError('Endpoint Azure non resource/v1: '+endpoint)
    if not urlparse(endpoint).hostname.endswith(('.openai.azure.com','.services.ai.azure.com')):
        raise AuditError('Host Azure inatteso')
    if not endpoint.endswith('/openai/v1'):endpoint+='/openai/v1'
    return OpenAI(base_url=endpoint+'/',api_key=key,timeout=150,max_retries=2),dep


def checkpoint_path(out,group):
    return out/'checkpoints'/(group['universe']+'__'+group['candidate_group_id']+'.json')


def checkpoint_validate(cp,group,evmap,evidence_sha,prompt_sha):
    pl=payload(group,evmap)
    if cp.get('version')!=VERSION or cp.get('prompt_version')!=PROMPT_VERSION or cp.get('prompt_sha256')!=prompt_sha or cp.get('evidence_sha256')!=evidence_sha or cp.get('payload_sha256')!=digest(pl):
        raise AuditError('Checkpoint stale o alterato: '+str((group['universe'],group['candidate_group_id'])))
    validate_answer(cp['answer'],[m['member_id'] for m in group['members']],evmap,group['universe'])
    if not cp.get('deployment') or not cp.get('usage') or not cp.get('created_utc'):
        raise AuditError('Metadati checkpoint incompleti')
    return cp


def read_checkpoints(out,queue,evmap):
    evidence_sha=sha(out/EVIDENCE_NAME);prompt_sha=digest(SYSTEM_PROMPT)
    cps={};models=set();files=set()
    for group in queue:
        p=checkpoint_path(out,group)
        if not p.exists():continue
        files.add(p.name)
        cp=checkpoint_validate(json.loads(p.read_text(encoding='utf-8')),group,evmap,evidence_sha,prompt_sha)
        k=(group['universe'],group['candidate_group_id'])
        cps[k]=cp;models.add(cp['deployment'])
    d=out/'checkpoints'
    if d.exists() and {p.name for p in d.iterdir() if p.is_file()} !=files:
        raise AuditError('Checkpoint estranei o file temporanei da ripulire dopo verifica')
    if len(models)>1:raise AuditError('Checkpoint con deployment differenti')
    return cps,models


def run_llm(root,bundle,limit,all_groups):
    out,queue=verify_prepared(root,bundle)
    evmap,_=evidence_map(out,bundle)
    cps,models=read_checkpoints(out,queue,evmap)
    pending=[g for g in queue if (g['universe'],g['candidate_group_id']) not in cps]
    target=pending if all_groups else pending[:limit]
    if not target:
        print('RUN PASS: nessun gruppo nuovo, checkpoint gia presenti:',len(cps));return
    client,dep=azure_client(root)
    if models and models!={dep}:raise AuditError('Deployment diverso dai checkpoint preesistenti')
    evsha=sha(out/EVIDENCE_NAME);psha=digest(SYSTEM_PROMPT)
    print(f'AZURE: {dep} | da elaborare {len(target)} / {len(pending)} ancora pendenti | '
          f'costo reale in base a token/prezzi Azure; stop al primo errore')
    for ix,g in enumerate(target,1):
        ans,mode,attempts,pl=request_validated_proposal(client,dep,g,evmap)
        if any(x['validation_status']!='VALID' for x in attempts):
            incident={'universe':g['universe'],'candidate_group_id':g['candidate_group_id'],
                      'generation_mode':mode,'attempts':attempts,
                      'final_answer_sha256':digest(ans),
                      'warning':'Risposte non conformi archiviate; un fallback non autorizza merge.'}
            ip=out/'validation_incidents'/(g['universe']+'__'+g['candidate_group_id']+'.json')
            atomic_json(ip,incident)
            print(f'VALIDATION {ix}/{len(target)}: {g["candidate_group_id"]} '+mode+
                  f' | chiamate Azure={len(attempts)}',flush=True)
        cp={'version':VERSION,'prompt_version':PROMPT_VERSION,'prompt_sha256':psha,
            'evidence_sha256':evsha,'payload_sha256':digest(pl),'universe':g['universe'],
            'candidate_group_id':g['candidate_group_id'],'deployment':dep,
            'created_utc':datetime.now(timezone.utc).isoformat(),
            'usage':attempts[-1]['usage'],'validation_attempts':len(attempts),
            'attempt_usages':[x['usage'] for x in attempts],
            'generation_mode':mode,'answer':ans,'status':'UNAPPROVED_LLM_PROPOSAL'}
        p=checkpoint_path(out,g)
        if p.exists():raise AuditError('Checkpoint gia esistente: '+str(p))
        atomic_json(p,cp)
        print(f'CHECKPOINT {ix}/{len(target)}: {g["universe"]} {g["candidate_group_id"]}, '
              f'{len(g["members"])} membri, {len(ans["groups"])} sottogruppi | {mode}',flush=True)
    print('RUN PASS: checkpoint salvati, esegui --report')


def report(root,bundle):
    out,queue=verify_prepared(root,bundle)
    evmap,stats=evidence_map(out,bundle)
    cps,models=read_checkpoints(out,queue,evmap)
    membership={}
    cluster_rows=[];subgroup_rows=[]
    counters=Counter()
    qa_held_rows=[]
    qa_risks_by_subgroup={}
    generation_modes=Counter(cp.get('generation_mode','LLM_VALIDATED_LEGACY') for cp in cps.values())
    for g in queue:
        key=(g['universe'],g['candidate_group_id']);cp=cps.get(key)
        member_to_group={}
        if cp:
            group_labels={m['member_id']:m['label'] for m in g['members']}
            for ix,s in enumerate(cp['answer']['groups'],1):
                for rid in s['member_ids']: member_to_group[rid]=(ix,s)
                labels=[group_labels[rid] for rid in s['member_ids']]
                risks=(qa_merge_risks(labels,g['universe'])
                       if s['decision']=='MERGE_CANDIDATE' else [])
                qa_risks_by_subgroup[(key,ix)]=risks
                if risks:
                    qa_held_rows.append({'universe':g['universe'],
                        'candidate_group_id':g['candidate_group_id'],
                        'llm_group_index':ix,
                        'member_count':len(s['member_ids']),
                        'member_ids':' | '.join(s['member_ids']),
                        'member_labels':' | '.join(labels),
                        'proposed_canonical_name':s['canonical_name'],
                        'qa_hold_flags':' | '.join(risks),
                        'required_action':'HUMAN_REVIEW_BEFORE_MERGE'})
                subgroup_rows.append({'universe':g['universe'],'candidate_group_id':g['candidate_group_id'],
                   'llm_group_index':ix,'member_count':len(s['member_ids']),
                   'member_ids':' | '.join(s['member_ids']),'decision_NOT_APPROVED':s['decision'],
                   'proposed_canonical_name':s['canonical_name'],
                   'proposed_definition':s['definition'],'confidence':s['confidence'],
                   'rationale':s['rationale'],'human_merge_approved':'NO',
                   'qa_gate':'HELD_NO_MERGE' if risks else 'NOT_FLAGGED',
                   'qa_hold_flags':' | '.join(risks)})
        for m in g['members']:
            rid=m['member_id']; human_lock=(m['universe'],rid) in bundle['human_lock']
            if not cp:
                membership[(m['universe'],rid)]={'status':'NOT_PROCESSED','candidate_id':'',
                                                 'name':'','definition':'','cluster_id':key[1]}
                counters['NOT_PROCESSED']+=1;continue
            ix,s=member_to_group[rid]
            unblocked=[x for x in s['member_ids'] if (m['universe'],x) not in bundle['human_lock']]
            qa_held=bool(qa_risks_by_subgroup.get((key,ix)))
            can_merge=(s['decision']=='MERGE_CANDIDATE' and len(unblocked)>=2
                       and not human_lock and not qa_held)
            # Human locks and deterministic QA holds prevent proposed semantic compression.
            if can_merge:
                keyids=sorted(unblocked)
                cid='PROP-'+digest({'universe':m['universe'],'cluster':key[1],'member_ids':keyids})[:20]
                status='PROPOSED_UNVALIDATED'
            elif human_lock:
                cid='';status='HUMAN_LOCKED_NO_MERGE'
            elif s['decision']=='MERGE_CANDIDATE' and qa_held:
                cid='';status='QA_HELD_NO_MERGE'
            elif s['decision']=='MERGE_CANDIDATE':
                cid='';status='PROPOSAL_BLOCKED_BY_HUMAN_LOCK'
            elif s['decision']=='UNRESOLVED':
                cid='';status='UNRESOLVED'
            else:
                cid='';status='KEEP_SEPARATE'
            membership[(m['universe'],rid)]={'status':status,'candidate_id':cid,
                     'name':s['canonical_name'],'definition':s['definition'],'cluster_id':key[1],
                     'llm_group_index':ix,'confidence':s['confidence']}
            counters[status]+=1
        cluster_rows.append({'universe':g['universe'],'candidate_group_id':g['candidate_group_id'],
                             'member_count':g['member_count'],'occurrences':g['total_occurrences'],
                             'llm_done':'YES' if cp else 'NO',
                             'generation_mode':cp.get('generation_mode','LLM_VALIDATED_LEGACY') if cp else '',
                             'proposed_subgroup_count':len(cp['answer']['groups']) if cp else '',
                             'cluster_flag':cp['answer']['cluster_flag'] if cp else '',
                             'cluster_name_proposal':cp['answer']['cluster_name_proposal'] if cp else '',
                             'cluster_definition_proposal':cp['answer']['cluster_definition_proposal'] if cp else '',
                             'cluster_rationale':cp['answer']['cluster_rationale'] if cp else '',
                             'deployment':cp['deployment'] if cp else '',
                             'checkpoint_sha256':sha(checkpoint_path(out,g)) if cp else ''})
    raw_rows=[];proposed_ids=set();proposal_groups=defaultdict(list)
    baseline_units=set();lexical_units=set()
    for r in bundle['raw']:
        u=r['universe'];req=r['embedding_request_id'];member=bundle['all_members'][(u,req)]
        orthographic_id='LEX-'+digest({'universe':u,'normalized':unicodedata.normalize('NFKC',r['predicate_raw'])})[:20]
        baseline_units.add((u,orthographic_id))
        signed_case=bundle['signed_case_by_member'].get((u,req))
        baseline_id=('LEXCASE-'+digest({'universe':u,'signed_case_normalized':signed_case})[:20]
                     if signed_case is not None else orthographic_id)
        lexical_units.add((u,baseline_id))
        decision=membership.get((u,req))
        cid=decision['candidate_id'] if decision and decision['candidate_id'] else baseline_id
        proposed_ids.add((u,cid))
        if decision and decision['status']=='PROPOSED_UNVALIDATED':
            proposal_groups[(u,cid)].append(r['predicate_id'])
        raw_rows.append({'universe':u,'predicate_id':r['predicate_id'],'predicate_raw':r['predicate_raw'],
             'embedding_request_id':req,'candidate_group_id':r['candidate_group_id'],
             'orthographic_baseline_id':orthographic_id,
             'signed_lexical_baseline_id':baseline_id,
             'proposed_canonical_id_NOT_APPROVED':cid,
             'proposed_canonical_name_NOT_APPROVED':decision.get('name','') if decision else '',
             'definition_proposal_NOT_APPROVED':decision.get('definition','') if decision else '',
             'proposal_status':decision['status'] if decision else 'NOISE_INDIVIDUAL',
             'human_merge_approved':'NO','canonical_predicate_id':'','canonical_predicate_name':''})
    if len(raw_rows)!=33046 or len(baseline_units)!=33044:
        raise AuditError('Il mapping finale non conserva tutti i predicati')
    # Validate each proposed ID (>=2 distinct embedding member labels, not just ligatures).
    for (u,cid),ids in proposal_groups.items():
        reqs={bundle['rawmap'][p]['embedding_request_id'] for p in ids}
        if len(reqs)<2:raise AuditError('Proposed merge di una sola label normalizzata: '+cid)
    full=(len(cps)==1843)
    metrics={'version':VERSION,'status':'COMPLETE_LLM_PROPOSALS' if full else 'PARTIAL_LLM_PROPOSALS',
        'raw_predicates':33046,'distinct_embedding_labels':33044,
        'orthographic_baseline_units':33044,
        'signed_lexical_baseline_units':len(lexical_units),
        'hdbscan_candidate_groups':1843,'candidate_members':9622,'noise_members':23422,
        'llm_groups_completed':len(cps),'llm_groups_remaining':1843-len(cps),
        'generation_mode_counts':dict(generation_modes),
        'fallback_unresolved_groups':generation_modes.get('FALLBACK_UNRESOLVED_AFTER_2_INVALID',0),
        'llm_member_status_counts':dict(counters),'signed_human_decisions':bundle['signed_counts'],
        'proposed_canonical_units_current_partial_view':len(proposed_ids),
        'proposed_compression_ratio_only_if_all_complete':round(33046/len(proposed_ids),8) if full else None,
        'orthographic_compression_ratio':round(33046/33044,8),
        'signed_lexical_compression_ratio':round(33046/len(lexical_units),8),
        'approved_semantic_compression_ratio':None,
        'approved_semantic_merges':0,
        'qa_held_subgroups':len(qa_held_rows),
        'qa_held_subgroup_members':sum(int(x['member_count']) for x in qa_held_rows),
        'qa_held_potential_reduction':sum(int(x['member_count'])-1 for x in qa_held_rows),
        'evidence_samples':stats['sample_count'],
        'llm_deployments':sorted(models),
        'warnings':['All LLM mergers are UNAPPROVED PROPOSALS, not validated equivalences.',
                    'Sampled evidence does not certify semantics across every occurrence.',
                    'Human decisions HOLD/REJECT/CASE_ONLY are protected from semantic merge.',
                    'Text-based QA holds are heuristics, not a semantic equivalence validator.',
                    'LLM fallback groups are explicitly marked UNRESOLVED with no merge.']}
    atomic_csv(out/'cluster_proposal_status.csv',cluster_rows,['universe','candidate_group_id','member_count',
                     'occurrences','llm_done','generation_mode','proposed_subgroup_count','cluster_flag',
                     'cluster_name_proposal','cluster_definition_proposal','cluster_rationale',
                     'deployment','checkpoint_sha256'])
    atomic_csv(out/'semantic_subgroup_proposals.csv',subgroup_rows,[
                     'universe','candidate_group_id','llm_group_index','member_count','member_ids',
                     'decision_NOT_APPROVED','proposed_canonical_name','proposed_definition',
                     'confidence','rationale','human_merge_approved','qa_gate','qa_hold_flags'])
    atomic_csv(out/'qa_held_subgroups.csv',qa_held_rows,[
                     'universe','candidate_group_id','llm_group_index','member_count',
                     'member_ids','member_labels','proposed_canonical_name','qa_hold_flags',
                     'required_action'])
    atomic_csv(out/'raw_to_canonical_PROPOSED_NOT_APPROVED.csv',raw_rows,[
                     'universe','predicate_id','predicate_raw','embedding_request_id','candidate_group_id',
                     'orthographic_baseline_id','signed_lexical_baseline_id',
                     'proposed_canonical_id_NOT_APPROVED',
                     'proposed_canonical_name_NOT_APPROVED','definition_proposal_NOT_APPROVED',
                     'proposal_status','human_merge_approved','canonical_predicate_id','canonical_predicate_name'])
    atomic_json(out/'canonicalization_metrics.json',metrics)
    report_md=['# Week 4b — Canonicalizzazione proposta, non approvata','',
       f'- Gruppi LLM completati: **{len(cps)}/1.843**',
       f'- Etichette: **33.046 raw**, **33.044 forme ortografiche NFKC**',
       f'- Unita lessicali dopo CASE_ONLY firmati: **{len(lexical_units)}**',
       f'- Unita\u0300 candidate nella vista corrente: **{len(proposed_ids)}**',
       f'- Compression ratio proposto (solo a copertura completa): **{metrics["proposed_compression_ratio_only_if_all_complete"]}**',
       '- Compression ratio semantico validato: **non disponibile** (nessun merge approvato).',
       '- Decisioni umane già firmate: '+str(bundle['signed_counts']),
       '- Modalità di generazione, inclusi fallback conservativi: '+str(dict(generation_modes)),
       f'- Sottogruppi LLM sospesi dal QA deterministico: **{len(qa_held_rows)}** (nessun merge).',
       '- Consultare qa_held_subgroups.csv prima di interpretare la compressione proposta.',
       '- Il QA deterministico e selettivo: assenza di flags NON prova equivalenza.',
       '- Separare sempre PROPOSED_UNVALIDATED da canonico approvato.',
       '', '## Interpretazione','',
       'I cluster sono stati suddivisi da LLM con etichette, frequenze e campioni di evidenza del Layer 1.',
       'Il join è per tipo e label esatti, non per predicate_id→assertion_id.',
       'Le proposte sono candidate: il registro canonico finale richiede revisione delle fusioni ad alto rischio.',
       'Gli outlier sono rimasti singoli. Non sono stati modificati Neo4j, i Gold o i predicati raw.',
       '', '## QA e freeze','',
       'Controllare le fusioni che cambiano modalità, negazione, direzione, ruolo, agentività o temporalità.',
       'Il rapporto completo è presentabile solo a 1.843/1.843 gruppi con checkpoint verificati.',
    ]
    atomic_text(out/'canonicalization_report.md','\n'.join(report_md)+'\n')
    atomic_json(out/'result_manifest.json',{'input_sha256':bundle['source_sha256'],
        'evidence_sha256':sha(out/EVIDENCE_NAME),
        'outputs_sha256':{n:sha(out/n) for n in ('cluster_proposal_status.csv',
               'raw_to_canonical_PROPOSED_NOT_APPROVED.csv','semantic_subgroup_proposals.csv',
               'qa_held_subgroups.csv','canonicalization_metrics.json',
               'canonicalization_report.md')},'version':VERSION,'approved_semantic_merges':0})
    print('REPORT PASS:',len(cps),'/1843 gruppi; raw=33046; unità candidate=',len(proposed_ids))
    if not full:print('PARZIALE: ratio proposto finale non calcolato; usare --run-llm --all')
    else:print('PROPOSED ratio:',metrics['proposed_compression_ratio_only_if_all_complete'],
               '(NON APPROVATO)')
    print('OUTPUT:',out)
    return metrics


def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1],help=argparse.SUPPRESS)
    m=ap.add_mutually_exclusive_group(required=True)
    for a in ('check-only','prepare','fetch-evidence','run-llm','report'):
        m.add_argument('--'+a,action='store_true')
    ap.add_argument('--limit',type=int,default=10,help='Limite di nuovi gruppi LLM, default 10')
    ap.add_argument('--all',action='store_true',help='Esegue tutti i gruppi LLM ancora pendenti (consuma Azure)')
    ap.add_argument('--samples-per-member',type=int,default=2,help='Campioni distinct report 1..3')
    args=ap.parse_args(argv)
    if args.limit<1 or args.limit>1843:raise AuditError('--limit deve essere 1..1843')
    if args.all and not args.run_llm:raise AuditError('--all valido soltanto con --run-llm')
    root=args.root.resolve()
    bundle=validate_sources(root)
    print('INPUT PASS: 33046 raw | 33044 embedding | 1843 cluster | Gate2 87850 PASS | '
          f'firme={bundle["signed_counts"]}')
    if args.check_only:
        print('CHECK-ONLY PASS: nessuna scrittura; nessuna chiamata Azure o Neo4j');return
    if args.prepare:prepare(root,bundle)
    if args.fetch_evidence:fetch_evidence(root,bundle,args.samples_per_member)
    if args.run_llm:run_llm(root,bundle,args.limit,args.all)
    if args.report:report(root,bundle)

if __name__=='__main__':
    try: main()
    except (AuditError,ValueError,FileNotFoundError,RuntimeError) as e:
        print('FAIL:',e,file=sys.stderr);sys.exit(2)
