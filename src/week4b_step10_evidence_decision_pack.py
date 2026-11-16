#!/usr/bin/env python3
"""Week 4b STEP 10 - evidence-backed semantic decision preparation.

Read-only bridge, not a semantic merger. Exact label+kind matches DO NOT by
THEMSELVES prove equivalence; evidence contexts are samples for human review.
"""
from __future__ import annotations
import argparse
import collections
import csv
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WB = ROOT / 'outputs/week4/week4b'
RAW = WB / 'week4b-step10-staging-v1/raw_to_candidate_qa_staging.csv'
BRIDGE = WB / 'week4b-week3-label-bridge-v1/raw_label_bridge_complete.csv'
MEMBERS = WB / 'week4b-step09-semantic-subgroups-v1/member_subgroup_proposals.csv'
SUBGROUPS = WB / 'week4b-step09-semantic-subgroups-v1/semantic_subgroup_proposals.csv'
QA = ROOT / 'docs/week4b_step09_pilot_subgroup_qa.csv'
GATE2 = ROOT / 'outputs/week3/evidence_graph_v1/gate2_audit.json'
OUT = WB / 'week4b-step10-evidence-review-v1'

KIND = {'entity_relations': 'ENTITY_RELATION', 'event_arguments': 'EVENT_ARGUMENT'}
Q_FIELDS = ['universe','assertion_kind','candidate_group_id','proposed_subgroup_id','qa_status',
            'embedding_request_id','predicate_id','predicate_raw','source_occurrences','source_reports',
            'example_assertion_id','qa_explanation']
D_FIELDS = ['universe','candidate_group_id','proposed_subgroup_id','proposed_name',
            'qa_status','member_ids','member_labels','review_decision','approved_canonical_name',
            'reviewer','review_date','decision_rationale','evidence_reviewed','decision_version']
E_FIELDS = Q_FIELDS + ['sample_number','assertion_id','report_id','chunk_id','report_title',
                      'publisher_raw','subject_surface','object_surface', 'span_id',
                      'start_char','end_char_exclusive','evidence_text','prompt_version',
                      'provenance_path_present','offsets_match_assertion']
QUERY = '''
MATCH (r:Report)-[:HAS_CHUNK]->(c:Chunk)-[:HAS_ASSERTION]->(a:RelationAssertion)
      -[:EVIDENCED_BY]->(e:EvidenceSpan)
WHERE a.assertion_kind = $kind AND a.predicate = $predicate
  AND (c)-[:HAS_EVIDENCE_SPAN]->(e)
WITH r, c, a, e
ORDER BY a.report_id, a.assertion_id
WITH r.report_id AS rid, head(collect({
  assertion_id: a.assertion_id,
  report_id: a.report_id,
  chunk_id: a.chunk_id,
  report_title: r.title,
  publisher_raw: r.publisher_raw,
  subject_surface: a.subject_surface,
  object_surface: a.object_surface,
  span_id: e.span_id,
  start_char: e.start_char,
  end_char_exclusive: e.end_char_exclusive,
  evidence_text: e.text,
  prompt_version: a.prompt_version,
  provenance_path_present: a.report_id = r.report_id
      AND a.chunk_id = c.chunk_id AND e.report_id = r.report_id,
  offsets_match_assertion: a.evidence_absolute_start_char = e.start_char
      AND a.evidence_absolute_end_char_exclusive = e.end_char_exclusive
})) AS sample
RETURN sample
ORDER BY rid LIMIT $limit
'''


def sha256(p:Path) -> str:
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()


