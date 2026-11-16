#!/usr/bin/env python3
"""Read-only selection of authoritative Week2 G09/G11 records for Week5 diagnosis.

Produces one ZIP in outputs/week5/pilot3-event-coverage-v1/ for uploading.
No Azure, Neo4j or writes to Week2 sources.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import io
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
TARGETS={
    'G09':'CM:ca7fb7c0312305d20e41bff716082169ff5f5a01',
    'G11':'AN:3de01836586fa9b94c0ab55e84ad715b2af4aa3c',
}
TARGET_IDS=set(TARGETS.values())
BASE=ROOT/'outputs'/'week2'
DEST=ROOT/'outputs'/'week5'/'pilot3-event-coverage-v1'/'raw_g09_g11_original_week2.zip'
SOURCES={
    'raw_extractions.jsonl':BASE/'extraction_full_v5_2'/'raw_chunk_extractions.jsonl',
    'source_chunks.jsonl':BASE/'chunking_v1'/'chunks.jsonl',
}
OPTIONAL={
    'original_extraction_rejections.csv':BASE/'extraction_full_v5_2'/'item_rejections.csv',
    'grounding_r1_rejections.csv':BASE/'extraction_full_v5_2_grounding_r1'/'item_rejections.csv',
    'grounding_r1_entity_relations.csv':BASE/'extraction_full_v5_2_grounding_r1'/'entity_relations.csv',
    'grounding_r1_event_arguments.csv':BASE/'extraction_full_v5_2_grounding_r1'/'event_arguments.csv',
    'grounding_r1_chunk_validation.csv':BASE/'extraction_full_v5_2_grounding_r1'/'chunk_validation.csv',
}


def select_jsonl(path:Path) -> list[dict]:
    items=[]
    with path.open('r',encoding='utf-8-sig') as f:
        for n,line in enumerate(f,1):
            if not line.strip():continue
            row=json.loads(line)
            if row.get('report_id') in TARGET_IDS:
                items.append(row)
    return items


def select_csv(path:Path) -> list[dict]:
    with path.open('r',encoding='utf-8-sig',newline='') as f:
        return [r for r in csv.DictReader(f) if r.get('report_id') in TARGET_IDS]


def csv_content(rows:list[dict], path:Path) -> bytes:
    if rows:
        fields=list(rows[0])
    else:
        with path.open('r',encoding='utf-8-sig',newline='') as f:
            fields=list(csv.DictReader(f).fieldnames or [])
    f=io.StringIO(newline='')
    w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n')
    w.writeheader();w.writerows(rows)
    return ('\ufeff'+f.getvalue()).encode('utf-8')


def display_source_path(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def payloads(sources=SOURCES,optional=OPTIONAL):
    for filename,path in sources.items():
        if not path.is_file():
            raise RuntimeError('Required Week2 input missing: '+str(path))
    raws=select_jsonl(sources['raw_extractions.jsonl'])
    chunks=select_jsonl(sources['source_chunks.jsonl'])
    counts_raw=Counter(r['report_id'] for r in raws)
    counts_chunks=Counter(c['report_id'] for c in chunks)
    if any(counts_raw[rep]!=5 or counts_chunks[rep]!=5 for rep in TARGET_IDS):
        raise RuntimeError('G09/G11 expected 5 raw and 5 chunk records each: raw='+str(dict(counts_raw))+' chunks='+str(dict(counts_chunks)))
    by_chunk={x['chunk_id']:x for x in chunks}
    if len(by_chunk)!=10 or len({r['chunk_id'] for r in raws})!=10:
        raise RuntimeError('Duplicate source chunk IDs')
    for r in raws:
        c=by_chunk.get(r['chunk_id'])
        if c is None:
            raise RuntimeError('Raw extraction chunk missing in source chunks: '+r['chunk_id'])
        if hashlib.sha256(c['text'].encode('utf-8')).hexdigest()!=r.get('chunk_sha256'):
            raise RuntimeError('Chunk text hash does not match raw extraction: '+r['chunk_id'])
    result={
        'raw_extractions.jsonl':(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in raws)).encode('utf-8'),
        'source_chunks.jsonl':(''.join(json.dumps(c,ensure_ascii=False)+'\n' for c in chunks)).encode('utf-8'),
    }
    missing=[]
    for name,path in optional.items():
        if path.is_file():
            rows=select_csv(path)
            result[name]=csv_content(rows,path)
        else:
            missing.append(display_source_path(path))
    receipt={
        'purpose':'G09/G11 original Week2 raw and grounding outputs for Week5 root-cause analysis',
        'reports':TARGETS,
        'raw_rows_by_report':{k:counts_raw[v] for k,v in TARGETS.items()},
        'chunk_rows_by_report':{k:counts_chunks[v] for k,v in TARGETS.items()},
        'optional_sources_not_available':missing,
        'source_file_paths':{name:display_source_path(path) for name,path in {**sources,**optional}.items()},
        'contained_sha256':{name:hashlib.sha256(b).hexdigest() for name,b in result.items()},
        'no_azure_no_neo4j':True,
        'no_week2_changes':True,
    }
    result['receipt.json']=(json.dumps(receipt,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode('utf-8')
    return result,receipt


def write_zip_atomic(path:Path, content:dict[str,bytes]):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.zip.tmp')
    try:
        with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=7) as z:
            for name,b in sorted(content.items()):
                zi=zipfile.ZipInfo('week5_raw_g09_g11/'+name,(2026,11,14,0,0,0))
                zi.compress_type=zipfile.ZIP_DEFLATED
                z.writestr(zi,b)
        if path.exists():
            # Do not overwrite a previous manually modified export.
            if path.read_bytes()!=tmp.read_bytes():
                raise RuntimeError('Existing exported ZIP differs; do not overwrite '+str(path))
        else:
            tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    g=ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--check-only',action='store_true')
    g.add_argument('--run',action='store_true')
    args=ap.parse_args(argv)
    content,receipt=payloads()
    print('WEEK2 SELECTION PASS: G09=5 chunks + 5 raw, G11=5 chunks + 5 raw')
    print('Optional source files absent: '+str(len(receipt['optional_sources_not_available'])))
    if args.check_only:
        print('CHECK-ONLY PASS: no writes')
    else:
        write_zip_atomic(DEST,content)
        print('ZIP EXPORT PASS: '+str(DEST))
        print('Upload this ZIP, not the full Week2 corpus.')
    return 0

if __name__=='__main__':
    try:
        raise SystemExit(main())
    except (ValueError,KeyError,RuntimeError) as e:
        print('EXPORT FAILED: '+str(e),file=sys.stderr)
        raise SystemExit(1)
