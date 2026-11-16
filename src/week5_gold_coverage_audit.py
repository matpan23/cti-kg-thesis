"""Week 5: annotate *coverage status* for unresolved Gold matches; never score them.
Usage:
    python src/week5_gold_coverage_audit.py --check-only
    python src/week5_gold_coverage_audit.py --run
No Azure, Neo4j, or modification of existing decisions; stdlib only.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'outputs/week5/pilot3-gold-coverage-audit-v1'
PRESENCE = BASE / 'inputs/gold_relation_presence_v1_2_frozen.csv'
ORIGINAL = BASE / 'inputs/original_11_column_template_frozen.csv'
REVIEW = ROOT / 'outputs/week5/pilot3-g09g11-pair-extension-v1/reviews/pair_decisions_11.csv'
GOLD = ROOT / 'outputs/week5/pilot3-event-coverage-v1/inputs/gold_relation_assertions_v1_2_frozen.csv'
OUT = BASE / 'results'
HEADERS = [
  'prediction_id','report','subject_surface','predicate','object_surface',
  'model_evidence','pair_decision_original','reviewer_reason_original',
  'candidate_universe_exact_endpoint_pair_count','candidate_universe_exact_endpoint_pairs',
  'gold_assertions_exact_endpoint_pair_count','gold_assertions_exact_endpoint_pairs',
  'audit_flag','next_action'
]

def rows(path):
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def norm(s): return ' '.join(str(s).casefold().split())

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def create_report():
    for p in (PRESENCE, ORIGINAL, REVIEW, GOLD):
        if not p.is_file():raise ValueError(f'Missing input: {p}')
    src = rows(REVIEW); orig = rows(ORIGINAL)
    presence = rows(PRESENCE); gold = rows(GOLD)
    if len(src)!=11 or len(orig)!=11 or len(presence)!=491 or len(gold)!=169:
        raise ValueError('Input count mismatch (11/11/491/169 expected)')
    if list(src[0])!=list(orig[0]):raise ValueError('Review CSV headers changed')
    frozen_cols=list(orig[0])[:19]
    if [r['prediction_id'] for r in src]!=[r['prediction_id'] for r in orig]:
        raise ValueError('Review order/IDs changed')
    for a,b in zip(src, orig):
        if any(a[k]!=b[k] for k in frozen_cols):
            raise ValueError(f'Original prediction fields modified: {a["prediction_id"]}')
    results=[]
    for r in src:
        if r['pair_decision'].strip().upper() not in {'UNCERTAIN','PENDING'}:continue
        report=r['report']; sub=norm(r['subject_surface']); obj=norm(r['object_surface'])
        # Verify endpoint *strings*, in either order; this is NOT a semantic equivalence test.
        exact_p=[p['relation_candidate_id'] for p in presence if p['gold_id']==report and
                 {norm(p['endpoint_1_surface']),norm(p['endpoint_2_surface'])} == {sub,obj}]
        exact_g=[g['relation_candidate_id']+':'+g['assertion_index'] for g in gold if g['gold_id']==report and
                 (g['relation_candidate_id'] in exact_p)]
        results.append({
            'prediction_id':r['prediction_id'],'report':report,
            'subject_surface':r['subject_surface'],'predicate':r['predicate'],
            'object_surface':r['object_surface'],'model_evidence':r['model_evidence'],
            'pair_decision_original':r['pair_decision'],'reviewer_reason_original':r['reviewer_reason'],
            'candidate_universe_exact_endpoint_pair_count':len(exact_p),
            'candidate_universe_exact_endpoint_pairs':'|'.join(exact_p),
            'gold_assertions_exact_endpoint_pair_count':len(exact_g),
            'gold_assertions_exact_endpoint_pairs':'|'.join(exact_g),
            'audit_flag':'EXACT_PAIR_NOT_IN_CANDIDATE_UNIVERSE' if not exact_p else 'EXACT_PAIR_CANDIDATE_PRESENT_REVIEW_NEEDED',
            'next_action':'INDEPENDENT_GOLD_COVERAGE_AUDIT_REQUIRED',
        })
    return results, {'version':'week5-gold-coverage-audit-v1',
       'scope':'unresolved G09/G11 only; exact surface pair lookup; does not decide semantics',
       'source_rows':len(src),'unresolved_rows':len(results),
       'unresolved_by_report':{k:sum(x['report']==k for x in results) for k in sorted(set(x['report'] for x in results))},
       'no_exact_candidate_pair':sum(x['candidate_universe_exact_endpoint_pair_count']==0 for x in results),
       'source_file_sha256':{p.name:sha(p) for p in (PRESENCE,ORIGINAL,REVIEW,GOLD)},
       'semantic_gold_coverage':'NOT_ASSESSED', 'semantic_tp_fp_fn':'NOT_RECALCULATED',
       'Gate4':'NOT_ASSESSED', 'changes_to_existing_reviews':0,'azure_calls':0,'neo4j_writes':0}

def write_csv_bytes(outrows):
    b=io.StringIO(newline='');w=csv.DictWriter(b,fieldnames=HEADERS,lineterminator='\n');w.writeheader();w.writerows(outrows)
    return ('\ufeff'+b.getvalue()).encode('utf-8')

def main():
    ap=argparse.ArgumentParser(); group=ap.add_mutually_exclusive_group(required=True)
    group.add_argument('--check-only',action='store_true');group.add_argument('--run',action='store_true')
    args=ap.parse_args()
    try:
        review, summary=create_report()
        print('INPUT PASS: 11 predictions | 491 candidate pairs | 169 Gold assertions | immutable columns verified')
        print('UNRESOLVED:',summary['unresolved_rows'],'| exact endpoint pairs absent:',summary['no_exact_candidate_pair'])
        print('NO F1 RECALCULATION / NO AUTOMATIC GOLD EXTENSION / Gate4 NOT_ASSESSED')
        if args.check_only:
            print('CHECK-ONLY PASS: zero writes, zero Azure/Neo4j');return 0
        csvdata=write_csv_bytes(review)
        jsondata=(json.dumps(summary,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
        paths={OUT/'unresolved_gold_coverage_audit.csv':csvdata,OUT/'gold_coverage_audit_summary.json':jsondata}
        for path,data in paths.items():
            if path.exists() and path.read_bytes()!=data:
                raise ValueError(f'Existing audit output differs; refusing overwrite: {path}')
        OUT.mkdir(parents=True,exist_ok=True)
        for path,data in paths.items():
            if not path.exists():path.write_bytes(data)
        print('AUDIT EXPORT PASS:',OUT)
        return 0
    except (ValueError, KeyError, UnicodeError) as e:
        print('FAIL:',e);return 2

if __name__=='__main__':raise SystemExit(main())
