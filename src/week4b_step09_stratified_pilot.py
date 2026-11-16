"""STEP 9: pilot stratificato del naming LLM; riusa prompt e checkpoint v1.

Dalla root del progetto (venv attivato):
    python src/week4b_step09_stratified_pilot.py --check-only
    python src/week4b_step09_stratified_pilot.py --batch
    python src/week4b_step09_stratified_pilot.py --report

Non modifica alcun clustering, embedding, Layer 1, Gold o Neo4j.
"""
from __future__ import annotations
import argparse
import csv
import json
import random
import sys
from collections import Counter
from pathlib import Path

import week4b_step09_llm_definitions as step9

CONFIG = Path('configs/week4b_step09_stratified_pilot_v1.json')
OUTPUT = Path('outputs/week4/week4b/week4b-step09-stratified-pilot-v1')
STRATA = ('3-4', '5-8', '9+')
UNIVERSES = step9.UNIVERSES
SELECTION_COLUMNS = ('universe','candidate_group_id','assertion_kind','members',
                     'stratum','sample_representative','llm_status','cluster_flag')


def stratum_for_size(size: int) -> str:
    if size < 3:
        raise ValueError(f'Dimensione gruppo inattesa: {size}')
    return '3-4' if size <= 4 else ('5-8' if size <= 8 else '9+')


def read_config(root: Path) -> dict:
    p=root/CONFIG
    if not p.is_file():
        raise ValueError(f'Configurazione mancante: {p}')
    c=json.loads(p.read_text(encoding='utf-8'))
    if (c.get('protocol')!='week4b-step09-stratified-pilot-v1' or
        c.get('seed')!=20261112 or c.get('per_stratum_per_universe')!=2 or
        c.get('max_new_groups_per_batch')!=4):
        raise ValueError('Configurazione modificata, STOP per riproducibilita')
    return c


def select_stratified(queue: list[dict], *, seed: int=20261112,
                      per_stratum: int=2, excluded: set[tuple[str,str]]|None=None) -> list[dict]:
    """Fixed-size, deterministic sampling across universe × size bins.

    Excludes only original 4 largest pilot keys, never current checkpoints. This
    ensures retries do not silently select a new cohort.
    """
    excluded=excluded or set()
    seen=set()
    buckets={(u,s):[] for u in UNIVERSES for s in STRATA}
    for row in queue:
        key=(row['universe'],row['candidate_group_id'])
        if key in seen:
            raise ValueError(f'Gruppo duplicato nella coda: {key}')
        seen.add(key)
        if key in excluded:
            continue
        if row['universe'] not in UNIVERSES:
            raise ValueError(f'Universo inatteso: {row["universe"]}')
        buckets[(row['universe'],stratum_for_size(int(row['members'])))].append(row)
    result=[]
    for u in UNIVERSES:
        for stratum in STRATA:
            candidates=sorted(buckets[(u,stratum)],key=lambda row:row['candidate_group_id'])
            if len(candidates)<per_stratum:
                raise ValueError(f'Troppi pochi gruppi nel campione {u}/{stratum}')
            rng=random.Random(seed + UNIVERSES.index(u)*100 + STRATA.index(stratum))
            chosen=sorted(rng.sample(candidates,per_stratum),key=lambda r:r['candidate_group_id'])
            result.extend(chosen)
    return result


def existing(root:Path,selected:list[dict],groups:dict,source:dict,prior:dict):
    result={}
    for row in selected:
        key=(row['universe'],row['candidate_group_id'])
        cp=prior.get(key)
        if cp:
            payload=step9.group_payload(row,groups[key])
            step9.read_checkpoint(root,key,payload,source)
        result[key]=cp
    return result


