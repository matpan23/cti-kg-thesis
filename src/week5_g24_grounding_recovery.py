"""Week 5 – G24 evidence-scoped, conservative relation recovery (offline).

Uses immutable Week 2 raw model outputs and the original G24 report text.
NEVER changes Week 2/3 or Neo4j; outputs are review candidates, not predictions.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
sys.dont_write_bytecode = True  # check-only will not create source-tree __pycache__
from collections import Counter
from pathlib import Path

# Reuse original, frozen grounding rules for unit construction, normalization and
# evidence closure. This import has no side effects; main() is guarded upstream.
import week2_revalidate_v5_2_grounding_r1_generic as grounding

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'outputs/week5/g24-recovery-v1'
INPUTS = WORK / 'inputs'
RESULTS = WORK / 'results'
BASELINE = WORK / 'baseline_r1_replay'
G24_ID = 'AN:d3549e1f2aad3cadcae13a201f5291cc3d2eaec6'
MAX_CLOSURE_EXTRA = 2
MAX_ADJACENT_MENTION_EXPAND = 2
MAX_EVIDENCE_SELECTED_LINES = 12   # extra safety – prevent long concatenated evidence


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    with path.open('r', encoding='utf-8-sig') as fh:
        return [json.loads(line) for line in fh if line.strip()]


def read_csv(path: Path) -> list[dict]:
    with path.open('r', encoding='utf-8-sig', newline='') as fh:
        return list(csv.DictReader(fh))


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)


def check_inputs() -> tuple[list[dict], list[dict]]:
    manifest = json.loads((INPUTS/'input_manifest.json').read_text(encoding='utf-8'))
    assert manifest['report_id'] == G24_ID
    expected_validator = manifest['original_generic_grounding_sha256']
    validator = ROOT/'src/week2_revalidate_v5_2_grounding_r1_generic.py'
    if not validator.is_file() or digest(validator.read_bytes()) != expected_validator:
        raise RuntimeError('Frozen Week2 generic grounding source missing/changed: baseline replay cannot be trusted')
    for name, expected in manifest['inputs'].items():
        f = INPUTS/name
        if digest(f.read_bytes()) != expected:
            raise RuntimeError(f'Input hash mismatch: {f}; expected {expected}')
    raw = read_jsonl(INPUTS/'g24_raw_extractions.jsonl')
    text = (INPUTS/'g24_report_original.txt').read_text(encoding='utf-8-sig')
    if len(raw) != 7 or len({r['chunk_id'] for r in raw}) != 7:
        raise RuntimeError('Expected 7 unique G24 chunk responses')
    chunks = []
    for r in raw:
        if r['report_id'] != G24_ID:
            raise RuntimeError(f'Unexpected report_id: {r["report_id"]}')
        start = int(r['chunk_start_absolute'])
        end = int(r['chunk_end_absolute'])
        frag = text[start:end]
        if end <= start or digest(frag.encode('utf-8')) != r['chunk_sha256']:
            raise RuntimeError(f'Chunk SHA mismatch or invalid offsets: {r["chunk_id"]}')
        chunks.append(dict(
            report_id=r['report_id'],chunk_id=r['chunk_id'],
            chunk_index=r.get('chunk_index'),start_char=start,
            end_char_exclusive=end, chunk_sha256=r['chunk_sha256'], text=frag,
        ))
    reference_rows = read_csv(INPUTS/'g24_chunk_validation_reference.csv')
    if len(reference_rows) != 7 or sum(int(x['accepted_items']) for x in reference_rows) != 48:
        raise RuntimeError('Frozen reference chunk counts do not agree with G24 baseline')
    reference_rej = read_csv(INPUTS/'g24_grounding_rejections_reference.csv')
    if len(reference_rej) != 83:
        raise RuntimeError('Frozen reference rejection count is not 83')
    return raw, chunks


def unit_indices(ids: list[str], by_id: dict) -> set[int] | None:
    if not ids or len(ids) != len(set(ids)) or any(i not in by_id for i in ids):
        return None
    indexes = [by_id[i]['unit_index'] for i in ids]
    if indexes != sorted(indexes):
        return None
    return set(indexes)


def surface_hits(surface: str, text: str) -> list[tuple[int, int, str]]:
    """Exact, else whitespace, else PDF-ligature normalized; no fuzzy matching."""
    if not surface:
        return []
    hits = grounding.find_all(text, surface)
    if hits:
        return [(s, s + len(surface), 'EXACT') for s in hits]
    normalized, starts, ends = grounding.normalize_ws_with_map(text)
    needle = ' '.join(surface.split())
    hits = grounding.find_all(normalized, needle)
    if hits:
        return [(starts[s], ends[s + len(needle) - 1], 'WHITESPACE_NORMALIZED') for s in hits]
    normalized, starts, ends = grounding.compose_ws_after_char_map(text)
    needle = grounding.normalize_pdf_ligatures_and_ws_surface(surface)
    hits = grounding.find_all(normalized, needle)
    return [(starts[s], ends[s + len(needle) - 1], 'PDF_LIGATURE_AND_WHITESPACE_NORMALIZED')
            for s in hits] if needle else []


def candidates_for_endpoint(item: dict, surface_key: str, evidence_ids: list[str],
                            units: list[dict], by_id: dict, text: str) -> tuple[list[dict], str]:
    """Ground within model-cited mention units, scoped to assertion evidence.

    A candidate must intersect an originally cited mention unit AND an originally
    cited entity/event evidence unit. It cannot be taken from an arbitrary part
    of the report. To allow PDF line wrapping, try 1 adjacent line on either side.
    Noncontiguous IDs are treated as *multiple possible occurrences*, not one
    long artificial mention window.
    """
    mentioned = unit_indices(item.get('mention_unit_ids', []), by_id)
    item_evidence = unit_indices(item.get('evidence_unit_ids', []), by_id)
    assertion_evidence = unit_indices(evidence_ids, by_id)
    if mentioned is None or item_evidence is None or assertion_evidence is None:
        return [], 'INVALID_OR_UNSORTED_IDS'
    if not (mentioned & item_evidence):
        return [], 'NO_OVERLAP_MENTION_AND_ITEM_EVIDENCE'

    n = len(units)
    found: dict[tuple[int,int],dict] = {}
    for anchor in sorted(mentioned & item_evidence):
        # Endpoint anchored at the actually cited unit; permit ONLY adjacent
        # physical line for a phrase split by original PDF line wrapping.
        for left, right in ((0,0),(1,0),(0,1),(1,1)):
            a,b = anchor-left,anchor+right
            if not (1 <= a <= b <= n):
                continue
            window = text[units[a-1]['start']:units[b-1]['end']]
            for rs,re,mode in surface_hits(item[surface_key], window):
                s = units[a-1]['start'] + rs
                e = units[a-1]['start'] + re
                covering = {u['unit_index'] for u in grounding.units_covering_span(units,s,e)}
                # Cited actual mention unit plus item citation are mandatory.
                if not (covering & mentioned & item_evidence):
                    continue
                # At least one model-cited assertion evidence unit must directly
                # touch this span; no whole-chunk candidate retrieval.
                if not covering & assertion_evidence:
                    continue
                found[(s,e)] = {
                    'start':s,'end':e,'surface_text_original':text[s:e],
                    'match_mode': mode,'covered_units':[f'U{i:03d}' for i in sorted(covering)],
                    'source_mention_unit_ids':item.get('mention_unit_ids', []),
                }
    return sorted(found.values(), key=lambda x:(x['start'],x['end'])), ('OK' if found else 'NO_EVIDENCE_SCOPED_MATCH')


def inspect_relation(raw: dict, chunk: dict, rel: dict) -> dict:
    """One candidate *only* if both endpoint spans are unique and evidence closes."""
    parsed = raw['parsed']
    ent = {e['local_id']:e for e in parsed.get('entities',[])}
    units = grounding.make_units(chunk['text'])
    by_id = {u['unit_id']:u for u in units}
    base = {
        'report_id':raw['report_id'],'chunk_id':raw['chunk_id'],
        'local_id':rel['local_id'], 'subject_local_id':rel['subject_entity_local_id'],
        'predicate':rel['relation_label'],'object_local_id':rel['object_entity_local_id'],
        'cited_evidence_unit_ids':'|'.join(rel.get('evidence_unit_ids',[])),
        'subject_surface':'','object_surface':'', 'subject_candidate_count':0,
        'object_candidate_count':0,'subject_start':'','subject_end':'',
        'object_start':'','object_end':'','evidence_start':'','evidence_end':'',
        'evidence_extra_units':'','evidence_text':'','decision':'', 'reason':'',
        'semantic_review':'PENDING',
    }
    si = ent.get(rel['subject_entity_local_id'])
    oi = ent.get(rel['object_entity_local_id'])
    if si is None or oi is None:
        base.update(decision='REJECT',reason='UNKNOWN_ENDPOINT_ID')
        return base
    base['subject_surface'] = si['surface_form'];base['object_surface']=oi['surface_form']
    selected, err = grounding.units_from_ids(rel.get('evidence_unit_ids',[]),by_id,
                                              'entity relation evidence_unit_ids',False)
    if err:
        base.update(decision='REJECT',reason=f'INVALID_ASSERTION_EVIDENCE: {err}')
        return base
    su,s_err = candidates_for_endpoint(si,'surface_form',rel['evidence_unit_ids'],units,by_id,chunk['text'])
    ob,o_err = candidates_for_endpoint(oi,'surface_form',rel['evidence_unit_ids'],units,by_id,chunk['text'])
    base['subject_candidate_count']=len(su);base['object_candidate_count']=len(ob)
    if len(su)!=1 or len(ob)!=1:
        decision = 'AMBIGUOUS' if len(su)>1 or len(ob)>1 else 'UNRESOLVED'
        base.update(decision=decision, reason=f'SUBJECT:{s_err}:{len(su)};OBJECT:{o_err}:{len(ob)}')
        return base
    s,o=su[0],ob[0]
    closure,err=grounding.resolve_assertion_evidence(
        rel['evidence_unit_ids'],by_id,units,
        [(s['start'],s['end']),(o['start'],o['end'])],
        chunk['text'],MAX_CLOSURE_EXTRA,'entity relation evidence_unit_ids')
    if err:
        base.update(decision='UNRESOLVED',reason=f'ASSERTION_EVIDENCE_CLOSURE: {err}')
        return base
    if closure['extra_unit_count'] > MAX_CLOSURE_EXTRA:
        raise AssertionError('closure bound was violated')
    if len(closure['resolved_unit_ids'])>MAX_EVIDENCE_SELECTED_LINES:
        base.update(decision='UNRESOLVED',reason='ASSERTION_EVIDENCE_TOO_LONG')
        return base
    a0=int(chunk['start_char'])
    base.update(
        decision='STRUCTURAL_CANDIDATE_REVIEW_REQUIRED',reason='UNIQUE_CITED_ENDPOINT_SPANS_AND_BOUNDED_EVIDENCE',
        subject_start=a0+s['start'],subject_end=a0+s['end'],
        object_start=a0+o['start'],object_end=a0+o['end'],
        evidence_start=a0+closure['start'],evidence_end=a0+closure['end'],
        evidence_extra_units=closure['extra_unit_count'],
        evidence_text=closure['text'],
    )
    # Strong invariants. This verifies lexical grounding, NOT semantic correctness.
    assert chunk['text'][s['start']:s['end']] == s['surface_text_original']
    assert chunk['text'][o['start']:o['end']] == o['surface_text_original']
    assert closure['text'] == chunk['text'][closure['start']:closure['end']]
    assert closure['start']<=s['start']<s['end']<=closure['end']
    assert closure['start']<=o['start']<o['end']<=closure['end']
    return base


def utf8_child_environment() -> dict[str, str]:
    """Ensure baseline subprocess prints Unicode even with Windows cp1252 console."""
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    return env


def baseline_replay(chunks: list[dict]) -> None:
    """Run the ORIGINAL grounding implementation via local Python, no Azure."""
    src=ROOT/'src/week2_revalidate_v5_2_grounding_r1_generic.py'
    config=ROOT/'configs/week5_g24_baseline_r1.yaml'
    if not src.is_file() or not config.is_file():
        raise RuntimeError('Original Week2 generic grounding source/config missing')
    # Outputs are confined to Week5; user supplied Week2 code is only executed.
    # The original validator prints PDF ligature characters in its JSON summary.
    # On Windows PowerShell, a captured child stdout may otherwise default to
    # cp1252, causing UnicodeEncodeError AFTER the baseline CSVs are written.
    # Set the child's I/O encoding without modifying frozen Week2 source code.
    proc=subprocess.run([sys.executable,str(src),'--config',str(config)],cwd=ROOT,
                        capture_output=True,encoding='utf-8',errors='replace',
                        env=utf8_child_environment())
    if proc.returncode!=0:
        raise RuntimeError('Original offline grounding failed:\n'+proc.stdout+'\n'+proc.stderr)
    orig_chunks=read_csv(BASELINE/'chunk_validation.csv')
    reference=read_csv(INPUTS/'g24_chunk_validation_reference.csv')
    if orig_chunks!=reference:
        raise RuntimeError('ORIGINAL BASELINE PARITY FAIL: chunk validation differs from frozen G24')
    orig_rejections=read_csv(BASELINE/'item_rejections.csv')
    ref_rejections=read_csv(INPUTS/'g24_grounding_rejections_reference.csv')
    if orig_rejections!=ref_rejections:
        raise RuntimeError('ORIGINAL BASELINE PARITY FAIL: exact rejection reasons differ from frozen G24')
    base_rel=read_csv(BASELINE/'entity_relations.csv')
    base_arg=read_csv(BASELINE/'event_arguments.csv')
    if len(base_rel)!=0 or len(base_arg)!=4:
        raise RuntimeError('Unexpected original relation and argument counts')


def generate_results(raw: list[dict], chunks: list[dict]) -> tuple[list[dict],dict]:
    by_id={c['chunk_id']:c for c in chunks}
    rows=[]
    for r in raw:
        for relation in r['parsed'].get('entity_relations', []):
            rows.append(inspect_relation(r,by_id[r['chunk_id']],relation))
    if len(rows)!=30:
        raise RuntimeError(f'Expected 30 proposed ENTITY_RELATION, got {len(rows)}')
    decisions=Counter(row['decision'] for row in rows)
    per_chunk=[]
    for c in chunks:
        part=[row for row in rows if row['chunk_id']==c['chunk_id']]
        per_chunk.append({'chunk_id':c['chunk_id'],'proposed':len(part),
                          'structural_candidates':sum(x['decision']=='STRUCTURAL_CANDIDATE_REVIEW_REQUIRED' for x in part),
                          'ambiguous':sum(x['decision']=='AMBIGUOUS' for x in part),
                          'unresolved':sum(x['decision']=='UNRESOLVED' for x in part),
                          'rejected':sum(x['decision']=='REJECT' for x in part)})
    summary={'experiment':'week5-g24-evidence-scoped-recovery-v1',
             'original_grounding_baseline':{'accepted_entities':29,'accepted_events':15,
                'accepted_entity_relations':0,'accepted_event_arguments':4,'rejections':83},
             'proposed_entity_relations':len(rows),
             'decision_counts':dict(decisions),'by_chunk':per_chunk,
             'label':'STRUCTURALLY_GROUNDED_CANDIDATES_NOT_GOLD_TRUE_POSITIVES',
             'strict':{'must_overlap_original_mention_citation':True,
                       'must_overlap_original_entity_evidence':True,
                       'must_overlap_original_assertion_evidence':True,
                       'max_assertion_endpoint_closure_extra_units':MAX_CLOSURE_EXTRA,
                       'max_evidence_lines':MAX_EVIDENCE_SELECTED_LINES,
                       'reject_ambiguous_endpoint_occurrences':True,
                       'no_fuzzy_matching':True,'semantic_validation_needed':True},
             'no_azure':True,'no_neo4j':True,'f1_not_evaluated':True}
    return rows,summary


FIELDS=['report_id','chunk_id','local_id','subject_local_id','subject_surface','predicate',
        'object_local_id','object_surface','cited_evidence_unit_ids',
        'subject_candidate_count','object_candidate_count','decision','reason',
        'subject_start','subject_end','object_start','object_end','evidence_start',
        'evidence_end','evidence_extra_units','evidence_text','semantic_review']


def write_results(rows:list[dict], summary:dict):
    RESULTS.mkdir(parents=True,exist_ok=True)
    write_csv(RESULTS/'all_proposed_entity_relations_30.csv',rows,FIELDS)
    write_csv(RESULTS/'structural_candidates_for_human_review.csv',
              [r for r in rows if r['decision']=='STRUCTURAL_CANDIDATE_REVIEW_REQUIRED'],FIELDS)
    write_csv(RESULTS/'unresolved_or_ambiguous.csv',
              [r for r in rows if r['decision']!='STRUCTURAL_CANDIDATE_REVIEW_REQUIRED'],FIELDS)
    write_csv(RESULTS/'per_chunk_summary.csv',summary['by_chunk'],
              ['chunk_id','proposed','structural_candidates','ambiguous','unresolved','rejected'])
    # One-time blank human review template. Never overwrite annotations on rerun.
    review_file = RESULTS/'human_review_template_14.csv'
    if not review_file.exists():
        review_fields=['report_id','chunk_id','local_id','subject_surface','predicate',
                       'object_surface','evidence_text','reviewer_decision',
                       'reviewer_reason','reviewer_identifier']
        review_rows=[{**row,'reviewer_decision':'','reviewer_reason':'','reviewer_identifier':''}
                     for row in rows if row['decision']=='STRUCTURAL_CANDIDATE_REVIEW_REQUIRED']
        write_csv(review_file,review_rows,review_fields)
    (RESULTS/'experiment_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    candidate=summary['decision_counts'].get('STRUCTURAL_CANDIDATE_REVIEW_REQUIRED',0)
    lines=[
      '# Week 5 – G24: conservatively grounded relation candidates',
      '',
      '## Risultati (diagnostica, NON metriche Gold)',
      '',
      f'- Week 2 frozen: **0/30 `ENTITY_RELATION`** accettate; 4 `EVENT_ARGUMENT` accettati.',
      f'- Nuovo esperimento offline: **{candidate}/30** relazioni sono *candidati strutturalmente localizzati*.',
      f'- Ambigue: **{summary["decision_counts"].get("AMBIGUOUS",0)}**; non risolte: **{summary["decision_counts"].get("UNRESOLVED",0)}**; invalide: **{summary["decision_counts"].get("REJECT",0)}**.',
      '',
      'Le nuove righe NON sono state importate nel grafo e NON sono automaticamente vere.',
      'Il Gold Standard NON viene letto da questo esperimento. Partial/strict F1 e Cancello 4 restano NON valutati.',
      '',
      '## Politica',
      '',
      '- Recupero solo dentro le linee citate dal modello per menzione, entità e asserzione.',
      '- Ricerca lessicale exact → whitespace → legature PDF, con offset sul testo originale.',
      '- Menzioni non contigue trattate come possibili occorrenze distinte, non come uno span unico.',
      '- Scarto se non c’è esattamente **un** match per ciascun endpoint nell’evidenza citata.',
      '- Evidenza originale contigua con chiusura bounded (max 2 nuove righe).',
      '- Un reviewer deve ancora verificare predicato, soggetto, oggetto, direzione e frase di supporto.',
      '',
      '## Output',
      '',
      '- `all_proposed_entity_relations_30.csv`: universo completo delle 30 proposte.',
      '- `structural_candidates_for_human_review.csv`: candidate localizzate, da approvare o respingere.',
      '- `unresolved_or_ambiguous.csv`: ragioni dei rifiuti residui.',
      '- `per_chunk_summary.csv`: diagnostica per ciascun chunk.',
      '- `human_review_template_14.csv`: YES/NO/UNCERTAIN + ragione; mai sovrascritto da `--run`.',
      '- `experiment_summary.json`: politiche e conteggi machine-readable.',
      '',
      'Nessun file nelle cartelle congelate `outputs/week2`, `outputs/week3`, `outputs/week4` è stato modificato.',
      ''
    ]
    (RESULTS/'README_results.md').write_text('\n'.join(lines),encoding='utf8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--check-only',action='store_true',help='Verify hashes/offsets only; no writes')
    group.add_argument('--run',action='store_true',help='Replay original grounding + generate experimental candidates')
    args=parser.parse_args()
    raw,chunks=check_inputs()
    print(f'INPUT PASS: report=G24 | raw_chunks={len(raw)} | SHA-256 and absolute offsets PASS')
    if args.check_only:
        print('CHECK-ONLY PASS: zero writes, zero Azure/Neo4j')
        return
    # Exactly these derived local input paths are written; frozen data untouched.
    chunkpath=INPUTS/'g24_chunks_verified.jsonl'
    with chunkpath.open('w',encoding='utf8',newline='\n') as f:
        for c in chunks:
            f.write(json.dumps(c,ensure_ascii=False)+'\n')
    baseline_replay(chunks)
    print('BASELINE PARITY PASS: 48 accepted, 83 identical rejection reasons; 0 ENTITY_RELATION, 4 EVENT_ARGUMENT')
    rows,summary=generate_results(raw,chunks)
    write_results(rows,summary)
    print('RECOVERY DIAGNOSTIC PASS: '+json.dumps(summary['decision_counts'],ensure_ascii=False))
    print(f'OUTPUTS: {RESULTS}')
    print('NO F1 CLAIMS / NO NEO4J / NO AZURE')


if __name__=='__main__':
    main()
