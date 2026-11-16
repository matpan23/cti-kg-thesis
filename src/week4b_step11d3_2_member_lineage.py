"""Week 4b STEP 11D.3.2 - collega i 538 membri ai predicati raw per ID.
Non certifica provenance e non genera nuovi embedding o cluster.
Eseguire dalla root del progetto con .venv attivo.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

INPUT_ROOT = Path("outputs/week4/week4b/week4b-embedding-input-v1")
OUT_ROOT = Path("outputs/week4/week4b/week4b-member-lineage-v1")
REQ_PATHS = {
    "entity_relations": INPUT_ROOT / "embedding_requests_entity_relations_v1.csv",
    "event_arguments": INPUT_ROOT / "embedding_requests_event_arguments_v1.csv",
}
RAW_PATHS = {
    "entity_relations": INPUT_ROOT / "embedding_input_entity_relations_v1.csv",
    "event_arguments": INPUT_ROOT / "embedding_input_event_arguments_v1.csv",
}
PRIOR_CONTEXT_SUMMARY = Path("outputs/week4/week4b/week4b-context-bridge-v2/context_bridge_summary.csv")
MEMBER_CANDIDATES = [
    Path("outputs/week4/week4b/week4b-semantic-review-v1/review_members.csv"),
    Path("outputs/week4/week4b/week4b-semantic-audit-v1/members_review_template_538.csv"),
    Path("docs/week4b-step11c-review-members-snapshot-538.csv"),
]
EXPECTED_MEMBERS = 538
EXPECTED_GROUPS = 49


def find_root() -> Path:
    for root in (Path.cwd(), Path(__file__).resolve().parent.parent):
        if all((root / p).is_file() for p in REQ_PATHS.values()):
            return root.resolve()
    raise RuntimeError("Avviare dalla root del progetto: mancano i CSV embedding_requests_*_v1.csv")


def checksum(p: Path) -> str:
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def read_csv(path: Path):
    with path.open('r',encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        head=reader.fieldnames or []
        rows=list(reader)
    return head, rows


def require_columns(head, need, path):
    missing=set(need)-set(head)
    if missing: raise ValueError(f"{path}: colonne mancanti: {sorted(missing)}")


def parse_raw_ids(value: str) -> list[str]:
    value=(value or '').strip()
    if not value: return []
    if value.startswith('['):
        try:
            parsed=json.loads(value)
        except json.JSONDecodeError:
            raise ValueError('predicate_ids in formato JSON non valido')
        if not isinstance(parsed,list):
            raise ValueError('predicate_ids deve essere lista JSON')
        values=[str(x).strip() for x in parsed]
    else:
        values=[x.strip() for x in value.split(';')]
    return list(dict.fromkeys(x for x in values if x))


def valid_members(path: Path):
    head,rows=read_csv(path)
    if not {'embedding_request_id','candidate_group_id'}.issubset(head): return None
    if not ({'universe','scope'} & set(head)): return None
    return head,rows


def select_members(root: Path, explicit: str|None):
    if explicit:
        p=Path(explicit)
        if not p.is_absolute(): p=root / p
        if not p.is_file(): raise ValueError(f"File membri non trovato: {p}")
        m=valid_members(p)
        if not m: raise ValueError(f"File membri con schema non valido: {p}; serve embedding_request_id")
        return p,m[1]
    for rel in MEMBER_CANDIDATES:
        p=root/rel
        if p.is_file():
            m=valid_members(p)
            if m: return p,m[1]
    # Solo le cartelle della Week 4b, senza scansionare l'intero progetto.
    wk=root/'outputs/week4/week4b'
    if wk.is_dir():
        for name in ('review_members.csv','members_review_template_538.csv'):
            for p in sorted(wk.rglob(name)):
                m=valid_members(p)
                if m: return p,m[1]
    raise ValueError("Membri non trovati. Estrai lo ZIP completo o passa --members-csv con il percorso di review_members.csv")


def index_requests(rows, scope, path):
    index={}
    for i,row in enumerate(rows):
        key=row['embedding_request_id'].strip()
        if not key: raise ValueError(f"{path}: embedding_request_id vuoto alla riga {i+2}")
        if key in index: raise ValueError(f"{path}: embedding_request_id duplicato {key}")
        index[key]=(i,row)
    return index


def index_raw(rows, path):
    idx={}
    for i,row in enumerate(rows):
        key=row['predicate_id'].strip()
        if not key: raise ValueError(f"{path}: predicate_id vuoto alla riga {i+2}")
        if key in idx: raise ValueError(f"{path}: predicate_id duplicato {key}")
        idx[key]=row
    return idx


def reconstruct(members, reqs, raws, prior=None):
    prior=prior or {}
    out=[]
    duplicates=set()
    seen=set()
    for m in members:
        scope=(m.get('universe') or m.get('scope') or '').strip()
        if scope not in reqs:
            raise ValueError(f"Universo non riconosciuto: {scope}")
        reqid=(m.get('embedding_request_id') or '').strip()
        group=(m.get('candidate_group_id') or '').strip()
        if not reqid or not group: raise ValueError(f"Membro privo di embedding_request_id o candidate_group_id: {m}")
        if (scope,reqid) in seen:
            duplicates.add((scope,reqid))
        seen.add((scope,reqid))
        if reqid not in reqs[scope]:
            raise ValueError(f"Non trovo {scope}/{reqid} negli embedding_requests congelati")
        index, req=reqs[scope][reqid]
        txt=(m.get('embedding_text') or '').strip()
        reqtxt=(req.get('embedding_text') or '').strip()
        if txt and txt!=reqtxt:
            raise ValueError(f"Testo non corrispondente per {scope}/{reqid}; fermo per evitare join scorretto")
        rawids=parse_raw_ids(req.get('predicate_ids',''))
        if not rawids:
            raise ValueError(f"{scope}/{reqid}: predicate_ids vuoto")
        missing=[p for p in rawids if p not in raws[scope]]
        if missing:
            raise ValueError(f"{scope}/{reqid}: predicate_ids mancanti nell'input raw: {missing[:4]}")
        rawtexts=[raws[scope][p].get('predicate_raw','').strip() for p in rawids]
        if not all(rawtexts): raise ValueError(f"{scope}/{reqid}: predicate_raw vuoto")
        sample=[]
        for pid in rawids:
            hit=prior.get((scope,pid))
            if hit and hit.get('context_status') and hit['context_status'] != 'NO_KEYED_CONTEXT':
                sample.append(hit)
        record=dict(m)
        record['universe']=scope
        record['embedding_request_id']=reqid
        record['request_source_row_0based']=str(index)
        record['raw_predicate_ids']=';'.join(rawids)
        record['raw_predicates_json']=json.dumps(rawtexts,ensure_ascii=False)
        record['raw_predicates_count']=str(len(rawids))
        record['embedding_text']=reqtxt
        record['member_lineage_status']='EXACT_EMBEDDING_REQUEST_TO_RAW_PREDICATE'
        record['context_status']='CONTEXT_CANDIDATE_UNCERTIFIED' if sample else 'NO_CONTEXT_FOR_MEMBER'
        record['context_example_1']=sample[0].get('context_example_1','') if sample else ''
        record['provenance_certified']='NO'
        record['semantic_equivalence_verified']='NO'
        out.append(record)
    if duplicates:
        raise ValueError(f"Trovati {len(duplicates)} embedding_request_id duplicati fra i membri: {list(duplicates)[:4]}")
    return out


def prepare(root, members_arg, allow_nonstandard_size=False):
    members_path, members=select_members(root,members_arg)
    if len(members)!=EXPECTED_MEMBERS and not allow_nonstandard_size:
        raise ValueError(f"Trovati {len(members)} membri, attesi {EXPECTED_MEMBERS}; verifica la versione del CSV")
    groups={(m.get('universe') or m.get('scope'),m.get('candidate_group_id')) for m in members}
    if len(groups)!=EXPECTED_GROUPS and not allow_nonstandard_size:
        raise ValueError(f"Trovati {len(groups)} gruppi, attesi {EXPECTED_GROUPS}; verifica la versione del CSV")
    reqs={}; raws={}; file_inventory={}
    for scope, rel in REQ_PATHS.items():
        p=root/rel
        head,rs=read_csv(p)
        require_columns(head,('embedding_request_id','embedding_text','predicate_ids'),p)
        reqs[scope]=index_requests(rs,scope,p)
        file_inventory[str(rel)]={'sha256':checksum(p),'rows':len(rs)}
    for scope,rel in RAW_PATHS.items():
        p=root/rel
        head,rs=read_csv(p)
        require_columns(head,('predicate_id','predicate_raw'),p)
        raws[scope]=index_raw(rs,p)
        file_inventory[str(rel)]={'sha256':checksum(p),'rows':len(rs)}
    prior={}
    priorpath=root/PRIOR_CONTEXT_SUMMARY
    if priorpath.is_file():
        h,rs=read_csv(priorpath)
        if {'universe','predicate_id'}.issubset(h):
            prior={(r['universe'].strip(),r['predicate_id'].strip()):r for r in rs}
            file_inventory[str(PRIOR_CONTEXT_SUMMARY)]={'sha256':checksum(priorpath),'rows':len(rs)}
    result=reconstruct(members,reqs,raws,prior)
    file_inventory[str(members_path.relative_to(root)) if members_path.is_relative_to(root) else str(members_path)]={'sha256':checksum(members_path),'rows':len(members)}
    return members_path, result, groups, file_inventory


def write_csv(path,rows):
    if not rows: raise ValueError('Nessuna riga da esportare')
    ordered=[]
    for r in rows:
        for k in r:
            if k not in ordered: ordered.append(k)
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=ordered,extrasaction='ignore'); w.writeheader(); w.writerows(rows)


def export(root, members_path, results, groups, file_inventory):
    out=root/OUT_ROOT
    out.mkdir(parents=True,exist_ok=True)
    write_csv(out/'cluster_context_review.csv',results)
    counts=Counter(r['universe'] for r in results)
    ccounts=Counter(r['context_status'] for r in results)
    pergroup=defaultdict(list)
    for r in results: pergroup[(r['universe'],r['candidate_group_id'])].append(r)
    summary=[]
    for (scope,gid),rr in sorted(pergroup.items()):
        summary.append({'universe':scope,'candidate_group_id':gid,'members':len(rr),
                        'members_with_context_candidate':sum(r['context_status']=='CONTEXT_CANDIDATE_UNCERTIFIED' for r in rr),
                        'provenance_certified':'NO'})
    write_csv(out/'group_coverage.csv',summary)
    report=[
        '# Week 4b — STEP 11D.3.2: riparazione del collegamento dei membri', '',
        '**Stato:** ponte ID verificato verso gli input dei predicati; provenance dei report NON certificata.', '',
        f'- File dei membri usato: `{members_path}`',
        f'- Membri: **{len(results)}** (entity_relations={counts["entity_relations"]}, event_arguments={counts["event_arguments"]}).',
        f'- Gruppi: **{len(groups)}**.',
        f'- Collegamenti `embedding_request_id → predicate_ids → predicate_raw`: **{len(results)}**.',
        f'- Membri con contesti candidati non certificati: **{ccounts.get("CONTEXT_CANDIDATE_UNCERTIFIED",0)}**.',
        f'- Membri senza contesti: **{ccounts.get("NO_CONTEXT_FOR_MEMBER",0)}**.', '',
        '## Interpretazione', '',
        'Questa riparazione non recupera magicamente le frasi originali. Il precedente bridge aveva soltanto 2 contesti diagnostici su 33.046 predicati raw; non vanno presentati come provenance.',
        'Il file `cluster_context_review.csv` conserva i 538 membri e gli ID raw collegati con uguaglianza esatta, non per similarità.',
        'Nessun merge, nessuna canonicalizzazione, nessuna chiamata Azure.', '',
        '## Prossima decisione', '',
        'La qualità dei gruppi va valutata con frasi originali tracciabili oppure con annotazioni umane esplicitamente limitate al testo del predicato. Non eseguire il clustering full finché non viene definita una strategia di validazione.',
    ]
    (out/'step11d3_2_results.md').write_text('\n'.join(report),encoding='utf-8')
    manifest={'step':'11D.3.2','created_utc':datetime.now(timezone.utc).isoformat(),
              'input_files':file_inventory, 'members':len(results),'groups':len(groups),
              'provenance_certified':False,'calls_azure':0,'merge_performed':False}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'EXPORT PASS: {out}')
    print(f'cluster review={len(results)} | groups={len(groups)} | non-certified contexts={ccounts.get("CONTEXT_CANDIDATE_UNCERTIFIED",0)}')
    print('STOP: nessuna provenance report certificata; non eseguire il clustering full.')


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--check-only',action='store_true',help='Controlla l’intera catena di join senza scrivere file')
    p.add_argument('--discover',action='store_true',help='Mostra il file membri selezionato')
    p.add_argument('--export',action='store_true',help='Esporta i 538 membri collegati ai predicati raw')
    p.add_argument('--members-csv',default=None,help='Percorso del review_members.csv se diverso da quelli standard')
    p.add_argument('--allow-nonstandard-size',action='store_true',help='Solo per debugging: non imporre 538 membri e 49 gruppi')
    args=p.parse_args()
    root=find_root()
    mp,results,groups,fi=prepare(root,args.members_csv,args.allow_nonstandard_size)
    print(f'INPUT PASS: members={len(results)} | groups={len(groups)} | member file={mp}')
    print('LINK PASS: tutti i membri collegati via embedding_request_id e predicate_ids; nessuna chiave semanticamente inferita')
    if args.discover:
        print('DISCOVER PASS: nessun output scritto.')
    elif args.check_only:
        print('CHECK-ONLY PASS: nessun output scritto, zero Azure.')
    elif args.export:
        export(root,mp,results,groups,fi)
    else:
        p.print_help()

if __name__=='__main__':
    main()