def read_csv(p:Path, fields=()) -> list[dict[str,str]]:
    with p.open('r',encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames or not set(fields).issubset(reader.fieldnames):
            raise ValueError(f'Intestazioni mancanti in {p}: {set(fields)-set(reader.fieldnames or [])}')
        return list(reader)


def write_csv(p:Path, fields:list[str], rows:list[dict]) -> None:
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore')
        writer.writeheader();writer.writerows(rows)


def inputs():
    return {'raw_staging':RAW,'bridge':BRIDGE,'member_subgroup_proposals':MEMBERS,
            'semantic_subgroup_proposals':SUBGROUPS,'qa_documental':QA,'week3_gate2_audit':GATE2}


def build_queue(raw,bridge,members,subgroups,qa,gate2):
    if gate2.get('status')!='PASS' or gate2.get('checks',{}).get('assertions_with_complete_provenance_path')!=87850:
        raise ValueError('Gate2 Week3 non coerente con freeze 87.850; STOP')
    if len(raw)!=33046 or len(bridge)!=33046:
        raise ValueError(f'Attesi 33.046 raw/bridge, ricevuti {len(raw)}/{len(bridge)}')
    rby={}
    for r in raw:
        k=(r['universe'],r['predicate_id'])
        if k in rby:raise ValueError('Duplicato raw predicate ID: '+str(k))
        rby[k]=r
    bby={}
    for b in bridge:
        k=(b['universe'],b['predicate_id'])
        if k in bby:raise ValueError('Duplicato bridge predicate ID: '+str(k))
        bby[k]=b
    if rby.keys()!=bby.keys():raise ValueError('ID raw/bridge non coincidenti')
    if sum(int(b['occurrences_in_neo4j']) for b in bridge)!=87850:
        raise ValueError('Occorrenze complessive nel bridge != Gate2 87.850')
    for k,r in rby.items():
        b=bby[k]
        if any(r[c]!=b[c] for c in ('predicate_raw','embedding_request_id','candidate_group_id','mapping_status')):
            raise ValueError('Mismatch raw ↔ bridge: '+str(k))
        if b['match_status']!='EXACT_LABEL_MATCH':
            raise ValueError('Bridge non esatto: '+str(k))
    grp={}
    for s in subgroups:
        k=(s['universe'],s['candidate_group_id'],s['proposed_subgroup_id'])
        if k in grp:raise ValueError('Duplicato sottogruppo '+str(k))
        grp[k]=s
    qa_by={}
    for a in qa:
        k=(a['universe'],a['candidate_group_id'],a['proposed_subgroup_id'])
        if k in qa_by:raise ValueError('Duplicato QA '+str(k))
        qa_by[k]=a
    if set(grp)!=set(qa_by) or len(grp)!=7:
        raise ValueError('QA e sottogruppi non coincidono (attesi 7)')
    cand=collections.defaultdict(list)
    for r in raw:
        if r['embedding_request_id']:
            cand[(r['universe'],r['candidate_group_id'],r['embedding_request_id'])].append(r)
    out=[];assigned=set()
    for m in members:
        sg=m['proposed_subgroup_id']
        if not sg:continue
        k=(m['universe'],m['candidate_group_id'],sg)
        if k not in grp:raise ValueError('Membro con subgroup non registrato '+str(k))
        refs=cand[(m['universe'],m['candidate_group_id'],m['embedding_request_id'])]
        if len(refs)!=1:
            raise ValueError('Join ID ambiguo o assente: '+str(k)+' '+m['embedding_request_id'])
        r=refs[0]
        if r['embedding_text']!=m['embedding_text']:
            raise ValueError('Testo embedding non coincide per '+m['embedding_request_id'])
        b=bby[(r['universe'],r['predicate_id'])]
        if (r['universe'],r['predicate_id']) in assigned:raise ValueError('Membro duplicato')
        assigned.add((r['universe'],r['predicate_id']))
        if r['mapping_status']=='NOISE_OR_UNASSIGNED':raise ValueError('Gruppo con noise: '+str(k))
        out.append({'universe':m['universe'], 'assertion_kind':KIND[m['universe']],
                    'candidate_group_id':m['candidate_group_id'],'proposed_subgroup_id':sg,
                    'qa_status':qa_by[k]['qa_status'],
                    'embedding_request_id':m['embedding_request_id'],
                    'predicate_id':r['predicate_id'],'predicate_raw':r['predicate_raw'],
                    'source_occurrences':b['occurrences_in_neo4j'],
                    'source_reports':b['distinct_reports_for_label'],
                    'example_assertion_id':b['example_assertion_id'],
                    'qa_explanation':qa_by[k]['qa_explanation']})
    if len(out)!=20:
        raise ValueError(f'Attesi 20 membri nei 7 nuclei, trovati {len(out)}')
    summary=collections.Counter(x['qa_status'] for x in out)
    if summary!={'PLAUSIBLE_NOT_VALIDATED':11,'REJECT_AS_PROPOSED':9}:
        raise ValueError('QA membri incoerenti: '+str(summary))
    decisions=[]
    for k in sorted(grp):
        s=grp[k];a=qa_by[k]
        submembers=[r for r in out if (r['universe'],r['candidate_group_id'],r['proposed_subgroup_id'])==k]
        if len(submembers)!=int(s['member_count']):raise ValueError('Member_count mismatch: '+str(k))
        decisions.append({'universe':k[0],'candidate_group_id':k[1],
                          'proposed_subgroup_id':k[2],'proposed_name':s['proposed_name'],
                          'qa_status':a['qa_status'],
                          'member_ids':' | '.join(x['predicate_id'] for x in submembers),
                          'member_labels':' | '.join(x['predicate_raw'] for x in submembers),
                          'review_decision':'PENDING','approved_canonical_name':'',
                          'reviewer':'','review_date':'','decision_rationale':'',
                          'evidence_reviewed':'NO',
                          'decision_version':'week4b_step10_semantic_review_v1'})
    return sorted(out,key=lambda x:(x['universe'],x['candidate_group_id'],x['proposed_subgroup_id'],x['embedding_request_id'])),decisions


def load_and_build():
    missing=[str(p) for p in inputs().values() if not p.is_file()]
    if missing:raise FileNotFoundError('File non trovati:\n'+'\n'.join(missing))
    raw=read_csv(RAW,['predicate_id','predicate_raw','embedding_request_id','mapping_status'])
    bridge=read_csv(BRIDGE,['predicate_id','predicate_raw','occurrences_in_neo4j','match_status'])
    members=read_csv(MEMBERS,['embedding_request_id','proposed_subgroup_id','embedding_text'])
    subgroups=read_csv(SUBGROUPS,['proposed_subgroup_id','member_count','proposed_name'])
    qa=read_csv(QA,['qa_status','candidate_group_id','proposed_subgroup_id'])
    gate2=json.loads(GATE2.read_text(encoding='utf-8-sig'))
    return build_queue(raw,bridge,members,subgroups,qa,gate2)


def manifest(queue,decisions):
    return {'version':'week4b_step10_evidence_review_v1',
            'input_sha256':{k:sha256(p) for k,p in inputs().items()},
            'raw_predicates':33046,'full_neo4j_label_matches':33046,
            'assertions_week3_gate2':87850,
            'review_groups':len(decisions),'review_members':len(queue),
            'plausible_members':sum(x['qa_status']=='PLAUSIBLE_NOT_VALIDATED' for x in queue),
            'rejected_as_proposed_members':sum(x['qa_status']=='REJECT_AS_PROPOSED' for x in queue),
            'semantic_merges_approved':0,
            'semantic_mapping_status':'UNAPPROVED_LABEL_LEVEL_REVIEW',
            'provenance_scope':'Week3 Gate2 complete; Week4b kind+label linkage, not unique predicate_id→assertion_id'}


def assert_not_existing(p:Path):
    if p.exists():raise FileExistsError(f'Output esistente, non sovrascrivo: {p}')


def prepare(out:Path=OUT):
    queue,decisions=load_and_build()
    assert_not_existing(out)
    out.mkdir(parents=True)
    write_csv(out/'evidence_review_queue.csv',Q_FIELDS,queue)
    write_csv(out/'semantic_decisions_template.csv',D_FIELDS,decisions)
    (out/'review_manifest.json').write_text(json.dumps(manifest(queue,decisions),indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print(f'PREPARE PASS: {len(decisions)} nuclei / {len(queue)} predicati, QA=4 plausibili + 3 respinti, nessun merge')
    print('OUTPUT:',out)


def load_dotenv_nonsecret(root=ROOT):
    env={}
    p=root/'.env'
    if p.exists():
        for line in p.read_text(encoding='utf-8-sig').splitlines():
            s=line.strip()
            if not s or s.startswith('#') or '=' not in s:continue
            key,val=s.split('=',1)
            env[key.strip()]=val.strip().strip('"\'')
    for k in ('NEO4J_URI','NEO4J_USER','NEO4J_USERNAME','NEO4J_PASSWORD','NEO4J_DATABASE'):
        if os.environ.get(k):env[k]=os.environ[k]
    return env


def samples_from_neo4j(queue,limit=3, driver=None, db='neo4j'):
    result=[]
    if driver is None:raise ValueError('Driver Neo4j mancante')
    for q in queue:
        with driver.session(database=db,default_access_mode='READ') as sess:
            # Calls are read-only, and only the parameters (not Cypher) change.
            samples=sess.execute_read(lambda tx: [rec['sample'] for rec in tx.run(
                QUERY,kind=q['assertion_kind'],predicate=q['predicate_raw'],limit=limit)])
        if not samples:raise ValueError('Nessuna evidence per '+q['predicate_id'])
        seen=set()
        for i,s in enumerate(samples,1):
            if not s or not s['assertion_id'] or s['report_id'] in seen:
                raise ValueError('Campione Neo4j duplicato/mancante '+q['predicate_id'])
            seen.add(s['report_id'])
            if not s['provenance_path_present'] or not s['offsets_match_assertion']:
                raise ValueError('Evidence path/offset incoerente: '+q['predicate_id'])
            result.append({**q,'sample_number':i,**s})
    return result


def fetch_evidence(out:Path=OUT, limit:int=3):
    from neo4j import GraphDatabase
    if limit<1 or limit>10:raise ValueError('limit valido 1..10')
    manifest_path=out/'review_manifest.json';queue_path=out/'evidence_review_queue.csv'
    if not manifest_path.exists() or not queue_path.exists():
        raise FileNotFoundError('Eseguire prima --prepare; queue o manifest assenti')
    manifest_obj=json.loads(manifest_path.read_text(encoding='utf-8'))
    if manifest_obj['input_sha256']!={k:sha256(p) for k,p in inputs().items()}:
        raise ValueError('Gli input sono cambiati dopo il prepare: STOP')
    q=read_csv(queue_path,Q_FIELDS)
    expected,_=load_and_build()
    if q!=expected:raise ValueError('Coda di revisione modificata: STOP')
    for name in ('evidence_contexts.csv','evidence_summary.json','evidence_review_report.md'):
        assert_not_existing(out/name)
    env=load_dotenv_nonsecret()
    pwd=env.get('NEO4J_PASSWORD')
    if not pwd:raise RuntimeError('NEO4J_PASSWORD non configurata nel .env')
    uri=env.get('NEO4J_URI','bolt://localhost:7687')
    user=env.get('NEO4J_USER',env.get('NEO4J_USERNAME','neo4j'))
    db=env.get('NEO4J_DATABASE','neo4j')
    with GraphDatabase.driver(uri,auth=(user,pwd)) as driver:
        driver.verify_connectivity()
        rows=samples_from_neo4j(q,limit=limit,driver=driver,db=db)
    summary={'version':'week4b_step10_evidence_review_v1',
             'member_count':len(q),'nuclei_count':7,'sample_count':len(rows),
             'unique_reviewed_member_ids':len({r['predicate_id'] for r in rows}),
             'evidence_paths_sampled_and_offsets_verified':len(rows),
             'sample_limit_distinct_reports_per_label':limit,
             'input_manifest_sha256':sha256(manifest_path),
             'semantic_merges_approved':0,
             'sample_scope':'EXAMPLES_NOT_ALL_OCCURRENCES',
             'join_scope':'EXACT_KIND_AND_LABEL_NOT_UNIQUE_PREDICATE_ID_TO_ASSERTION_ID'}
    write_csv(out/'evidence_contexts.csv',E_FIELDS,rows)
    (out/'evidence_summary.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    (out/'evidence_review_report.md').write_text('''# Week4b STEP 10 — Evidenze per revisione semantica

- Nuclei: **7** (4 plausibili, 3 respinti nella forma proposta).
- Predicati raw: **20**.
- Campioni di evidence verificati su percorsi Neo4j: **{count}**, da report distinti per etichetta (massimo {limit}).
- **Nessuna fusione automatica approvata.**
- La compatibilità degli offset è stata verificata per i campioni; il Gate 2 congelato della Week3 certifica 87.850/87.850 asserzioni.
- Il join Week4b→Week3 è per **assertion_kind + predicate**, non per ID di occorrenza.
- Un campione non dimostra equivalenza in tutti i contesti né corrispondenza di ruoli.
- `semantic_decisions_template.csv` è un foglio di lavoro: nessun `PENDING` deve essere presentato come `APPROVED`.
'''.format(count=len(rows),limit=limit),encoding='utf-8')
    print('EVIDENCE PASS:',len(q),'predicati |',len(rows),'contesti | 0 merge | 0 Azure | Neo4j sola lettura')
    print('OUTPUT:',out)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check-only',action='store_true')
    mode.add_argument('--prepare',action='store_true')
    mode.add_argument('--fetch-evidence',action='store_true')
    parser.add_argument('--max-reports',type=int,default=3)
    args=parser.parse_args()
    try:
        if args.check_only:
            q,d=load_and_build()
            print(f'INPUT PASS: raw=33046 | bridge=33046 | Gate2=87850 | nuclei={len(d)} | membri={len(q)}')
            print('CHECK-ONLY PASS: zero scritture, zero Azure e zero Neo4j')
        elif args.prepare:prepare()
        else:fetch_evidence(limit=args.max_reports)
    except (ValueError,FileNotFoundError,FileExistsError,RuntimeError) as e:
        print('ERRORE:',e,file=sys.stderr);sys.exit(1)

if __name__=='__main__':main()
