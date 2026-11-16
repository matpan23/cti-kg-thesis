#!/usr/bin/env python3
"""Week4b offline QA: reproducible stratified sample of 24 LLM merge proposals.

Reads immutable input seed, full proposed mapping and sampled source evidences.
No calls to Azure or Neo4j. No writes to previous mappings/revisions.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import io
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

OUTREL = Path('outputs/week4/week4b/week4b-stratified-qa-v1')
FULLREL = Path('outputs/week4/week4b/week4b-full-canonicalization-v1')
MAP_NAME = 'raw_to_canonical_PROPOSED_NOT_APPROVED.csv'
EVIDENCE_NAME = 'member_evidence.jsonl'
SEED_NAME = 'stratified_sample_seed.csv'
SEED_SHA = 'cc36d7f1bbbdb9b20e7276ff2c2f3641133bec363ec0bb74e7c7e08859c9092c'
MAP_SHA = '7000bcf9355856164ddaeea20a5c7985378eaadf3d7162139e8d52506eb1b038'
EXPECTED_EVIDENCE_SHA = 'f3c2589cf55d65071ec56c1f25d20bbc68768cccfc9bbf6ffd2b145ecd083ae6'
EXPECTED_QUEUE_SHA = '26679a8a417fe9a8d19b7ff9052ab862a81375b62f04b3e1e48cfcba3da42ac1'

class AuditError(ValueError): pass

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):
            digest.update(chunk)
    return digest.hexdigest()

def csv_rows(path: Path) -> list[dict]:
    with path.open('r',encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

def csv_bytes(rows: list[dict]) -> bytes:
    if not rows:raise AuditError('CSV vuoto')
    f=io.StringIO(newline='')
    writer=csv.DictWriter(f,fieldnames=list(rows[0]))
    writer.writeheader();writer.writerows(rows)
    return ('\ufeff'+f.getvalue()).encode('utf-8')

def validate_selection(seed:list[dict],mapping:list[dict]):
    if len(seed)!=24:raise AuditError(f'Campione inatteso: {len(seed)} invece di 24')
    by_prop=defaultdict(list)
    for m in mapping:
        if m['proposal_status']=='PROPOSED_UNVALIDATED':
            by_prop[(m['universe'],m['proposed_canonical_id_NOT_APPROVED'])].append(m)
    selected=[];seen_props=set();seen_ids=set();strata=Counter()
    for item in seed:
        key=(item['universe'],item['proposal_id_NOT_APPROVED'])
        if key in seen_props:raise AuditError('Proposta duplicata '+str(key))
        seen_props.add(key)
        members=by_prop.get(key,[])
        if len(members)!=int(item['member_count']):raise AuditError(f'Incoerenza membri per {key}: {len(members)} invece di {item["member_count"]}')
        if len(members)<2:raise AuditError('Proposta con meno di due membri '+str(key))
        for m in members:
            if m['predicate_id'] in seen_ids:raise AuditError('predicate_id ripetuto fra proposte: '+m['predicate_id'])
            seen_ids.add(m['predicate_id'])
            if m['candidate_group_id']!=item['candidate_group_id']:
                raise AuditError('Cluster della proposta diverso nel mapping per '+m['predicate_id'])
            if m['human_merge_approved']!='NO' or m['canonical_predicate_id'] or m['canonical_predicate_name']:
                raise AuditError('Merge già approvato o canonico presente: stop')
        flag=item['cluster_flag'];size='PAIR' if len(members)==2 else 'MULTI'
        expected=f'{item["universe"]}|{flag}|{size}'
        if expected!=item['stratum']:raise AuditError('Strato errato: '+expected)
        strata[item['stratum']]+=1
        selected.append((item,sorted(members,key=lambda x:x['predicate_id'])))
    if len(strata)!=6 or set(strata.values())!={4}:
        raise AuditError('La stratificazione 6x4 non è rispettata')
    return selected

def read_selected_evidence(path:Path,required:set[tuple[str,str]]):
    selected={};all_seen=set();member_count=0;sample_count=0
    with path.open('r',encoding='utf-8') as f:
        for line_no,line in enumerate(f,1):
            if not line.strip():continue
            try: item=json.loads(line)
            except json.JSONDecodeError as exc:raise AuditError(f'Evidence JSONL riga {line_no}: {exc}') from exc
            key=(item['universe'],item['member_id'])
            if key in all_seen:raise AuditError('Membro duplicato nelle evidenze: '+str(key))
            all_seen.add(key);member_count+=1
            samples=item.get('samples')
            if not isinstance(samples,list) or len(samples) not in (1,2):raise AuditError('Samples non validi '+str(key))
            sample_count+=len(samples)
            if key in required:
                reports=set()
                for s in samples:
                    for fld in ('assertion_id','report_id','chunk_id','evidence_text','subject_surface','object_surface','start_char','end_char_exclusive'):
                        if fld not in s:raise AuditError('Evidence priva di '+fld+' '+str(key))
                    if not s['assertion_id'] or not s['report_id'] or not s['evidence_text']:
                        raise AuditError('Evidence non identificabile '+str(key))
                    if s['report_id'] in reports:raise AuditError('Due campioni dello stesso report '+str(key))
                    reports.add(s['report_id'])
                    if int(s['start_char'])<0 or int(s['end_char_exclusive'])<=int(s['start_char']):
                        raise AuditError('Offset invalido '+str(key))
                selected[key]=samples
    if len(all_seen)!=9622 or sample_count!=12254:
        raise AuditError(f'Corpus evidence diverso: {member_count} membri, {sample_count} samples')
    if required-set(selected):raise AuditError(f'Evidenze mancanti per {len(required-set(selected))} membri')
    return selected

def build_outputs(selected,evidence):
    contexts=[];coverage=[];decisions=[]
    for seed,members in selected:
        ids=[]
        for m in members:
            p=m['predicate_id'];req=m['embedding_request_id'];univ=m['universe']
            samples=evidence[(univ,req)];ids.append(p)
            coverage.append({'stratum':seed['stratum'],'universe':univ,'candidate_group_id':seed['candidate_group_id'],
                             'proposal_id_NOT_APPROVED':seed['proposal_id_NOT_APPROVED'],'predicate_id':p,'predicate_raw':m['predicate_raw'],
                             'embedding_request_id':req,'evidence_sample_count':len(samples)})
            for n,s in enumerate(samples,1):
                contexts.append({'stratum':seed['stratum'],'universe':univ,'candidate_group_id':seed['candidate_group_id'],
                                 'proposal_id_NOT_APPROVED':seed['proposal_id_NOT_APPROVED'],
                                 'proposed_name_NOT_APPROVED':seed['proposed_name_NOT_APPROVED'],
                                 'predicate_id':p,'predicate_raw':m['predicate_raw'],'embedding_request_id':req,
                                 'sample_number':n,'assertion_id':s['assertion_id'],'report_id':s['report_id'],
                                 'chunk_id':s['chunk_id'],'report_title':s.get('report_title',''),
                                 'subject_surface':s.get('subject_surface',''),'object_surface':s.get('object_surface',''),
                                 'evidence_text':s['evidence_text'],'span_id':s.get('span_id',''),
                                 'start_char':s['start_char'],'end_char_exclusive':s['end_char_exclusive']})
        decisions.append({'stratum':seed['stratum'],'universe':seed['universe'],
                          'candidate_group_id':seed['candidate_group_id'],'proposal_id_NOT_APPROVED':seed['proposal_id_NOT_APPROVED'],
                          'proposed_name_NOT_APPROVED':seed['proposed_name_NOT_APPROVED'],'member_count':len(members),
                          'member_predicate_ids':'|'.join(ids),'review_decision':'PENDING',
                          'decision_scope':'SAMPLED_EVIDENCE_ONLY','suggested_subgroups':'',
                          'counterexample_assertion_ids':'','supporting_assertion_ids':'',
                          'review_rationale':'','reviewer':'','review_date':'','human_signoff':'NO'})
    return contexts,coverage,decisions

def text_esc(text:object,limit:int=350)->str:
    s=' '.join(str(text or '').split()).replace('|','\\|').replace('`',"'")
    return s[:limit]+('…' if len(s)>limit else '')

def brief_text(selected,contexts)->str:
    by=defaultdict(list)
    for c in contexts:by[c['proposal_id_NOT_APPROVED']].append(c)
    lines=['# Week 4b — QA stratificato su 24 proposte nuove','','**Campione diagnostico, non Gold e non autorizzazione automatica al merge.**','',
           'Gli esempi sono massimo due report distinti per etichetta. Confrontare predicato, soggetto/oggetto, direzione, negazione, modalità e testo originale.','',
           'Stati suggeriti: `REJECT_AS_PROPOSED`, `HOLD_TYPED_REVIEW`, `SUPPORTS_MERGE_ON_SAMPLES` oppure `UNRESOLVED`.','',
           'Non usare `SUPPORTS_MERGE_ON_SAMPLES` come approvazione di tutte le occorrenze.','']
    for i,(seed,members) in enumerate(selected,1):
        name=seed['proposed_name_NOT_APPROVED'];id=seed['proposal_id_NOT_APPROVED'];first={}
        for c in by[id]:first.setdefault(c['predicate_id'],c)
        lines.extend([f'## {i}. {seed["universe"]} {seed["candidate_group_id"]} — {seed["stratum"]}', '',
                      f'Proposta: **{text_esc(name,160)}** · {len(members)} etichette · `{id}`','',
                      '| Etichetta | Soggetto → Oggetto | Report | Evidenza campionata |', '|---|---|---|---|'])
        for m in members:
            s=first[m['predicate_id']]
            lines.append(f'| `{text_esc(m["predicate_raw"],80)}` | {text_esc(s["subject_surface"],65)} → {text_esc(s["object_surface"],65)} | {text_esc(s["report_title"],50)} | {text_esc(s["evidence_text"],320)} |')
        lines.extend(['','**Decisione umana:** `PENDING` — consulta `stratified_evidence_contexts.csv` per frasi integrali e ID.',''])
    return '\n'.join(lines)+'\n'

def write_once(path:Path,data:bytes):
    if path.exists():raise AuditError('File esistente; non sovrascrivo: '+str(path))
    temp=path.with_name(path.name+'.tmp')
    with temp.open('wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
    os.replace(temp,path)

def load_and_prepare(root:Path):
    out=root/OUTREL;full=root/FULLREL
    paths={'seed':out/SEED_NAME,'selection_manifest':out/'sampling_manifest.json',
           'mapping':full/MAP_NAME,'evidence':full/EVIDENCE_NAME,'summary':full/'evidence_summary.json',
           'queue':full/'cluster_queue.jsonl'}
    for name,path in paths.items():
        if not path.is_file():raise AuditError(f'Input mancante ({name}): {path}')
    if sha256(paths['seed'])!=SEED_SHA:raise AuditError('Seed modificato: SHA256 non coincide')
    if sha256(paths['mapping'])!=MAP_SHA:raise AuditError('Mapping modificato: SHA256 non coincide')
    summary=json.loads(paths['summary'].read_text(encoding='utf-8-sig'))
    manifest=json.loads(paths['selection_manifest'].read_text(encoding='utf-8-sig'))
    if manifest['seed_sha256']!=SEED_SHA or manifest['sampling_population']!=1803:
        raise AuditError('Manifest di campionamento incompatibile')
    if summary['evidence_sha256']!=sha256(paths['evidence']) or summary['evidence_sha256']!=EXPECTED_EVIDENCE_SHA:
        raise AuditError('Evidence cambiato: SHA256 non coincide')
    if summary['queue_sha256']!=sha256(paths['queue']) or summary['queue_sha256']!=EXPECTED_QUEUE_SHA:
        raise AuditError('Cluster queue diversa: SHA256 non coincide')
    if summary['members_with_evidence']!=9622 or summary['sample_count']!=12254:
        raise AuditError('Evidence summary non coincide con il freeze')
    mapping=csv_rows(paths['mapping'])
    if len(mapping)!=33046 or len({r['predicate_id'] for r in mapping})!=33046:
        raise AuditError('Il mapping non contiene esattamente 33046 ID univoci')
    selected=validate_selection(csv_rows(paths['seed']),mapping)
    required={(m['universe'],m['embedding_request_id']) for _,members in selected for m in members}
    evidence=read_selected_evidence(paths['evidence'],required)
    contexts,coverage,decisions=build_outputs(selected,evidence)
    if len(coverage)!=sum(int(s['member_count']) for s,_ in selected):
        raise AuditError('Copertura predicati incompleta')
    result={'version':'week4b-stratified-qa-v1','status':'READY_FOR_INDEPENDENT_MANUAL_REVIEW',
            'sampling_population':1803,'prioritized_previous_reviews_excluded':11,
            'proposals_sampled':len(selected),'predicate_ids_sampled':len(coverage),
            'evidence_samples_exported':len(contexts),
            'stratum_counts':dict(Counter(seed['stratum'] for seed,_ in selected)),
            'input_sha256':{name:sha256(path) for name,path in paths.items()},
            'limitations':['24 group-level proposals in equal-sized strata; not self-weighting or a population accuracy estimate',
                           'Evidence contexts are sampled, not every occurrence',
                           'No merge is approved; decisions default PENDING and must be signed by actual reviewers']}
    return selected,contexts,coverage,decisions,result

def main():
    parser=argparse.ArgumentParser(description='Week4b: QA stratificato delle proposte, completamente offline')
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check-only',action='store_true')
    mode.add_argument('--export',action='store_true')
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    try:
        selected,contexts,coverage,decisions,result=load_and_prepare(root)
        print(f'INPUT PASS: {len(selected)} proposte | {len(coverage)} predicati | {len(contexts)} evidenze | 6 strati | SHA256 PASS')
        print('SAFETY PASS: zero Azure/Neo4j; decisioni=PENDING; nessun merge approvato')
        if args.check_only:
            print('CHECK-ONLY PASS: nessuna scrittura');return
        out=root/OUTREL
        files={'stratified_evidence_contexts.csv':csv_bytes(contexts),
               'stratified_member_coverage.csv':csv_bytes(coverage),
               'stratified_review_decisions.csv':csv_bytes(decisions),
               'stratified_review_brief.md':brief_text(selected,contexts).encode('utf-8'),
               'stratified_review_summary.json':(json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode('utf-8')}
        for name in files:
            if (out/name).exists():raise AuditError('Esportazione già presente; nessun file sovrascritto: '+name)
        for name,data in files.items():write_once(out/name,data)
        print('EXPORT PASS:',out)
        print('INVIA: stratified_evidence_contexts.csv + stratified_review_decisions.csv + stratified_review_summary.json')
    except (AuditError, KeyError, OSError, ValueError, TypeError) as exc:
        print('FAIL:',exc)
        raise SystemExit(1) from exc

if __name__=='__main__':main()
