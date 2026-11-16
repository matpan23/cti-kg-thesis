"""STEP 11F.2: QA conservativa e batch incrementali dei 15 gruppi prioritari.

Usa i risultati e checkpoint della v2 senza riemettere giudizi o fare merge.
Tutti gli output QA sono diagnostici PREDICATE_ONLY, NON gold/provenance.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import yaml
import week4b_step11f1_llm_calibrated as core

POLICY = Path('configs/week4b_step11f2_priority_gate_v1.yaml')
OUT = Path('outputs/week4/week4b/week4b-llm-assisted-qa-v2')
V1 = Path('outputs/week4/week4b/week4b-llm-assisted-review-v1/llm_member_assessments.csv')
V2 = core.OUT/'llm_member_assessments.csv'
KEY = ('universe', 'candidate_group_id', 'embedding_request_id')
FIELDS = ('universe','candidate_group_id','embedding_request_id','embedding_text',
          'group_representative','judgement','reason','proposed_subgroup',
          'provenance_certified','evaluation_scope')


def project_root() -> Path:
    for base in (Path.cwd(), Path(__file__).resolve().parent.parent):
        if (base/'src/week4b_step11f1_llm_calibrated.py').is_file() and (base/core.MEMBERS).is_file():
            return base
    raise SystemExit('Manca lo STEP 11F.1 o review_members.csv; estrai nella root corretta.')


def policy(root: Path):
    cfg = yaml.safe_load((root/POLICY).read_text(encoding='utf-8'))
    if cfg.get('protocol_version') != 'week4b-step11f2-priority-gate-v1':
        raise ValueError('Versione config QA inattesa')
    n = cfg.get('max_new_groups_per_batch')
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= 12:
        raise ValueError('max_new_groups_per_batch deve essere tra 1 e 12')
    if cfg.get('automatic_merge') is not False or cfg.get('provenance_certified') is not False:
        raise ValueError('La policy deve imporre automatic_merge=false e provenance_certified=false')
    return cfg


def load_csv(path):
    if not path.is_file():
        raise ValueError(f'Manca il file: {path}')
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        rows=list(csv.DictReader(f))
    if not rows or not set(FIELDS).issubset(rows[0]):
        raise ValueError(f'Schema/riga di valutazione non valido: {path}')
    seen=set()
    for row in rows:
        key=tuple(row[c].strip() for c in KEY)
        if not all(key) or key in seen:
            raise ValueError(f'ID mancanti/duplicati nel CSV: {path} {key}')
        seen.add(key)
        if row['provenance_certified'].strip() != 'NO' or row['evaluation_scope'].strip() != 'PREDICATE_ONLY':
            raise ValueError(f'Etichette di scope/provenance errate per {key}')
        if row['judgement'] not in core.LABELS:
            raise ValueError(f'Giudizio non valido per {key}')
    return rows


def row_id(row):
    return tuple(row[k].strip() for k in KEY)


def flag_risk(row):
    a=row['embedding_text'].strip(); b=row['group_representative'].strip(); j=row['judgement']
    if a==b and j=='EQUIVALENT': return ('IDENTITY_CONTROL','INFO','SELF_MATCH_ONLY')
    if a==b: return ('IDENTITY_INCONSISTENCY','HIGH','HUMAN_REVIEW')
    if j=='EQUIVALENT': return ('NONTRIVIAL_EQUIVALENCE','HIGH','HUMAN_REVIEW')
    if j=='INVERSE': return ('DIRECTION_NOT_VERIFIED','HIGH','HUMAN_REVIEW')
    if j=='UNCERTAIN': return ('CONTEXT_NEEDED','MEDIUM','DEFER')
    return ('DIFFERENT_DIAGNOSTIC','LOW','NO_MERGE')


def evaluate(v1, v2):
    old={row_id(r):r for r in v1}
    delta=[];qa=[];changed=0
    for r in v2:
        flag, priority, action=flag_risk(r)
        prev=old.get(row_id(r))
        if prev:
            if r['embedding_text'] != prev['embedding_text'] or r['group_representative']!=prev['group_representative']:
                raise ValueError(f'Testo non confrontabile tra v1 e v2: {row_id(r)}')
            ischanged=prev['judgement']!=r['judgement']
            changed+=int(ischanged)
            delta.append({**{k:r[k] for k in KEY}, 'embedding_text':r['embedding_text'],
                          'judgement_v1':prev['judgement'],'judgement_v2':r['judgement'],
                          'changed':'YES' if ischanged else 'NO'})
        qa.append({**r,'qa_flag':flag,'qa_priority':priority,'safe_action':action,
                   'is_nontrivial_equivalence':'YES' if flag=='NONTRIVIAL_EQUIVALENCE' else 'NO'})
    return qa,delta,changed


def priority_state(root,groups,priority):
    completed=[];remaining=[]
    for key in priority:
        p=core.checkpoint_path(root,key)
        if p.is_file():
            payload=json.loads(p.read_text(encoding='utf-8'))
            group=core.group_input(key,groups[key])
            if payload.get('input_sha256') != core.stable_hash(group) or payload.get('prompt_version') != core.PROMPT_VERSION:
                raise ValueError(f'Checkpoint incompatibile: {p}')
            core.validate_answer(payload['answer'],group)
            completed.append(key)
        else:
            remaining.append(key)
    return completed,remaining


def sha256(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for part in iter(lambda:f.read(1024*1024),b''): h.update(part)
    return h.hexdigest()


def validate_against_pilot_members(rows, groups):
    by_key = {}
    for group_key, members in groups.items():
        for m in members:
            k = (group_key[0], group_key[1], m['embedding_request_id'])
            by_key[k] = m
    for r in rows:
        k = row_id(r)
        m = by_key.get(k)
        if m is None:
            raise ValueError(f'ID LLM assente dai 538 membri del pilot: {k}')
        if r['embedding_text'] != m['embedding_text'] or r['group_representative'] != m['group_representative']:
            raise ValueError(f'Testo LLM non identico al membro congelato: {k}')


def audit(root,groups,priority,write=False):
    old=load_csv(root/V1)
    new=load_csv(root/V2)
    validate_against_pilot_members(old,groups)
    validate_against_pilot_members(new,groups)
    qa,delta,changed=evaluate(old,new)
    done,remaining=priority_state(root,groups,priority)
    counts=Counter(x['judgement'] for x in new)
    risk_counts=Counter(x['qa_flag'] for x in qa)
    print(f'AUDIT PASS v2: {len(new)} valutazioni | gruppi prioritari completati={len(done)}/15 | restanti={len(remaining)}')
    print('  '+ ' | '.join(f'{k}={counts[k]}' for k in ['EQUIVALENT','DIFFERENT','INVERSE','UNCERTAIN']))
    print(f'  EQUIVALENT non identici da verificare={risk_counts["NONTRIVIAL_EQUIVALENCE"]} | confronti v1/v2={len(delta)} | decisioni modificate={changed}')
    if write:
        out=root/OUT
        out.mkdir(parents=True,exist_ok=True)
        core.write_csv(out/'llm_v2_quality_flags.csv',list(qa[0].keys()),qa)
        core.write_csv(out/'v1_v2_decision_deltas.csv',list(delta[0].keys()),delta)
        report=[
            '# STEP 11F.2 — QA conservativa e ampliamento prioritario',
            '',
            '**Stato:** diagnostica sulle sole etichette; non Gold Standard e non provenance certificata.',
            '',
            f'- Giudizi v2: **{len(new)}**.',
            f'- Gruppi prioritari completati: **{len(done)}/15**, rimanenti **{len(remaining)}**.',
            f'- Predicati v2 EQUIVALENT: **{counts["EQUIVALENT"]}**, di cui **{risk_counts["IDENTITY_CONTROL"]}** identità testuali e **{risk_counts["NONTRIVIAL_EQUIVALENCE"]}** equivalenze non banali da verificare.',
            f'- DIFFERENT: **{counts["DIFFERENT"]}**, INVERSE: **{counts["INVERSE"]}**, UNCERTAIN: **{counts["UNCERTAIN"]}**.',
            f'- Confronti v1/v2 effettuati: **{len(delta)}**; giudizi modificati: **{changed}**.',
            '',
            '## Vincoli',
            '',
            '- I self-match servono solo da controlli di identità, non misurano la precisione del clustering.',
            '- Ogni EQUIVALENT tra testi diversi è una proposta da controllare, non una autorizzazione al merge.',
            '- Il giudice non dispone di soggetti, oggetti o evidence span.',
            '- Non calcolare precisione, F1 o compression ratio finale usando queste etichette LLM.',
            '- Non eseguire il clustering full; non modificare il layer 1/Gold.',
            '',
            '## Prossima decisione',
            '',
            'Completare prima i 15 gruppi prioritari in piccoli batch, ispezionare hard negatives e quindi decidere se estendere agli altri 34 gruppi del PILOT.',
        ]
        (out/'step11f2_qa_results.md').write_text('\n'.join(report)+'\n',encoding='utf-8')
        manifest={
            'step':'11F.2','timestamp_utc':datetime.now(timezone.utc).isoformat(),
            'source_v1_sha256':sha256(root/V1),'source_v2_sha256':sha256(root/V2),
            'groups_priority_completed':len(done),'groups_priority_remaining':len(remaining),
            'evaluated_v2':len(new),'changed_vs_v1':changed,
            'nontrivial_equivalences_to_verify':risk_counts['NONTRIVIAL_EQUIVALENCE'],
            'automatic_merge':False,'provenance_certified':False,
        }
        (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
        print(f'QA EXPORT PASS: {out}')
    return len(done),len(remaining),len(new)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    group=ap.add_mutually_exclusive_group(required=True)
    group.add_argument('--check-only',action='store_true')
    group.add_argument('--audit',action='store_true')
    group.add_argument('--priority-batch',action='store_true')
    args=ap.parse_args()
    root=project_root()
    gate=policy(root)
    cfg=core.load_config(root)
    groups,priority=core.load_data(root)
    if args.check_only:
        audit(root,groups,priority,write=False)
        print('CHECK-ONLY PASS: nessun file scritto, zero Azure.');return
    if args.audit:
        audit(root,groups,priority,write=True)
        print('AUDIT PASS: nessun Azure, nessun merge.');return
    done,remaining=priority_state(root,groups,priority)
    chosen=remaining[:gate['max_new_groups_per_batch']]
    print(f'PRIORITY BATCH: completati={len(done)}/15 | mancanti={len(remaining)} | nuovi in questo batch={len(chosen)}')
    if not chosen:
        print('Nessuna nuova chiamata necessaria; tutti i 15 prioritari hanno checkpoint validi.')
    else:
        core.review_groups(root,chosen,groups,cfg)
    core.aggregate(root,groups)
    audit(root,groups,priority,write=True)
    print('STOP: validare il QA, senza merge e senza eseguire il full clustering.')

if __name__=='__main__':
    main()
