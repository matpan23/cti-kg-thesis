"""Week 5: audit G09/G11 raw outputs, safe relation recovery, verified event IDs.

Offline; no Azure, Neo4j or mutation of frozen Week 2-4 data. Reuses the
already-tested G24 conservative evidence-scoped inspector without altering it.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

sys.dont_write_bytecode = True
from week5_g24_grounding_recovery import inspect_relation

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'outputs/week5/pilot3-raw-rootcause-v1'
ZIP = WORK / 'inputs/raw_g09_g11_original_week2.zip'
RESULTS = WORK / 'results'
PRIOR = ROOT / 'outputs/week5/pilot3-event-coverage-v1'
REPORTS = {
    'G09': 'CM:ca7fb7c0312305d20e41bff716082169ff5f5a01',
    'G11': 'AN:3de01836586fa9b94c0ab55e84ad715b2af4aa3c',
    'G24': 'AN:d3549e1f2aad3cadcae13a201f5291cc3d2eaec6',
}
BY_REPORT = {v:k for k,v in REPORTS.items()}
PREFIX='week5_raw_g09_g11/'
SRC_NAMES = [
    'grounding_r1_chunk_validation.csv', 'grounding_r1_entity_relations.csv',
    'grounding_r1_event_arguments.csv', 'grounding_r1_rejections.csv',
    'original_extraction_rejections.csv', 'raw_extractions.jsonl',
    'source_chunks.jsonl',
]


def sha(data:bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def csv_bytes(data:bytes) -> list[dict]:
    return list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))


def jsonl_bytes(data:bytes) -> list[dict]:
    return [json.loads(x) for x in data.decode('utf-8-sig').splitlines() if x.strip()]


def load_inputs() -> dict:
    if not ZIP.is_file():
        raise FileNotFoundError(f'Missing source ZIP: {ZIP}')
    with zipfile.ZipFile(ZIP) as z:
        receipt = json.loads(z.read(PREFIX+'receipt.json').decode('utf-8-sig'))
        for name in SRC_NAMES:
            data = z.read(PREFIX+name)
            if sha(data) != receipt['contained_sha256'][name]:
                raise ValueError('Input SHA mismatch: '+name)
        records = {n: z.read(PREFIX+n) for n in SRC_NAMES}
    raw = jsonl_bytes(records['raw_extractions.jsonl'])
    chunks = jsonl_bytes(records['source_chunks.jsonl'])
    if len(raw)!=10 or len(chunks)!=10:
        raise ValueError('Expected exactly 10 raw extractions and 10 source chunks.')
    chunkmap = {c['chunk_id']:c for c in chunks}
    rawmap={r['chunk_id']:r for r in raw}
    if len(chunkmap)!=10 or len(rawmap)!=10 or set(chunkmap)!=set(rawmap):
        raise ValueError('Duplicate/missing chunk IDs.')
    for r in raw:
        c=chunkmap[r['chunk_id']]
        if c['report_id']!=r['report_id'] or c['report_id'] not in (REPORTS['G09'],REPORTS['G11']):
            raise ValueError('Report mismatch.')
        if len(c['text'])!=int(c['end_char_exclusive'])-int(c['start_char']):
            raise ValueError('Chunk character length/offset mismatch.')
        if sha(c['text'].encode('utf-8'))!=c['chunk_sha256'] or c['chunk_sha256']!=r['chunk_sha256']:
            raise ValueError('Immutable chunk text SHA mismatch: '+c['chunk_id'])
        if int(r['chunk_start_absolute'])!=int(c['start_char']) or int(r['chunk_end_absolute'])!=int(c['end_char_exclusive']):
            raise ValueError('Raw chunk offset mismatch.')
    for rid in (REPORTS['G09'],REPORTS['G11']):
        if sum(c['report_id']==rid for c in chunks)!=5:
            raise ValueError('Expected five chunks per source report.')
    tables = {n:csv_bytes(records[n]) for n in SRC_NAMES if n.endswith('.csv')}
    frozen_neo=csv_bytes((PRIOR/'inputs/model_neo4j_pilot3_frozen.csv').read_bytes())
    old_frames=csv_bytes((PRIOR/'results/event_frames_41.csv').read_bytes())
    unmatched_gold=csv_bytes((PRIOR/'results/unmatched_gold_149.csv').read_bytes())
    scores=json.loads((PRIOR/'inputs/scores_after_human_pair_review_frozen.json').read_text(encoding='utf-8-sig'))
    if len(frozen_neo)!=74 or len(old_frames)!=41 or len(unmatched_gold)!=149:
        raise ValueError('Frozen Week5 coverage inputs have unexpected counts.')
    if scores['gate4']!='NOT_ASSESSED' or scores['scores']['baseline_original_17']['tp']!=10 or scores['scores']['improved_29']['tp']!=20:
        raise ValueError('Frozen adjudicated score changed.')
    return dict(raw=raw, chunks=chunks, rawmap=rawmap, chunkmap=chunkmap, tables=tables,
                frozen_neo=frozen_neo, old_frames=old_frames, unmatched_gold=unmatched_gold,
                scores=scores, source_sha256=sha(ZIP.read_bytes()))


def source_units(chunk:dict) -> dict[str,tuple[int,int,str]]:
    """Original source line offsets: no character normalization, no broad-window repair."""
    units={}
    pos=0
    for idx,line in enumerate(chunk['text'].splitlines(keepends=True),1):
        units[f'U{idx:03d}']=(int(chunk['start_char'])+pos, int(chunk['start_char'])+pos+len(line),line)
        pos+=len(line)
    if pos !=len(chunk['text']):raise ValueError('Unit reconstruction is not lossless.')
    return units


def overlap(a:int,b:int,c:int,d:int) -> bool:
    return a<d and c<b


def build_relation_audit(inp:dict):
    rejections=inp['tables']['grounding_r1_rejections.csv']
    original=inp['tables']['original_extraction_rejections.csv']
    rejmap={(r['chunk_id'],r['item_kind'],r['local_id']):r['reason'] for r in rejections}
    origmap={(r['chunk_id'],r['item_kind'],r['local_id']):r['reason'] for r in original}
    if len(rejmap)!=64 or len(rejections)!=64 or len(origmap)!=109 or len(original)!=109:
        raise ValueError('Frozen original/grounding rejection counts differ.')
    grounded=inp['tables']['grounding_r1_entity_relations.csv']
    acceptmap={(r['chunk_id'],r['local_id']):r for r in grounded}
    if len(acceptmap)!=17 or len(grounded)!=17:
        raise ValueError('Expected 17 accepted G09/G11 entity relations.')
    rows=[]; candidates=[]; unresolved=[]
    by_report=defaultdict(Counter)
    for raw in sorted(inp['raw'],key=lambda r:(BY_REPORT[r['report_id']],r['chunk_index'])):
        chunk=inp['chunkmap'][raw['chunk_id']]
        entities={e['local_id']:e for e in raw['parsed']['entities']}
        for rel in raw['parsed']['entity_relations']:
            key=(raw['chunk_id'],rel['local_id'])
            rkey=(raw['chunk_id'],'entity_relation',rel['local_id'])
            rejer=rejmap.get(rkey,'')
            was_accepted=key in acceptmap
            if was_accepted==(rkey in rejmap):
                raise ValueError('Accepted and rejected source relations inconsistent: '+str(key))
            decision='ACCEPTED_ORIGINAL'
            if rejer:
                decision='REJECTED_ENDPOINT' if 'was not accepted' in rejer else ('REJECTED_EVIDENCE_CLOSURE' if 'closure' in rejer else 'REJECTED_OTHER')
            res=inspect_relation(raw,chunk,rel)
            if res['decision']=='STRUCTURAL_CANDIDATE_REVIEW_REQUIRED' and not was_accepted:
                recovery='STRUCTURAL_CANDIDATE_REVIEW_REQUIRED'
            elif not was_accepted:
                recovery=res['decision']
            else:
                recovery='ALREADY_ACCEPTED_ORIGINAL'
            source_err=[]
            for loc in (rel['subject_entity_local_id'],rel['object_entity_local_id']):
                er=rejmap.get((raw['chunk_id'],'entity',loc),'')
                if er:source_err.append(f'{loc}: {er}')
            row={
                'report':BY_REPORT[raw['report_id']], 'chunk_id':raw['chunk_id'],
                'relation_local_id':rel['local_id'], 'subject_local_id':rel['subject_entity_local_id'],
                'subject_surface':entities[rel['subject_entity_local_id']]['surface_form'],
                'predicate':rel['relation_label'],
                'object_local_id':rel['object_entity_local_id'],
                'object_surface':entities[rel['object_entity_local_id']]['surface_form'],
                'cited_evidence_unit_ids':'|'.join(rel.get('evidence_unit_ids',[])),
                'original_validation_rejection':origmap.get(rkey,''),
                'grounding_status':decision,
                'grounding_rejection_reason':rejer,
                'endpoint_rejection_chain':' ; '.join(source_err),
                'recovery_status':recovery,
                'recovery_reason':res['reason'],
                'recovered_evidence_text':res['evidence_text'],
                'recovered_evidence_start':res['evidence_start'],
                'recovered_evidence_end':res['evidence_end'],
                'recovered_subject_start':res['subject_start'],
                'recovered_object_start':res['object_start'],
                'evidence_extra_units':res['evidence_extra_units'],
                'WARNING':'Structural grounding is NOT semantic correctness and NOT a Gold match.',
            }
            rows.append(row)
            by_report[row['report']]['proposed']+=1
            by_report[row['report']]['accepted' if was_accepted else 'rejected']+=1
            if rejer:
                by_report[row['report']][decision]+=1
                if recovery=='STRUCTURAL_CANDIDATE_REVIEW_REQUIRED':
                    candidates.append({**row,'reviewer_decision':'PENDING','reviewer_reason':'','reviewer_identifier':''})
                    by_report[row['report']]['candidates']+=1
                else:
                    unresolved.append(row)
                    by_report[row['report']]['unresolved']+=1
    if len(rows)!=45 or len(candidates)!=12 or len(unresolved)!=16:
        raise ValueError(f'Unexpected relation/recovery counts: {len(rows)}, {len(candidates)}, {len(unresolved)}')
    expected={'G09':{'proposed':10,'accepted':2,'rejected':8,'REJECTED_ENDPOINT':5,'REJECTED_EVIDENCE_CLOSURE':3,'candidates':2,'unresolved':6},
              'G11':{'proposed':35,'accepted':15,'rejected':20,'REJECTED_ENDPOINT':15,'REJECTED_EVIDENCE_CLOSURE':5,'candidates':10,'unresolved':10}}
    for report,counts in expected.items():
        for k,v in counts.items():
            if by_report[report][k]!=v:raise ValueError(f'Unexpected {report} {k}: {by_report[report][k]}')
    return rows,candidates,unresolved,{r:dict(c) for r,c in by_report.items()}


def build_verified_events(inp:dict):
    source=inp['tables']['grounding_r1_event_arguments.csv']
    if len(source)!=53:raise ValueError('Expected 53 grounded G09/G11 event arguments.')
    neoarg={r['assertion_id']:r for r in inp['frozen_neo'] if r['assertion_kind']=='EVENT_ARGUMENT'}
    if len(neoarg)!=57:raise ValueError('Expected 57 original Neo4j event arguments.')
    source_ids=set(); groups=defaultdict(list)
    for a in source:
        key=a['chunk_id']+'::EVENT_ARGUMENT::'+a['local_id']
        if key in source_ids or key not in neoarg:raise ValueError('Event assertion missing/duplicate from Neo4j: '+key)
        source_ids.add(key); nm=neoarg[key]
        for nf,af in [('predicate','role_label'),('subject_surface','event_trigger_surface'),
                      ('object_surface','argument_surface'),('evidence_start_char','evidence_absolute_start_char'),
                      ('evidence_end_char_exclusive','evidence_absolute_end_char_exclusive'),
                      ('evidence_text','evidence_text_original')]:
            if nm[nf]!=a[af]:raise ValueError(f'Neo4j does not match grounded event {key}: {nf}')
        raw=inp['rawmap'][a['chunk_id']]
        events=[e for e in raw['parsed']['events'] if e['local_id']==a['event_local_id']]
        if len(events)!=1 or ' '.join(events[0]['trigger_surface'].split()) != ' '.join(a['event_trigger_surface'].split()):
            raise ValueError('Unable to verify event local ID/trigger: '+key)
        groups[(a['report_id'],a['chunk_id'],a['event_local_id'])].append(a)
    if len(groups)!=40:raise ValueError(f'Expected 40 verified original G09/G11 event groups, not {len(groups)}')
    out=[]; i_by_report=Counter()
    for (report_id,chunk_id,ev_id),args in sorted(groups.items(),key=lambda kv:(BY_REPORT[kv[0][0]],kv[0][1],int(kv[0][2][2:]))):
        rep=BY_REPORT[report_id]
        i_by_report[rep]+=1
        raw=inp['rawmap'][chunk_id]
        ev=next(e for e in raw['parsed']['events'] if e['local_id']==ev_id)
        chunk=inp['chunkmap'][chunk_id]
        start=min(int(x['evidence_absolute_start_char']) for x in args)
        end=max(int(x['evidence_absolute_end_char_exclusive']) for x in args)
        a0=int(chunk['start_char']);b0=int(chunk['end_char_exclusive'])
        if not(a0<=start<end<=b0):raise ValueError('Event evidence outside chunk')
        evidence=chunk['text'][start-a0:end-a0]
        out.append(dict(
            frame_id=f'{rep}-VEF{i_by_report[rep]:04d}',report=rep,chunk_id=chunk_id,
            event_local_id_verified=ev_id,event_type_model=ev['event_type'],
            event_trigger_model=ev['trigger_surface'],
            event_trigger_grounded=args[0]['event_trigger_surface'],
            number_of_arguments=len(args),
            distinct_role_count=len({a['role_label'] for a in args}),
            roles_and_entities=' | '.join(f'{a["role_label"]}={a["argument_surface"]}' for a in args),
            model_assertion_ids=' | '.join(a['chunk_id']+'::EVENT_ARGUMENT::'+a['local_id'] for a in args),
            evidence_start_absolute=start,evidence_end_absolute=end,
            original_evidence_text=evidence,
            evidence_scope='GROUNDED_ORIGINAL_TEXT',
            reviewer_decision='UNREVIEWED',reviewer_reason='',reviewer_identifier='',
            WARNING='Event roles are not entity relations; do not infer a Gold triple automatically.'
        ))
    for frame in inp['old_frames']:
        if frame['report']!='G24':continue
        if frame['frame_identity_basis']!='RAW_LOCAL_EVENT_ID' or not frame['local_event_id_if_verified']:
            raise ValueError('G24 frames not verified in old audit')
        ids=[i.strip() for i in frame['model_assertion_ids'].split(' | ')]
        if not all(i in neoarg for i in ids):raise ValueError('G24 missing original event assertion')
        out.append(dict(
            frame_id=frame['frame_id'].replace('G24-EF','G24-VEF'),report='G24',
            chunk_id=frame['chunk_id'],event_local_id_verified=frame['local_event_id_if_verified'],
            event_type_model='ORIGINAL_RAW_VERIFIED_IN_PREVIOUS_G24_AUDIT',
            event_trigger_model=frame['trigger_surface'],event_trigger_grounded=frame['trigger_surface'],
            number_of_arguments=len(ids),distinct_role_count=len({neoarg[i]['predicate'] for i in ids}),
            roles_and_entities=frame['arguments_roles_and_entities'],model_assertion_ids=' | '.join(ids),
            evidence_start_absolute=frame['evidence_absolute_start_char'],
            evidence_end_absolute=frame['evidence_absolute_end_char_exclusive'],
            original_evidence_text=frame['evidence_text_original'],
            evidence_scope='G24_EVIDENCE_VERIFIED_IN_PREVIOUS_AUDIT',
            reviewer_decision='UNREVIEWED',reviewer_reason='',reviewer_identifier='',
            WARNING='Event roles are not entity relations; do not infer a Gold triple automatically.'
        ))
    if len(out)!=42 or Counter(r['report'] for r in out)!=Counter({'G09':19,'G11':21,'G24':2}):
        raise ValueError('Verified event count did not resolve to 42.')
    assigned={}
    for row in out:
        for assertion in row['model_assertion_ids'].split(' | '):
            if assertion in assigned:raise ValueError('Event assertion appears in multiple frames')
            assigned[assertion]=row['frame_id']
    if set(assigned)!=set(neoarg):raise ValueError('Verified event frames do not cover the 57 original arguments.')
    mapping=[]
    for old in inp['old_frames']:
        ids=[i.strip() for i in old['model_assertion_ids'].split(' | ')]
        target_ids=sorted({assigned[x] for x in ids})
        mapping.append(dict(old_frame_id=old['frame_id'],report=old['report'],
                            old_identity_basis=old['frame_identity_basis'],
                            verified_frame_ids='|'.join(target_ids),verified_group_count=len(target_ids),
                            CHANGE='SPLIT_REQUIRED' if len(target_ids)>1 else 'ONE_TO_ONE',
                            source_argument_ids=old['model_assertion_ids']))
    split=[m for m in mapping if m['CHANGE']=='SPLIT_REQUIRED']
    if len(split)!=1 or split[0]['report']!='G11':
        raise ValueError('Expected precisely one heuristic group requiring split.')
    return out,mapping,split[0]


def build_gold_triage(inp:dict, audit:list[dict]) -> list[dict]:
    raw_by_key={(r['chunk_id'],r['relation_local_id']):r for r in audit}
    orig_rel=[]
    for raw in inp['raw']:
        chunk=inp['chunkmap'][raw['chunk_id']]
        units=source_units(chunk)
        for rel in raw['parsed']['entity_relations']:
            cited=[units[x] for x in rel.get('evidence_unit_ids',[]) if x in units]
            rr=raw_by_key[(raw['chunk_id'],rel['local_id'])]
            orig_rel.append((rr,cited))
    events=inp['tables']['grounding_r1_event_arguments.csv']
    final=[]
    for g in inp['unmatched_gold']:
        if g['report'] not in ('G09','G11'):continue
        gs=int(g['gold_evidence_start_char']);ge=int(g['gold_evidence_end_char_exclusive'])
        rep=g['report']
        relhits=[]
        for rr,units in orig_rel:
            if rr['report']!=rep:continue
            if any(overlap(gs,ge,s,e) for s,e,_ in units):
                relhits.append(rr)
        eventhits=[a for a in events if BY_REPORT[a['report_id']]==rep and overlap(gs,ge,int(a['evidence_absolute_start_char']),int(a['evidence_absolute_end_char_exclusive']))]
        reasons=Counter(r['grounding_status'] for r in relhits)
        row={
            'report':rep,'gold_relation_candidate_id':g['gold_relation_candidate_id'],
            'gold_assertion_index':g['gold_assertion_index'],
            'subject_surface':g['subject_surface'],'predicate':g['predicate'],
            'object_surface':g['object_surface'],
            'gold_evidence_text_original':g['gold_evidence_text_original'],
            'proposed_entity_relations_with_cited_unit_evidence_overlap':len(relhits),
            'accepted_entity_relations_with_overlap':reasons['ACCEPTED_ORIGINAL'],
            'rejected_endpoint_entity_relations_with_overlap':reasons['REJECTED_ENDPOINT'],
            'rejected_evidence_closure_entity_relations_with_overlap':reasons['REJECTED_EVIDENCE_CLOSURE'],
            'proposed_entity_relation_ids_with_overlap':' | '.join(r['chunk_id']+'::'+r['relation_local_id'] for r in relhits),
            'accepted_event_arguments_with_evidence_overlap':len(eventhits),
            'event_assertion_ids_with_overlap':' | '.join(a['chunk_id']+'::EVENT_ARGUMENT::'+a['local_id'] for a in eventhits),
            'root_cause_decision':'UNREVIEWED','reviewer_identifier':'','reviewer_reason':'',
            'WARNING':'Mechanical text-unit overlap only; NOT proof of equal facts or a causal diagnosis.'
        }
        final.append(row)
    if len(final)!=72 or Counter(r['report'] for r in final)!=Counter({'G09':24,'G11':48}):
        raise ValueError('Unexpected unmatched Gold G09/G11 count.')
    return final


def analyze() -> tuple[dict,dict[str,list[dict]]]:
    inp=load_inputs()
    audit,candidates,unresolved,byrep=build_relation_audit(inp)
    frames,mapping,split=build_verified_events(inp)
    triage=build_gold_triage(inp,audit)
    events=inp['tables']['grounding_r1_event_arguments.csv']
    summary={
        'version':'week5-pilot3-raw-rootcause-v1',
        'source_zip_sha256':inp['source_sha256'],
        'source_chunks':10, 'reports':{'G09':5,'G11':5},
        'raw_entity_relations_proposed':45,
        'entity_relations_grounded_original':17,
        'entity_relations_grounding_rejected':28,
        'original_extraction_rejections_all_item_kinds':109,
        'grounding_rejections_all_item_kinds':64,
        'grounding_rejected_endpoint':20,
        'grounding_rejected_evidence_closure':8,
        'structural_candidates_to_review':12,
        'rejected_still_unresolved':16,
        'by_report':byrep,
        'original_event_arguments_g09_g11':len(events),
        'neo4j_event_arguments_all_three_reports':57,
        'previous_heuristic_frames':41,
        'verified_frames':42,
        'verified_frames_by_report':dict(Counter(r['report'] for r in frames)),
        'old_frames_requiring_split':1,
        'split_details':split,
        'unmatched_gold_g09_g11':len(triage),
        'frozen_scores_unchanged':{
            'baseline_17_f1':inp['scores']['scores']['baseline_original_17']['f1'],
            'improved_29_f1':inp['scores']['scores']['improved_29']['f1'],
        },
        'gate4':'NOT_ASSESSED',
        'semantic_true_positives_automatically_added':0,
        'no_azure':True,'no_neo4j_write':True,
        'warnings':[
            '12 recovered relations pass conservative structure checks only; human review required.',
            'Overlap with a Gold evidence span does not establish a matching fact.',
            'Verified event identity does not turn an event argument into a binary relation.',
            'Only 3/25 frozen selection reports have definitive Gold; Gate4 is not evaluated.',
        ],
    }
    rows={
        'raw_entity_relations_45.csv':audit,
        'rejected_entity_relations_28.csv':[r for r in audit if r['grounding_status']!='ACCEPTED_ORIGINAL'],
        'recovered_structural_candidates_12.csv':candidates,
        'human_review_template_12.csv':candidates,
        'unresolved_relations_16.csv':unresolved,
        'verified_event_frames_42.csv':frames,
        'old_to_verified_event_frames_41.csv':mapping,
        'unmatched_gold_g09_g11_72.csv':triage,
    }
    return summary,rows


def csv_content(rows:list[dict]) -> bytes:
    if not rows:raise ValueError('Cannot export empty CSV.')
    s=io.StringIO(newline='')
    writer=csv.DictWriter(s,fieldnames=list(rows[0]),lineterminator='\n')
    writer.writeheader();writer.writerows(rows)
    return ('\ufeff'+s.getvalue()).encode('utf-8')


def json_content(obj:dict)->bytes:
    return (json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode('utf-8')


def write_once(path:Path,content:bytes):
    if path.exists():
        if path.read_bytes()!=content:
            raise ValueError('Refusing to overwrite existing modified output: '+str(path))
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(content)


def export(summary:dict,rows:dict[str,list[dict]]):
    prepared={RESULTS/name:csv_content(data) for name,data in rows.items()}
    prepared[RESULTS/'rootcause_summary.json']=json_content(summary)
    manifest={name.name:sha(blob) for name,blob in prepared.items()}
    prepared[RESULTS/'results_sha256.json']=json_content(manifest)
    # Precheck all paths, to avoid partial export when an existing file was edited.
    for path,content in prepared.items():
        if path.exists() and path.read_bytes()!=content:
            raise ValueError('An existing edited result would be overwritten: '+str(path))
    for path,content in prepared.items():write_once(path,content)
    return len(prepared)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    x=ap.add_mutually_exclusive_group(required=True)
    x.add_argument('--check-only',action='store_true')
    x.add_argument('--run',action='store_true')
    args=ap.parse_args()
    summary,rows=analyze()
    print('INPUT PASS: 10 source chunks; SHA-256 + absolute offsets verified; 53 grounded G09/G11 event arguments match Neo4j')
    print('ROOT CAUSE: proposed=45 | accepted=17 | rejected=28 (20 endpoints, 8 evidence closure)')
    print('RECOVERY: 12 STRUCTURAL CANDIDATES TO REVIEW | 16 unresolved | no semantic true positives assigned')
    print('EVENT IDENTITY: 41 heuristic frames -> 42 verified (G09=19, G11=21, G24=2); G11 EV1/EV4 split')
    print('UNMATCHED GOLD G09/G11: 72; evidence-overlap hints only')
    print('F1 unchanged: 0.1075 original / 0.2020 G24 experiment; Gate4=NOT_ASSESSED')
    if args.check_only:
        print('CHECK-ONLY PASS: zero writes, no Azure/Neo4j')
    else:
        count=export(summary,rows)
        print(f'EXPORT PASS: {count} result files in {RESULTS}')
        print('NO GOLD/PREDICTION MUTATION / NO F1 RECOMPUTATION / NO AZURE / NO NEO4J')

if __name__=='__main__':main()
