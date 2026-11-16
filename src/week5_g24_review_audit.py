"""Week5 G24: read-only validation of human review vs frozen Gold; never computes F1.
Usage: python src/week5_g24_review_audit.py --check-only | --run
Only writes under outputs/week5/g24-semantic-review-v1/results.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'outputs/week5/g24-semantic-review-v1'
INPUT = BASE / 'inputs'
RESULT = BASE / 'results'
EXPECTED_REPORT = 'AN:d3549e1f2aad3cadcae13a201f5291cc3d2eaec6'

# Provisional expert comparison, never an adjudicated pair match.
# Keys are chunk suffix and local_id; Gold candidate IDs are versioned Week4a identifiers.
AUDIT = {
    ('00001','R1'): ('PLAUSIBLE_GOLD_MATCH','G24-RC0003','1','Source reports a high-confidence *attribution*, not independent proof; preserve HEDGED qualifier.','YES (source-supported, preserving uncertainty)'),
    ('00001','R2'): ('SOURCE_SUPPORTED_NO_DIRECT_GOLD_PAIR','','','Ternary statement encodes APT3 inside predicate; Gold instead records APT3 attributed to company. Do not equate these directed triples.','YES for source support; separate Gold coverage review'),
    ('00001','R4'): ('SOURCE_SUPPORTED_NO_DIRECT_GOLD_PAIR','','','Sentence says intrusiontruth identified an MSS contractor as behind intrusions. Extracted pair omits contractor identity and APT3; not the same triple as Gold.','YES with qualification; no direct Gold pairing'),
    ('00002','R1'): ('PLAUSIBLE_GOLD_MATCH','G24-RC0022','1','APT3 is explicitly also known as UPS in evidence.','YES'),
    ('00002','R2'): ('PLAUSIBLE_GOLD_MATCH','G24-RC0025','1','APT3 alias Gothic Panda explicitly stated; predicate wording differs from Gold but meaning agrees.','YES'),
    ('00002','R3'): ('PLAUSIBLE_GOLD_MATCH','G24-RC0026','1','APT3 alias TG-011 explicitly stated; predicate wording differs from Gold but meaning agrees.','YES'),
    ('00002','R6'): ('PLAUSIBLE_GOLD_MATCH','G24-RC0056','1','Evidence explicitly lists Boyusec partnership with Huawei Technologies.','YES'),
    ('00002','R7'): ('PLAUSIBLE_GOLD_MATCH','G24-RC0057','1','Evidence explicitly lists Boyusec partnership with Guangdong Information Technology Security Evaluation Center.','YES'),
    ('00004','R2'): ('PLAUSIBLE_GOLD_MATCH','G24-RC0095','1','CNITSEC is run by MSS; same meaning as inverse directed Gold MSS runs CNITSEC.','YES (inverse direction) '),
    ('00004','R4'): ('PLAUSIBLE_GOLD_MATCH','G24-RC0099','1','Wu Shizhong self-identifies as MSS; source and Gold use same wording.','YES'),
    ('00005','R3'): ('SOURCE_MEANING_CONCERN','','','Evidence says national, provincial and local *elements*, not provincial-level *governments*. Stronger specific organizational category is unsupported.','NO suggested; request human reconsideration'),
    ('00005','R4'): ('SOURCE_MEANING_CONCERN','','','Evidence says local *elements*, not *offices*. This substitutes an organizational type not explicitly asserted.','NO suggested; request human reconsideration'),
    ('00006','R4'): ('PLAUSIBLE_GOLD_MATCH','G24-RC0127','1','Partner relation is symmetric in this context; reverse surface order is supported by Boyusec-Huawei partnership.','YES (symmetric relation)'),
    ('00007','R1'): ('PLAUSIBLE_GOLD_MATCH','G24-RC0140','1','Source says research indicates Boyusec is an MSS asset. Retain HEDGED/attribution qualifier.','YES (source-supported, preserving uncertainty)'),
}


def read_csv(path):
    with path.open('r',encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def key(r):
    suffix = str(r['chunk_id']).rsplit('chunk-',1)[-1]
    return suffix,str(r['local_id'])


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check():
    review=read_csv(INPUT/'reviewer_submitted_14.csv')
    candidates=read_csv(INPUT/'structural_candidates_frozen_14.csv')
    gold=read_csv(INPUT/'gold_g24_relation_assertions_v1_2.csv')
    inventory=read_csv(INPUT/'gold_g24_entity_inventory_v1_2.csv')
    txt=(INPUT/'G24.txt').read_text(encoding='utf-8')
    assert len(review)==14 and len(candidates)==14 and len(gold)==87 and len(AUDIT)==14
    assert all(r['report_id']==EXPECTED_REPORT and r['reviewer_decision'] in ('YES','NO','UNCERTAIN') for r in review)
    assert len({key(r) for r in review})==14 and {key(r) for r in review}==set(AUDIT)
    cmap={key(r):r for r in candidates}
    for r in review:
        cand=cmap[key(r)]
        assert cand['decision']=='STRUCTURAL_CANDIDATE_REVIEW_REQUIRED'
        for a,b in [('subject_surface','subject_surface'),('predicate','predicate'),('object_surface','object_surface'),('evidence_text','evidence_text')]:
            assert r[a]==cand[b],(key(r),a)
    assert all(r['report_id']==EXPECTED_REPORT for r in gold)
    inv={r['candidate_id']:r for r in inventory}
    assert all(g['subject_candidate_id'] in inv and g['object_candidate_id'] in inv for g in gold)
    gold_by={(r['relation_candidate_id'],r['assertion_index']):r for r in gold}
    assert len(gold_by)==87
    for g in gold:
        s,e=int(g['evidence_start_char']),int(g['evidence_end_char_exclusive'])
        assert txt[s:e]==g['evidence_text']
    for k,(status,gid,ai,_,_) in AUDIT.items():
        if status=='PLAUSIBLE_GOLD_MATCH':
            assert (gid,ai) in gold_by,(k,gid)
        else:
            assert not gid and not ai
    assert len([1 for x in AUDIT.values() if x[0]=='PLAUSIBLE_GOLD_MATCH'])==10
    return review,gold_by,inv,cmap


def calculate_rows(review,gold_by,inv,cmap):
    out=[]
    for r in review:
        k=key(r); status,gid,ai,rationale,suggestion=AUDIT[k]
        g=gold_by.get((gid,ai))
        gold_sub=inv[g['subject_candidate_id']]['surface'] if g else ''
        gold_obj=inv[g['object_candidate_id']]['surface'] if g else ''
        out.append({
            'chunk_suffix':k[0],'local_id':k[1],
            'subject_surface':r['subject_surface'],'predicate':r['predicate'],'object_surface':r['object_surface'],
            'original_reviewer_decision':r['reviewer_decision'],
            'original_reviewer_reason':r['reviewer_reason'],
            'original_reviewer_identifier':r['reviewer_identifier'],
            'audit_category':status,
            'provisional_gold_relation_candidate_id':gid,
            'provisional_gold_assertion_index':ai,
            'gold_subject':gold_sub,
            'gold_predicate':g['predicate'] if g else '',
            'gold_object':gold_obj,
            'gold_assertion_status':g['assertion_status'] if g else '',
            'assistant_audit_reason_not_final':rationale,
            'suggested_followup_not_an_override':suggestion,
            'evidence_text':r['evidence_text'],
        })
    return out


def export():
    review,gold,inv,cand=check()
    RESULT.mkdir(parents=True,exist_ok=True)
    out=calculate_rows(review,gold,inv,cand)
    file=RESULT/'review_vs_gold_provisional_audit_14.csv'
    with file.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(out[0])); w.writeheader();w.writerows(out)
    counts=Counter(x['audit_category'] for x in out)
    report={
        'scope':'G24 14 structurally recovered ENTITY_RELATION candidate reviews',
        'review_rows':14,
        'user_review_decisions':dict(Counter(r['reviewer_decision'] for r in review)),
        'review_reasons_nonempty':sum(bool(r['reviewer_reason'].strip()) for r in review),
        'provisional_gold_comparison':dict(counts),
        'gold_relation_assertions_G24':87,
        'human_gold_pair_adjudications_completed':0,
        'tp_fp_fn_not_computed':True,'partial_f1_not_computed':True,'strict_f1_not_computed':True,'gate4':'NOT_ASSESSED',
        'note':'Source-supported statements need not be included as same-shape Gold pairs. This is not a benchmark metric.',
        'sha256_inputs':{p.name:sha(p) for p in sorted(INPUT.iterdir()) if p.is_file()},
    }
    (RESULT/'review_vs_gold_summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    text='''# Week 5 — Audit delle 14 review G24 (non ancora valutazione F1)\n\n'
'''
    text=(
        '# Week 5 — Audit preliminare delle 14 revisioni di G24\n\n'
        '* Annotatore: 14 YES / 14; tutte le motivazioni originarie sono vuote. Nessun giudizio originale viene modificato.\n'
        '* Associazioni a una specifica asserzione Gold: **10 plausibili** (non adjudicate), con mapping e status nel CSV.\n'
        '* 2 fatti citati nel report non hanno la stessa struttura di una coppia Gold: intrusiontruth→Boyusec e intrusiontruth→MSS; non sono automaticamente sbagliati, ma non equivalgono alle triple Gold APT3→Boyusec o APT3→contractor.\n'
        '* 2 relazioni richiedono revisione critica: `MSS composed of provincial-level governments` e `MSS composed of local offices`. Il testo parla soltanto di «national, provincial, and local elements». Il revisore dovrebbe riconsiderare YES (NO suggerito), oppure motivare con evidenza ulteriore.\n'
        '* Due Gold match sono **HEDGED**: APT3 attributed to MSS e Boyusec asset of MSS. Preservare il qualificatore nella valutazione.\n\n'
        '## Stato delle metriche\n\n'
        '**Precision/Recall/F1 partial/strict, TP/FP/FN e Gate4 non vengono calcolati.** Il Gold di 87 asserzioni potrebbe avere multiple istanze dello stesso fatto, la comparabilità tra rappresentazioni è ancora da definire e il pairing deve essere deciso da un revisore indipendente.\n'
        'Non inserire il Gold nel grafo delle predizioni. Non considerare le 14 YES come 14 true positive.\n\n'
        '## File\n\n'
        '- `review_vs_gold_provisional_audit_14.csv`: CSV completo, contiene risposte originali, suggerimenti motivati e Gold-ID provvisori.\n'
        '- `review_vs_gold_summary.json`: riepilogo, SHA256 input e dichiarazione esplicita delle metriche non valutate.\n'
    )
    (RESULT/'AUDIT_README.md').write_text(text,encoding='utf-8')
    print('EXPORT PASS:',RESULT)
    print(' '.join(f'{k}={v}' for k,v in sorted(counts.items())))
    print('NO F1 / NO AUTOMATIC GOLD APPROVAL / NO AZURE / NO NEO4J')


def main():
    ap=argparse.ArgumentParser();grp=ap.add_mutually_exclusive_group(required=True)
    grp.add_argument('--check-only',action='store_true');grp.add_argument('--run',action='store_true')
    args=ap.parse_args()
    check()
    if args.check_only:print('CHECK-ONLY PASS: 14 reviewer rows, 14 original candidates, 87 Gold assertions; zero writes')
    else: export()

if __name__=='__main__':main()
