#!/usr/bin/env python3
"""Offline evidence extraction for 11 high-risk Week4b LLM merge proposals.

Reads frozen prior artifacts; NEVER approves merges, never calls Azure/Neo4j,
never alters existing mappings or user decisions. Standard library only.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import io
import json
import os
from collections import defaultdict, Counter
from datetime import datetime
from pathlib import Path

OUTREL = 'outputs/week4/week4b/week4b-priority-evidence-review-v1'
FULLREL = 'outputs/week4/week4b/week4b-full-canonicalization-v1'
MAPREL = FULLREL + '/raw_to_canonical_PROPOSED_NOT_APPROVED.csv'
BRIDGEREL = 'outputs/week4/week4b/week4b-week3-label-bridge-v1/raw_label_bridge_complete.csv'
SEEDREL = OUTREL + '/priority_review_seed.csv'
MAP_SHA = '7000bcf9355856164ddaeea20a5c7985378eaadf3d7162139e8d52506eb1b038'
SEED_SHA = '9795dd32369ca2fbb7acc706fad08867a3afc9d83978d872739b580a240d8f25'
EXPECTED_EVIDENCE_SHA = 'f3c2589cf55d65071ec56c1f25d20bbc68768cccfc9bbf6ffd2b145ecd083ae6'
EXPECTED_QUEUE_SHA = '26679a8a417fe9a8d19b7ff9052ab862a81375b62f04b3e1e48cfcba3da42ac1'

class AuditError(ValueError):
    pass

def sha(path):
    h = hashlib.sha256()
    with open(path,'rb') as f:
        for block in iter(lambda:f.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()

def load_csv(path):
    with open(path,'r',encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames: raise AuditError(f'CSV senza header: {path}')
        rows=list(reader)
    if any(None in x for x in rows):raise AuditError(f'CSV malformato: {path}')
    return rows

def validate_priority(seed, mapping, expected_seed_count=11, expected_members=110):
    """Return ordered (seed, matched mapping rows) with complete group cardinalities."""
    if len(seed)!=expected_seed_count: raise AuditError(f'Attese {expected_seed_count} proposte prioritarie, trovate {len(seed)}')
    byprop=defaultdict(list)
    raw_ids=set()
    for r in mapping:
        rid=r['predicate_id']
        if rid in raw_ids:raise AuditError('predicate_id duplicato: '+rid)
        raw_ids.add(rid)
        if r['proposal_status']=='PROPOSED_UNVALIDATED':
            byprop[(r['universe'],r['candidate_group_id'],r['proposed_canonical_id_NOT_APPROVED'])].append(r)
    selected=[];seen=set();count=0
    for s in seed:
        key=(s['universe'],s['candidate_group_id'],s['proposal_id_NOT_APPROVED'])
        if key in seen:raise AuditError('Proposta duplicata: '+str(key))
        seen.add(key)
        rows=sorted(byprop.get(key,[]),key=lambda x:x['predicate_raw'])
        if len(rows)!=int(s['member_count']):raise AuditError(f'Cardinalita incoerente: {key}: {len(rows)} / {s["member_count"]}')
        if {r['proposed_canonical_name_NOT_APPROVED'] for r in rows}!={s['proposed_name_NOT_APPROVED']}:
            raise AuditError('Nome proposto non coincide con il mapping: '+str(key))
        if len({r['embedding_request_id'] for r in rows})!=len(rows):
            raise AuditError('Richieste embedding duplicate nella proposta '+str(key))
        if any(r['human_merge_approved']!='NO' or r['canonical_predicate_id'].strip() or r['canonical_predicate_name'].strip() for r in rows):
            raise AuditError('Esiste un merge approvato: STOP e riconciliare il registro')
        count+=len(rows);selected.append((s,rows))
    if count!=expected_members:raise AuditError(f'Attesi {expected_members} predicati da revisionare, trovati {count}')
    all_req=[(r['universe'],r['embedding_request_id']) for _,rows in selected for r in rows]
    if len(set(all_req))!=len(all_req):raise AuditError('Membro ripetuto tra proposte prioritarie')
    return selected

def read_evidence(path, required, expected_count=9622, expected_samples=12254):
    """Stream the frozen JSONL, verify distinct keys and samples, retain selected ones."""
    selected={};seen=set();count=0;samples_total=0
    with open(path,'r',encoding='utf-8') as f:
        for ln,line in enumerate(f,1):
            if not line.strip():continue
            try:r=json.loads(line)
            except json.JSONDecodeError as ex:raise AuditError(f'JSONL non valido riga {ln}: {ex}')
            key=(r['universe'],r['member_id']);count+=1
            if key in seen:raise AuditError('Evidence member duplicato '+str(key))
            seen.add(key)
            samples=r.get('samples')
            if not isinstance(samples,list) or not (1<=len(samples)<=2):
                raise AuditError('Numero samples inatteso '+str(key))
            report_ids=set()
            for x in samples:
                for field in ('assertion_id','report_id','chunk_id','evidence_text','subject_surface','object_surface','start_char','end_char_exclusive'):
                    if field not in x:raise AuditError(f'Campo evidence {field} assente per {key}')
                if not x['assertion_id'] or not x['report_id'] or not x['evidence_text']:
                    raise AuditError('Evidence vuota '+str(key))
                if int(x['start_char'])<0 or int(x['end_char_exclusive'])<=int(x['start_char']):
                    raise AuditError('Offset malformati per '+str(key))
                if x['report_id'] in report_ids:raise AuditError('Report duplicato per membro '+str(key))
                report_ids.add(x['report_id'])
            samples_total+=len(samples)
            if key in required:selected[key]=samples
    if count!=expected_count or samples_total!=expected_samples:
        raise AuditError(f'Evidenze incompleto: membri {count}/{expected_count}, frasi {samples_total}/{expected_samples}')
    if set(selected)!=set(required):
        raise AuditError(f'Mancano evidenze per {len(set(required)-set(selected))} membri prioritari')
    return selected

def prepare_rows(selected, evidence, bridge, require_full_bridge=True):
    bmap={}
    for b in bridge:
        pid=b['predicate_id']
        if pid in bmap:raise AuditError('Bridge ID duplicato')
        bmap[pid]=b
    if (require_full_bridge and (len(bmap)!=33046 or sum(int(b['occurrences_in_neo4j']) for b in bridge)!=87850)):
        raise AuditError('Bridge non coincide con le 87.850 asserzioni Week3')
    contexts=[];coverage=[];decision=[]
    for seed,members in selected:
        count_groups=Counter()
        ids=[]
        for m in members:
            pid=m['predicate_id'];req=m['embedding_request_id'];universe=m['universe']
            b=bmap.get(pid)
            if not b or b['predicate_raw']!=m['predicate_raw'] or b['embedding_request_id']!=req or b['match_status']!='EXACT_LABEL_MATCH':
                raise AuditError('Bridge non coincide per '+pid)
            sample=evidence[(universe,req)]
            count_groups[len(sample)]+=1
            coverage.append(dict(review_priority=seed['review_priority'],universe=universe,candidate_group_id=seed['candidate_group_id'],proposal_id=seed['proposal_id_NOT_APPROVED'],predicate_id=pid,predicate_raw=m['predicate_raw'],embedding_request_id=req,label_occurrences_in_neo4j=b['occurrences_in_neo4j'],label_distinct_reports=b['distinct_reports_for_label'],evidence_samples_available=len(sample),distinct_sampled_reports=len({s['report_id'] for s in sample})))
            ids.append(pid)
            for number,s in enumerate(sample,1):
                contexts.append(dict(review_priority=seed['review_priority'],universe=universe,candidate_group_id=seed['candidate_group_id'],proposal_id_NOT_APPROVED=seed['proposal_id_NOT_APPROVED'],proposed_name_NOT_APPROVED=seed['proposed_name_NOT_APPROVED'],predicate_id=pid,predicate_raw=m['predicate_raw'],embedding_request_id=req,label_occurrences_in_neo4j=b['occurrences_in_neo4j'],sample_number=number,assertion_id=s['assertion_id'],report_id=s['report_id'],chunk_id=s['chunk_id'],report_title=s.get('report_title',''),subject_surface=s.get('subject_surface',''),object_surface=s.get('object_surface',''),evidence_text=s['evidence_text'],span_id=s.get('span_id',''),start_char=s['start_char'],end_char_exclusive=s['end_char_exclusive'],manual_context_note=''))
        decision.append(dict(review_priority=seed['review_priority'],universe=seed['universe'],candidate_group_id=seed['candidate_group_id'],proposal_id_NOT_APPROVED=seed['proposal_id_NOT_APPROVED'],proposed_name_NOT_APPROVED=seed['proposed_name_NOT_APPROVED'],member_count=len(members),original_candidate_reduction=seed['candidate_reduction'],risk_reason_from_audit=seed['reason_for_review'],member_predicate_ids='|'.join(ids),review_decision='PENDING',decision_scope='SAMPLED_EVIDENCE_ONLY',suggested_subgroups='',counterexample_assertion_ids='',supporting_assertion_ids='',review_rationale='',reviewer='',review_date='',human_signoff='NO'))
    return contexts,coverage,decision

def emit_csv(path,rows):
    if not rows:raise AuditError('Impossibile scrivere CSV senza righe')
    fh=io.StringIO(newline='');writer=csv.DictWriter(fh,fieldnames=list(rows[0]))
    writer.writeheader();writer.writerows(rows)
    return ('\ufeff'+fh.getvalue()).encode('utf-8')

def review_brief(selected,contexts):
    by=defaultdict(list)
    for c in contexts:by[c['proposal_id_NOT_APPROVED']].append(c)
    lines=['# Week 4b — Revisione delle 11 fusioni prioritarie','',
           '**STATO: BOZZA PER REVISIONE, nessuna fusione approvata.**',
           'Campioni di evidenza già raccolti nella Week 3; le frasi riportate non sono l’intero universo delle occorrenze.',
           'Confrontare semantica, direzione, polarità, modalità e tipi/ruoli degli endpoint prima di modificare qualsiasi decisione.','']
    for i,(seed,rows) in enumerate(selected,1):
        pid=seed['proposal_id_NOT_APPROVED']
        lines+= [f'## {i}. {seed["universe"]} / {seed["candidate_group_id"]} — {seed["review_priority"]}',
                 '',f'Proposta LLM: `{seed["proposed_name_NOT_APPROVED"]}`; membri: **{len(rows)}**.',
                 '',f'Rischio individuato: {seed["reason_for_review"]}','',
                 '| Predicato | Soggetto → Oggetto | Report | Evidenza (estratto) |',
                 '|---|---|---|---|']
        first={}
        for c in by[pid]:first.setdefault(c['predicate_id'],c)
        for r in rows:
            c=first[r['predicate_id']]
            def clean(s,n):
                s=' '.join(str(s or '').split()).replace('|','\\|').replace('`',"'")
                return s[:n]+('…' if len(s)>n else '')
            lines.append(f'| `{clean(r["predicate_raw"],65)}` | {clean(c["subject_surface"],60)} → {clean(c["object_surface"],60)} | {clean(c["report_title"],55)} | {clean(c["evidence_text"],370)} |')
        lines+=['', '**Decisione:** `PENDING`. Il CSV `priority_review_decisions.csv` conserva gli ID di asserzione per la revisione.', '']
    return '\n'.join(lines)+'\n'

def load_and_check(root):
    out=root/OUTREL;full=root/FULLREL
    files={'seed':root/SEEDREL,'mapping':root/MAPREL,'bridge':root/BRIDGEREL,
           'evidence':full/'member_evidence.jsonl','summary':full/'evidence_summary.json',
           'queue':full/'cluster_queue.jsonl'}
    for k,p in files.items():
        if not p.is_file():raise AuditError(f'INPUT MANCANTE ({k}): {p}')
    if sha(files['mapping'])!=MAP_SHA:raise AuditError('SHA del mapping cambiato: non revisionare una versione diversa senza riconciliazione')
    if sha(files['seed'])!=SEED_SHA:raise AuditError('SHA del registro delle 11 priorità cambiato')
    summary=json.loads(files['summary'].read_text(encoding='utf-8-sig'))
    if summary.get('evidence_sha256')!=sha(files['evidence']) or summary.get('evidence_sha256')!=EXPECTED_EVIDENCE_SHA:
        raise AuditError('SHA evidence non coincidente con il corpus campionato Week4b')
    if summary.get('queue_sha256')!=sha(files['queue']) or summary.get('queue_sha256')!=EXPECTED_QUEUE_SHA:
        raise AuditError('SHA queue diverso: stop')
    if summary.get('members_with_evidence')!=9622 or summary.get('sample_count')!=12254:
        raise AuditError('Evidence summary inatteso')
    seed=load_csv(files['seed']);mapping=load_csv(files['mapping'])
    if len(mapping)!=33046:raise AuditError('Mapping non contiene 33.046 raw')
    selected=validate_priority(seed,mapping)
    required={(r['universe'],r['embedding_request_id']) for _,members in selected for r in members}
    samples=read_evidence(files['evidence'],required)
    bridge=load_csv(files['bridge'])
    contexts,coverage,decisions=prepare_rows(selected,samples,bridge)
    if len(coverage)!=110 or len(decisions)!=11:raise AuditError('Conteggi finali errati')
    return files,selected,contexts,coverage,decisions

def write_once(path,data):
    if path.exists():raise AuditError(f'File già esistente, nessuna sovrascrittura: {path}')
    tmp=path.with_name(path.name+'.tmp')
    with open(tmp,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)

def main():
    a=argparse.ArgumentParser(description='Revisione 11 proposte senza Azure/Neo4j')
    mode=a.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check-only',action='store_true')
    mode.add_argument('--export',action='store_true')
    args=a.parse_args();root=Path(__file__).resolve().parents[1]
    try:
        files,selected,contexts,coverage,decisions=load_and_check(root)
        print(f'INPUT PASS: 11 proposte | {len(coverage)} predicati | {len(contexts)} evidence campionate | SHA mapping/evidenze PASS')
        print('SAFETY PASS: decisioni=PENDING, merge approvati=0, Azure/Neo4j=0')
        if args.check_only:
            print('CHECK-ONLY PASS: nessun output scritto');return
        out=root/OUTREL;out.mkdir(parents=True,exist_ok=True)
        report={
            'version':'week4b-priority-evidence-review-v1',
            'status':'EVIDENCE_PREPARED_MANUAL_REVIEW_PENDING',
            'priority_proposals':len(selected),'distinct_predicates':len(coverage),
            'evidence_samples_exported':len(contexts),
            'proposals_by_priority':dict(Counter(s['review_priority'] for s,_ in selected)),
            'source_sha256':{k:sha(v) for k,v in files.items()},
            'note':'Evidence sample non equivale a verifica esaustiva delle occorrenze; nessuna fusione automaticamente approvata.'
        }
        outputs={
            'priority_evidence_contexts.csv':emit_csv(None,contexts),
            'priority_member_coverage.csv':emit_csv(None,coverage),
            'priority_review_decisions.csv':emit_csv(None,decisions),
            'priority_review_brief.md':review_brief(selected,contexts).encode('utf-8'),
            'priority_review_summary.json':(json.dumps(report,indent=2,ensure_ascii=False,sort_keys=True)+'\n').encode('utf-8')
        }
        for n in outputs:
            if (out/n).exists():raise AuditError('Export già presente: nessun file sarà sovrascritto ('+n+')')
        for n,body in outputs.items():write_once(out/n,body)
        print('EXPORT PASS:',out)
        print('INVIA: priority_evidence_contexts.csv + priority_review_decisions.csv + priority_review_summary.json')
    except (AuditError,FileNotFoundError,KeyError,ValueError) as err:
        print('FAIL:',err);raise SystemExit(1)

if __name__=='__main__':main()
