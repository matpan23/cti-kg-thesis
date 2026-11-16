"""Week 4b STEP 11E — preparazione e QA delle annotazioni semanticamente limitate al predicato.
Zero Azure, zero Neo4j, zero merge. Nessuna provenance certificata.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

SOURCE = Path('outputs/week4/week4b/week4b-member-lineage-v1/cluster_context_review.csv')
PRIORITIES = Path('docs/week4b-step11e-priority-groups-snapshot.csv')
OUTDIR = Path('outputs/week4/week4b/week4b-predicate-only-review-v1')
EXPECTED_MEMBERS = 538
EXPECTED_GROUPS = 49
EXPECTED_PRIORITY_GROUPS = 15
EXPECTED_PRIORITY_MEMBERS = 261
ALLOWED = {'EQUIVALENT', 'DIFFERENT', 'UNCERTAIN'}
CONFIDENCE = {'HIGH', 'MEDIUM', 'LOW'}
LOCKED = ('universe', 'candidate_group_id', 'embedding_request_id', 'embedding_text',
          'group_representative', 'raw_predicate_ids', 'raw_predicates_json',
          'member_lineage_status', 'context_status', 'provenance_certified')
REVIEW_FIELDS = [
    'priority_rank','priority_group','universe','candidate_group_id','embedding_request_id',
    'source_embedding_index','assertion_kind','group_representative','embedding_text',
    'raw_predicate_ids','raw_predicates_json','hdbscan_membership_probability',
    'member_lineage_status','context_status','provenance_certified',
    'reviewer_id','meaning_decision','proposed_subgroup','confidence','review_notes','record_fingerprint'
]


def project_root():
    for root in (Path.cwd(), Path(__file__).resolve().parent.parent):
        if (root / SOURCE).is_file():
            return root.resolve()
    raise SystemExit('Non trovo la lineage STEP 11D.3.2. File atteso: ' + str(SOURCE))


def read_csv(path):
    with path.open('r', encoding='utf-8-sig', newline='') as file:
        r=csv.DictReader(file)
        header=r.fieldnames or []
        rows=list(r)
    return header, rows


def sha256(path):
    digest=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024), b''):
            digest.update(block)
    return digest.hexdigest()


def fingerprint(row):
    obj={k:(row.get(k) or '').strip() for k in LOCKED}
    text=json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',',':'))
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def validate_source(rows, expected_size=EXPECTED_MEMBERS, expected_groups=EXPECTED_GROUPS):
    if len(rows)!=expected_size:
        raise ValueError(f'Righe lineage {len(rows)}, attese {expected_size}.')
    seen=set(); groups=defaultdict(list)
    for i,r in enumerate(rows,2):
        for k in LOCKED:
            if k not in r: raise ValueError(f'Campo mancante {k} riga {i}.')
        key=(r['universe'],r['embedding_request_id'])
        if key in seen: raise ValueError(f'embedding_request_id duplicato: {key}')
        seen.add(key)
        if r['universe'] not in {'entity_relations','event_arguments'}:
            raise ValueError(f'universo sconosciuto {r["universe"]}')
        if r['member_lineage_status']!='EXACT_EMBEDDING_REQUEST_TO_RAW_PREDICATE':
            raise ValueError(f'lineage non verificata {key}')
        if r['provenance_certified'].strip().upper()!='NO':
            raise ValueError(f'Flag provenance inatteso {key}')
        if r['context_status'] not in {'NO_CONTEXT_FOR_MEMBER','CONTEXT_CANDIDATE_UNCERTIFIED'}:
            raise ValueError(f'context_status inatteso {key}')
        try: texts=json.loads(r['raw_predicates_json'])
        except json.JSONDecodeError as e: raise ValueError(f'JSON predicati non valido {key}') from e
        if not isinstance(texts,list) or not texts or not all(isinstance(x,str) and x.strip() for x in texts):
            raise ValueError(f'Predicati raw assenti/invalidi {key}')
        groups[(r['universe'],r['candidate_group_id'])].append(r)
    if len(groups)!=expected_groups:
        raise ValueError(f'Gruppi {len(groups)}, attesi {expected_groups}')
    for key,rr in groups.items():
        reps={r['group_representative'] for r in rr}
        if len(reps)!=1: raise ValueError(f'Rappresentanti incoerenti per {key}')
        if next(iter(reps)) not in {r['embedding_text'] for r in rr}:
            raise ValueError(f'Rappresentante non trovato tra i membri per {key}')
    return groups


def load_priority(path, groups, expected_count=EXPECTED_PRIORITY_GROUPS):
    head, rows=read_csv(path)
    required={'priority_rank','universe','candidate_group_id'}
    if not required.issubset(head): raise ValueError('Shortlist prioritaria con colonne mancanti.')
    mapping={}
    for r in rows:
        key=(r['universe'],r['candidate_group_id'])
        if key in mapping: raise ValueError(f'Gruppo prioritario duplicato {key}')
        if key not in groups: raise ValueError(f'Gruppo prioritario estraneo {key}')
        mapping[key]=r['priority_rank']
    if len(mapping)!=expected_count: raise ValueError(f'Gruppi prioritari {len(mapping)}, attesi {expected_count}')
    return mapping


def make_templates(source, priority):
    rows=[]
    for r in source:
        key=(r['universe'], r['candidate_group_id'])
        p_rank=priority.get(key,'')
        clean={k:(r.get(k) or '') for k in REVIEW_FIELDS}
        clean.update(priority_rank=p_rank, priority_group='YES' if p_rank else 'NO')
        clean.update(reviewer_id='', meaning_decision='', proposed_subgroup='', confidence='', review_notes='')
        clean['record_fingerprint']=fingerprint(clean)
        rows.append(clean)
    rows.sort(key=lambda r:(0 if r['priority_group']=='YES' else 1,
                            int(r['priority_rank']) if r['priority_rank'] else 10**8,
                            r['universe'], r['candidate_group_id'],r['embedding_request_id']))
    return rows


def write_csv(path, fields, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer=csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        writer.writeheader();writer.writerows(rows)


def group_view(groups, priority):
    rows=[]
    for key, rr in groups.items():
        scope,gid=key
        rows.append({'priority_rank':priority.get(key,''), 'priority_group':'YES' if key in priority else 'NO',
                     'universe':scope, 'candidate_group_id':gid, 'members':len(rr),
                     'group_representative':rr[0]['group_representative'],
                     'provenance_certified':'NO','review_status':'PENDING_HUMAN_REVIEW'})
    return sorted(rows,key=lambda r:(0 if r['priority_group']=='YES' else 1,
                   int(r['priority_rank']) if r['priority_rank'] else 10**8,
                   r['universe'],r['candidate_group_id']))


def load(root):
    source=root/SOURCE; pr=root/PRIORITIES
    if not source.is_file() or not pr.is_file():
        raise ValueError('Input STEP 11E mancanti.')
    _,original=read_csv(source)
    groups=validate_source(original)
    priority=load_priority(pr,groups)
    n_priority=sum(len(groups[k]) for k in priority)
    if n_priority!=EXPECTED_PRIORITY_MEMBERS:
        raise ValueError(f'Gruppi prioritari: {n_priority} membri anziché {EXPECTED_PRIORITY_MEMBERS}')
    return source,pr,original,groups,priority


def prepare(root):
    src,prior,rows,groups,priority=load(root)
    out=root/OUTDIR
    protected=[out/'reviewer_A_538.csv',out/'reviewer_B_538.csv']
    existing=[str(p) for p in protected if p.exists()]
    if existing: raise ValueError('File annotatori già presenti: NON sovrascrivo. '+ '; '.join(existing))
    out.mkdir(parents=True,exist_ok=True)
    template=make_templates(rows,priority)
    for who in ('A','B'):
        copy=[dict(r, reviewer_id=who) for r in template]
        write_csv(out/f'reviewer_{who}_538.csv',REVIEW_FIELDS,copy)
    g=group_view(groups,priority)
    write_csv(out/'group_priority_overview.csv', list(g[0].keys()),g)
    write_csv(out/'priority_261_readonly.csv',REVIEW_FIELDS,[r for r in template if r['priority_group']=='YES'])
    manifest={
        'step':'11E','created_utc':datetime.now(timezone.utc).isoformat(),
        'source_sha256':sha256(src), 'source_path':str(SOURCE),
        'priority_sha256':sha256(prior),'priority_path':str(PRIORITIES),
        'members':len(rows),'groups':len(groups),'priority_groups':len(priority),'priority_members':EXPECTED_PRIORITY_MEMBERS,
        'annotation_scope':'predicate_text_only', 'report_provenance_certified':False,'merge_performed':False,
        'azure_calls':0,
    }
    (out/'review_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'PREPARE PASS: {out}')
    print('  538 righe × 2 annotatori; 49 gruppi; 15 gruppi prioritari (261 membri)')
    print('  NON sono state assegnate equivalenze. I file annotatori non verranno sovrascritti.')


def review_validation(root):
    src,prior,rows,groups,priority=load(root)
    out=root/OUTDIR
    manifestpath=out/'review_manifest.json'
    if not manifestpath.is_file(): raise ValueError('Eseguire prima --prepare')
    manifest=json.loads(manifestpath.read_text(encoding='utf-8'))
    if manifest['source_sha256']!=sha256(src) or manifest['priority_sha256']!=sha256(prior):
        raise ValueError('Input originali modificati dopo la creazione delle schede: STOP')
    master={(r['universe'],r['embedding_request_id']):r for r in make_templates(rows,priority)}
    data={}; stats={}; errors=[]
    for who in ('A','B'):
        p=out/f'reviewer_{who}_538.csv'
        _,records=read_csv(p)
        if len(records)!=len(master): raise ValueError(f'Annotatore {who}: {len(records)} righe, attese 538')
        seen=set(); data[who]={}; reviewed=0; reviewed_priority=0
        for i,r in enumerate(records,2):
            k=(r['universe'],r['embedding_request_id'])
            if k in seen: errors.append(f'{who} riga {i}: ID duplicato {k}')
            seen.add(k)
            if k not in master: errors.append(f'{who} riga {i}: ID inatteso {k}');continue
            correct=master[k]
            if r.get('record_fingerprint')!=fingerprint(r) or r.get('record_fingerprint')!=correct['record_fingerprint']:
                errors.append(f'{who} riga {i}: campi bloccati modificati {k}')
            if r.get('reviewer_id')!=who: errors.append(f'{who} riga {i}: reviewer_id non corrispondente')
            d=r.get('meaning_decision','').strip().upper()
            subgroup=r.get('proposed_subgroup','').strip()
            confidence=r.get('confidence','').strip().upper()
            note=r.get('review_notes','').strip()
            if d and d not in ALLOWED: errors.append(f'{who} riga {i}: decisione invalida {d}')
            if not d and (subgroup or confidence or note): errors.append(f'{who} riga {i}: annotazione senza decisione')
            if d and confidence not in CONFIDENCE: errors.append(f'{who} riga {i}: confidence mancante/non valida')
            if d in {'DIFFERENT','UNCERTAIN'} and not note: errors.append(f'{who} riga {i}: motivazione obbligatoria per {d}')
            if subgroup and d!='DIFFERENT': errors.append(f'{who} riga {i}: subgroup solo per DIFFERENT')
            if d:
                reviewed+=1
                if correct['priority_group']=='YES': reviewed_priority+=1
            data[who][k]=d
        stats[who]={'reviewed_total':reviewed,'reviewed_priority':reviewed_priority,'total':len(master),
                    'priority_total':EXPECTED_PRIORITY_MEMBERS}
    if errors:
        raise ValueError('Errori QA, non produco report:\n'+'\n'.join(errors[:25]))
    agreements=0; both=0; conflicts=[]
    for key in master:
        a=data['A'][key];b=data['B'][key]
        if not a or not b:continue
        both+=1
        if a==b: agreements+=1
        else:
            r=master[key]
            conflicts.append({'universe':key[0],'embedding_request_id':key[1],
                              'candidate_group_id':r['candidate_group_id'],
                              'embedding_text':r['embedding_text'],
                              'reviewer_A':a,'reviewer_B':b,'adjudication':'PENDING'})
    denom = both if both else 1
    report=[
        '# Week 4b — STEP 11E: QA delle annotazioni predicate-only','',
        '**Limite:** queste decisioni riguardano solo il testo dei predicati. Non certificano provenance o equivalenza contestuale.','',
        f'- Annotatore A: {stats["A"]["reviewed_total"]}/538 completati; prioritari {stats["A"]["reviewed_priority"]}/261.',
        f'- Annotatore B: {stats["B"]["reviewed_total"]}/538 completati; prioritari {stats["B"]["reviewed_priority"]}/261.',
        f'- Record revisionati da entrambi: {both}.',
        f'- Concordanze: {agreements}; disaccordi: {len(conflicts)}.',
        f'- Accordo osservato: {agreements/both:.4f}' if both else '- Accordo osservato: non calcolabile (nessun record in comune).',
        '',
        'Nessuna equivalenza applicata. I disaccordi richiedono arbitraggio umano.',
    ]
    (out/'qa_review_summary.md').write_text('\n'.join(report),encoding='utf-8')
    write_csv(out/'review_disagreements.csv',
              ['universe','embedding_request_id','candidate_group_id','embedding_text','reviewer_A','reviewer_B','adjudication'],conflicts)
    print(f'QA PASS: A={stats["A"]["reviewed_total"]}/538; B={stats["B"]["reviewed_total"]}/538; entrambi={both}; conflitti={len(conflicts)}')
    if both:print(f'Accordo osservato: {agreements/both:.3f} (NON è precision/recall o prova di validità)')
    print(f'QA REPORT: {out / "qa_review_summary.md"}')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    group=ap.add_mutually_exclusive_group(required=True)
    group.add_argument('--check-only',action='store_true')
    group.add_argument('--prepare',action='store_true')
    group.add_argument('--validate',action='store_true')
    args=ap.parse_args(); root=project_root()
    if args.check_only:
        _,_,rows,groups,priority=load(root)
        print(f'CHECK PASS: {len(rows)} membri, {len(groups)} gruppi, {len(priority)} prioritari, {sum(len(groups[k]) for k in priority)} membri prioritari')
        print('Lineage interna verificata; provenance dei report NON certificata. Nessun output scritto.')
    elif args.prepare: prepare(root)
    elif args.validate: review_validation(root)

if __name__=='__main__':main()
