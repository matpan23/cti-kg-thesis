#!/usr/bin/env python3
"""Week 4b: audit-only consolidation of signed human decisions into LLM *proposals*.

Only stdlib. No Azure/Neo4j calls, no writes outside a new outputs subdirectory.
Critical: NO semantic merges are authorized; signed CANDIDATE_FOR_MERGE is not approval.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, re
from collections import Counter
from pathlib import Path

VERSION = 'week4b-reviewed-proposals-v1'
BASE = Path('outputs/week4/week4b')
SOURCE = BASE / 'week4b-full-canonicalization-v1/raw_to_canonical_PROPOSED_NOT_APPROVED.csv'
OUT = BASE / VERSION
INPUTS = OUT / 'inputs'
SIGNED = {'priority_review_decisions_SIGNED.csv':'37e1bb91fcd9b6700bdbea3c78070a35887d8ad428070dc7ff597e9b3181eb74',
          'stratified_review_decisions_SIGNED.csv':'17d7372e6391414a98809af2e82cbb240016a087226334de173e611ed03cde34',
          'proposals_inventory_FROZEN.csv':'e6f9e70ea754c52d4c936178596b7678ba4a41a42934a3de0bdc363166104357',
          'full_llm_metrics_FROZEN.json':'b850c639d32a6c7552402ed463bf196b9af1d56b8cff4198ec8bf0fc1d2fb2b1'}
SOURCE_SHA='7000bcf9355856164ddaeea20a5c7985378eaadf3d7162139e8d52506eb1b038'
VALID={'REJECT_AS_PROPOSED','HOLD_TYPED_REVIEW','CANDIDATE_FOR_MERGE'}
OUT_MAP='raw_to_canonical_REVIEWED_PROPOSAL_v1.csv'
OUT_DEC='reviewed_proposal_register_v1.csv'
OUT_MET='review_consolidation_metrics_v1.json'
OUT_REPORT='review_consolidation_report_v1.md'

class AuditError(ValueError): pass

def sha(p:Path)->str:
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1<<20), b''):h.update(chunk)
    return h.hexdigest()

def read_csv(path):
    with path.open('r', encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames:raise AuditError(f'CSV senza intestazione: {path}')
        return list(reader)

def write_csv(path, rows, headers):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=headers,lineterminator='\n')
        writer.writeheader();writer.writerows(rows)

def validate(root:Path):
    source=root/SOURCE
    if not source.is_file():raise AuditError(f'Mapping originale non trovato: {source}')
    if sha(source)!=SOURCE_SHA:raise AuditError('SHA-256 del mapping sorgente inatteso: non sovrascrivere il mapping o forzare l\'audit')
    for name,expected in SIGNED.items():
        p=root/INPUTS/name
        if not p.is_file() or sha(p)!=expected:raise AuditError(f'Input firmato/congelato mancante o alterato: {p}')
    rows=read_csv(source)
    if len(rows)!=33046:raise AuditError('Attese 33046 righe di mapping')
    if len({r['predicate_id'] for r in rows})!=33046:raise AuditError('predicate_id duplicati')
    if len(set(r['proposed_canonical_id_NOT_APPROVED'] for r in rows))!=29522:
        raise AuditError('Il mapping proposto non ha 29522 unità')
    if len(set(r['signed_lexical_baseline_id'] for r in rows))!=33043:
        raise AuditError('La baseline firmata non ha 33043 unità')
    original_metrics=json.loads((root/INPUTS/'full_llm_metrics_FROZEN.json').read_text(encoding='utf-8'))
    if original_metrics['llm_groups_completed']!=1843 or original_metrics['proposed_canonical_units_current_partial_view']!=29522:
        raise AuditError('Metriche LLM congelate incoerenti')
    inventory=read_csv(root/INPUTS/'proposals_inventory_FROZEN.csv')
    if len(inventory)!=1814:raise AuditError('Attese 1814 fusioni proposte nell\'inventario')
    inventory_by={r['proposal_id_NOT_APPROVED']:r for r in inventory}
    if len(inventory_by)!=1814:raise AuditError('proposal_id duplicati nell\'inventario')
    by_id={r['predicate_id']:r for r in rows}
    decisions=[]; members={}
    for signed_path,kind in [('priority_review_decisions_SIGNED.csv','PRIORITY_11'),('stratified_review_decisions_SIGNED.csv','STRATIFIED_24')]:
        group=read_csv(root/INPUTS/signed_path)
        if len(group)!=(11 if kind=='PRIORITY_11' else 24):raise AuditError('Numero righe firmate inatteso '+kind)
        for r in group:
            rid=r['proposal_id_NOT_APPROVED']
            status=r['review_decision'].strip()
            if status not in VALID:raise AuditError(f'Stato decisione inatteso per {rid}: {status}')
            if r['human_signoff'].strip()!='YES' or not r['reviewer'].strip():raise AuditError('Decisione priva di firma: '+rid)
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',r['review_date']):raise AuditError('Data non ISO per '+rid)
            if r.get('decision_scope')!='SAMPLED_EVIDENCE_ONLY':raise AuditError('Ambito diverso dalle evidenze campionate '+rid)
            ref=inventory_by.get(rid)
            if ref is None or any(r[f]!=ref[f] for f in ('universe','candidate_group_id','proposal_id_NOT_APPROVED')):
                raise AuditError('Decisione priva di corrispondenza nell\'inventario: '+rid)
            if any(prev['proposal_id_NOT_APPROVED']==rid for prev in decisions):raise AuditError('Decisione ripetuta: '+rid)
            ids=r['member_predicate_ids'].split('|')
            if len(ids)!=int(r['member_count']) or len(ids)!=int(ref['member_count']):raise AuditError('Member count errato: '+rid)
            if len(ids)!=len(set(ids)):raise AuditError('Predicati duplicati nella decisione '+rid)
            for pid in ids:
                m=by_id.get(pid)
                if m is None or (m['universe'],m['candidate_group_id'],m['proposed_canonical_id_NOT_APPROVED'])!=(r['universe'],r['candidate_group_id'],rid):
                    raise AuditError(f'Member {pid} non coincide con proposta {rid}')
                if pid in members:raise AuditError('Member in due decisioni: '+pid)
                members[pid]=(r,kind)
            decisions.append({**r,'source_review':kind,'member_ids':ids})
    if len(decisions)!=35 or len(members)!=186:raise AuditError('Attese 35 decisioni e 186 membri distinti')
    types=Counter(r['review_decision'] for r in decisions)
    if types!={'REJECT_AS_PROPOSED':20,'HOLD_TYPED_REVIEW':6,'CANDIDATE_FOR_MERGE':9}:
        raise AuditError('Conteggio stati decisioni inatteso: '+str(types))
    return rows, decisions, members, inventory

def consolidate(root:Path, export=False):
    rows,decisions,members,inventory=validate(root)
    outrows=[]; old=set(); new=set();lex=set(); changed=0;flags=Counter()
    for original in rows:
        pid=original['predicate_id']
        attached=members.get(pid)
        if attached:
            decision,source=attached
            d=decision['review_decision']
            if d in ('REJECT_AS_PROPOSED','HOLD_TYPED_REVIEW'):
                effective=original['signed_lexical_baseline_id']
                status='HUMAN_REVIEW_VETO_NO_SEMANTIC_MERGE' if d=='REJECT_AS_PROPOSED' else 'HUMAN_REVIEW_HOLD_NO_SEMANTIC_MERGE'
                cname='' # no canonical semantic name authorized
            else:
                effective=original['proposed_canonical_id_NOT_APPROVED']
                status='HUMAN_CANDIDATE_NOT_APPROVED'
                cname=original['proposed_canonical_name_NOT_APPROVED']
            flags[status]+=1
            decision_id=decision['proposal_id_NOT_APPROVED'];review_date=decision['review_date']
        else:
            effective=original['proposed_canonical_id_NOT_APPROVED']
            status='UNREVIEWED_LLM_PROPOSAL_OR_BASELINE'
            cname=original['proposed_canonical_name_NOT_APPROVED']
            d='NOT_REVIEWED';decision_id='';review_date='';source=''
        if effective!=original['proposed_canonical_id_NOT_APPROVED']:changed+=1
        old.add(original['proposed_canonical_id_NOT_APPROVED']);new.add(effective);lex.add(original['signed_lexical_baseline_id'])
        outrows.append({**original,
            'effective_unit_id_AFTER_SIGNED_REVIEW_NOT_APPROVED':effective,
            'effective_name_AFTER_SIGNED_REVIEW_NOT_APPROVED':cname,
            'signed_review_decision':d,
            'signed_review_status':status,
            'signed_review_proposal_id':decision_id,
            'signed_review_source':source,
            'signed_review_date':review_date})
    decrows=[]
    for d in decisions:
        veto=d['review_decision'] in ('REJECT_AS_PROPOSED','HOLD_TYPED_REVIEW')
        decrows.append({'source_review':d['source_review'],'universe':d['universe'],
                        'candidate_group_id':d['candidate_group_id'],
                        'proposal_id_NOT_APPROVED':d['proposal_id_NOT_APPROVED'],
                        'proposed_name_NOT_APPROVED':d['proposed_name_NOT_APPROVED'],
                        'member_count':len(d['member_ids']),
                        'review_decision':d['review_decision'],
                        'decision_effect':'REVERT_TO_SIGNED_LEXICAL_BASELINE' if veto else 'RETAIN_LLM_PROPOSAL_UNAPPROVED',
                        'reduction_removed_from_candidate_view':len(d['member_ids'])-1 if veto else 0,
                        'reviewer':d['reviewer'], 'review_date':d['review_date'],
                        'review_scope':d['decision_scope'],
                        'suggested_subgroups_NOTE_ONLY':d['suggested_subgroups'],
                        'review_rationale':d['review_rationale'],
                        'counterexample_assertion_ids':d['counterexample_assertion_ids'],
                        'supporting_assertion_ids':d['supporting_assertion_ids'],
                        'human_signoff':d['human_signoff']})
    decrows.sort(key=lambda r:(r['source_review'],r['universe'],r['candidate_group_id']))
    n=len(rows);old_n=len(old);new_n=len(new);lex_n=len(lex)
    vetoed=sum(d['review_decision']!='CANDIDATE_FOR_MERGE' for d in decisions)
    if (n,old_n,new_n,lex_n,changed,vetoed)!=(33046,29522,29654,33043,158,26):
        raise AuditError('Controllo conteggi consolidamento fallito: '+str((n,old_n,new_n,lex_n,changed,vetoed)))
    # Discrepancies of documented signoffs are disclosed, not silently repaired.
    metrics={
        'version':VERSION,'status':'REVIEWED_LLM_PROPOSALS_NOT_SEMANTIC_APPROVED',
        'raw_predicates':n,'original_llm_proposed_units':old_n,
        'revised_llm_proposed_units_after_signed_review':new_n,
        'signed_lexical_baseline_units':lex_n,
        'original_llm_proposed_compression_ratio':round(n/old_n,8),
        'reviewed_llm_proposed_compression_ratio':round(n/new_n,8),
        'signed_lexical_only_compression_ratio':round(n/lex_n,8),
        'original_llm_proposed_reduction_units':n-old_n,
        'revised_llm_proposed_reduction_units':n-new_n,
        'rejected_or_held_candidate_reduction_removed':new_n-old_n,
        'revised_llm_proposed_reduction_percent':round((n-new_n)/n*100,6),
        'signed_decisions_total':len(decisions),
        'signed_decision_counts':dict(sorted(Counter(d['review_decision'] for d in decisions).items())),
        'reviewed_predicate_ids':len(members),
        'review_vetoed_predicate_ids':changed,
        'candidate_for_merge_predicate_ids':len(members)-changed,
        'llm_merge_proposals_inventory':len(inventory),
        'proposals_without_signed_review':len(inventory)-len(decisions),
        'missing_review_rationale_count':sum(not d['review_rationale'].strip() for d in decisions),
        'missing_all_assertion_references_count':sum(not d['supporting_assertion_ids'].strip() and not d['counterexample_assertion_ids'].strip() for d in decisions),
        'approved_semantic_merges':0,
        'approved_semantic_compression_ratio':None,
        'policy':{'REJECT_AS_PROPOSED':'restore each member to signed lexical baseline; no semantic merge',
                  'HOLD_TYPED_REVIEW':'restore each member to signed lexical baseline pending review',
                  'CANDIDATE_FOR_MERGE':'retain LLM proposal only, NOT an approval',
                  'suggested_subgroups':'free-text notes only; NOT automatically applied'},
        'limitations':['Only 35/1814 candidate subgroup proposals have signed review; no population accuracy estimate.',
                       'Evidence was sampled, not all occurrences.',
                       'Signed review decisions with empty rationale or evidence IDs are not silently enriched.',
                       'The approved canonical predicate ID/name fields remain blank.',
                       'No Azure/Neo4j calls, no updates to underlying KG.'],
    }
    report=f'''# Week 4b — Registro delle proposte dopo revisione umana ({VERSION})

## Esito

- Predicati raw preservati: **{n:,}**.
- Checkpoint LLM già completi: **1.843/1.843**, non ripetuti.
- Unità proposte prima della revisione: **{old_n:,}**; compression ratio **{n/old_n:.8f}×**.
- Unità proposte dopo aver applicato i blocchi firmati: **{new_n:,}**; compression ratio **{n/new_n:.8f}×**.
- Baseline solo lessicale firmata: **{lex_n:,}**; compression ratio **{n/lex_n:.8f}×**.
- Fusioni/riduzioni candidate annullate: **{new_n-old_n}**. Le decisioni non cancellano i checkpoint originari.

## Decisioni firmate

- **20 REJECT_AS_PROPOSED**, **6 HOLD_TYPED_REVIEW**, **9 CANDIDATE_FOR_MERGE**.
- **{len(members)}** predicate ID distinti esaminati nei **35** sottogruppi.
- Per REJECT/HOLD ogni membro torna alla propria signed lexical baseline, non al predicato canonico proposto dall'LLM.
- CANDIDATE_FOR_MERGE rimane un candidato; non costituisce l'approvazione della fusione.
- Le suddivisioni suggerite nei registri sono note di revisione, non decisioni member-to-subgroup verificabili e applicate.

## Limitazioni e provenance

- Le **{len(inventory)-len(decisions):,}** proposte rimanenti nell'inventario non sono state firmate in questi due cicli.
- **{metrics['missing_review_rationale_count']}** delle 35 righe firmate non riportano una motivazione e **{metrics['missing_all_assertion_references_count']}** non riportano ID delle asserzioni; i dati non vengono inventati o completati automaticamente.
- Le 24 scelte stratificate sono un campione con quote uguali tra strati, non una stima non distorta della precision globale.
- La provenance Week 3 era stata verificata separatamente (Gate 2 PASS): qui non è eseguito un nuovo audit del database.
- Questo registro documenta **proposte di predicati canonici** e blocchi umani. Il rapporto semantico *approvato* rimane non disponibile.
- I campi `canonical_predicate_id`, `canonical_predicate_name` e `human_merge_approved` originali NON sono promossi.

## File

- `{OUT_MAP}`: una riga per predicato raw; colonne originali mantenute, più vista di proposta rivista.
- `{OUT_DEC}`: le 35 decisioni con ambito, autore, data ed effetto del consolidamento.
- `{OUT_MET}`: statistiche e caveat leggibili da macchina.
- `inputs/*`: copie congelate di decisioni, inventario 1814 proposte e metriche LLM.

## Formula

`compression_ratio_proposto_rivisto = 33046 / 29654 = {n/new_n:.8f}x`.

Questo valore non è una F1 semantica e non è una compressione approvata sul KG.
'''
    if export:
        out=root/OUT;out.mkdir(parents=True,exist_ok=True)
        write_csv(out/OUT_MAP,outrows,list(outrows[0].keys()))
        write_csv(out/OUT_DEC,decrows,list(decrows[0].keys()))
        (out/OUT_MET).write_text(json.dumps(metrics,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
        (out/OUT_REPORT).write_text(report,encoding='utf-8')
        manifest={'version':VERSION,'mapping_source_path':str(SOURCE).replace('\\','/'),
                  'mapping_source_sha256':SOURCE_SHA,
                  'input_sha256':dict(SIGNED),
                  'output_sha256':{n:sha(out/n) for n in (OUT_MAP,OUT_DEC,OUT_MET,OUT_REPORT)}}
        (out/'manifest_sha256_v1.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
        print('EXPORT PASS: '+str(out))
    else:print('CHECK-ONLY PASS: validati 33046 predicati, 35 decisioni, 1814 proposte; nessuna scrittura')
    print(f'REVIEW: REJECT=20 HOLD=6 CANDIDATE=9 | blocchi 158 membri | riduzioni rimosse={new_n-old_n}')
    print(f'PROPOSTA RIVISTA: {old_n} -> {new_n} unita | compression ratio={n/new_n:.8f}x | merge approvati=0')
    return metrics

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    sel=ap.add_mutually_exclusive_group(required=True)
    sel.add_argument('--check-only',action='store_true');sel.add_argument('--export',action='store_true')
    ap.add_argument('--project-root',type=Path,default=Path(__file__).resolve().parents[1])
    args=ap.parse_args()
    try:consolidate(args.project_root.resolve(),args.export)
    except (AuditError,KeyError,ValueError,FileNotFoundError) as exc:
        print('FAIL:',exc);raise SystemExit(1)

if __name__=='__main__':main()
