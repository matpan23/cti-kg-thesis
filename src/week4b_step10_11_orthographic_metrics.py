"""Week 4b STEP10/11: deterministic NFKC view and provisional baseline metrics.

Only standard library; does not update input, authorize semantic merges, call Azure,
write Neo4j, certify provenance, or generate a final canonical compression ratio.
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

VERSION = 'week4b_step10_11_orthographic_v1'
BASE = Path('outputs/week4/week4b/week4b-step10-identity-baseline-v1')
STAGING = Path('outputs/week4/week4b/week4b-step10-staging-v1/raw_to_candidate_qa_staging.csv')
CONFIG = Path('configs/week4b_step10_11_orthographic_v1.json')
OUT = Path('outputs/week4/week4b/week4b-step10-orthographic-view-v1')
RAW_CSV = 'raw_to_identity_baseline.csv'
ORTHO_CSV = 'orthographic_equivalence_candidates.csv'
SUMMARY_JSON = 'step10_identity_summary.json'
OUTPUT_COLUMNS = (
    'universe', 'predicate_id', 'predicate_raw', 'embedding_request_id',
    'candidate_group_id', 'mapping_status', 'identity_effective_id',
    'orthographic_effective_id', 'orthographic_effective_name',
    'orthographic_normalization_applied', 'orthographic_class_size',
    'orthographic_candidate_id', 'canonical_predicate_id',
    'canonical_predicate_name', 'semantic_merge_authorized',
    'provenance_certified', 'decision_version',
)
DECISION_COLUMNS = (
    'orthographic_candidate_id', 'universe', 'raw_predicate_ids_json',
    'raw_surfaces_json', 'normalized_surface', 'normalization_rule',
    'decision', 'decision_reason', 'decision_version', 'semantic_merge_authorized',
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def as_json(obj: object) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode('utf-8')


def as_csv(columns: tuple[str, ...], rows: list[dict]) -> bytes:
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=columns, lineterminator='\n', extrasaction='raise')
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode('utf-8-sig')


def read_csv_bytes(data: bytes, required: set[str]) -> list[dict]:
    reader = csv.DictReader(io.StringIO(data.decode('utf-8-sig'), newline=''))
    columns = reader.fieldnames or []
    if not required.issubset(columns) or len(columns) != len(set(columns)):
        raise ValueError('CSV non valido: schema mancante o colonne duplicate')
    rows = list(reader)
    if any(None in row or any(value is None for value in row.values()) for row in rows):
        raise ValueError('CSV malformato')
    return rows


def read_inputs(root: Path) -> tuple[list[dict], list[dict], dict, dict, dict]:
    path = root / BASE
    manifest = json.loads((path / 'manifest.json').read_text(encoding='utf-8'))
    if manifest.get('canonical_mapping_approved') is not False or manifest.get('automatic_semantic_merges') is not False:
        raise ValueError('Manifest base autorizza fusioni: STOP')
    if manifest.get('version') != 'week4b_step10_identity_baseline_v1':
        raise ValueError('Manifest della baseline inatteso')
    expected = manifest.get('outputs_sha256', {})
    if not expected or set(expected) != {RAW_CSV, ORTHO_CSV, SUMMARY_JSON, 'step10_identity_results.md', 'orthographic_decision_template.csv'}:
        raise ValueError('Manifest incompleto o schema output inatteso')
    for name, digest in expected.items():
        if sha((path / name).read_bytes()) != digest:
            raise ValueError(f'SHA256 baseline non valido: {name}')
    staging_data = (root / STAGING).read_bytes()
    if sha(staging_data) != manifest.get('source_sha256'):
        raise ValueError('SHA256 staging differente dalla sorgente congelata')
    cfgpath = root / manifest.get('config_path', '')
    if not cfgpath.is_file() or sha(cfgpath.read_bytes()) != manifest.get('config_sha256'):
        raise ValueError('Configurazione precedente mancante o modificata')
    rows = read_csv_bytes((path / RAW_CSV).read_bytes(),
        {'universe','predicate_id','predicate_raw','embedding_request_id','candidate_group_id',
         'mapping_status','identity_effective_id','orthographic_normalized_surface',
         'orthographic_candidate_id','canonical_predicate_id','canonical_predicate_name',
         'semantic_merge_authorized','provenance_certified','decision_version'})
    orthos = read_csv_bytes((path / ORTHO_CSV).read_bytes(),
        {'orthographic_candidate_id','universe','embedding_request_id',
         'raw_predicate_ids_json','raw_surfaces_json','normalized_surface',
         'normalization_rule','semantic_equivalence_approved','disposition'})
    summary = json.loads((path / SUMMARY_JSON).read_text(encoding='utf-8'))
    config = json.loads((root / CONFIG).read_text(encoding='utf-8'))
    return rows, orthos, summary, manifest, config


def build(rows: list[dict], orthos: list[dict], summary: dict, config: dict) -> tuple[dict[str, bytes], dict]:
    if config.get('version') != VERSION or config.get('normalization') != 'NFKC_ONLY':
        raise ValueError('Config non valida')
    if config.get('allow_semantic_merges') is not False:
        raise ValueError('Fusioni semantiche non consentite')
    expected = config.get('expected', {})
    if len(rows) != summary.get('raw_predicates') or len(rows) != expected.get('raw_predicates'):
        raise ValueError('Conteggi raw diversi dal freeze')
    if summary.get('semantic_merges_approved') != 0 or summary.get('canonical_predicates_approved') != 0:
        raise ValueError('La baseline non deve contenere canonicalizzazioni semantiche')
    if summary.get('identity_baseline_ratio') != 1.0 or summary.get('identity_effective_predicates') != len(rows):
        raise ValueError('La baseline non e 1:1')
    groups = defaultdict(list)
    seen = set()
    statuses = Counter()
    univ = Counter()
    group_ids = set()
    req_ids = set()
    certified = 0
    for row in rows:
        u, pid, raw = row['universe'], row['predicate_id'], row['predicate_raw']
        key = (u, pid)
        if u not in ('entity_relations', 'event_arguments') or key in seen or not pid or not raw:
            raise ValueError(f'Identificativo raw duplicato/mancante: {key}')
        seen.add(key)
        normal = unicodedata.normalize('NFKC', raw)
        if row['orthographic_normalized_surface'] != normal:
            raise ValueError(f'Normalizzazione non corrisponde: {key}')
        if row['canonical_predicate_id'] or row['canonical_predicate_name'] or row['semantic_merge_authorized'] != 'NO':
            raise ValueError(f'Input contiene canonicalizzazione non autorizzata: {key}')
        if row['provenance_certified'] not in ('NO', 'YES'):
            raise ValueError(f'Valore provenance non valido: {key}')
        certified += row['provenance_certified'] == 'YES'
        if not row['embedding_request_id'] or not row['identity_effective_id']:
            raise ValueError(f'Mancano i collegamenti base: {key}')
        groups[(u, normal)].append(row)
        univ[u] += 1
        statuses[row['mapping_status']] += 1
        req_ids.add((u, row['embedding_request_id']))
        if row['candidate_group_id']:
            group_ids.add((u, row['candidate_group_id']))
    if certified:
        raise ValueError('Baseline marcata provenance YES: non e la versione attesa')
    if len(groups) != expected.get('orthographic_distinct') or len(req_ids) != expected.get('embedding_requests'):
        raise ValueError('Numero forme NFKC o richieste embedding diverso dal freeze')
    if len(group_ids) != expected.get('candidate_groups'):
        raise ValueError('Numero gruppi candidati diverso dal freeze')
    if dict(univ) != summary.get('universe_rows') or dict(statuses) != summary.get('status_counts'):
        raise ValueError('Suddivisione stati/universi non coincide con baseline')
    duplicated = {key: members for key, members in groups.items() if len(members) > 1}
    if len(duplicated) != expected.get('duplicate_classes') or len(duplicated) != len(orthos):
        raise ValueError('Numero classi ortografiche inatteso')
    by_candidate = {}
    for ortho in orthos:
        cid = ortho['orthographic_candidate_id']
        if cid in by_candidate:
            raise ValueError('ID ortografico duplicato')
        if ortho['normalization_rule'] != 'NFKC_ONLY' or ortho['semantic_equivalence_approved'] != 'NO':
            raise ValueError('Il file sorgente deve contenere solo candidate ortografiche')
        rawkeys = json.loads(ortho['raw_predicate_ids_json'])
        raws = json.loads(ortho['raw_surfaces_json'])
        key = (ortho['universe'], ortho['normalized_surface'])
        members = duplicated.get(key)
        if not members or sorted(r['predicate_id'] for r in members) != sorted(rawkeys) or sorted(r['predicate_raw'] for r in members) != sorted(raws):
            raise ValueError(f'Candidato NFKC incoerente: {cid}')
        if len({r['embedding_request_id'] for r in members}) != 1 or ortho['embedding_request_id'] != members[0]['embedding_request_id']:
            raise ValueError(f'Embedding non coerenti nella classe ortografica: {cid}')
        by_candidate[cid] = (key, ortho)
    if {r['orthographic_candidate_id'] for members in duplicated.values() for r in members} != set(by_candidate):
        raise ValueError('Gli ID di normalizzazione non coprono tutte le classi duplicate')

    result = []
    orthographic_ids = set()
    changed_rows = 0
    for row in rows:
        u, raw = row['universe'], row['predicate_raw']
        normal = unicodedata.normalize('NFKC', raw)
        effective_id = 'NFKC-' + u + '-' + sha(normal.encode('utf-8'))[:24]
        if (u, normal, effective_id) not in orthographic_ids:
            orthographic_ids.add((u, normal, effective_id))
        class_size = len(groups[(u, normal)])
        cand = row['orthographic_candidate_id']
        if (class_size > 1) != bool(cand):
            raise ValueError(f'Candidato mancante o spurio: {row["predicate_id"]}')
        changed_rows += normal != raw
        result.append({
            'universe': u, 'predicate_id': row['predicate_id'], 'predicate_raw': raw,
            'embedding_request_id': row['embedding_request_id'],
            'candidate_group_id': row['candidate_group_id'],
            'mapping_status': row['mapping_status'],
            'identity_effective_id': row['identity_effective_id'],
            'orthographic_effective_id': effective_id,
            'orthographic_effective_name': normal,
            'orthographic_normalization_applied': 'YES' if class_size > 1 else 'NO',
            'orthographic_class_size': str(class_size),
            'orthographic_candidate_id': cand,
            'canonical_predicate_id': '', 'canonical_predicate_name': '',
            'semantic_merge_authorized': 'NO', 'provenance_certified': 'NO',
            'decision_version': VERSION,
        })
    # Hash collisions (very unlikely) must not silently collapse different NFKC surfaces.
    if len({row['orthographic_effective_id'] for row in result}) != len(groups):
        raise ValueError('Collisione ID della vista ortografica: STOP')
    decisions = []
    for cid, ((u, normal), ortho) in sorted(by_candidate.items()):
        decisions.append({
            'orthographic_candidate_id': cid, 'universe': u,
            'raw_predicate_ids_json': ortho['raw_predicate_ids_json'],
            'raw_surfaces_json': ortho['raw_surfaces_json'],
            'normalized_surface': normal, 'normalization_rule': 'NFKC_ONLY',
            'decision': 'APPLY_ORTHOGRAPHIC_NFKC',
            'decision_reason': 'Le superfici coincidono esattamente dopo normalizzazione Unicode NFKC; non e una equivalenza inferita semanticamente.',
            'decision_version': VERSION, 'semantic_merge_authorized': 'NO',
        })
    raw_count = len(rows)
    norm_count = len(groups)
    reduction = raw_count - norm_count
    metrics = {
        'version': VERSION,
        'raw_predicates': raw_count,
        'embedding_requests': len(req_ids),
        'candidate_groups_not_approved': len(group_ids),
        'identity_predicates_1_to_1': raw_count,
        'orthographic_effective_predicates': norm_count,
        'orthographic_duplicate_classes': len(duplicated),
        'orthographic_raw_rows_reduced': reduction,
        'orthographic_changed_surface_rows': changed_rows,
        'identity_baseline_ratio': 1.0,
        'orthographic_only_compression_ratio': raw_count / norm_count,
        'orthographic_only_reduction_percent': 100 * reduction / raw_count,
        'semantic_merges_approved': 0,
        'canonical_predicates_approved': 0,
        'canonical_compression_ratio_final': None,
        'provenance_certified_from_staging': False,
        'provenance_certified_raw_rows': certified,
        'universe_rows': dict(sorted(univ.items())),
        'mapping_status_counts': dict(sorted(statuses.items())),
        'mapping_kind': 'DETERMINISTIC_ORTHOGRAPHIC_VIEW_NOT_SEMANTIC_CANONICAL',
        'provenance_gate_status': 'NOT_VERIFIED_FROM_THIS_DATASET',
    }
    report = f'''# Week 4b — STEP 10/11: vista ortografica e metriche baseline

**Non e canonicalizzazione semantica e non chiude lo STEP 11 finale.**

- Input raw: **{raw_count:,}**; richieste embedding: **{len(req_ids):,}**.
- Mapping identita (1:1): **{raw_count:,}** chiavi; ratio **1,0x**.
- Vista NFKC: **{norm_count:,}** chiavi; **{len(duplicated)}** classi ortografiche duplicate, **{reduction}** duplicati eliminabili dalla vista.
- Rapporto di riduzione *solo ortografico*: **{raw_count/norm_count:.8f}x**; riduzione **{100*reduction/raw_count:.6f}%**.
- Gruppi HDBSCAN: **{len(group_ids):,} candidati**, non predicati canonici approvati.
- Fusioni semantiche approvate: **0**. Compression ratio canonico finale: **non disponibile**.
- Provenance certificate nel registro staging: **{certified}**. Questa vista NON verifica gli archi del Layer 1.

### Cosa resta prima della chiusura Week 4b

1. Definire il registro di decisioni di canonicalizzazione con equivalenze non banali giustificate da evidenze testuali verificabili.
2. Verificare separatamente, sul Layer 1, che ogni arco osservato sia riconducibile a un report, chunk, frase e offset coerenti (Cancello 2).
3. Eseguire valutazione con Gold ove compatibile, riportare le metriche finali e congelare configurazioni/output.
'''
    provenance = f'''# Gap di provenance: stato del registro STEP 10

**Risultato del controllo:** {certified}/{raw_count} righe di questo mapping hanno `provenance_certified=YES`.
Questo campo non costituisce un audit indipendente del database e non prova che le evidenze non esistano nei file originali.

Il registro che abbiamo analizzato contiene identificativi di predicato, richiesta embedding, gruppo candidato e stato QA, ma **non certifica** il join assertion → report → chunk → evidence span → offset originale.

## Verifica separata necessaria (Cancello 2)

Per ogni asserzione originale servono almeno: `assertion_id`, `report_id`, `chunk_id`, `evidence_sentence` o `evidence_span_id`, offset assoluti validati nel report sorgente, versione del modello/prompt, soggetto/oggetto o ruoli.

Calcolare sul **Layer 1** il numero di archi osservati e quanti hanno riferimenti verificabili fino alla frase sorgente. Il requisito del piano e **100%**; non inferire tale percentuale dai {raw_count} predicati raw, che sono un'unita diversa dalle asserzioni.

Fino al superamento del gate, mantenere `canonical_predicate_id` e `canonical_predicate_name` vuoti. Questa vista permette soltanto di confrontare forme tipograficamente normalizzate.
'''
    out = {
        'raw_to_orthographic_view.csv': as_csv(OUTPUT_COLUMNS, result),
        'orthographic_normalization_decisions.csv': as_csv(DECISION_COLUMNS, decisions),
        'step10_11_baseline_metrics.json': as_json(metrics),
        'step10_11_baseline_results.md': report.encode('utf-8'),
        'provenance_gap_report.md': provenance.encode('utf-8'),
    }
    return out, metrics


def run(root: Path, export: bool) -> dict:
    rows, orthos, summary, previous_manifest, config = read_inputs(root)
    outputs, metrics = build(rows, orthos, summary, config)
    print(f'INPUT PASS: raw={metrics["raw_predicates"]} | embedding={metrics["embedding_requests"]} | '
          f'gruppi candidati={metrics["candidate_groups_not_approved"]} | baseline SHA256 PASS')
    print(f'NFKC PASS: forme={metrics["orthographic_effective_predicates"]} | classi duplicate={metrics["orthographic_duplicate_classes"]} | '
          f'ratio ortografico={metrics["orthographic_only_compression_ratio"]:.8f}x | merge semantici=0')
    if not export:
        print('CHECK-ONLY PASS: nessuna scrittura, zero Azure/Neo4j')
        return metrics
    manifest = {
        'version': VERSION, 'source_baseline_manifest_sha256': sha((root / BASE / 'manifest.json').read_bytes()),
        'config_path': str(CONFIG), 'config_sha256': sha((root / CONFIG).read_bytes()),
        'outputs_sha256': {name: sha(data) for name, data in sorted(outputs.items())},
        'canonical_approval': False, 'semantic_merges': 0,
    }
    outputs['manifest.json'] = as_json(manifest)
    target = root / OUT
    if target.exists():
        present = {p.name for p in target.iterdir()}
        if present == set(outputs) and all((target / name).is_file() and (target / name).read_bytes() == data for name, data in outputs.items()):
            print('EXPORT IDEMPOTENTE PASS: output gia presenti e identici')
            return metrics
        raise ValueError('Cartella di output gia presente e non identica: STOP, nessuna sovrascrittura')
    target.mkdir(parents=True, exist_ok=False)
    for name, data in outputs.items():
        (target / name).write_bytes(data)
    print(f'EXPORT PASS: {target} | vista NFKC versionata, metriche baseline, gap provenance')
    return metrics


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check-only', action='store_true')
    mode.add_argument('--export', action='store_true')
    parser.add_argument('--root', type=Path, default=Path.cwd())
    args = parser.parse_args()
    try:
        run(args.root, export=args.export)
        return 0
    except (ValueError, OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError) as exc:
        print(f'ERRORE: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
