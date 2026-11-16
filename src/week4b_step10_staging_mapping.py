"""Week4b STEP10 staging: raw predicate inventory -> embedding -> cluster -> QA.

NO canonicalized mappings or merges are produced. The goal is a lossless,
reversible register with auditable statuses before any semantic promotion.
Python stdlib only, no Azure, Neo4j, embeddings or LLM calls.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import io
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

VERSION = 'week4b_step10_staging_v1'
UNIVERSES = ('entity_relations', 'event_arguments')
EXPECTED = {'entity_relations': (12689, 12690, 768, 3942),
            'event_arguments': (20355, 20356, 1075, 5680)}
INPUT = Path('outputs/week4/week4b/week4b-embedding-input-v1')
FULL = Path('outputs/week4/week4b/week4b-clustering-candidates-v1/full')
QA = Path('outputs/week4/week4b/week4b-step09-semantic-qa-v1')
OUT = Path('outputs/week4/week4b/week4b-step10-staging-v1')
SUMMARY = Path('outputs/week4/week4b/week4b-canonicalization-workspace-v1/step06_09_full_candidates_summary.json')
CONFIG = Path('configs/week4b_step10_staging_v1.json')
FROZEN = Path('outputs/week4/week4b/week4b-embedding-full-v1')
FIELDS = ['universe','predicate_id','predicate_raw','embedding_request_id',
          'embedding_text','candidate_group_id','proposed_subgroup_id',
          'proposed_name','mapping_status','canonical_predicate_id',
          'canonical_predicate_name','provenance_certified',
          'merge_authorized','decision_version']
GOOD_QA = {'PLAUSIBLE_NOT_VALIDATED_NO_MERGE',
           'REJECTED_AS_PROPOSED_NO_MERGE','UNRESOLVED_NO_MERGE'}


def digest(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()


def csv_rows(path: Path, mandatory: set[str]) -> list[dict]:
    if not path.is_file():
        raise ValueError(f'Manca file richiesto: {path}')
    with path.open('r',encoding='utf-8-sig',newline='') as f:
        rd=csv.DictReader(f)
        fields=rd.fieldnames or []
        if len(fields)!=len(set(fields)) or not mandatory.issubset(fields):
            raise ValueError(f'Schema CSV non valido in {path}, attesi {sorted(mandatory)}')
        rows=list(rd)
    if any(None in row or any(v is None for v in row.values()) for row in rows):
        raise ValueError(f'CSV malformato: {path}')
    return rows


def parse_ids(value: str) -> list[str]:
    """Expand the three observed encodings of frozen ``predicate_ids``.

    The frozen input can encode multiple exact predicate IDs as a JSON array,
    as semicolon-separated text, or as pipe-separated text (e.g. ER-1|ER-2).
    Always parse JSON first so a delimiter inside a JSON string is preserved.
    Do not infer IDs or alter the input files.
    """
    value=(value or '').strip()
    if not value:
        raise ValueError('predicate_ids vuoto')
    if value.startswith('['):
        try:
            items=json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError('predicate_ids JSON non valido') from exc
        if not isinstance(items,list) or any(not isinstance(s,str) for s in items):
            raise ValueError('predicate_ids JSON non-lista di stringhe')
        ids=[s.strip() for s in items]
    else:
        # A single request can correspond to two or more raw predicate IDs.
        # Both ';' and '|' are input delimiters, never part of an ER/EA ID.
        ids=[s.strip() for s in re.split(r'[;|]',value)]
    if not ids or any(not s for s in ids) or len(set(ids))!=len(ids):
        raise ValueError('predicate_ids incompleto o duplicato')
    return ids


def read_hashed_csv(path: Path, expected_sha: str, fields: set[str]):
    if not expected_sha or digest(path)!=expected_sha:
        raise ValueError(f'Integrita SHA256 non valida: {path}')
    return csv_rows(path, fields)


def build(root: Path, expected: dict = EXPECTED) -> tuple[list[dict], dict, dict]:
    cfg_path=root/CONFIG
    if not cfg_path.is_file():
        raise ValueError(f'Manca la config versionata: {cfg_path}')
    cfg=json.loads(cfg_path.read_text(encoding='utf-8'))
    if (cfg.get('version') != VERSION or cfg.get('decision_policy')!='NO_AUTOMATIC_CANONICALIZATION' or
        cfg.get('noise_policy')!='KEEP_AS_UNRESOLVED' or cfg.get('merge_authorized') is not False):
        raise ValueError('Config modificata/non conservativa: STOP')
    summary_path=root/SUMMARY
    if not summary_path.is_file():
        raise ValueError(f'Manca summary STEP 6-9: {summary_path}')
    summary=json.loads(summary_path.read_text(encoding='utf-8'))
    qa_manip=root/QA/'qa_manifest.json'
    if not qa_manip.is_file():
        raise ValueError('Manca il manifest SHA del QA STEP9')
    qa_manifest=json.loads(qa_manip.read_text(encoding='utf-8'))
    if qa_manifest.get('automatic_merge_authorized') is not False or qa_manifest.get('canonical_mapping_created') is not False or qa_manifest.get('provenance_certified') is not False:
        raise ValueError('Il manifest QA non e conservativo')
    qa_file=root/QA/'qa_member_dispositions.csv'
    qa_rows=read_hashed_csv(qa_file, qa_manifest.get('output_sha256',{}).get(qa_file.name),
                           {'universe','candidate_group_id','embedding_request_id','embedding_text',
                            'proposed_subgroup_id','proposed_name','qa_disposition',
                            'automatic_merge_authorized','canonical_approved','provenance_certified'})
    qa_idx={}
    for row in qa_rows:
        k=(row['universe'],row['embedding_request_id'])
        if k in qa_idx: raise ValueError(f'QA duplicata {k}')
        if row['qa_disposition'] not in GOOD_QA:
            raise ValueError(f'Stato QA sconosciuto: {k}')
        if row['automatic_merge_authorized']!='NO' or row['canonical_approved']!='NO' or row['provenance_certified']!='NO':
            raise ValueError(f'QA propone merge/provenance: {k}')
        qa_idx[k]=row
    register=[]
    sources={str(CONFIG):digest(cfg_path),str(QA/'qa_manifest.json'):digest(qa_manip),str(qa_file.relative_to(root)):digest(qa_file),str(SUMMARY):digest(summary_path)}
    qa_used=set()
    stats={}
    for universe in UNIVERSES:
        request_path=root/INPUT/f'embedding_requests_{universe}_v1.csv'
        frozen_manifest_path=root/FROZEN/f'manifest_{universe}_v1.json'
        if not frozen_manifest_path.is_file():
            raise ValueError(f'Manca manifest embedding congelati: {frozen_manifest_path}')
        frozen=json.loads(frozen_manifest_path.read_text(encoding='utf-8'))
        if digest(request_path)!=frozen.get('input_frozen_csv_sha256'):
            raise ValueError(f'{universe}: SHA embedding_requests NON coincide col freeze')
        sources[str(frozen_manifest_path.relative_to(root))]=digest(frozen_manifest_path)
        raw_path=root/INPUT/f'embedding_input_{universe}_v1.csv'
        group_path=root/FULL/universe/'candidate_assignments.csv'
        full_manifest_path=root/FULL/universe/'manifest.json'
        if not full_manifest_path.is_file():
            raise ValueError(f'Clustering full mancante per {universe}')
        full_manifest=json.loads(full_manifest_path.read_text(encoding='utf-8'))
        assigned=read_hashed_csv(group_path, full_manifest.get('output_sha256',{}).get(group_path.name),
            {'universe','source_embedding_index','embedding_request_id','embedding_text','candidate_group_id'})
        stats_full_path=root/FULL/universe/'statistics.json'
        full_stats=json.loads(stats_full_path.read_text(encoding='utf-8'))
        if digest(stats_full_path)!=full_manifest.get('output_sha256',{}).get('statistics.json'):
            raise ValueError(f'Statistiche full manomesse: {universe}')
        requests=csv_rows(request_path, {'embedding_request_id','embedding_text','predicate_ids'})
        raw=csv_rows(raw_path, {'predicate_id','predicate_raw'})
        req_n, raw_n, group_n, assigned_n=expected[universe]
        if (len(requests),len(raw),full_stats.get('candidate_groups_for_review'),full_stats.get('rows_in_candidate_groups')) != (req_n,raw_n,group_n,assigned_n):
            raise ValueError(f'Conteggi non coerenti con input congelato: {universe}')
        if len(assigned)!=req_n or full_stats.get('noise_or_unassigned_rows')!=req_n-assigned_n:
            raise ValueError(f'Assegnazioni mancanti o incoerenti: {universe}')
        if summary.get('universe_statistics',{}).get(universe)!={'total':req_n,'groups':group_n,'assigned':assigned_n,'noise':req_n-assigned_n}:
            raise ValueError(f'Summary non corrisponde al full: {universe}')
        req_idx={}
        raw_to_req={}
        for i,req in enumerate(requests):
            rid=req['embedding_request_id'].strip()
            if not rid or rid in req_idx:
                raise ValueError(f'ID embedding duplicato/vuoto: {universe}/{rid}')
            req_idx[rid]=(i,req)
            for pid in parse_ids(req['predicate_ids']):
                if pid in raw_to_req:
                    raise ValueError(f'Raw predicate_id associato a piu richieste: {universe}/{pid}')
                raw_to_req[pid]=rid
        if len(req_idx)!=len(assigned):
            raise ValueError(f'Numero embedding requests/assignments discordante: {universe}')
        by_req={}
        seen_indices=set()
        group_counts=Counter()
        for row in assigned:
            rid=row['embedding_request_id']
            idx=row['source_embedding_index']
            if row['universe']!=universe or rid not in req_idx or not idx.isdigit():
                raise ValueError(f'Indice/ID cluster non valido {universe}/{rid}')
            if (int(idx)!=req_idx[rid][0] or int(idx) in seen_indices or rid in by_req):
                raise ValueError(f'Mismatch ID/indice o duplicati: {universe}/{rid}')
            seen_indices.add(int(idx));by_req[rid]=row
            if row['candidate_group_id']:
                group_counts[row['candidate_group_id']]+=1
        if len(group_counts)!=group_n or sum(group_counts.values())!=assigned_n:
            raise ValueError(f'Mismatch numero o copertura gruppi: {universe}')
        raw_ids=set()
        status_counts=Counter()
        for r in raw:
            pid=r['predicate_id'].strip()
            if not pid or pid in raw_ids or not r['predicate_raw'].strip():
                raise ValueError(f'Raw predicate_id/testo duplicato/vuoto: {universe}/{pid}')
            raw_ids.add(pid)
            reqid=raw_to_req.get(pid,'')
            req=req_idx[reqid][1] if reqid else {}
            group=by_req[reqid]['candidate_group_id'] if reqid else ''
            qa=qa_idx.get((universe,reqid)) if reqid else None
            if qa:
                if not group or group!=qa['candidate_group_id'] or qa['embedding_text'] != by_req[reqid]['embedding_text']:
                    raise ValueError(f'QA non coincide con assegnazione: {universe}/{reqid}')
                state=qa['qa_disposition']
                qa_used.add((universe,reqid))
            elif not reqid:
                state='RAW_NOT_IN_EMBEDDING_REQUESTS'
            elif not group:
                state='NOISE_OR_UNASSIGNED'
            else:
                state='GROUP_PENDING_SEMANTIC_VALIDATION'
            status_counts[state]+=1
            register.append({'universe':universe,'predicate_id':pid,
                'predicate_raw':r['predicate_raw'],'embedding_request_id':reqid,
                'embedding_text':req.get('embedding_text',''),
                'candidate_group_id':group,
                'proposed_subgroup_id':qa['proposed_subgroup_id'] if qa else '',
                'proposed_name':qa['proposed_name'] if qa else '',
                'mapping_status':state,
                'canonical_predicate_id':'','canonical_predicate_name':'',
                'provenance_certified':'NO','merge_authorized':'NO',
                'decision_version':VERSION})
        missing=set(raw_to_req)-raw_ids
        if missing:
            raise ValueError(f'predicate_ids presenti nelle richieste ma assenti nel raw: {universe} - {sorted(missing)[:3]}')
        stats[universe]={'raw_rows':len(raw),'embedding_requests':len(requests),
                         'raw_rows_not_embedded':status_counts['RAW_NOT_IN_EMBEDDING_REQUESTS'],
                         'mapped_raw_ids':len(raw_to_req),
                         'cluster_groups':len(group_counts),
                         'qa_embedding_requests':sum(1 for k in qa_used if k[0]==universe),
                         'status_counts':dict(status_counts)}
        for p in (request_path,raw_path,group_path,full_manifest_path):
            sources[str(p.relative_to(root))]=digest(p)
    if qa_used!=set(qa_idx):
        raise ValueError(f'QA contiene richieste mancanti/duplicate nel mapping: {sorted(set(qa_idx)-qa_used)[:3]}')
    if len(register)!=sum(x[1] for x in expected.values()):
        raise ValueError('Copertura raw complessiva non esatta')
    if any(r['canonical_predicate_id'] or r['canonical_predicate_name'] or r['merge_authorized']!='NO' for r in register):
        raise ValueError('ERRORE: canonico non autorizzato')
    return register,stats,sources


def content_csv(rows: list[dict]):
    st=io.StringIO(newline='')
    w=csv.DictWriter(st,fieldnames=FIELDS,lineterminator='\n')
    w.writeheader();w.writerows(rows)
    return st.getvalue().encode('utf-8-sig')


def outputs(root: Path,register: list[dict],stats: dict,sources: dict,write:bool):
    counts=Counter(r['mapping_status'] for r in register)
    summary={'version':VERSION,'raw_rows':len(register),
             'embedding_requests':sum(s['embedding_requests'] for s in stats.values()),
             'canonical_predicates_approved':0,'automatic_merges':0,
             'provenance_certified':False,'universe_statistics':stats,
             'mapping_status_counts':dict(counts),
             'notes':['STAGING ONLY: non e il mapping canonico definitivo',
                      'Le proposte LLM e la QA sulle label NON autorizzano equivalenze',
                      'Nessun compression ratio canonico, Gold o Layer1 modificato']}
    report='\n'.join(['# Week4b STEP10 — Staging raw → embedding → candidate → QA','',
        '**NON e il mapping raw → canonical approvato.**','',
        f'- Raw predicate IDs coperti: **{len(register)}**',
        f'- Embedding requests: **{summary["embedding_requests"]}**',
        '- Predicati canonici approvati: **0**','- Merge: **0**','',
        '## Stati',
        *[f'- {k}: **{v}**' for k,v in sorted(counts.items())],'',
        '## Interpretazione','',
        '- Nessuna entita viene fusa; canonical_predicate_id/name sono vuoti.',
        '- Rumore e predicati senza embedding rimangono distinti e tracciati.',
        '- Per approvare nuclei non identici occorre evidence/provenance e decisione versionata.',
        '- Lo STEP 10 definitivo e STEP 11 (compression ratio) non sono ancora completati.',''])
    print(f'REGISTER PASS: raw={len(register)} | embedding_requests={summary["embedding_requests"]} | QA/no merge')
    print('STATI: '+', '.join(f'{k}={v}' for k,v in sorted(counts.items())))
    if not write:
        print('CHECK-ONLY PASS: nessuna scrittura, zero Azure/Neo4j')
        return
    out=root/OUT
    blobs={'raw_to_candidate_qa_staging.csv':content_csv(register),
           'step10_staging_summary.json':(json.dumps(summary,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode('utf-8'),
           'step10_staging_results.md':report.encode('utf-8')}
    expected={name:hashlib.sha256(payload).hexdigest() for name,payload in blobs.items()}
    manifest={'version':VERSION,'source_sha256':sources,'output_sha256':expected,
              'canonical_mapping_created':False,'automatic_merge_authorized':False,
              'provenance_certified':False,'azure_calls':0,'gold_modified':False}
    if (out/'manifest.json').exists():
        previous=json.loads((out/'manifest.json').read_text(encoding='utf-8'))
        if previous!=manifest:
            raise ValueError('Output precedente con input cambiati; non sovrascrivo')
        for name,sha in expected.items():
            p=out/name
            if not p.is_file() or digest(p)!=sha:
                raise ValueError(f'Output esistente alterato: {p}')
        print(f'REUSE PASS: {out}');return
    if out.exists() and any(out.iterdir()):
        raise ValueError('Cartella output non vuota, senza manifest valido; non sovrascrivo')
    out.mkdir(parents=True,exist_ok=True)
    for name,payload in blobs.items():
        (out/name).write_bytes(payload)
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    print(f'EXPORT PASS: {out} | zero Azure, no mapping canonico')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--check-only',action='store_true')
    group.add_argument('--export',action='store_true')
    args=parser.parse_args(argv)
    root=Path.cwd().resolve()
    register,stats,sources=build(root)
    outputs(root,register,stats,sources,write=args.export)

if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError,TypeError,json.JSONDecodeError) as exc:
        print('ERRORE:',exc,file=sys.stderr)
        sys.exit(2)