def report(root,selected,checkpoint_lookup,*,write):
    rows=[]; flags=Counter(); reviewed=Counter(); ready=Counter()
    for r in selected:
        key=(r['universe'],r['candidate_group_id'])
        cp=checkpoint_lookup.get(key)
        sf=stratum_for_size(int(r['members']))
        bucket=f'{key[0]} / {sf}'
        if cp:
            flag=cp['answer']['cluster_flag']
            flags[flag]+=1
            reviewed[bucket]+=1
            status='COMPLETED'
        else:
            flag=''
            status='PENDING'
        ready[bucket]+=1
        rows.append({'universe':key[0],'candidate_group_id':key[1],
                     'assertion_kind':r['assertion_kind'],'members':r['members'],
                     'stratum':sf,'sample_representative':r['sample_representative'],
                     'llm_status':status,'cluster_flag':flag})
    n=sum(1 for x in rows if x['llm_status']=='COMPLETED')
    if write:
        target=root/OUTPUT
        target.mkdir(parents=True,exist_ok=True)
        step9.atomic_csv(target/'stratified_selection.csv',list(SELECTION_COLUMNS),rows)
        summary={
            'protocol':'week4b-step09-stratified-pilot-v1','seed':20261112,
            'total_groups_selected':len(rows),'completed':n,'remaining':len(rows)-n,
            'flags':dict(flags),'completed_by_bucket':dict(reviewed),
            'selected_by_bucket':dict(ready),'llm_is_not_gold':True,
            'automatic_merge_authorized':False,'scope':'PREDICATE_LABEL_ONLY',
            'note':'Non stimare precisione/F1; 2 gruppi per strato non stimano tassi robusti. '
                   'Il campione serve a decidere se espandere lo STEP9.'}
        step9.atomic_json(target/'stratified_manifest.json',summary)
        lines=[
            '# Week4b STEP9 — Pilot stratificato per dimensione dei gruppi','',
            '**Diagnostica su sole label; non Gold, non canonicalizzazione.**','',
            f'- Gruppi selezionati: {len(rows)} (2 × 3 fasce × 2 universi)',
            f'- Completati: {n}/{len(rows)}',
            f'- Flags LLM: {dict(flags)}','',
            '| Universo / fascia | Completati | Selezionati |',
            '|---|---:|---:|',
        ]
        for u in UNIVERSES:
            for s in STRATA:
                k=f'{u} / {s}'
                lines.append(f'| {k} | {reviewed[k]} | {ready[k]} |')
        lines.extend(['','## Vincoli',
             '- I 4 gruppi grandi dello STEP9 originale restano salvati e invariati.',
             '- I gruppi campionati sono fissi tra esecuzioni: i checkpoint non cambiano la selezione.',
             '- Non eseguire tutti i 1.843 gruppi prima di valutare la coesione per fascia.',
             '- Rumore e non assegnati non possono essere fusi automaticamente.',
             '- Nessun mapping canonico o metriche finali prima del controllo dei giudizi.',
        ])
        (target/'step09_stratified_results.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
        print(f'REPORT PASS: {n}/{len(rows)} gruppi stratificati | flags={dict(flags)}')
        print(f'OUTPUT: {target}')
    return n,rows


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    for action in ('check-only','batch','report'):
        mode.add_argument('--'+action,action='store_true')
    args=parser.parse_args(argv)
    root=Path.cwd().resolve()
    c=read_config(root)
    primary_config=step9.read_config(root)
    queue,groups,source=step9.load_inputs(root)
    allcp=step9.all_done(root,queue,groups,source)
    fixed=set(step9.select_pilot(queue))
    if not fixed.issubset(allcp):
        raise ValueError('Prima completare e verificare i quattro gruppi del pilot STEP9')
    chosen=select_stratified(queue,seed=c['seed'],per_stratum=c['per_stratum_per_universe'],excluded=fixed)
    states=existing(root,chosen,groups,source,allcp)
    completed=sum(1 for v in states.values() if v)
    print(f'INPUT PASS: gruppi={len(queue)} | originali completati={len(fixed)} | '
          f'campione stratificato={len(chosen)} | completati={completed}/{len(chosen)}')
    if args.check_only:
        for r in chosen:
            key=(r['universe'],r['candidate_group_id'])
            flag=states[key]['answer']['cluster_flag'] if states[key] else 'PENDING'
            print(f'  {key[0]} {key[1]} | n={r["members"]} | {stratum_for_size(int(r["members"]))} | {flag} | {r["sample_representative"]}')
        print('CHECK-ONLY PASS: zero Azure, zero scritture.')
        return
    if args.batch:
        keys=[(r['universe'],r['candidate_group_id']) for r in chosen
              if not states[(r['universe'],r['candidate_group_id'])]][:c['max_new_groups_per_batch']]
        print(f'STRATIFIED BATCH: nuove valutazioni={len(keys)}; max=4')
        if keys:
            step9.run_calls(root,queue,groups,source,primary_config,keys)
        allcp=step9.all_done(root,queue,groups,source)
        step9.save_report(root,queue,groups,source,allcp)
        states=existing(root,chosen,groups,source,allcp)
    report(root,chosen,states,write=True)
    print('STOP: sole proposte LLM; nessun merge, Gold o mapping canonico.')


if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,OSError,json.JSONDecodeError,RuntimeError) as ex:
        print(f'ERRORE: {ex}',file=sys.stderr)
        sys.exit(2)
