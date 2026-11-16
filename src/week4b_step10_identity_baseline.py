"""Week 4b STEP 10: reversible raw-identity baseline + orthographic candidates.

STDlib only. Does NOT approve semantic equivalence, rename/mutate raw data,
write to Azure/Neo4j, or produce a final canonical compression ratio.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

VERSION = 'week4b_step10_identity_baseline_v1'
STAGING = Path('outputs/week4/week4b/week4b-step10-staging-v1/raw_to_candidate_qa_staging.csv')
CONFIG = Path('configs/week4b_step10_identity_baseline_v1.json')
OUT = Path('outputs/week4/week4b/week4b-step10-identity-baseline-v1')
UNIVERSES = ('entity_relations', 'event_arguments')
STATUS_NAMES = (
    'GROUP_PENDING_SEMANTIC_VALIDATION',
    'NOISE_OR_UNASSIGNED',
    'PLAUSIBLE_NOT_VALIDATED_NO_MERGE',
    'REJECTED_AS_PROPOSED_NO_MERGE',
    'UNRESOLVED_NO_MERGE',
)
REQUIRED = {
    'universe', 'predicate_id', 'predicate_raw', 'embedding_request_id',
    'embedding_text', 'candidate_group_id', 'proposed_subgroup_id',
    'proposed_name', 'mapping_status', 'canonical_predicate_id',
    'canonical_predicate_name', 'provenance_certified',
    'merge_authorized', 'decision_version',
}
BASE_FIELDS = (
    'universe', 'predicate_id', 'predicate_raw', 'embedding_request_id',
    'candidate_group_id', 'mapping_status', 'identity_effective_id',
    'identity_effective_name', 'orthographic_normalized_surface',
    'orthographic_candidate_id', 'canonical_predicate_id',
    'canonical_predicate_name', 'semantic_merge_authorized',
    'provenance_certified', 'decision_version',
)
ORTHO_FIELDS = (
    'orthographic_candidate_id', 'universe', 'embedding_request_id',
    'raw_predicate_ids_json', 'raw_surfaces_json', 'normalized_surface',
    'normalization_rule', 'semantic_equivalence_approved',
    'disposition',
)
DECISION_FIELDS = (
    'orthographic_candidate_id', 'universe', 'raw_predicate_ids_json',
    'normalized_surface', 'decision', 'reviewer', 'rationale',
    'evidence_ref', 'decision_version',
)


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def json_bytes(data: object) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode('utf-8')


def csv_bytes(fields: tuple[str, ...], rows: list[dict]) -> bytes:
    buf = io.StringIO(newline='')
    writer = csv.DictWriter(buf, fieldnames=list(fields), lineterminator='\n', extrasaction='raise')
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode('utf-8-sig')


def checked_csv(data: bytes) -> list[dict]:
    decoded = data.decode('utf-8-sig')
    rd = csv.DictReader(io.StringIO(decoded, newline=''))
    fields = rd.fieldnames or []
    if len(fields) != len(set(fields)) or not REQUIRED.issubset(fields):
        raise ValueError('Schema staging non valido: intestazioni mancanti o duplicate')
    rows = list(rd)
    if any(None in r or any(v is None for v in r.values()) for r in rows):
        raise ValueError('CSV di staging malformato')
    return rows


def validate_config(config: dict, input_sha: str) -> None:
    if config.get('version') != VERSION:
        raise ValueError('Versione config non valida')
    if config.get('source_sha256') != input_sha:
        raise ValueError('SHA256 staging non coincide con il freeze della config')
    if config.get('semantic_merges_authorized') is not False:
        raise ValueError('Config tenterebbe di autorizzare merge semantici')
    if config.get('normalization') != 'NFKC_ONLY':
        raise ValueError('La normalizzazione deve restare NFKC_ONLY')


def build(rows: list[dict], config: dict) -> tuple[dict[str, bytes], dict]:
    seen = set()
    req_index = defaultdict(list)
    normalized = defaultdict(list)
    status = Counter()
    universe_counts = Counter()
    group_ids = set()
    order = []
    for r in rows:
        u, pid = r['universe'], r['predicate_id']
        key = (u, pid)
        if u not in UNIVERSES or not pid or not r['predicate_raw'] or key in seen:
            raise ValueError(f'Universo/ID/raw mancante o duplicato: {key}')
        if r['mapping_status'] not in STATUS_NAMES:
            raise ValueError(f'Stato non ammesso per {key}: {r["mapping_status"]}')
        if (r['mapping_status'] == 'NOISE_OR_UNASSIGNED') != (not r['candidate_group_id']):
            raise ValueError(f'Stato/gruppo incoerente: {key}')
        if (r['canonical_predicate_id'] or r['canonical_predicate_name'] or
            r['merge_authorized'] != 'NO' or r['provenance_certified'] != 'NO'):
            raise ValueError(f'Input contiene una fusione o provenance non certificate: {key}')
        if r['decision_version'] != 'week4b_step10_staging_v1':
            raise ValueError(f'Versione staged diversa da quella attesa: {key}')
        if not r['embedding_request_id'] or not r['embedding_text']:
            raise ValueError(f'Senza collegamento embedding: {key}')
        seen.add(key)
        order.append(r)
        req_index[(u, r['embedding_request_id'])].append(r)
        norm = unicodedata.normalize('NFKC', r['predicate_raw'])
        normalized[(u, norm)].append(r)
        status[r['mapping_status']] += 1
        universe_counts[u] += 1
        if r['candidate_group_id']:
            group_ids.add((u, r['candidate_group_id']))

    expected_rows = config.get('expected_raw_rows')
    expected_requests = config.get('expected_embedding_requests')
    expected_groups = config.get('expected_candidate_groups')
    if len(rows) != expected_rows or len(req_index) != expected_requests or len(group_ids) != expected_groups:
        raise ValueError('Conteggi raw / embedding / gruppi diversi dal freeze')
    if dict(universe_counts) != config.get('expected_universe_rows'):
        raise ValueError('Conteggi per universo diversi dal freeze')
    if dict(status) != config.get('expected_statuses'):
        raise ValueError('Conteggi degli stati diversi dal freeze')

    shared = {key: items for key, items in req_index.items() if len(items) > 1}
    dupe_ortho = {key: items for key, items in normalized.items() if len(items) > 1}
    if len(shared) != config.get('expected_shared_embedding_requests') or len(dupe_ortho) != config.get('expected_nfkc_duplicate_classes'):
        raise ValueError('Le duplicazioni ortografiche non coincidono con il freeze')
    # A shared embedding is acceptable here ONLY if the raw surfaces are NFKC-identical.
    for key, items in shared.items():
        norm_names = {unicodedata.normalize('NFKC', r['predicate_raw']) for r in items}
        if len(norm_names) != 1 or len(items) != 2 or (key[0], next(iter(norm_names))) not in dupe_ortho:
            raise ValueError(f'Richiesta embedding condivisa senza identità NFKC: {key}')
    for (u, norm), items in dupe_ortho.items():
        if len(items) != 2 or len({x['embedding_request_id'] for x in items}) != 1:
            raise ValueError(f'NFKC dup non corrisponde a unica richiesta embedding: {u}/{norm}')

    orthographic_rows = []
    decision_rows = []
    ortho_idx = {}
    for i, ((u, norm), items) in enumerate(sorted(dupe_ortho.items()), 1):
        cid = f'ORTHO-{i:04d}'
        ortho_idx[(u, norm)] = cid
        ids = json.dumps([r['predicate_id'] for r in items], ensure_ascii=False)
        raws = json.dumps([r['predicate_raw'] for r in items], ensure_ascii=False)
        orthographic_rows.append({
            'orthographic_candidate_id': cid,
            'universe': u, 'embedding_request_id': items[0]['embedding_request_id'],
            'raw_predicate_ids_json': ids, 'raw_surfaces_json': raws,
            'normalized_surface': norm, 'normalization_rule': 'NFKC_ONLY',
            'semantic_equivalence_approved': 'NO', 'disposition': 'ORTHOGRAPHIC_CANDIDATE_ONLY',
        })
        decision_rows.append({
            'orthographic_candidate_id': cid, 'universe': u,
            'raw_predicate_ids_json': ids, 'normalized_surface': norm,
            'decision': 'PENDING', 'reviewer': '', 'rationale': '',
            'evidence_ref': '', 'decision_version': VERSION,
        })

    baseline_rows = []
    for r in order:
        u, pid, surface = r['universe'], r['predicate_id'], r['predicate_raw']
        norm = unicodedata.normalize('NFKC', surface)
        baseline_rows.append({
            'universe': u,
            'predicate_id': pid,
            'predicate_raw': surface,
            'embedding_request_id': r['embedding_request_id'],
            'candidate_group_id': r['candidate_group_id'],
            'mapping_status': r['mapping_status'],
            'identity_effective_id': u + '::' + pid,
            'identity_effective_name': surface,
            'orthographic_normalized_surface': norm,
            'orthographic_candidate_id': ortho_idx.get((u, norm), ''),
            'canonical_predicate_id': '',
            'canonical_predicate_name': '',
            'semantic_merge_authorized': 'NO',
            'provenance_certified': 'NO',
            'decision_version': VERSION,
        })
    identity_ids = {(r['universe'], r['identity_effective_id']) for r in baseline_rows}
    if len(identity_ids) != len(rows):
        raise ValueError('Mapping di identita non iniettivo')

    summary = {
        'version': VERSION,
        'raw_predicates': len(rows),
        'embedding_requests': len(req_index),
        'candidate_groups': len(group_ids),
        'universe_rows': dict(sorted(universe_counts.items())),
        'status_counts': {key: status[key] for key in STATUS_NAMES},
        'identity_effective_predicates': len(identity_ids),
        'identity_baseline_ratio': 1.0,
        'normalized_surface_distinct': len(normalized),
        'nfkc_duplicate_classes': len(dupe_ortho),
        'nfkc_only_extra_rows': len(rows) - len(normalized),
        'shared_embedding_requests': len(shared),
        'semantic_merges_approved': 0,
        'canonical_predicates_approved': 0,
        'canonical_compression_ratio_final': None,
        'provenance_certified': False,
        'note': 'Mapping identita e candidate ortografiche; nessuna equivalenza semantica approvata.',
    }
    report = (
        '# Week 4b — STEP 10: baseline di identità / audit ortografico\n\n'
        '**Non è la canonicalizzazione semantica definitiva.** Nessun merge, Azure, Neo4j o modifica al Gold.\n\n'
        f'- Predicati raw con identity mapping 1:1: **{len(rows):,}**.\n'
        f'- Richieste embedding: **{len(req_index):,}**.\n'
        f'- Gruppi candidati HDBSCAN: **{len(group_ids):,}**.\n'
        f'- Classi di duplicazione NFKC: **{len(dupe_ortho)}**, da **{sum(len(x) for x in dupe_ortho.values())}** raw in totale.\n'
        f'- Forme distinte dopo sola NFKC: **{len(normalized):,}** (dato lessicale, NON ratio canonico).\n'
        f'- Predicati semanticamente canonici approvati: **0**.\n'
        '- `identity_effective_id` conserva un ID diverso per ogni raw; il campo `canonical_predicate_id` resta vuoto.\n'
        '- NFKC `defines`/`deﬁnes` e `exfiltrated file`/`exﬁltrated file` sono solo duplicazioni tipografiche candidate.\n'
        '- Per la canonicalizzazione semantica servono decisioni versionate e provenance delle asserzioni; '
        'il QA su label e gli embedding da soli non bastano.\n'
    )
    output = {
        'raw_to_identity_baseline.csv': csv_bytes(BASE_FIELDS, baseline_rows),
        'orthographic_equivalence_candidates.csv': csv_bytes(ORTHO_FIELDS, orthographic_rows),
        'orthographic_decision_template.csv': csv_bytes(DECISION_FIELDS, decision_rows),
        'step10_identity_summary.json': json_bytes(summary),
        'step10_identity_results.md': report.encode('utf-8'),
    }
    return output, summary


def run(root: Path, mode: str) -> dict:
    input_path = root / STAGING
    cfg_path = root / CONFIG
    if not input_path.is_file() or not cfg_path.is_file():
        raise ValueError('Manca staging STEP10 o config: eseguire dalla root del repository')
    input_data = input_path.read_bytes()
    cfg_data = cfg_path.read_bytes()
    cfg = json.loads(cfg_data)
    validate_config(cfg, sha_bytes(input_data))
    rows = checked_csv(input_data)
    output, summary = build(rows, cfg)
    print(f'INPUT PASS: {summary["raw_predicates"]} raw | {summary["embedding_requests"]} embedding | '
          f'{summary["candidate_groups"]} gruppi | SHA256 staging PASS')
    print(f'IDENTITY BASELINE: {summary["identity_effective_predicates"]} ID distinti | '
          f'candidate NFKC={summary["nfkc_duplicate_classes"]} | merge semantici=0')
    if mode == 'check-only':
        print('CHECK-ONLY PASS: zero scritture, zero Azure/Neo4j')
        return summary

    manifest = {
        'version': VERSION,
        'source_path': str(STAGING),
        'source_sha256': sha_bytes(input_data),
        'config_path': str(CONFIG),
        'config_sha256': sha_bytes(cfg_data),
        'outputs_sha256': {name: sha_bytes(data) for name, data in sorted(output.items())},
        'automatic_semantic_merges': False,
        'canonical_mapping_approved': False,
    }
    output['manifest.json'] = json_bytes(manifest)
    target = root / OUT
    # All-or-nothing: prevent modifying ANY existing output, including incomplete exports.
    existing = [name for name in output if (target / name).exists()]
    if existing:
        if len(existing) == len(output) and all((target / name).read_bytes() == data for name, data in output.items()):
            print('EXPORT IDEMPOTENTE PASS: artefatti identici gia presenti; nessuna sovrascrittura')
            return summary
        raise ValueError('Output preesistente non coincidente/incompleto: STOP, non sovrascrivere revisione precedente')
    if target.exists() and any(target.iterdir()):
        raise ValueError('La cartella output contiene altri file: STOP')
    target.mkdir(parents=True, exist_ok=True)
    for name, data in output.items():
        (target / name).write_bytes(data)
    print(f'EXPORT PASS: {target} | baseline 1:1, candidate NFKC=2, no merge')
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check-only', action='store_true')
    mode.add_argument('--export', action='store_true')
    ap.add_argument('--root', type=Path, default=Path.cwd(), help='Root del repository')
    args = ap.parse_args()
    try:
        run(args.root, 'check-only' if args.check_only else 'export')
        return 0
    except (OSError, ValueError, json.JSONDecodeError, UnicodeError) as exc:
        print('ERRORE:', exc, file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
