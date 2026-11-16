"""Week 5: independent source-review-to-Gold pair extension for G09 and G11.

Pure offline workflow, no Neo4j / Azure calls or modifications to prior scoring.
Usage:
  python src/week5_g09g11_pair_extension.py --check-only
  python src/week5_g09g11_pair_extension.py --run
  python src/week5_g09g11_pair_extension.py --score
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/'outputs/week5/pilot3-g09g11-pair-extension-v1'
INPUT = BASE/'inputs/human_review_template_12_signed.csv'
SOURCE = ROOT/'outputs/week5/pilot3-raw-rootcause-v1/results/human_review_template_12.csv'
GOLD_DIR = ROOT/'outputs/week5/pilot3-event-coverage-v1/inputs'
GOLD = GOLD_DIR/'gold_relation_assertions_v1_2_frozen.csv'
ENTITIES = GOLD_DIR/'gold_entity_inventory_v1_2_frozen.csv'
OLD_LEDGER = GOLD_DIR/'pair_decisions_29_adjudicated_frozen.csv'
OLD_SCORE = GOLD_DIR/'scores_after_human_pair_review_frozen.json'
REVIEW = BASE/'reviews/pair_decisions_11.csv'
RESULTS = BASE/'results'
REPORTS = {'G09': 'CM:ca7fb7c0312305d20e41bff716082169ff5f5a01',
           'G11': 'AN:3de01836586fa9b94c0ab55e84ad715b2af4aa3c',
           'G24': 'AN:d3549e1f2aad3cadcae13a201f5291cc3d2eaec6'}

# Explicit *suggestions*, never signed matches. Keyed to original chunk and local relation ID.
# Last note is an uncertainty or annotation-level duplication warning, not approval.
SUGGESTIONS = {
 ('G09','00001','R1'): ('','','SUGGEST_NO_MATCH','Gold G09 has no direct APT36 delivers Crimson RAT relation; source support does not establish a Gold match.'),
 ('G09','00004','R1'): ('','','SUGGEST_NO_MATCH','Gold G09 has no direct Crimson RAT to hardcoded C&C IP relation.'),
 ('G11','00001','R1'): ('G11-RC0001','1','SUGGEST_MATCH','APT15 alias Ke3chang is explicitly annotated.'),
 ('G11','00001','R2'): ('G11-RC0002','1','SUGGEST_MATCH','APT15 alias Mirage is explicitly annotated.'),
 ('G11','00001','R3'): ('G11-RC0003','1','CHECK_GROUPED_ALIAS','Gold treats Vixen Panda GREF as ONE surface; model splits it. Do not automatically count as MATCH.'),
 ('G11','00001','R4'): ('G11-RC0003','1','CHECK_GROUPED_ALIAS','Same grouped Gold as Vixen Panda. Gold cannot be claimed twice; check source label and conservatively NO_MATCH if unequal.'),
 ('G11','00001','R5'): ('G11-RC0004','1','SUGGEST_MATCH','APT15 alias Playful Dragon is explicitly annotated.'),
 ('G11','00001','R6'): ('G11-RC0017','1','SUGGEST_MATCH_CHECK_HEDGE','Gold is HEDGED (appears to be): predicate alone does not express uncertainty.'),
 ('G11','00002','R1'): ('','','SUGGEST_NO_MATCH','Gold NEGATED item G11-RC0042 concerns RoyalDNS, not this model APT15->batch scripts fact.'),
 ('G11','00003','R3'): ('G11-RC0046','1','SUGGEST_MATCH','Gold explicitly asserts APT15 uses Mimikatz.'),
 ('G11','00003','R5'): ('G11-RC0047','1','CHECK_COREFERENCE_DUPLICATE','Gold says APT15 opted for RoyalDNS. Source maps DNS based backdoor to RoyalDNS, but existing Gold G11-RC0112 is already claimed for similar fact. Check mention-level duplication.'),
}
REVIEW_COLUMNS = [
 'prediction_id','report','chunk_id','relation_local_id','source_review_decision',
 'subject_surface','predicate','object_surface','model_evidence','source_reviewer_reason',
 'suggested_gold_relation_candidate_id','suggested_gold_assertion_index','suggested_gold_subject',
 'suggested_gold_predicate','suggested_gold_object','suggested_gold_assertion_status',
 'suggested_gold_evidence','suggestion_type_NOT_APPROVAL','suggestion_reason_NOT_APPROVAL',
 'pair_decision','gold_relation_candidate_id','gold_assertion_index','modality_review',
 'reviewer_identifier','reviewer_reason',
]
IMMUTABLE_COLS = REVIEW_COLUMNS[:19]
DECISIONS = {'MATCH','NO_MATCH','UNCERTAIN','PENDING'}
MODALITY = {'SOURCE_HEDGE_PRESERVED','MODALITY_NOT_REPRESENTED'}


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_csv(path: Path) -> list[dict]:
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict], columns: list[str]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction='ignore')
        writer.writeheader(); writer.writerows(rows)


def write_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def score_counts(gold: int, pred: int, tp: int) -> dict:
    if tp < 0 or tp > pred or tp > gold:
        raise ValueError('Invalid TP bounds')
    p = tp/pred if pred else 0.0
    r = tp/gold if gold else 0.0
    return {'gold':gold, 'predictions':pred, 'tp':tp, 'fp':pred-tp,
            'fn':gold-tp, 'precision':p, 'recall':r,
            'f1':2*tp/(pred+gold) if (pred+gold) else 0.0}


def ref_ids(row: dict) -> tuple[str,str,str]:
    return row['report'],row['chunk_id'].rsplit('chunk-',1)[-1],row['relation_local_id']


def validate_all_inputs() -> dict:
    for p in (INPUT,SOURCE,GOLD,ENTITIES,OLD_LEDGER,OLD_SCORE):
        if not p.is_file():
            raise FileNotFoundError(f'Manca il file richiesto: {p}')
    reviewer = read_csv(INPUT)
    source = read_csv(SOURCE)
    if len(reviewer)!=12 or len(source)!=12:
        raise ValueError('Expected exactly 12 source recovery candidates')
    if list(reviewer[0])!=list(source[0]):
        raise ValueError('Source CSV headers changed')
    review_immutable = [x for x in source[0] if not x.startswith('reviewer_')]
    for a,b in zip(reviewer, source):
        if any(a[k] != b[k] for k in review_immutable):
            raise ValueError(f'Recovered input modified at {a.get("chunk_id")}/{a.get("relation_local_id")}')
    if Counter(x['reviewer_decision'].upper().strip() for x in reviewer)!=Counter({'YES':11,'NO':1}):
        raise ValueError('Expected source review 11 YES + 1 NO')
    if any(not r['reviewer_identifier'].strip() for r in reviewer):
        raise ValueError('Missing source reviewer identifier')
    no = [r for r in reviewer if r['reviewer_decision']=='NO']
    if len(no)!=1 or no[0]['report']!='G11' or no[0]['relation_local_id']!='R4' or not no[0]['chunk_id'].endswith('chunk-00003'):
        raise ValueError('The sole NO must be G11 chunk-00003 R4 Kerberos tickets')
    ids = [ref_ids(r) for r in reviewer]
    if len(set(ids))!=12 or set(ids[:8]+ids[8:]) != set(list(SUGGESTIONS)+[('G11','00003','R4')]):
        raise ValueError('Unexpected report/chunk/relation keys')
    gold_rows = read_csv(GOLD)
    entities= {r['candidate_id']:r['surface'] for r in read_csv(ENTITIES)}
    if len(gold_rows)!=169:
        raise ValueError('Gold must contain 169 assertions')
    gold_by={(g['gold_id'],g['relation_candidate_id'],g['assertion_index']):g for g in gold_rows}
    if len(gold_by)!=169:
        raise ValueError('Duplicate Gold keys')
    old_ledger = read_csv(OLD_LEDGER)
    if len(old_ledger)!=29 or Counter(x['pair_decision'] for x in old_ledger)!=Counter({'MATCH':20,'NO_MATCH':9}):
        raise ValueError('Prior 29-prediction adjudication is not the expected frozen version')
    old_match = [r for r in old_ledger if r['pair_decision']=='MATCH']
    used = {(r['report'],r['gold_relation_candidate_id'],r['gold_assertion_index']) for r in old_match}
    if len(used)!=20:
        raise ValueError('Prior ledger reuses Gold IDs')
    prev = json.loads(OLD_SCORE.read_text(encoding='utf-8-sig'))
    if prev['scores']['improved_29']['tp']!=20 or prev['scores']['baseline_original_17']['tp']!=10:
        raise ValueError('Prior signed score mismatch')
    if prev.get('review_file_sha256')!=sha_bytes(OLD_LEDGER.read_bytes()):
        raise ValueError('Prior ledger hash does not match frozen score')
    if set(r['report'] for r in reviewer)!= {'G09','G11'}:
        raise ValueError('Unexpected report in source review')
    for r in reviewer:
        if r['report'] not in REPORTS or not r['chunk_id'].startswith(REPORTS[r['report']]+'::'):
            raise ValueError('Source report/chunk ID inconsistency')
    for r in reviewer:
        if r['reviewer_decision']=='YES' and ref_ids(r) not in SUGGESTIONS:
            raise ValueError('Missing deterministic suggestion')
    for t in SUGGESTIONS.values():
        if t[0] and ('G11',t[0],t[1]) not in gold_by:
            raise ValueError(f'Unknown suggested Gold {t}')
    return {'reviewer':reviewer,'gold':gold_rows,'gold_by':gold_by,'entities':entities,
            'old':old_ledger,'old_score':prev,'claimed':used,
            'sha':{'source_review':sha_bytes(INPUT.read_bytes()), 'source_candidates':sha_bytes(SOURCE.read_bytes()),
                   'prior_review_29':sha_bytes(OLD_LEDGER.read_bytes()),'prior_scores':sha_bytes(OLD_SCORE.read_bytes()),
                   'gold_assertions':sha_bytes(GOLD.read_bytes()),'gold_entities':sha_bytes(ENTITIES.read_bytes())}}


def build_review(d: dict) -> list[dict]:
    rows=[]
    for r in d['reviewer']:
        if r['reviewer_decision']!='YES':continue
        rp,chunk,local=ref_ids(r)
        gid, idx, kind, note = SUGGESTIONS[(rp,chunk,local)]
        g=d['gold_by'].get((rp,gid,idx)) if gid else None
        row={
            'prediction_id':f'{r["chunk_id"]}::ENTITY_RELATION::{local}',
            'report':rp,'chunk_id':r['chunk_id'],'relation_local_id':local,
            'source_review_decision':'YES','subject_surface':r['subject_surface'],
            'predicate':r['predicate'],'object_surface':r['object_surface'],
            'model_evidence':r['recovered_evidence_text'],
            'source_reviewer_reason':r['reviewer_reason'],
            'suggested_gold_relation_candidate_id':gid,'suggested_gold_assertion_index':idx,
            'suggested_gold_subject':d['entities'].get(g['subject_candidate_id'],'') if g else '',
            'suggested_gold_predicate':g['predicate'] if g else '',
            'suggested_gold_object':d['entities'].get(g['object_candidate_id'],'') if g else '',
            'suggested_gold_assertion_status':g['assertion_status'] if g else '',
            'suggested_gold_evidence':g['evidence_text'] if g else '',
            'suggestion_type_NOT_APPROVAL':kind,'suggestion_reason_NOT_APPROVAL':note,
            'pair_decision':'PENDING','gold_relation_candidate_id':'','gold_assertion_index':'',
            'modality_review':'','reviewer_identifier':'','reviewer_reason':''}
        rows.append(row)
    if len(rows)!=11 or len({x['prediction_id'] for x in rows})!=11:
        raise ValueError('Expected 11 distinct review rows')
    return rows


def validate_pair_review(d: dict, rows: list[dict]) -> dict:
    expected={r['prediction_id']:r for r in build_review(d)}
    if len(rows)!=11 or set(r['prediction_id'] for r in rows)!=set(expected):
        raise ValueError('Review must have exactly 11 original prediction IDs')
    matches=[]; undecided=[]; no_match=[]; used=set(d['claimed'])
    for row in rows:
        model=expected[row['prediction_id']]
        for k in IMMUTABLE_COLS:
            if row.get(k)!=model.get(k):
                raise ValueError(f'IMMUTABLE altered: {k} / {row["prediction_id"]}')
        action=row['pair_decision'].strip().upper()
        if action not in DECISIONS:
            raise ValueError(f'Invalid {action!r} in {row["prediction_id"]}')
        if action in {'PENDING','UNCERTAIN'}:
            undecided.append(row['prediction_id']);continue
        if not row['reviewer_reason'].strip() or not row['reviewer_identifier'].strip():
            raise ValueError(f'Missing signed reason/identifier: {row["prediction_id"]}')
        gid=row['gold_relation_candidate_id'].strip(); idx=row['gold_assertion_index'].strip()
        if action=='NO_MATCH':
            if gid or idx or row['modality_review'].strip():
                raise ValueError('NO_MATCH requires empty Gold and modality columns')
            no_match.append(row)
            continue
        if not gid or not idx:
            raise ValueError(f'MATCH requires Gold ID AND assertion index: {row["prediction_id"]}')
        k=(row['report'],gid,idx)
        if k not in d['gold_by']:
            raise ValueError(f'Gold ID/index unknown for this report: {k}')
        if k in used:
            raise ValueError(f'Gold key reused by earlier or new prediction: {k}')
        used.add(k)
        gold=d['gold_by'][k]
        mod=row['modality_review'].strip()
        if gold['assertion_status']=='HEDGED' and mod not in MODALITY:
            raise ValueError(f'HEDGED Gold requires modality review: {k}')
        if gold['assertion_status']!='HEDGED' and mod:
            raise ValueError(f'Modality column must remain empty for non-HEDGED Gold: {k}')
        if gold['assertion_status']=='NEGATED':
            raise ValueError(f'NEGATED Gold cannot be automatically matched in this affirmative source-review scope: {k}')
        matches.append(row)
    return {'complete':not undecided,'pending':undecided,'matches':matches,'no_matches':no_match}


def score_final(d: dict, result: dict) -> dict:
    if not result['complete']:
        raise ValueError('Cannot score with pending pair decisions')
    old=d['old_score']['scores']
    tp_delta=len(result['matches']); old_tp=old['improved_29']['tp']
    pred_new=29+11
    metric=score_counts(169,pred_new,old_tp+tp_delta)
    per_report={}
    for report in ('G09','G11','G24'):
        prior=old['per_report_improved'][report]
        if report not in {'G09','G11'}: assert prior['predictions']==12
        delta_pred=sum(r['report']==report for r in build_review(d))
        delta_tp=sum(r['report']==report for r in result['matches'])
        per_report[report]=score_counts(prior['gold'],prior['predictions']+delta_pred,prior['tp']+delta_tp)
    return {
        'version':'week5-pilot3-g09g11-pair-extension-v1',
        'label':'HUMAN_ADJUDICATED_ENTITY_RELATION_PILOT3_CLOSED_WORLD_NOT_GATE4',
        'metric_scope':'Gold relation assertion keys per report; original 29 + 11 source-supported G09/G11 candidate assertions',
        'scores':{'baseline_original_17':old['baseline_original_17'],
                  'improved_g24_29':old['improved_29'],
                  'improved_g24_g09_g11_40':metric,
                  'per_report_improved_40':per_report},
        'new_source_yes':11,'new_source_no_excluded':1,
        'new_signed_gold_matches':tp_delta,'new_no_match':len(result['no_matches']),
        'event_arguments_excluded':57,'gold_scope':'G09_G11_G24_ONLY',
        'partial_EDC_full':None,'strict_typed':None,'gate4':'NOT_ASSESSED',
        'methodology_caveat':'Closed-world report-level Gold assertions; possible semantic duplicate annotations and event roles need separate evaluation; not an independent holdout.',
        'input_sha256':d['sha'],
        'pair_review_sha256':sha_bytes(REVIEW.read_bytes()) if REVIEW.is_file() else None,
    }


def main() -> int:
    ap=argparse.ArgumentParser(description=__doc__)
    flags=ap.add_mutually_exclusive_group(required=True)
    flags.add_argument('--check-only',action='store_true')
    flags.add_argument('--run',action='store_true')
    flags.add_argument('--score',action='store_true')
    args=ap.parse_args()
    try:
        d=validate_all_inputs(); template=build_review(d)
        print('INPUT PASS: 12 source reviews | YES=11 NO=1 | existing signed matches=20/29 | Gold=169')
        if args.check_only:
            print('CHECK-ONLY PASS: zero writes, no Azure/Neo4j, Gate4 NOT_ASSESSED')
            return 0
        if args.run:
            if REVIEW.exists():
                validate_pair_review(d,read_csv(REVIEW))
                print('REVIEW PRESERVED: existing file checked and NOT overwritten')
            else:
                write_csv(REVIEW,template,REVIEW_COLUMNS)
                print(f'REVIEW CREATED: {REVIEW}')
            print('11 pair decisions required: do not confuse source YES with Gold MATCH')
            return 0
        if not REVIEW.exists():
            raise ValueError('Run --run first to create the pair review file')
        scored=validate_pair_review(d,read_csv(REVIEW))
        if not scored['complete']:
            print(f'SCORE BLOCKED: unresolved={len(scored["pending"])}/11; NO WRITES')
            return 2
        output=score_final(d,scored)
        # Protect existing scored outputs against accidental overwrite from altered reviews.
        out=RESULTS/'scores_after_11_pair_decisions.json'
        if out.exists() and json.loads(out.read_text(encoding='utf-8-sig')) != output:
            raise ValueError('Existing score differs from review; preserve previous result before a new version')
        pairs=[]
        for r in scored['matches']:
            pairs.append({k:r[k] for k in ['prediction_id','report','gold_relation_candidate_id','gold_assertion_index','modality_review','reviewer_identifier','reviewer_reason']})
        matchfile=RESULTS/'new_approved_gold_pairs_11_scope.csv'
        if matchfile.exists() and read_csv(matchfile)!=pairs:
            raise ValueError('Existing match CSV differs: stop, do not overwrite')
        write_json(out,output)
        write_csv(matchfile,pairs,['prediction_id','report','gold_relation_candidate_id','gold_assertion_index','modality_review','reviewer_identifier','reviewer_reason'])
        print(f'SCORE PASS: old_20 + new_{len(pairs)} = {20+len(pairs)} | F1={output["scores"]["improved_g24_g09_g11_40"]["f1"]:.6f} | Gate4 NOT_ASSESSED')
        print(f'OUTPUTS: {RESULTS}')
        return 0
    except (KeyError, ValueError, AssertionError, FileNotFoundError, UnicodeError, TypeError) as e:
        print('FAIL:',e)
        return 2

if __name__=='__main__':
    raise SystemExit(main())
