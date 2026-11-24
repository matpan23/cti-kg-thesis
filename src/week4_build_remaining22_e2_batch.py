from __future__ import annotations
import argparse, copy, json, re, shutil, zipfile
from pathlib import Path

PROTOCOL='week4-schemafree-annotation-v1.2'
REPORTS_DEFAULT=['G02','G05','G08','G18','G22','G23']


def load(p: Path):
    return json.loads(p.read_text(encoding='utf-8'))

def dump(p: Path, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')

def mc_num(cid: str) -> int:
    m=re.search(r'-MC(\d+)$', cid or '')
    return int(m.group(1)) if m else 0

def validate_e1(d: dict, who: str, fn: str):
    req=['protocol_id','annotator_id','mentions','new_mention_proposals','entity_review_complete','relations']
    miss=[x for x in req if x not in d]
    if miss: raise ValueError(f'{who}/{fn}: missing top-level {miss}')
    if d['protocol_id'] != PROTOCOL: raise ValueError(f'{who}/{fn}: unexpected protocol_id {d["protocol_id"]}')
    if d['annotator_id'] != who: raise ValueError(f'{who}/{fn}: annotator_id={d["annotator_id"]!r}')
    if not d['entity_review_complete']: raise ValueError(f'{who}/{fn}: E1 entity_review_complete is not true')
    ids=set()
    for r in d['mentions']:
        cid=r.get('candidate_id')
        if not cid or cid in ids: raise ValueError(f'{who}/{fn}: invalid/duplicate candidate_id {cid!r}')
        ids.add(cid)
        if r.get('decision') not in ('PRESENT','ABSENT'):
            raise ValueError(f'{who}/{fn}: E1 decision invalid for {cid}: {r.get("decision")!r}')
    for p in d['new_mention_proposals']:
        for k in ('start_char','end_char_exclusive','surface'):
            if k not in p: raise ValueError(f'{who}/{fn}: proposal missing {k}')
        if int(p['end_char_exclusive']) <= int(p['start_char']):
            raise ValueError(f'{who}/{fn}: invalid proposal span')


def assert_same_universe(a: dict, b: dict, fn: str):
    for k in ('gold_set_id','guideline_version','candidate_universe_version','report_id','document_sha256','entity_candidate_universe_sha256'):
        if a.get(k) != b.get(k): raise ValueError(f'{fn}: A/B mismatch in {k}')
    ma={x['candidate_id']:(x['start_char'],x['end_char_exclusive'],x['surface'],x.get('proposal_source')) for x in a['mentions']}
    mb={x['candidate_id']:(x['start_char'],x['end_char_exclusive'],x['surface'],x.get('proposal_source')) for x in b['mentions']}
    if ma != mb: raise ValueError(f'{fn}: A/B original candidate universes differ')


def build_one(a: dict,b: dict,short_id: str):
    # Existing GLiNER (or pre-E2) spans are not valid additions: already judged in E1.
    existing={(int(x['start_char']), int(x['end_char_exclusive'])) for x in a['mentions']}
    union={}
    source_counts={'A':0,'B':0}
    duplicate_between_annotators=0
    overlap_existing=0
    for who,d in [('A',a),('B',b)]:
        seen_local=set()
        for p in d['new_mention_proposals']:
            span=(int(p['start_char']),int(p['end_char_exclusive']))
            surface=str(p['surface'])
            if span in seen_local: continue
            seen_local.add(span); source_counts[who]+=1
            if span in existing:
                overlap_existing += 1
                continue
            if span in union:
                duplicate_between_annotators += 1
                if union[span]['surface'] != surface:
                    raise ValueError(f'{short_id}: same exact span {span} has conflicting surfaces {union[span]["surface"]!r} vs {surface!r}')
            else:
                union[span]={'start_char':span[0],'end_char_exclusive':span[1],'surface':surface}

    maxnum=max([mc_num(x['candidate_id']) for x in a['mentions']] or [0])
    additions=[]
    for i,span in enumerate(sorted(union), start=maxnum+1):
        x=union[span]
        additions.append({
            'candidate_id':f'{short_id}-MC{i:04d}',
            'start_char':x['start_char'],
            'end_char_exclusive':x['end_char_exclusive'],
            'surface':x['surface'],
            'proposal_source':'HUMAN_ADDED',
            'decision':'',
            'notes':''
        })

    outs={}
    for who,d in [('A',a),('B',b)]:
        o=copy.deepcopy(d)
        o['mentions']=copy.deepcopy(d['mentions'])+copy.deepcopy(additions)
        o['new_mention_proposals']=[]  # anonymize provenance of who proposed what
        o['entity_review_complete']=False
        o['relation_review_complete']=False
        o['report_complete']=False
        o['relations']=[]
        outs[who]=o
    return outs, additions, {
        'report_short_id':short_id,
        'e1_proposals_A_unique_spans':source_counts['A'],
        'e1_proposals_B_unique_spans':source_counts['B'],
        'duplicates_between_A_B_by_exact_span':duplicate_between_annotators,
        'proposals_already_present_in_E1_universe_skipped':overlap_existing,
        'human_added_candidates_E2':len(additions)
    }


def instruction(who: str) -> str:
    return f'''E2 — MENTION AGGIUNTE — Annotatore {who}\n\nQuesta è la seconda fase dell'annotazione delle entità.\nIl file JSON contiene tutte le decisioni E1 già prese da te e una serie di nuovi candidati con proposal_source = HUMAN_ADDED.\n\nREGOLE:\n1. NON modificare nessuna decisione E1 già presente.\n2. Giudica SOLO le righe in mentions con proposal_source = HUMAN_ADDED e decision vuota.\n3. Per ciascuna inserisci esclusivamente PRESENT oppure ABSENT in decision.\n4. PRESENT = lo span indica una specifica entità nominata/identificabile nel testo secondo le stesse linee guida E1 v1.2.\n5. ABSENT = scaffolding, concetto generico, frammento/span non valido o elemento che non soddisfa le linee guida.\n6. Non aggiungere nuove mention in E2: new_mention_proposals deve restare vuoto.\n7. Non modificare candidate_id, start_char, end_char_exclusive, surface o proposal_source.\n8. notes è facoltativo.\n9. Al termine imposta entity_review_complete = true. relation_review_complete e report_complete restano false.\n10. Non compilare relations.\n\nIMPORTANTE: i candidati HUMAN_ADDED sono stati anonimizzati. Non cercare di dedurre quale annotatore li abbia proposti e non confrontarti con l'altro annotatore.\n\nRestituisci i JSON con gli stessi nomi dei file ricevuti.\n'''


def zipdir(zip_path: Path, src: Path):
    with zipfile.ZipFile(zip_path,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(src.rglob('*')):
            if p.is_file(): z.write(p,p.relative_to(src))


def main():
    ap=argparse.ArgumentParser()
    base=Path('outputs/week4/week4a/annotations/gold25_remaining22_v1_2/reviews')
    ap.add_argument('--a-l1',type=Path,default=base/'annotator_A/L1')
    ap.add_argument('--b-l1',type=Path,default=base/'annotator_B/L1')
    ap.add_argument('--a-e2',type=Path,default=base/'annotator_A/E2')
    ap.add_argument('--b-e2',type=Path,default=base/'annotator_B/E2')
    ap.add_argument('--package-dir',type=Path,default=Path('outputs/week4/week4a/annotations/gold25_remaining22_v1_2/packages/E2_batch_G02_G05_G08_G18_G22_G23'))
    ap.add_argument('--reports',nargs='*',default=REPORTS_DEFAULT)
    ap.add_argument('--force',action='store_true')
    args=ap.parse_args()

    for out in (args.a_e2,args.b_e2,args.package_dir):
        if out.exists() and any(out.iterdir()) and not args.force:
            raise SystemExit(f'Refusing to overwrite non-empty {out}; rerun with --force only if intentional.')
    if args.force:
        for out in (args.a_e2,args.b_e2,args.package_dir):
            if out.exists(): shutil.rmtree(out)

    args.a_e2.mkdir(parents=True,exist_ok=True);args.b_e2.mkdir(parents=True,exist_ok=True)
    pkgA=args.package_dir/'annotator_A'; pkgB=args.package_dir/'annotator_B'
    pkgA.mkdir(parents=True,exist_ok=True);pkgB.mkdir(parents=True,exist_ok=True)
    audit=[]; total=0
    for rid in args.reports:
        fn=f'{rid}_annotation.json'; pa=args.a_l1/fn;pb=args.b_l1/fn
        if not pa.exists() or not pb.exists(): raise SystemExit(f'Missing A/B L1 file for {rid}: {pa} / {pb}')
        A=load(pa);B=load(pb);validate_e1(A,'A',fn);validate_e1(B,'B',fn);assert_same_universe(A,B,fn)
        outs,adds,met=build_one(A,B,rid);audit.append(met);total+=len(adds)
        dump(args.a_e2/fn,outs['A']);dump(args.b_e2/fn,outs['B'])
        dump(pkgA/fn,outs['A']);dump(pkgB/fn,outs['B'])
    (pkgA/'E2_INSTRUCTIONS.txt').write_text(instruction('A'),encoding='utf-8')
    (pkgB/'E2_INSTRUCTIONS.txt').write_text(instruction('B'),encoding='utf-8')
    args.package_dir.mkdir(parents=True,exist_ok=True)
    dump(args.package_dir/'e2_build_metrics.json',{
        'protocol_id':PROTOCOL,'reports':args.reports,'n_reports':len(args.reports),
        'deduplication_rule':'exact span (start_char,end_char_exclusive) within report',
        'proposer_identity_exposed':False,'total_human_added_candidates_E2':total,'per_report':audit
    })
    zipdir(args.package_dir/'ANNOTATORE_A_E2.zip',pkgA)
    zipdir(args.package_dir/'ANNOTATORE_B_E2.zip',pkgB)
    print(f'PASS E2 BUILD | reports={len(args.reports)} | HUMAN_ADDED={total}')
    for m in audit:
        print(f"{m['report_short_id']} | A_props={m['e1_proposals_A_unique_spans']} | B_props={m['e1_proposals_B_unique_spans']} | dedup_AB={m['duplicates_between_A_B_by_exact_span']} | existing_skipped={m['proposals_already_present_in_E1_universe_skipped']} | E2={m['human_added_candidates_E2']}")
    print('A_E2:',args.a_e2.resolve())
    print('B_E2:',args.b_e2.resolve())
    print('PACKAGES:',args.package_dir.resolve())
    return 0
if __name__=='__main__': raise SystemExit(main())
