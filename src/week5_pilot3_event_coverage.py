#!/usr/bin/env python3
"""Week 5, pilot 3: offline EVENT_ARGUMENT/frame and unmatched-Gold diagnostic.

Conservative by design: signals and rankings are NOT semantic adjudications.
No Azure/Neo4j, no modifications to frozen inputs, no new F1 calculations.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'outputs' / 'week5' / 'pilot3-event-coverage-v1'
INP = BASE / 'inputs'
OUT = BASE / 'results'
REPORTS = {
    'G09': 'CM:ca7fb7c0312305d20e41bff716082169ff5f5a01',
    'G11': 'AN:3de01836586fa9b94c0ab55e84ad715b2af4aa3c',
    'G24': 'AN:d3549e1f2aad3cadcae13a201f5291cc3d2eaec6',
}
REVERSE_REPORTS = {v: k for k,v in REPORTS.items()}
FILES = {
    'model': 'model_neo4j_pilot3_frozen.csv',
    'gold': 'gold_relation_assertions_v1_2_frozen.csv',
    'entities': 'gold_entity_inventory_v1_2_frozen.csv',
    'pairs': 'pair_decisions_29_adjudicated_frozen.csv',
    'scores': 'scores_after_human_pair_review_frozen.json',
    'g24raw': 'g24_raw_extractions_v5_2_frozen.jsonl',
    'g24chunks': 'g24_chunks_verified_frozen.jsonl',
    'G09': 'G09_original.txt',
    'G11': 'G11_original.txt',
    'G24': 'G24_original.txt',
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_csv(data: bytes) -> list[dict]:
    return list(csv.DictReader(io.StringIO(data.decode('utf-8-sig')), strict=True))


def parse_jsonl(data: bytes) -> list[dict]:
    return [json.loads(line) for line in data.decode('utf-8-sig').splitlines() if line.strip()]


def normalize(s: str) -> str:
    return ' '.join(unicodedata.normalize('NFKC', s or '').casefold().split())


def exact_surface_equal(a: str, b: str) -> bool:
    return bool(a and b and normalize(a) == normalize(b))


def span_overlap(a: int, b: int, c: int, d: int) -> int:
    return max(0, min(b, d) - max(a, c))


def gold_key(r: dict) -> tuple[str,str,str]:
    return (r['report_id'], r['relation_candidate_id'], str(r['assertion_index']))


def make_units(text: str) -> dict[str,tuple[int,int]]:
    units = {}
    offset = 0
    for ix, part in enumerate(text.splitlines(keepends=True), 1):
        units[f'U{ix:03d}'] = (offset, offset + len(part))
        offset += len(part)
    if offset < len(text):
        units[f'U{len(units)+1:03d}'] = (offset, len(text))
        offset = len(text)
    assert offset == len(text)
    return units


def raw_evidence_span(raw: dict, chunk: dict, ids: list[str]) -> tuple[int,int] | None:
    if not ids:
        return None
    units = make_units(chunk['text'])
    if not all(x in units for x in ids):
        return None
    return (int(chunk['start_char']) + min(units[x][0] for x in ids),
            int(chunk['start_char']) + max(units[x][1] for x in ids))


def load_data() -> dict:
    manifest_file = INP / 'input_sha256_frozen.json'
    manifest = json.loads(manifest_file.read_text(encoding='utf-8'))
    if set(manifest) != set(FILES.values()):
        raise ValueError('Input manifest does not match the expected 10 files.')
    binaries = {}
    for _, filename in FILES.items():
        payload = (INP / filename).read_bytes()
        if digest(payload) != manifest[filename]:
            raise ValueError('Input SHA-256 mismatch: ' + filename)
        binaries[filename] = payload
    data = {k: binaries[v] for k,v in FILES.items()}
    out = {
        'model': parse_csv(data['model']),
        'gold': parse_csv(data['gold']),
        'entities': parse_csv(data['entities']),
        'pairs': parse_csv(data['pairs']),
        'scores': json.loads(data['scores'].decode('utf-8-sig')),
        'raw': parse_jsonl(data['g24raw']),
        'chunks': parse_jsonl(data['g24chunks']),
        'docs': {k:data[k].decode('utf-8-sig') for k in REPORTS},
        'hashes': manifest,
    }
    validate(out, data)
    return out


def validate(d: dict, binary: dict) -> None:
    assert len(d['model']) == 74 and len(d['gold']) == 169
    assert len(d['entities']) == 448 and len(d['pairs']) == 29
    assert len(d['raw']) == len(d['chunks']) == 7
    events = [r for r in d['model'] if r['assertion_kind']=='EVENT_ARGUMENT']
    ents = [r for r in d['model'] if r['assertion_kind']=='ENTITY_RELATION']
    assert len(events) == 57 and len(ents) == 17
    assert set(r['report_id'] for r in d['gold']) == set(REPORTS.values())
    assert len({gold_key(r) for r in d['gold']}) == 169
    assert d['scores']['review_file_sha256'] == digest(binary['pairs'])
    keys = {gold_key(r) for r in d['gold']}
    matched = []
    for p in d['pairs']:
        assert p['pair_decision'] in {'MATCH','NO_MATCH'}
        if p['pair_decision'] == 'MATCH':
            k = (REPORTS[p['report']], p['gold_relation_candidate_id'],p['gold_assertion_index'])
            assert k in keys
            matched.append(k)
        else:
            assert not p['gold_relation_candidate_id'] and not p['gold_assertion_index']
    assert len(matched) == len(set(matched)) == 20
    assert Counter(r['model_source'] for r in d['pairs']) == {'FROZEN_NEO4J_WEEK3':17,'OFFLINE_G24_RECOVERY_REVIEW_YES':12}
    for run, predicted, tp, fp, fn in [('baseline_original_17',17,10,7,159),('improved_29',29,20,9,149)]:
        s = d['scores']['scores'][run]
        assert (s['gold'],s['predictions'],s['tp'],s['fp'],s['fn']) == (169,predicted,tp,fp,fn)
        assert abs(s['f1'] - (2*tp/(2*tp+fp+fn))) < 1e-12
    for r in d['model']:
        report = REVERSE_REPORTS[r['report_id']]
        a,b = int(r['evidence_start_char']),int(r['evidence_end_char_exclusive'])
        if not d['docs'][report][a:b] == r['evidence_text']:
            raise ValueError('Model evidence mismatch ' + r['assertion_id'])
    for r in d['gold']:
        report = REVERSE_REPORTS[r['report_id']]
        a,b = int(r['evidence_start_char']),int(r['evidence_end_char_exclusive'])
        if not d['docs'][report][a:b] == r['evidence_text']:
            raise ValueError('Gold evidence mismatch '+r['relation_candidate_id'])
    chunks = {x['chunk_id']: x for x in d['chunks']}
    assert len(chunks) == 7
    for r in d['raw']:
        assert r['report_id'] == REPORTS['G24'] and r['chunk_id'] in chunks
        c = chunks[r['chunk_id']]
        assert digest(c['text'].encode('utf-8')) == r['chunk_sha256']
        assert d['docs']['G24'][int(c['start_char']):int(c['end_char_exclusive'])] == c['text']
    assert d['scores']['gate4'] == 'NOT_ASSESSED'


def event_arg_rows(d: dict) -> tuple[list[dict],list[dict]]:
    raw_by_chunk = {r['chunk_id']:r for r in d['raw']}
    event_rows = [r for r in d['model'] if r['assertion_kind'] == 'EVENT_ARGUMENT']
    grouped = defaultdict(list)
    for row in event_rows:
        rep = REVERSE_REPORTS[row['report_id']]
        local_arg = row['assertion_id'].rsplit('::',1)[-1]
        actual_event_id = ''
        if rep == 'G24':
            parsed = raw_by_chunk[row['chunk_id']]['parsed']['event_arguments']
            hits = [p for p in parsed if p['local_id'] == local_arg]
            if len(hits) != 1:
                raise ValueError('G24 frozen event argument ID not found in original LLM output: '+row['assertion_id'])
            actual_event_id = hits[0]['event_local_id']
            key = ('RAW_LOCAL_EVENT_ID',rep,row['chunk_id'],actual_event_id)
        else:
            key = ('HEURISTIC_TRIGGER_SAME_CHUNK',rep,row['chunk_id'],normalize(row['subject_surface']))
        grouped[key].append((row,actual_event_id))
    output_frames = []
    output_args = []
    for rep in ['G09','G11','G24']:
        groups = [(key,entries) for key,entries in grouped.items() if key[1] == rep]
        groups.sort(key=lambda x:(x[0][2],str(x[0][3])))
        for frame_num,(key,entries) in enumerate(groups,1):
            fid = f'{rep}-EF{frame_num:04d}'
            first = entries[0][0]
            a = min(int(r['evidence_start_char']) for r,_ in entries)
            b = max(int(r['evidence_end_char_exclusive']) for r,_ in entries)
            role_summary = ' | '.join(f"{r['predicate']}={r['object_surface']}" for r,_ in entries)
            output_frames.append({
                'frame_id': fid, 'report': rep,'chunk_id':first['chunk_id'],
                'trigger_surface': first['subject_surface'],
                'frame_identity_basis': key[0],
                'local_event_id_if_verified':entries[0][1],
                'argument_count':len(entries),
                'arguments_roles_and_entities':role_summary,
                'model_assertion_ids':' | '.join(r['assertion_id'] for r,_ in entries),
                'evidence_absolute_start_char':a,
                'evidence_absolute_end_char_exclusive':b,
                'evidence_text_original':d['docs'][rep][a:b],
                'interpretation_warning':'Grouping by identical trigger in same chunk is provisional; may conflate different events.' if key[0]=='HEURISTIC_TRIGGER_SAME_CHUNK' else 'Event ID from G24 original parsed LLM output; semantic mapping still unverified.'
            })
            for r,_ in entries:
                output_args.append({
                    'frame_id':fid,'report':rep,'chunk_id':r['chunk_id'],
                    'model_assertion_id':r['assertion_id'],
                    'event_trigger':r['subject_surface'],
                    'role_label':r['predicate'],
                    'argument_entity_surface':r['object_surface'],
                    'event_local_id_if_verified':entries[0][1],
                    'frame_identity_basis':key[0],
                    'evidence_absolute_start_char':r['evidence_start_char'],
                    'evidence_absolute_end_char_exclusive':r['evidence_end_char_exclusive'],
                    'evidence_text_original':r['evidence_text'],
                    'note':'An argument alone is not an entity-entity relation.'
                })
    assert len(output_args)==57
    assert len(output_frames)==41, len(output_frames)
    assert Counter(x['report'] for x in output_args)=={'G09':21,'G11':32,'G24':4}
    return output_frames,output_args


def gold_with_surfaces(d: dict) -> list[dict]:
    lookup = {(r['report_id'],r['candidate_id']): r['surface'] for r in d['entities']}
    out=[]
    for g in d['gold']:
        row=dict(g)
        row['subject_surface'] = lookup[(g['report_id'],g['subject_candidate_id'])]
        row['object_surface'] = lookup[(g['report_id'],g['object_candidate_id'])]
        out.append(row)
    return out


def make_frame_candidates(frames: list[dict], gold: list[dict], matched: set) -> tuple[list[dict],dict[str,list[dict]]]:
    scores=[]
    byframe={}
    for frame in frames:
        role_objects = [x.split('=',1)[1] for x in frame['arguments_roles_and_entities'].split(' | ') if '=' in x]
        rank=[]
        for g in gold:
            if REVERSE_REPORTS[g['report_id']] != frame['report']:
                continue
            eq_subject = any(exact_surface_equal(ob,g['subject_surface']) for ob in role_objects)
            eq_object = any(exact_surface_equal(ob,g['object_surface']) for ob in role_objects)
            ov=span_overlap(int(frame['evidence_absolute_start_char']),int(frame['evidence_absolute_end_char_exclusive']),int(g['evidence_start_char']),int(g['evidence_end_char_exclusive']))
            hits = int(eq_subject)+int(eq_object)
            # Retrieval hints only. A score is NOT probability of semantic equivalence.
            rank_score = 10*hits + (1 if ov else 0)
            if rank_score==0:
                continue
            rank.append((rank_score,ov,g,eq_subject,eq_object))
        rank.sort(key=lambda x:(-x[0],-x[1],x[2]['relation_candidate_id'],int(x[2]['assertion_index'])))
        byframe[frame['frame_id']] = []
        for ix,(rank_score,ov,g,subj,obj) in enumerate(rank[:3],1):
            already=gold_key(g) in matched
            item={
                'frame_id': frame['frame_id'],'report':frame['report'],'rank':ix,
                'gold_relation_candidate_id':g['relation_candidate_id'],
                'gold_assertion_index':g['assertion_index'],
                'gold_subject':g['subject_surface'],'gold_predicate':g['predicate'],'gold_object':g['object_surface'],
                'gold_assertion_status':g['assertion_status'],
                'gold_already_matched_in_20_pairs': 'YES' if already else 'NO',
                'exact_argument_matches_gold_subject':'YES' if subj else 'NO',
                'exact_argument_matches_gold_object':'YES' if obj else 'NO',
                'evidence_overlap_characters':ov,
                'retrieval_rank_score_not_semantic':rank_score,
                'gold_evidence':g['evidence_text'],
                'IMPORTANT':'Potential retrieval hint only. Never mark MATCH without reviewing full frame, direction, modality and Gold evidence.'
            }
            scores.append(item)
            byframe[frame['frame_id']].append(item)
    return scores,byframe


def raw_relation_spans(d: dict) -> list[dict]:
    chunks = {c['chunk_id']:c for c in d['chunks']}
    out=[]
    for raw in d['raw']:
        ch=chunks[raw['chunk_id']]
        entities={e['local_id']:e['surface_form'] for e in raw['parsed']['entities']}
        for r in raw['parsed']['entity_relations']:
            span=raw_evidence_span(raw,ch,r.get('evidence_unit_ids',[]))
            out.append({'chunk_id':raw['chunk_id'], 'local_id':r['local_id'],
                        'relation_label':r['relation_label'],
                        'subject':entities.get(r['subject_entity_local_id'],''),
                        'object':entities.get(r['object_entity_local_id'],''),
                        'span':span})
    assert len(out)==30
    return out


def unmatched_gold_diagnostic(d:dict, gold: list[dict], matched:set, event_rows:list[dict], raw_rels:list[dict]) -> list[dict]:
    out=[]
    for g in gold:
        if gold_key(g) in matched:
            continue
        rep=REVERSE_REPORTS[g['report_id']]
        a,b=int(g['evidence_start_char']),int(g['evidence_end_char_exclusive'])
        ev_overlap=[x for x in event_rows if x['report']==rep and span_overlap(a,b,int(x['evidence_absolute_start_char']),int(x['evidence_absolute_end_char_exclusive']))>0]
        rel_overlap=[r for r in raw_rels if r['span'] and span_overlap(a,b,*r['span'])>0] if rep=='G24' else []
        if rep!='G24':
            signal='RAW_EXTRACTION_NOT_INCLUDED_FOR_THIS_REPORT'
        elif rel_overlap:
            signal='RAW_ENTITY_RELATION_EVIDENCE_OVERLAP_ONLY'
        elif ev_overlap:
            signal='FROZEN_EVENT_ARGUMENT_EVIDENCE_OVERLAP_ONLY'
        else:
            signal='NO_OVERLAPPING_RELATION_EVIDENCE_IN_SAVED_G24_RAW'
        out.append({
            'report':rep,'gold_relation_candidate_id':g['relation_candidate_id'],
            'gold_assertion_index':g['assertion_index'],'subject_surface':g['subject_surface'],
            'predicate':g['predicate'],'object_surface':g['object_surface'],
            'gold_assertion_status':g['assertion_status'],
            'gold_evidence_start_char':a,'gold_evidence_end_char_exclusive':b,
            'gold_evidence_text_original':g['evidence_text'],
            'frozen_event_arguments_with_overlapping_evidence_count':len(ev_overlap),
            'overlapping_event_argument_ids':' | '.join(x['model_assertion_id'] for x in ev_overlap),
            'g24_raw_proposed_entity_relations_with_overlapping_evidence_count':len(rel_overlap) if rep=='G24' else 'NOT_AVAILABLE',
            'g24_raw_entity_relation_local_ids_with_overlap':' | '.join(r['chunk_id'].rsplit('::',1)[-1]+'/'+r['local_id'] for r in rel_overlap) if rep=='G24' else 'NOT_AVAILABLE',
            'mechanical_evidence_signal_NOT_CAUSE':signal,
            'root_cause_decision':'UNREVIEWED',
            'reviewer_identifier':'','reviewer_reason':'',
            'WARNING':'Evidence overlap alone does not prove the same fact; no automatic classification as LLM omission or grounding rejection.'
        })
    assert len(out)==149
    return out


def to_csv_bytes(rows:list[dict]) -> bytes:
    assert rows, 'CSV cannot be empty'
    stream=io.StringIO(newline='')
    writer=csv.DictWriter(stream,fieldnames=list(rows[0]),extrasaction='raise',lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return ('\ufeff'+stream.getvalue()).encode('utf-8')


def generate(d:dict) -> tuple[dict[str,bytes],dict]:
    gold=gold_with_surfaces(d)
    matched={(REPORTS[p['report']],p['gold_relation_candidate_id'],p['gold_assertion_index']) for p in d['pairs'] if p['pair_decision']=='MATCH'}
    frames,args=event_arg_rows(d)
    candidates,candidate_lookup=make_frame_candidates(frames,gold,matched)
    raw_rels=raw_relation_spans(d)
    misses=unmatched_gold_diagnostic(d,gold,matched,args,raw_rels)
    frame_review=[]
    for f in frames:
        hints=candidate_lookup[f['frame_id']]
        top=hints[0] if hints else None
        frame_review.append({
            'frame_id':f['frame_id'],'report':f['report'],'chunk_id':f['chunk_id'],
            'event_trigger':f['trigger_surface'],'frame_identity_basis':f['frame_identity_basis'],
            'roles_and_entities':f['arguments_roles_and_entities'],
            'argument_count':f['argument_count'],
            'event_evidence':f['evidence_text_original'],
            'suggested_gold_id_NOT_APPROVED':top['gold_relation_candidate_id'] if top else '',
            'suggested_gold_assertion_index_NOT_APPROVED':top['gold_assertion_index'] if top else '',
            'suggested_gold_already_in_20_matches':top['gold_already_matched_in_20_pairs'] if top else '',
            'frame_review_decision':'UNREVIEWED',
            'reviewed_gold_relation_candidate_id':'',
            'reviewed_gold_assertion_index':'',
            'reviewer_identifier':'','reviewer_reason':'',
            'WARNING':'An event frame is not automatically an entity relation; inspect all roles and the Gold sentence.'
        })
    details=Counter(r['report'] for r in args)
    status={
        'version':'week5-pilot3-event-coverage-v1',
        'evaluation_scope':'OFFLINE_DIAGNOSTIC_ONLY_NOT_NEW_F1',
        'original_gold_assertions':169,
        'reviewed_entity_relation_matches':20,
        'unmatched_gold_assertions':len(misses),
        'frozen_neo4j_event_arguments':len(args),
        'candidate_event_frames':len(frames),
        'frame_identity_verified_g24':sum(f['frame_identity_basis']=='RAW_LOCAL_EVENT_ID' for f in frames),
        'frame_identity_heuristic_other_reports':sum(f['frame_identity_basis']!='RAW_LOCAL_EVENT_ID' for f in frames),
        'raw_g24_entity_relation_proposals':len(raw_rels),
        'event_arguments_by_report':{k:details[k] for k in REPORTS},
        'missing_gold_by_report':{k:sum(r['report']==k for r in misses) for k in REPORTS},
        'unmatched_signal_counts':dict(sorted(Counter(x['mechanical_evidence_signal_NOT_CAUSE'] for x in misses).items())),
        'frozen_baseline_entity_relation_f1': d['scores']['scores']['baseline_original_17']['f1'],
        'frozen_improved_entity_relation_f1': d['scores']['scores']['improved_29']['f1'],
        'strict_typed':'NOT_EVALUATED',
        'partial_event_frame':'NOT_EVALUATED',
        'gate4':'NOT_ASSESSED',
        'user_review_is_required_for_semantic_and_causal_claims':True,
        'no_azure_no_neo4j':True,
        'input_sha256':d['hashes'],
    }
    docs = [
        '# Week 5 — Event frame and missing-Gold diagnosis (3-report pilot)',
        '',
        'Status: **diagnostic only**. No additional TP, no new F1, Gate4 NOT_ASSESSED.',
        '',
        f"- Frozen Gold: **169**; signed entity-relation matches **20**; unmatched Gold **{len(misses)}**.",
        f"- Original `EVENT_ARGUMENT`: **{len(args)}**; provisional/verified frames: **{len(frames)}**.",
        '- G09/G11 frames grouped by identical trigger and chunk: **heuristic**, not actual event IDs.',
        '- G24 frames use original LLM `event_local_id`: ID grouping verified, not semantic correctness.',
        '- Suggested Gold IDs are retrieval hints only. They can point to Gold already counted in the 20 entity-relation matches.',
        '- For G09/G11 original raw Week2 outputs are NOT in this package; causal assignment (extraction omission vs grounding rejection) cannot be made.',
        '- G24 raw extraction is available, but overlap of evidence does not imply equivalence or correctness.',
        '',
        'Files:',
        '- `event_arguments_57.csv`: every frozen role/argument, traceable by `assertion_id`.',
        '- `event_frames_41.csv`: grouped frames; `frame_identity_basis` distinguishes verified from heuristic.',
        '- `event_frame_gold_hints_top3.csv`: up to three Gold search hints per frame, never approved.',
        '- `event_frame_review_41.csv`: human review queue, initially UNREVIEWED; leave unmodified until instructed.',
        '- `unmatched_gold_149.csv`: Gold assertions without a signed match, with overlap diagnostics and optional cause review fields.',
        '- `summary.json`: auditable counts and explicit non-assessment declarations.',
        '',
        'Do not label a missing Gold relation as LLM omission based on these outputs alone.',
        'Do not add EVENT_ARGUMENT counts to 20 TP or put these events directly into the Week5 F1.',
        '',
        'Example: G11 event `used`, actor APT15, tool RemoteExec; the event frame may semantically express a Gold `uses` fact, but that Gold assertion already has an approved ENTITY_RELATION match. Double-counting it is prohibited.',
        '',
        'For an actual event-based evaluation, develop and freeze a frame-to-relation conversion/adjudication protocol and use independent Gold reports. Baselines must be evaluated under the same scope.',
        ''
    ]
    result={
        'event_arguments_57.csv':to_csv_bytes(args),
        'event_frames_41.csv':to_csv_bytes(frames),
        'event_frame_gold_hints_top3.csv':to_csv_bytes(candidates),
        'event_frame_review_41.csv':to_csv_bytes(frame_review),
        'unmatched_gold_149.csv':to_csv_bytes(misses),
        'summary.json':(json.dumps(status,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode('utf-8'),
        'DIAGNOSTIC_README.md':('\n'.join(docs)+'\n').encode('utf-8'),
    }
    manifests={name:digest(content) for name,content in result.items()}
    result['results_sha256.json']=(json.dumps(manifests,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode('utf-8')
    return result,status


def export_safe(output:dict[str,bytes]) -> None:
    # Preflight ALL files first; never write partially when a human-edited result exists.
    for name,payload in output.items():
        p=OUT/name
        if p.exists() and p.read_bytes()!=payload:
            raise RuntimeError('Refusing to overwrite an existing modified result: '+str(p))
    OUT.mkdir(parents=True,exist_ok=True)
    for name,payload in output.items():
        p=OUT/name
        if not p.exists():
            p.write_bytes(payload)


def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    x=ap.add_mutually_exclusive_group(required=True)
    x.add_argument('--check-only',action='store_true',help='Verify all inputs and compute diagnosis in memory; no writes')
    x.add_argument('--run',action='store_true',help='Write deterministic results, never overwrite edited reviews')
    ns=ap.parse_args(argv)
    d=load_data()
    output,summary=generate(d)
    print('INPUT PASS: Gold=169 | reviewed_pairs=29 | signed_matches=20 | 74 Neo4j assertions | SHA + evidence offsets PASS')
    print('DIAGNOSTIC: EVENT_ARGUMENT=57 | event_frames=41 | unmatched_gold=149 | raw_G24_relations=30')
    print('EXISTING F1: baseline={:.4f} | improved={:.4f} | Gate4=NOT_ASSESSED'.format(summary['frozen_baseline_entity_relation_f1'],summary['frozen_improved_entity_relation_f1']))
    if ns.check_only:
        print('CHECK-ONLY PASS: zero writes, zero Azure/Neo4j, no new semantic scores')
    else:
        export_safe(output)
        print('EXPORT PASS: '+str(OUT))
        print('NO AUTOMATIC EVENT TP / NO NEW F1 / NO NEO4J / NO AZURE')
    return 0


if __name__=='__main__':
    try:
        raise SystemExit(main())
    except (AssertionError,ValueError,KeyError,RuntimeError) as exc:
        print('DIAGNOSTIC FAILED: '+repr(exc),file=sys.stderr)
        raise SystemExit(1)
