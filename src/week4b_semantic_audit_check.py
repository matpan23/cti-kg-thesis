#!/usr/bin/env python3
"""Week4b STEP 11C: sola verifica di coerenza tra CSV e audit; no API calls."""
import csv, json, sys, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
IN=ROOT/'outputs/week4/week4b/week4b-semantic-review-v1'
OUT=ROOT/'outputs/week4/week4b/week4b-semantic-audit-v1'

def load(path):
    with path.open(encoding='utf-8-sig',newline='') as handle:
        return list(csv.DictReader(handle))

def validate(original_members, original_priority, audit_groups, pairs):
    group_counts={}
    index={}
    for r in original_members:
        key=(r['universe'],r['candidate_group_id'])
        group_counts[key]=group_counts.get(key,0)+1
        triple=key+(r['embedding_request_id'],)
        if triple in index: raise ValueError(f'Duplicate ID {triple}')
        index[triple]=r['embedding_text']
    if len(audit_groups)!=len(group_counts):raise ValueError('Group count mismatch')
    for r in audit_groups:
        key=(r['universe'],r['candidate_group_id'])
        if group_counts.get(key)!=int(r['members']):raise ValueError(f'Group size mismatch {key}')
        if r['source_context_checked']!='NO' or r['review_status']!='NOT_VALIDATED': raise ValueError('Unexpected review status')
    if len(original_priority)!=15:raise ValueError('Priority group count mismatch')
    for r in original_priority:
        if group_counts.get((r['universe'],r['candidate_group_id'])) is None:raise ValueError('Unknown priority group')
    for r in pairs:
        key=(r['universe'],r['group'])
        a=key+(r['id_a'],);b=key+(r['id_b'],)
        if index.get(a)!=r['text_a'] or index.get(b)!=r['text_b']:raise ValueError(f'Counterexample mismatched: {a}, {b}')
    return dict(members=len(original_members),groups=len(group_counts),priority=len(original_priority),pairs=len(pairs))

def main():
    req=['review_members.csv','review_priority_first.csv']
    for filename in req:
        if not (IN/filename).is_file():
            print('INPUT MANCANTE:',IN/filename,'\nCopia nella cartella sopra il CSV generato dallo STEP 11C.');return 2
    manifest=json.loads((OUT/'audit_manifest.json').read_text(encoding='utf-8'))
    for filename in req:
        value=hashlib.sha256((IN/filename).read_bytes()).hexdigest()
        exp=manifest['inputs'][filename]['sha256']
        if value!=exp:
            print('AVVISO: hash non identico all’upload analizzato per',filename)
            print('Le verifiche strutturali proseguono, ma non riutilizzare il report senza conferma.')
    counts=validate(load(IN/req[0]),load(IN/req[1]),load(OUT/'group_assessment_49.csv'),load(OUT/'counterexample_pairs_24.csv'))
    print('STEP 11C AUDIT PASS:',counts,'| sola verifica, nessun output scritto, zero Azure')
    return 0
if __name__=='__main__':sys.exit(main())
