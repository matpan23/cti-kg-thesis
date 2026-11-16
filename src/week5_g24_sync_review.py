"""Sincronizza una revisione G24 finale senza modificare Gold, Week 2 o Neo4j.

Usage:
  python src/week5_g24_sync_review.py --check-only
  python src/week5_g24_sync_review.py --run
  python src/week5_g24_sync_review.py --check-only --source <csv_revisionato>
"""
from __future__ import annotations
import argparse
import csv
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / 'outputs/week5/g24-recovery-v1/results/human_review_template_14.csv'
TARGET = ROOT / 'outputs/week5/g24-semantic-review-v1/inputs/reviewer_submitted_14.csv'
BACKUP = ROOT / 'outputs/week5/g24-semantic-review-v1/results/reviewer_submitted_14_original_backup.csv'
EXPECTED_NO = {('00005','R3'), ('00005','R4')}
PROTECTED = ('report_id', 'chunk_id', 'local_id', 'subject_surface', 'predicate', 'object_surface', 'evidence_text')
FIELDS = (*PROTECTED, 'reviewer_decision', 'reviewer_reason', 'reviewer_identifier')

def read_csv(path: Path):
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        r = csv.DictReader(f)
        if r.fieldnames is None or set(r.fieldnames) != set(FIELDS):
            raise ValueError(f'CSV schema inatteso: {path}; colonne={r.fieldnames}')
        return list(r)

def key(r):
    return (r['chunk_id'].rsplit('chunk-', 1)[-1], r['local_id'])

def validate(source: Path):
    if not source.exists():
        raise FileNotFoundError(f'CSV revisionato non trovato: {source}')
    if not TARGET.exists():
        raise FileNotFoundError(f'Input audit originario non trovato: {TARGET}')
    a, b = read_csv(source), read_csv(TARGET)
    if len(a) != 14 or len(b) != 14:
        raise ValueError(f'Attese 14 righe; source={len(a)}, target={len(b)}')
    ad, bd = {key(x):x for x in a}, {key(x):x for x in b}
    if len(ad) != 14 or len(bd) != 14 or set(ad) != set(bd):
        raise ValueError('ID duplicati o insieme di relazioni differente: nessuna scrittura')
    for k, x in ad.items():
        y = bd[k]
        if any(x[c] != y[c] for c in PROTECTED):
            raise ValueError(f'Campi frozen modificati in {k}: nessuna scrittura')
        expected = 'NO' if k in EXPECTED_NO else 'YES'
        if x['reviewer_decision'].strip().upper() != expected:
            raise ValueError(f'Decisione {k}={x["reviewer_decision"]!r}, atteso {expected}')
        if not x['reviewer_identifier'].strip():
            raise ValueError(f'Identificativo revisore mancante in {k}')
    print('REVIEW INPUT PASS: 14 righe; YES=12; NO=2; chunk-00005 R3/R4=NO; campi frozen invariati')
    return a

def run():
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument('--check-only', action='store_true')
    g.add_argument('--run', action='store_true')
    p.add_argument('--source', type=Path, default=DEFAULT_SOURCE)
    args = p.parse_args()
    a = validate(args.source)
    if args.check_only:
        print('CHECK-ONLY PASS: zero scritture')
        return
    BACKUP.parent.mkdir(parents=True, exist_ok=True)
    if not BACKUP.exists():
        BACKUP.write_bytes(TARGET.read_bytes())
    temp = TARGET.with_suffix('.csv.tmp')
    with temp.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for row in a:
            w.writerow({c: row[c] for c in FIELDS})
    temp.replace(TARGET)
    print(f'SYNC PASS: input audit aggiornato: {TARGET}')
    print(f'Originale conservato: {BACKUP}')
    print('Zero modifiche Gold / Neo4j / Week2–4')

if __name__ == '__main__':
    run()
