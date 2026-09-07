from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def p(rel: str) -> Path:
    path = ROOT / rel
    if not path.exists():
        raise FileNotFoundError(f'Required input does not exist: {rel}')
    return path


def rows(path: Path):
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        yield from csv.DictReader(f)


def i(value: str, field: str, ctx: str) -> int:
    try:
        return int(value)
    except Exception as exc:
        raise ValueError(f'Invalid integer {field}={value!r} at {ctx}') from exc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load(p(args.config).read_text(encoding='utf-8'))
    inp = {k: p(v) for k, v in cfg['inputs'].items()}
    exp = cfg['expected']

    out_dir = ROOT / cfg['outputs']['directory']
    out_dir.mkdir(parents=True, exist_ok=True)
    out_summary = ROOT / cfg['outputs']['summary']

    checks = {}
    problems = []

    # 1) Frozen baseline identity
    receipt = json.loads(inp['grounding_freeze_receipt'].read_text(encoding='utf-8-sig'))
    manifest_sha = sha256_file(inp['grounding_artifact_manifest'])
    checks['freeze_receipt_status'] = receipt.get('status')
    checks['artifact_manifest_sha256_actual'] = manifest_sha
    checks['artifact_manifest_sha256_receipt'] = receipt.get('artifact_manifest_sha256')
    checks['artifact_manifest_sha256_expected'] = exp['grounding_manifest_sha256']
    if receipt.get('status') != 'WEEK2_FULL_CORPUS_V5_2_GROUNDING_R1_FROZEN':
        problems.append('Unexpected Week 2 freeze receipt status.')
    if manifest_sha != receipt.get('artifact_manifest_sha256'):
        problems.append('artifact_hashes_sha256.csv hash does not match freeze_receipt.json.')
    if manifest_sha != exp['grounding_manifest_sha256']:
        problems.append('Grounding artifact manifest hash differs from frozen Week 3 config.')

    # 2) Documents
    docs = {}
    doc_rows = 0
    doc_hash_fail = 0
    doc_validation_fail = 0
    for r in rows(inp['document_manifest']):
        doc_rows += 1
        rid = r['report_id']
        if rid in docs:
            problems.append(f'Duplicate report_id in document_manifest: {rid}')
            continue
        text_path = ROOT / r['document_text_path']
        if not text_path.exists():
            problems.append(f'Missing document_text_path for {rid}: {r["document_text_path"]}')
            continue
        text = text_path.read_text(encoding='utf-8')
        if hashlib.sha256(text.encode('utf-8')).hexdigest() != r['document_sha256']:
            doc_hash_fail += 1
        if r.get('slice_validation') != 'PASS' or r.get('coverage_validation') != 'PASS':
            doc_validation_fail += 1
        docs[rid] = {'row': r, 'text': text}
    checks['reports'] = doc_rows
    checks['document_hash_failures'] = doc_hash_fail
    checks['document_validation_failures'] = doc_validation_fail
    if doc_rows != exp['reports']:
        problems.append(f'Report count {doc_rows} != expected {exp["reports"]}.')
    if doc_hash_fail:
        problems.append(f'{doc_hash_fail} document text SHA-256 mismatches.')
    if doc_validation_fail:
        problems.append(f'{doc_validation_fail} document rows are not slice/coverage PASS.')

    # 3) Chunks + immutable slice integrity
    chunks = {}
    chunk_rows = 0
    chunk_slice_fail = 0
    chunk_sha_fail = 0
    with inp['chunks_jsonl'].open('r', encoding='utf-8') as f:
        for line_no, line in enumerate(f, 1):
            if not line.strip():
                continue
            r = json.loads(line)
            chunk_rows += 1
            cid, rid = r['chunk_id'], r['report_id']
            if cid in chunks:
                problems.append(f'Duplicate chunk_id in chunks.jsonl: {cid}')
                continue
            if rid not in docs:
                problems.append(f'Chunk {cid} references unknown report {rid}')
                continue
            start, end, text = int(r['start_char']), int(r['end_char_exclusive']), r['text']
            doc_text = docs[rid]['text']
            if not (0 <= start <= end <= len(doc_text)) or doc_text[start:end] != text:
                chunk_slice_fail += 1
            if hashlib.sha256(text.encode('utf-8')).hexdigest() != r['chunk_sha256']:
                chunk_sha_fail += 1
            chunks[cid] = r
    checks['chunks'] = chunk_rows
    checks['chunk_slice_failures'] = chunk_slice_fail
    checks['chunk_sha_failures'] = chunk_sha_fail
    if chunk_rows != exp['chunks']:
        problems.append(f'Chunk count {chunk_rows} != expected {exp["chunks"]}.')
    if chunk_slice_fail:
        problems.append(f'{chunk_slice_fail} chunk/document slice mismatches.')
    if chunk_sha_fail:
        problems.append(f'{chunk_sha_fail} chunk SHA-256 mismatches.')

    # 4) Grounded chunks must be exact complement of upstream failures
    validation = list(rows(inp['chunk_validation']))
    failures = list(rows(inp['extraction_failures']))
    validated_ids = {r['chunk_id'] for r in validation}
    failure_ids = {r['chunk_id'] for r in failures}
    all_chunk_ids = set(chunks)
    checks['grounded_chunks'] = len(validation)
    checks['upstream_failures'] = len(failures)
    checks['failure_type_counts'] = dict(Counter(r['failure_type'] for r in failures))
    checks['validated_failure_overlap'] = len(validated_ids & failure_ids)
    checks['unaccounted_chunks'] = len(all_chunk_ids - validated_ids - failure_ids)
    checks['failure_complement_mismatch'] = len((all_chunk_ids - validated_ids).symmetric_difference(failure_ids))
    if len(validation) != exp['grounded_chunks']:
        problems.append(f'Grounded chunk count {len(validation)} != expected {exp["grounded_chunks"]}.')
    if len(failures) != exp['upstream_failures']:
        problems.append(f'Failure count {len(failures)} != expected {exp["upstream_failures"]}.')
    if validated_ids & failure_ids:
        problems.append('Some chunks occur both in chunk_validation and failures.')
    if all_chunk_ids - validated_ids != failure_ids:
        problems.append('Upstream failures are not exactly the complement of grounded chunks.')

    # 5) Entity mentions: deterministic IDs + exact absolute spans
    entity_local = defaultdict(set)
    entity_ids = set()
    entity_count = 0
    entity_span_fail = 0
    entity_ref_fail = 0
    for r in rows(inp['entity_mentions']):
        entity_count += 1
        cid, rid = r['chunk_id'], r['report_id']
        gid = f'{cid}::ENTITY::{r["local_id"]}'
        if gid in entity_ids:
            problems.append(f'Duplicate EntityMention deterministic id: {gid}')
        entity_ids.add(gid)
        entity_local[cid].add(r['local_id'])
        if cid not in chunks or rid not in docs or chunks.get(cid, {}).get('report_id') != rid:
            entity_ref_fail += 1
            continue
        start = i(r['absolute_start_char'], 'absolute_start_char', gid)
        end = i(r['absolute_end_char_exclusive'], 'absolute_end_char_exclusive', gid)
        text = docs[rid]['text']
        if not (0 <= start <= end <= len(text)) or text[start:end] != r['surface_text_original']:
            entity_span_fail += 1
    checks['entity_mentions'] = entity_count
    checks['entity_span_failures'] = entity_span_fail
    checks['entity_unknown_chunk_or_report'] = entity_ref_fail
    if entity_count != exp['entity_mentions']:
        problems.append(f'Entity mention count {entity_count} != expected {exp["entity_mentions"]}.')
    if entity_span_fail:
        problems.append(f'{entity_span_fail} entity mention absolute span mismatches.')
    if entity_ref_fail:
        problems.append(f'{entity_ref_fail} entity mentions reference unknown chunk/report.')

    # 6) Event mentions
    event_local = defaultdict(set)
    event_ids = set()
    event_count = 0
    event_span_fail = 0
    event_ref_fail = 0
    for r in rows(inp['event_mentions']):
        event_count += 1
        cid, rid = r['chunk_id'], r['report_id']
        gid = f'{cid}::EVENT::{r["local_id"]}'
        if gid in event_ids:
            problems.append(f'Duplicate EventMention deterministic id: {gid}')
        event_ids.add(gid)
        event_local[cid].add(r['local_id'])
        if cid not in chunks or rid not in docs or chunks.get(cid, {}).get('report_id') != rid:
            event_ref_fail += 1
            continue
        start = i(r['absolute_start_char'], 'absolute_start_char', gid)
        end = i(r['absolute_end_char_exclusive'], 'absolute_end_char_exclusive', gid)
        text = docs[rid]['text']
        if not (0 <= start <= end <= len(text)) or text[start:end] != r['trigger_text_original']:
            event_span_fail += 1
    checks['event_mentions'] = event_count
    checks['event_span_failures'] = event_span_fail
    checks['event_unknown_chunk_or_report'] = event_ref_fail
    if event_count != exp['event_mentions']:
        problems.append(f'Event mention count {event_count} != expected {exp["event_mentions"]}.')
    if event_span_fail:
        problems.append(f'{event_span_fail} event mention absolute span mismatches.')
    if event_ref_fail:
        problems.append(f'{event_ref_fail} event mentions reference unknown chunk/report.')

    # 7) Entity relations: endpoint integrity + exact evidence
    rel_count = rel_endpoint_fail = rel_evidence_fail = rel_outside = 0
    rel_ids = set()
    for r in rows(inp['entity_relations']):
        rel_count += 1
        cid, rid = r['chunk_id'], r['report_id']
        aid = f'{cid}::ENTITY_RELATION::{r["local_id"]}'
        if aid in rel_ids:
            problems.append(f'Duplicate EntityRelation assertion id: {aid}')
        rel_ids.add(aid)
        if r['subject_entity_local_id'] not in entity_local.get(cid, set()) or r['object_entity_local_id'] not in entity_local.get(cid, set()):
            rel_endpoint_fail += 1
        if cid not in chunks or rid not in docs:
            rel_evidence_fail += 1
            continue
        start = i(r['evidence_absolute_start_char'], 'evidence_absolute_start_char', aid)
        end = i(r['evidence_absolute_end_char_exclusive'], 'evidence_absolute_end_char_exclusive', aid)
        doc_text = docs[rid]['text']
        if not (0 <= start <= end <= len(doc_text)) or doc_text[start:end] != r['evidence_text_original']:
            rel_evidence_fail += 1
        cstart, cend = int(chunks[cid]['start_char']), int(chunks[cid]['end_char_exclusive'])
        if not (cstart <= start <= end <= cend):
            rel_outside += 1
    checks['entity_relations'] = rel_count
    checks['entity_relation_endpoint_failures'] = rel_endpoint_fail
    checks['entity_relation_evidence_failures'] = rel_evidence_fail
    checks['entity_relation_evidence_outside_chunk'] = rel_outside
    if rel_count != exp['entity_relations']:
        problems.append(f'Entity relation count {rel_count} != expected {exp["entity_relations"]}.')
    if rel_endpoint_fail:
        problems.append(f'{rel_endpoint_fail} entity relation endpoint references do not resolve.')
    if rel_evidence_fail:
        problems.append(f'{rel_evidence_fail} entity relation evidence span mismatches.')
    if rel_outside:
        problems.append(f'{rel_outside} entity relation evidence spans fall outside source chunk.')

    # 8) Event arguments
    arg_count = arg_endpoint_fail = arg_evidence_fail = arg_outside = 0
    arg_ids = set()
    for r in rows(inp['event_arguments']):
        arg_count += 1
        cid, rid = r['chunk_id'], r['report_id']
        aid = f'{cid}::EVENT_ARGUMENT::{r["local_id"]}'
        if aid in arg_ids:
            problems.append(f'Duplicate EventArgument assertion id: {aid}')
        arg_ids.add(aid)
        if r['event_local_id'] not in event_local.get(cid, set()) or r['argument_entity_local_id'] not in entity_local.get(cid, set()):
            arg_endpoint_fail += 1
        if cid not in chunks or rid not in docs:
            arg_evidence_fail += 1
            continue
        start = i(r['evidence_absolute_start_char'], 'evidence_absolute_start_char', aid)
        end = i(r['evidence_absolute_end_char_exclusive'], 'evidence_absolute_end_char_exclusive', aid)
        doc_text = docs[rid]['text']
        if not (0 <= start <= end <= len(doc_text)) or doc_text[start:end] != r['evidence_text_original']:
            arg_evidence_fail += 1
        cstart, cend = int(chunks[cid]['start_char']), int(chunks[cid]['end_char_exclusive'])
        if not (cstart <= start <= end <= cend):
            arg_outside += 1
    checks['event_arguments'] = arg_count
    checks['event_argument_endpoint_failures'] = arg_endpoint_fail
    checks['event_argument_evidence_failures'] = arg_evidence_fail
    checks['event_argument_evidence_outside_chunk'] = arg_outside
    if arg_count != exp['event_arguments']:
        problems.append(f'Event argument count {arg_count} != expected {exp["event_arguments"]}.')
    if arg_endpoint_fail:
        problems.append(f'{arg_endpoint_fail} event argument endpoint references do not resolve.')
    if arg_evidence_fail:
        problems.append(f'{arg_evidence_fail} event argument evidence span mismatches.')
    if arg_outside:
        problems.append(f'{arg_outside} event argument evidence spans fall outside source chunk.')

    # 9) Rejections + aggregate
    rejection_count = sum(1 for _ in rows(inp['item_rejections']))
    accepted = entity_count + event_count + rel_count + arg_count
    checks['item_rejections'] = rejection_count
    checks['accepted_items'] = accepted
    checks['assertions_total'] = rel_count + arg_count
    if rejection_count != exp['item_rejections']:
        problems.append(f'Item rejection count {rejection_count} != expected {exp["item_rejections"]}.')
    if accepted != exp['accepted_items']:
        problems.append(f'Accepted item count {accepted} != expected {exp["accepted_items"]}.')

    summary = {
        'experiment_id': cfg['experiment']['id'],
        'status': 'PASS' if not problems else 'FAIL',
        'azure_calls_made': 0,
        'neo4j_calls_made': 0,
        'checks': checks,
        'problems': problems,
    }
    out_summary.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')

    print('WEEK3_INPUT_INTEGRITY_PREFLIGHT_OK' if not problems else 'WEEK3_INPUT_INTEGRITY_PREFLIGHT_FAIL')
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if not problems else 1


if __name__ == '__main__':
    raise SystemExit(main())
